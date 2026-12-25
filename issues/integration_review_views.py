"""Human-facing review queue for external agent suggestions.

All actions run through the same transactional, audited service as Django admin.
Bearer integration credentials never grant access to these session-only views.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from .integration_review import review_integration_proposal
from .models import IntegrationProposal


REVIEW_PERMISSIONS = (
    "issues.view_issue",
    "issues.change_issue",
    "issues.change_integrationproposal",
)


def _check_reviewer(request):
    user = request.user
    if not user.is_active or not user.is_staff or not user.has_perms(REVIEW_PERMISSIONS):
        raise PermissionDenied("Ticket review requires delegated staff permissions.")


@login_required
@require_GET
def review_queue(request):
    _check_reviewer(request)
    status = request.GET.get("status", "pending")
    if status not in ("pending", "approved", "rejected", "stale", "all"):
        return HttpResponseBadRequest("Unknown review status.")
    queryset = IntegrationProposal.objects.select_related(
        "issue", "issue__priority", "credential", "reviewed_by"
    )
    if status != "all":
        queryset = queryset.filter(status=status)
    page = Paginator(queryset.order_by("-created_at", "-pk"), 20).get_page(
        request.GET.get("page")
    )
    response = render(request, "issue/integration_review_queue.html", {
        "page_obj": page,
        "proposals": page.object_list,
        "filter_status": status,
        "pending_count": IntegrationProposal.objects.filter(status="pending").count(),
    })
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@require_POST
def review_decision(request, proposal_id):
    _check_reviewer(request)
    action = request.POST.get("decision", "")
    if action not in ("approve", "reject"):
        return HttpResponseBadRequest("Choose approve or reject.")
    get_object_or_404(IntegrationProposal, pk=proposal_id)
    decided = review_integration_proposal(
        proposal_id, request.user, approve=(action == "approve")
    )
    if decided:
        messages.success(request, "Proposal approved and audited." if action == "approve"
                         else "Proposal rejected without changing the ticket.")
    else:
        messages.warning(
            request,
            "Proposal was already reviewed or is stale. No additional ticket change was made.",
        )
    return redirect("issues:review_queue")
