"""Read-only, versioned ServDesk contract for external orchestrators.

Separate from Djoser's account API. Bearer tokens are hashes in the database,
issued in Django admin, and bound to the service user's ordinary RBAC grants.
"""
import hashlib
import json
import re

from django.conf import settings
from django.db import transaction
from django.views.decorators.csrf import csrf_exempt
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import IntegrationCredential, IntegrationProposal, Issue, IssueChange


TOKEN_PATTERN = re.compile(r"^sd1_[A-Za-z0-9_-]{43}$")
MAX_PAGE_SIZE = 100


def _json(body, status=200):
    response = JsonResponse(body, status=status)
    response["Cache-Control"] = "private, no-store"
    response["Vary"] = "Authorization"
    return response


def _reject(code, status):
    response = _json({"error": {"code": code}}, status)
    if status == 401:
        response["WWW-Authenticate"] = 'Bearer realm="ServDesk integration"'
    return response


def _authorize(request):
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None, _reject("unauthorized", 401)
    token = header[7:]
    if not TOKEN_PATTERN.fullmatch(token):
        return None, _reject("unauthorized", 401)
    digest = hashlib.sha256(token.encode("ascii")).hexdigest()
    credential = (
        IntegrationCredential.objects.select_related("user")
        .filter(token_hash=digest, is_active=True)
        .first()
    )
    if credential is None or (credential.expires_at and credential.expires_at <= timezone.now()):
        return None, _reject("unauthorized", 401)
    user = credential.user
    if not user.is_active or user.is_superuser or not user.has_perm("issues.view_issue"):
        return None, _reject("forbidden", 403)

    # The default LocMemCache limit is per process. Operators must configure a
    # shared atomic-increment cache at the ingress for a multi-worker deployment.
    limit = getattr(settings, "SERVICEDESK_API_REQUESTS_PER_MINUTE", 120)
    if not isinstance(limit, int) or limit <= 0:
        return None, _reject("unavailable", 503)
    bucket = int(timezone.now().timestamp()) // 60
    key = f"servdesk-api-throttle:{digest}:{bucket}"
    cache.add(key, 0, timeout=120)
    try:
        count = cache.incr(key)
    except ValueError:
        # Expired between add/incr; fail closed until a new bucket.
        return None, _reject("rate_limited", 429)
    if count > limit:
        response = _reject("rate_limited", 429)
        response["Retry-After"] = str(60 - int(timezone.now().timestamp()) % 60)
        return None, response
    return credential, None


def _ticket(ticket, detail=False):
    value = {
        "id": ticket.pk,
        "external_id": f"servdesk:ticket:{ticket.pk}",
        "summary": ticket.summary,
        "status": "open" if ticket.issue_open else "closed",
        "priority": {"id": ticket.priority_id, "name": ticket.priority.name},
        "assignee": (
            {"id": ticket.assigned_id, "username": ticket.assigned.get_username()}
            if ticket.assigned_id else None
        ),
        "created_at": ticket.pub_date.isoformat(),
        "web_path": f"/issues/issues/{ticket.pk}/",
    }
    if detail:
        value["description"] = ticket.description
        value["requestor"] = ticket.requestor_name
    return value


@require_GET
def health(request):
    # No installation secrets, account counts or private records.
    return _json({
        "service": "servdesk",
        "contract": "integration.v1",
        "capabilities": ["tickets.read", "tickets.propose", "tickets.events"],
    })


@require_GET
def list_tickets(request):
    _, rejected = _authorize(request)
    if rejected is not None:
        return rejected
    try:
        limit = int(request.GET.get("limit", "50"))
        if not 1 <= limit <= MAX_PAGE_SIZE:
            raise ValueError
        before_cursor = request.GET.get("before_id")
        after_cursor = request.GET.get("after_id")
        if before_cursor is not None and after_cursor is not None:
            raise ValueError
        for cursor in (before_cursor, after_cursor):
            if cursor is not None and (
                not cursor.isascii()
                or not cursor.isdecimal()
                or not 1 <= len(cursor) <= 18
                or int(cursor) >= 2**63
            ):
                raise ValueError
        before_id = int(before_cursor) if before_cursor is not None else None
        after_id = int(after_cursor) if after_cursor is not None else None
    except (ValueError, TypeError):
        return _reject("invalid_pagination", 400)
    status = request.GET.get("status", "all")
    if status not in ("all", "open", "closed"):
        return _reject("invalid_status", 400)
    ascending = after_id is not None
    queryset = Issue.objects.select_related("priority", "assigned").order_by(
        "pk" if ascending else "-pk"
    )
    if status != "all":
        queryset = queryset.filter(issue_open=(status == "open"))
    if before_id is not None:
        queryset = queryset.filter(pk__lt=before_id)
    if after_id is not None:
        queryset = queryset.filter(pk__gt=after_id)
    records = list(queryset[:limit + 1])
    has_more = len(records) > limit
    page = records[:limit]
    # Ascending discovery must persist its last seen ID even on the final
    # page, so the next poll resumes strictly after the known high-water mark.
    # Existing descending queue pagination deliberately keeps its old
    # None-on-final-page contract.
    if ascending:
        next_cursor = str(page[-1].pk) if page else str(after_id)
    else:
        next_cursor = str(page[-1].pk) if has_more and page else None
    return _json({
        "contract": "integration.v1",
        "items": [_ticket(issue) for issue in page],
        "next_cursor": next_cursor,
        "has_more": has_more,
    })


@require_GET
def ticket_detail(request, issue_id):
    _, rejected = _authorize(request)
    if rejected is not None:
        return rejected
    issue = (
        Issue.objects.select_related("priority", "assigned")
        .filter(pk=issue_id).first()
    )
    if issue is None:
        return _reject("not_found", 404)
    return _json({"contract": "integration.v1", "ticket": _ticket(issue, detail=True)})


def _proposal_data(proposal):
    return {
        "id": proposal.pk,
        "external_ref": proposal.external_ref,
        "ticket_id": proposal.issue_id,
        "action": proposal.action,
        "status": proposal.status,
        "created_at": proposal.created_at.isoformat(),
        "reviewed_at": proposal.reviewed_at.isoformat() if proposal.reviewed_at else None,
    }


@csrf_exempt
@require_POST
def propose_status(request):
    """Untrusted agent suggestion only. Cannot mutate an Issue."""
    credential, rejected = _authorize(request)
    if rejected is not None:
        return rejected
    if not credential.can_propose or not credential.user.has_perm("issues.add_integrationproposal"):
        return _reject("forbidden", 403)
    if request.content_type != "application/json" or len(request.body) > 4096:
        return _reject("invalid_payload", 400)
    try:
        payload = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return _reject("invalid_payload", 400)
    if not isinstance(payload, dict) or set(payload) != {
        "ticket_id", "external_ref", "action", "rationale"
    }:
        return _reject("invalid_payload", 400)
    ticket_id = payload["ticket_id"]
    external_ref = payload["external_ref"]
    action = payload["action"]
    rationale = payload["rationale"]
    if (
        type(ticket_id) is not int or not 1 <= ticket_id < 2**63
        or not isinstance(external_ref, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", external_ref)
        or action not in ("close", "reopen")
        or not isinstance(rationale, str) or not 1 <= len(rationale.strip()) <= 2000
    ):
        return _reject("invalid_payload", 400)
    # Capture the version while holding the issue row lock. A different
    # writer cannot change ticket state between this capture and insertion.
    # The DB uniqueness constraint protects concurrent delivery/retries.
    with transaction.atomic():
        ticket = Issue.objects.select_for_update().filter(pk=ticket_id).first()
        if ticket is None:
            return _reject("not_found", 404)
        last_change_id = (
            IssueChange.objects.filter(issue_id=ticket.pk)
            .order_by("-pk").values_list("pk", flat=True).first()
        )
        proposal, created = IntegrationProposal.objects.get_or_create(
            credential=credential,
            external_ref=external_ref,
            defaults={
                "issue_id": ticket_id,
                "action": action,
                "rationale": rationale,
                "expected_issue_open": ticket.issue_open,
                "expected_change_id": last_change_id,
            },
        )
    if (
        proposal.issue_id != ticket_id
        or proposal.action != action
        or proposal.rationale != rationale
    ):
        return _reject("idempotency_conflict", 409)
    return _json(
        {"contract": "integration.v1", "proposal": _proposal_data(proposal)},
        status=201 if created else 200,
    )


@require_GET
def proposal_detail(request, proposal_id):
    credential, rejected = _authorize(request)
    if rejected is not None:
        return rejected
    if not credential.can_propose or not credential.user.has_perm("issues.add_integrationproposal"):
        return _reject("forbidden", 403)
    proposal = IntegrationProposal.objects.filter(
        pk=proposal_id, credential=credential
    ).first()
    if proposal is None:
        return _reject("not_found", 404)
    return _json({"contract": "integration.v1", "proposal": _proposal_data(proposal)})


@require_GET
def ticket_events(request):
    """Monotonic, read-only cursor over audited ticket changes.

    Creation/deletion events are not available yet; consumers must initially
    enumerate tickets and periodically reconcile the full list.
    """
    _, rejected = _authorize(request)
    if rejected is not None:
        return rejected
    try:
        limit = int(request.GET.get("limit", "50"))
        if not 1 <= limit <= MAX_PAGE_SIZE:
            raise ValueError
        cursor = request.GET.get("after_id", "0")
        if not cursor.isascii() or not cursor.isdecimal() or not 1 <= len(cursor) <= 18:
            raise ValueError
        after_id = int(cursor)
    except (ValueError, TypeError):
        return _reject("invalid_pagination", 400)

    changes = list(
        IssueChange.objects.filter(pk__gt=after_id)
        .order_by("pk")[:limit + 1]
    )
    has_more = len(changes) > limit
    page = changes[:limit]
    events = [{
        "event_id": change.pk,
        "type": "ticket.updated",
        "ticket_id": change.issue_id,
        "occurred_at": change.created_at.isoformat(),
        "before": change.before,
        "after": change.after,
    } for change in page]
    last = page[-1].pk if page else after_id
    return _json({
        "contract": "integration.v1",
        "events": events,
        "next_cursor": str(last),
        "has_more": has_more,
    })
