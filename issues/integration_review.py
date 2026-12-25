"""Human-only approval/rejection for external suggestions."""
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from .models import IntegrationProposal, Issue
from .services import bulk_update_ticket_status


@transaction.atomic
def review_integration_proposal(proposal_id, actor, approve):
    """Review once, with audited ticket status change only on human approval.

    Returns False if the proposal has already been decided. No agent bearer
    credential can invoke this function through the public integration API.
    """
    if (
        not actor.is_authenticated or not actor.is_active or not actor.is_staff
        or not actor.has_perms((
            "issues.view_issue",
            "issues.change_issue",
            "issues.change_integrationproposal",
        ))
    ):
        raise PermissionDenied("A staff ticket editor must review this proposal.")

    proposal = IntegrationProposal.objects.select_for_update().get(pk=proposal_id)
    if proposal.status != "pending":
        return False
    if approve:
        # Revalidate against the latest committed ticket state. A later
        # staff update, assignment, or priority change invalidates an
        # earlier agent proposal even if the status changed back.
        current = Issue.objects.select_for_update().get(pk=proposal.issue_id)
        current_change_id = (
            current.changes.order_by("-pk")
            .values_list("pk", flat=True).first()
        )
        if (
            proposal.expected_issue_open is None
            or current.issue_open != proposal.expected_issue_open
            or current_change_id != proposal.expected_change_id
        ):
            # Existing pre-migration drafts lack a trustworthy snapshot:
            # invalidate them rather than approving unverified old state.
            proposal.status = "stale"
            proposal.reviewed_by = actor
            proposal.reviewed_at = timezone.now()
            proposal.save(update_fields=("status", "reviewed_by", "reviewed_at"))
            return False
        desired_open = proposal.action == "reopen"
        bulk_update_ticket_status(
            Issue.objects.filter(pk=proposal.issue_id), desired_open, actor
        )
    proposal.status = "approved" if approve else "rejected"
    proposal.reviewed_by = actor
    proposal.reviewed_at = timezone.now()
    proposal.save(update_fields=("status", "reviewed_by", "reviewed_at"))
    return True
