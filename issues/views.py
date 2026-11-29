import csv
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.db.models import Q
from django.contrib.auth.decorators import login_required, permission_required
from django.views.decorators.http import require_http_methods, require_POST

from .models import Issue, IssueChange, Priority
from .forms import IssueForm, IssueTriageForm
from .services import bulk_update_ticket_status, claim_unassigned_ticket, release_own_ticket, update_ticket

def _safe_spreadsheet_cell(value):
    """Avoid formula execution in CSV readers such as Excel or Sheets."""
    text = str(value) if value is not None else ''
    if text.lstrip(' \t\r\n').startswith(('=', '+', '-', '@')):
        return "'" + text
    return text


class _CSVWriter:
    def write(self, value):
        return value


def _ticket_csv(queryset, ordering):
    writer = csv.writer(_CSVWriter())

    def rows():
        yield writer.writerow((
            'Ticket ID', 'Summary', 'Requestor', 'Description',
            'Priority', 'Assignee', 'Status', 'Created (ISO 8601)',
        ))
        for ticket in queryset.select_related('priority', 'assigned').order_by(
            *ordering
        ).iterator(chunk_size=500):
            yield writer.writerow((
                ticket.pk, _safe_spreadsheet_cell(ticket.summary),
                _safe_spreadsheet_cell(ticket.requestor_name),
                _safe_spreadsheet_cell(ticket.description),
                _safe_spreadsheet_cell(ticket.priority.name),
                _safe_spreadsheet_cell(
                    ticket.assigned.get_username() if ticket.assigned_id else 'Unassigned'
                ),
                'Open' if ticket.issue_open else 'Closed',
                ticket.pub_date.isoformat(),
            ))

    response = StreamingHttpResponse(rows(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="servdesk-tickets.csv"'
    response['Cache-Control'] = 'private, no-store'
    return response


def _issue_list(request, queryset, title):
    # Offer only users who have assignments within the current queue scope.
    assignees = get_user_model().objects.filter(
        pk__in=queryset.exclude(assigned__isnull=True).values('assigned_id')
    ).order_by('username', 'pk')
    status = request.GET.get('status', 'all')
    if status not in ('all', 'open', 'closed'):
        status = 'all'
    if status != 'all':
        queryset = queryset.filter(issue_open=(status == 'open'))
    priority = request.GET.get('priority', '')
    priorities = Priority.objects.order_by('name', 'pk')
    if priority and priority.isdecimal() and priorities.filter(pk=priority).exists():
        queryset = queryset.filter(priority_id=priority)
    else:
        priority = ''
    assignee = request.GET.get('assignee', '')
    if assignee == 'unassigned':
        queryset = queryset.filter(assigned__isnull=True)
    elif (
        assignee.isdecimal() and len(assignee) <= 18
        and assignees.filter(pk=assignee).exists()
    ):
        queryset = queryset.filter(assigned_id=assignee)
    else:
        assignee = ''
    age = request.GET.get('age', '')
    # Only open tickets older than the selected age: closed tickets do not
    # contribute to the aging queue, even when status=all.
    if age in ('1', '3', '7'):
        queryset = queryset.filter(
            issue_open=True,
            pub_date__lte=timezone.now() - timedelta(days=int(age)),
        )
    else:
        age = ''
    sort = request.GET.get('sort', 'newest')
    if sort not in ('newest', 'oldest'):
        sort = 'newest'
    ordering = ('pub_date', 'pk') if sort == 'oldest' else ('-pub_date', '-pk')
    if request.method == 'GET' and request.GET.get('export') == 'csv':
        return _ticket_csv(queryset, ordering)
    page = Paginator(
        queryset.select_related('assigned', 'priority').order_by(*ordering), 15
    ).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    params.pop('export', None)
    return render(request, 'issue/issue_list.html', {
        'issue_list': page.object_list,
        'page_obj': page,
        'queue_title': title,
        'status': status,
        'sort': sort,
        'age': age,
        'priority': priority,
        'priorities': priorities,
        'assignee': assignee,
        'assignees': assignees,
        'pagination_query': params.urlencode(),
    })


@login_required
@permission_required('issues.view_issue', raise_exception=True)
def index(request):
    return _issue_list(request, Issue.objects.all(), 'All tickets')


@login_required
@permission_required('issues.view_issue', raise_exception=True)
def issues(request, issue_id):
    issue = get_object_or_404(Issue, pk=issue_id)
    history = None
    if request.user.has_perm('issues.change_issue'):
        history = Paginator(issue.changes.all(), 10).get_page(request.GET.get('history_page'))
    return render(request, 'issue/issue_single.html', {'issue': issue, 'history': history})


@login_required
@permission_required('issues.view_issue', raise_exception=True)
def my_issues(request):
    return _issue_list(request, Issue.objects.filter(assigned=request.user), 'Assigned to me')


@login_required
@permission_required('issues.view_issue', raise_exception=True)
def unassigned_issues(request):
    return _issue_list(request, Issue.objects.filter(assigned__isnull=True), 'Unassigned tickets')


@login_required
@permission_required(('issues.view_issue', 'issues.add_issue', 'issues.view_priority'), raise_exception=True)
@require_http_methods(['GET', 'POST'])
def issue_new(request):
    if request.method == "POST":
        form = IssueForm(request.POST)
        if form.is_valid():
            issue = form.save(commit=False)
            issue.requestor_name = request.user.username
            issue.pub_date = timezone.now()
            issue.save()
            return redirect('issues:issue', issue_id=issue.pk)
    else:
        form = IssueForm()
    return render(request, 'issue/issue_new.html', {'form': form})


@login_required
@permission_required('issues.view_issue', raise_exception=True)
def search(request):
    query = request.GET.get('q', '').strip()
    issue_list = Issue.objects.none()
    if query:
        criteria = (
            Q(summary__icontains=query)
            | Q(description__icontains=query)
            | Q(requestor_name__icontains=query)
            | Q(assigned__username__icontains=query)
            | Q(priority__name__icontains=query)
        )
        # Exact numeric ticket lookups are common in support handoffs.
        # Bound the length before integer conversion to avoid enormous PK
        # values or database integer overflow for attacker-controlled input.
        if query.isdecimal() and len(query) <= 18:
            criteria |= Q(pk=int(query))
        issue_list = Issue.objects.filter(criteria)
    return _issue_list(request, issue_list, 'Search results')


@login_required
@permission_required(('issues.view_issue', 'issues.change_issue', 'issues.view_priority'), raise_exception=True)
@require_http_methods(['GET', 'POST'])
def issue_edit(request, issue_id):
    issue = get_object_or_404(Issue, pk=issue_id)
    if request.method == 'POST':
        try:
            form = update_ticket(issue.pk, request.POST, request.user)
        except Issue.DoesNotExist:
            raise Http404('Ticket not found')
        if not form.errors:
            return redirect('issues:issue', issue_id=issue.pk)
    else:
        form = IssueTriageForm(instance=issue)
    return render(request, 'issue/issue_edit.html', {'issue': issue, 'form': form})


@login_required
@permission_required(('issues.view_issue', 'issues.change_issue'), raise_exception=True)
@require_POST
def issue_quick_status(request, issue_id):
    """Perform one audited status transition using the existing bulk service."""
    action = request.POST.get('action', '')
    if action not in ('close', 'reopen'):
        from django.http import HttpResponseBadRequest
        return HttpResponseBadRequest('Choose close or reopen.')
    issue = get_object_or_404(Issue, pk=issue_id)
    bulk_update_ticket_status(
        Issue.objects.filter(pk=issue.pk), action == 'reopen', request.user,
    )
    return redirect('issues:issue', issue_id=issue.pk)


@login_required
@permission_required(('issues.view_issue', 'issues.change_issue'), raise_exception=True)
def issue_history_csv(request, issue_id):
    """Download this ticket's audit history without relaxing existing permissions."""
    issue = get_object_or_404(Issue, pk=issue_id)
    writer = csv.writer(_CSVWriter())

    def rows():
        yield writer.writerow((
            'Ticket ID', 'Changed (ISO 8601)', 'Actor',
            'Previous status', 'New status', 'Previous priority', 'New priority',
            'Previous assignee', 'New assignee',
        ))
        for change in IssueChange.objects.filter(issue=issue).order_by(
            '-created_at', '-pk',
        ).iterator(chunk_size=500):
            before, after = change.before, change.after
            yield writer.writerow((
                issue.pk, change.created_at.isoformat(),
                _safe_spreadsheet_cell(change.actor_name),
                _safe_spreadsheet_cell(before.get('status', '')),
                _safe_spreadsheet_cell(after.get('status', '')),
                _safe_spreadsheet_cell(before.get('priority', {}).get('name', '')),
                _safe_spreadsheet_cell(after.get('priority', {}).get('name', '')),
                _safe_spreadsheet_cell(before.get('assigned', {}).get('name', '')),
                _safe_spreadsheet_cell(after.get('assigned', {}).get('name', '')),
            ))

    response = StreamingHttpResponse(rows(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = (
        f'attachment; filename="servdesk-ticket-{issue.pk}-history.csv"'
    )
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
@permission_required(('issues.view_issue', 'issues.change_issue'), raise_exception=True)
@require_POST
def issue_claim(request, issue_id):
    """Claim an open, unassigned ticket with a single audited POST."""
    try:
        claimed = claim_unassigned_ticket(issue_id, request.user)
    except Issue.DoesNotExist:
        raise Http404('Ticket not found')
    if not claimed:
        return HttpResponse(
            'This ticket is already assigned or closed. Refresh the queue.',
            status=409,
        )
    return redirect('issues:issue', issue_id=issue_id)


@login_required
@permission_required(('issues.view_issue', 'issues.change_issue'), raise_exception=True)
@require_POST
def issue_release(request, issue_id):
    """Return an owned open ticket to the unassigned queue."""
    try:
        released = release_own_ticket(issue_id, request.user)
    except Issue.DoesNotExist:
        raise Http404('Ticket not found')
    if not released:
        return HttpResponse(
            'You may only release your own open ticket. Refresh the queue.',
            status=409,
        )
    return redirect('issues:issue', issue_id=issue_id)
