"""Read-only, versioned ServDesk contract for external orchestrators.

Separate from Djoser's account API. Bearer tokens are hashes in the database,
issued in Django admin, and bound to the service user's ordinary RBAC grants.
"""
import hashlib
import re

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET

from .models import IntegrationCredential, Issue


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
        "capabilities": ["tickets.read"],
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
        cursor = request.GET.get("before_id")
        if cursor is not None:
            if not cursor.isascii() or not cursor.isdecimal() or not 1 <= len(cursor) <= 18:
                raise ValueError
            before_id = int(cursor)
        else:
            before_id = None
    except (ValueError, TypeError):
        return _reject("invalid_pagination", 400)
    status = request.GET.get("status", "all")
    if status not in ("all", "open", "closed"):
        return _reject("invalid_status", 400)
    queryset = Issue.objects.select_related("priority", "assigned").order_by("-pk")
    if status != "all":
        queryset = queryset.filter(issue_open=(status == "open"))
    if before_id is not None:
        queryset = queryset.filter(pk__lt=before_id)
    records = list(queryset[:limit + 1])
    has_more = len(records) > limit
    page = records[:limit]
    return _json({
        "contract": "integration.v1",
        "items": [_ticket(issue) for issue in page],
        "next_cursor": str(page[-1].pk) if has_more and page else None,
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
