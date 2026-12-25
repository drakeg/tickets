"""Paperclip status proposals are suggestions, never unapproved ticket writes."""
import hashlib
import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .integration_review import review_integration_proposal
from .services import bulk_update_ticket_status
from .models import IntegrationCredential, IntegrationProposal, Issue, IssueChange, Priority


class IntegrationProposalTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.service_user = User.objects.create_user(username="agent-reader")
        grants = Permission.objects.filter(
            content_type__app_label="issues",
            codename__in=("view_issue", "add_integrationproposal"),
        )
        self.service_user.user_permissions.add(*grants)
        self.token = "sd1_" + "C" * 43
        self.credential = IntegrationCredential.objects.create(
            name="Propose-only agent",
            user=self.service_user,
            token_hash=hashlib.sha256(self.token.encode()).hexdigest(),
            can_propose=True,
        )
        self.ticket = Issue.objects.create(
            requestor_name="Synthetic", summary="Help needed",
            description="Human review is mandatory",
            priority=Priority.objects.create(name="Standard"),
            pub_date=timezone.now(),
            issue_open=True,
        )
        self.endpoint = reverse("integration_api:proposals")
        self.payload = {
            "ticket_id": self.ticket.pk,
            "external_ref": "company-one:paperclip-issue-123",
            "action": "close",
            "rationale": "Agent recommends closing after testing.",
        }
        self.api = Client(enforce_csrf_checks=True)

    def post(self, payload=None, token=None):
        return self.api.post(
            self.endpoint,
            data=json.dumps(self.payload if payload is None else payload),
            content_type="application/json",
            HTTP_AUTHORIZATION="Bearer " + (token or self.token),
        )

    def test_proposal_is_created_once_without_touching_ticket(self):
        response = self.post()
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["proposal"]["status"], "pending")
        self.ticket.refresh_from_db()
        self.assertTrue(self.ticket.issue_open)
        self.assertEqual(IssueChange.objects.count(), 0)
        second = self.post()
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["proposal"]["id"], response.json()["proposal"]["id"])
        self.assertEqual(IntegrationProposal.objects.count(), 1)
        self.assertEqual(IssueChange.objects.count(), 0)

    def test_idempotency_conflict_does_not_mutate_previous_proposal(self):
        self.assertEqual(self.post().status_code, 201)
        changed = dict(self.payload, action="reopen")
        response = self.post(changed)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(IntegrationProposal.objects.get().action, "close")

    def test_invalid_inputs_and_missing_ticket_fail_closed(self):
        for payload in (
            {"ticket_id": self.ticket.pk, "external_ref": "e"},
            dict(self.payload, ticket_id=True),
            dict(self.payload, ticket_id=99999),
            dict(self.payload, action="delete"),
            dict(self.payload, external_ref="../../bad"),
            dict(self.payload, rationale=""),
            dict(self.payload, rationale="x" * 2500),
        ):
            result = self.post(payload)
            self.assertIn(result.status_code, (400, 404))
        self.assertEqual(IntegrationProposal.objects.count(), 0)

    def test_no_scope_or_permission_cannot_submit_or_read(self):
        self.credential.can_propose = False
        self.credential.save(update_fields=["can_propose"])
        self.assertEqual(self.post().status_code, 403)
        self.credential.can_propose = True
        self.credential.save(update_fields=["can_propose"])
        self.service_user.user_permissions.clear()
        self.assertEqual(self.post().status_code, 403)

    def test_proposal_status_read_is_scoped_to_credential(self):
        proposal_id = self.post().json()["proposal"]["id"]
        path = reverse("integration_api:proposal", args=[proposal_id])
        response = self.api.get(path, HTTP_AUTHORIZATION="Bearer " + self.token)
        self.assertEqual(response.status_code, 200)
        other_token = "sd1_" + "D" * 43
        IntegrationCredential.objects.create(
            name="Other connector", user=self.service_user, can_propose=True,
            token_hash=hashlib.sha256(other_token.encode()).hexdigest(),
        )
        self.assertEqual(
            self.api.get(path, HTTP_AUTHORIZATION="Bearer " + other_token).status_code,
            404,
        )

    def test_only_authorized_human_can_approve_and_audit(self):
        proposal_id = self.post().json()["proposal"]["id"]
        with self.assertRaises(PermissionDenied):
            review_integration_proposal(proposal_id, self.service_user, approve=True)
        reviewer = get_user_model().objects.create_user(
            username="reviewer", password="synthetic-password", is_staff=True
        )
        reviewer.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="issues",
            codename__in=("view_issue", "change_issue", "change_integrationproposal"),
        ))
        self.assertTrue(review_integration_proposal(proposal_id, reviewer, approve=True))
        self.ticket.refresh_from_db()
        self.assertFalse(self.ticket.issue_open)
        change = IssueChange.objects.get()
        self.assertEqual(change.actor, reviewer)
        proposal = IntegrationProposal.objects.get(pk=proposal_id)
        self.assertEqual(proposal.status, "approved")
        self.assertEqual(proposal.reviewed_by, reviewer)
        self.assertIsNotNone(proposal.reviewed_at)
        self.assertFalse(review_integration_proposal(proposal_id, reviewer, approve=True))
        self.assertEqual(IssueChange.objects.count(), 1)
        path = reverse("integration_api:proposal", args=[proposal_id])
        self.assertEqual(
            self.api.get(path, HTTP_AUTHORIZATION="Bearer " + self.token).json()["proposal"]["status"],
            "approved",
        )

    def test_rejection_never_mutates_ticket(self):
        proposal_id = self.post().json()["proposal"]["id"]
        reviewer = get_user_model().objects.create_superuser(
            username="admin-reviewer", password="synthetic-password", email=""
        )
        self.assertTrue(review_integration_proposal(proposal_id, reviewer, approve=False))
        self.assertEqual(IntegrationProposal.objects.get().status, "rejected")
        self.ticket.refresh_from_db()
        self.assertTrue(self.ticket.issue_open)
        self.assertFalse(IssueChange.objects.exists())

    def test_admin_bulk_review_action_requires_human_session(self):
        proposal_id = self.post().json()["proposal"]["id"]
        reviewer = get_user_model().objects.create_superuser(
            username="staff-reviewer", email="", password="test-admin-password"
        )
        url = reverse("admin:issues_integrationproposal_changelist")
        self.client.force_login(reviewer)
        response = self.client.post(url, {
            "action": "approve_selected",
            "_selected_action": [str(proposal_id)],
            "index": "0",
        })
        self.assertEqual(response.status_code, 302)
        self.ticket.refresh_from_db()
        self.assertFalse(self.ticket.issue_open)
        self.assertEqual(IntegrationProposal.objects.get(pk=proposal_id).reviewed_by, reviewer)
        self.assertEqual(IssueChange.objects.count(), 1)

    def test_state_change_after_proposal_marks_it_stale(self):
        proposal_id = self.post().json()["proposal"]["id"]
        reviewer = get_user_model().objects.create_superuser(
            username="state-editor", email="", password="testing-only"
        )
        bulk_update_ticket_status(
            Issue.objects.filter(pk=self.ticket.pk), False, reviewer
        )
        self.assertFalse(review_integration_proposal(proposal_id, reviewer, approve=True))
        proposal = IntegrationProposal.objects.get(pk=proposal_id)
        self.assertEqual(proposal.status, "stale")
        self.assertEqual(proposal.reviewed_by, reviewer)
        self.assertIsNotNone(proposal.reviewed_at)
        self.ticket.refresh_from_db()
        self.assertFalse(self.ticket.issue_open)
        self.assertEqual(IssueChange.objects.count(), 1)
        self.assertFalse(review_integration_proposal(proposal_id, reviewer, approve=True))
        self.assertEqual(IssueChange.objects.count(), 1)
        result = self.api.get(
            reverse("integration_api:proposal", args=[proposal_id]),
            HTTP_AUTHORIZATION="Bearer " + self.token,
        )
        self.assertEqual(result.json()["proposal"]["status"], "stale")

    def test_even_reverted_ticket_state_invalidates_old_proposal(self):
        proposal_id = self.post().json()["proposal"]["id"]
        reviewer = get_user_model().objects.create_superuser(
            username="reverting-editor", email="", password="testing-only"
        )
        bulk_update_ticket_status(
            Issue.objects.filter(pk=self.ticket.pk), False, reviewer
        )
        bulk_update_ticket_status(
            Issue.objects.filter(pk=self.ticket.pk), True, reviewer
        )
        self.ticket.refresh_from_db()
        self.assertTrue(self.ticket.issue_open)
        self.assertFalse(review_integration_proposal(proposal_id, reviewer, approve=True))
        self.assertEqual(IntegrationProposal.objects.get(pk=proposal_id).status, "stale")
        self.assertEqual(IssueChange.objects.count(), 2)

    def test_legacy_pending_proposal_without_snapshot_cannot_be_approved(self):
        legacy = IntegrationProposal.objects.create(
            issue=self.ticket,
            credential=self.credential,
            external_ref="legacy-import:1",
            action="close",
            rationale="Saved before precondition migration",
        )
        reviewer = get_user_model().objects.create_superuser(
            username="legacy-reviewer", email="", password="testing-only"
        )
        self.assertFalse(review_integration_proposal(legacy.pk, reviewer, approve=True))
        self.assertEqual(IntegrationProposal.objects.get(pk=legacy.pk).status, "stale")
        self.ticket.refresh_from_db()
        self.assertTrue(self.ticket.issue_open)
        self.assertFalse(IssueChange.objects.exists())

    def test_proposal_captures_precondition_and_retries_cannot_reset_it(self):
        self.assertEqual(self.post().status_code, 201)
        proposal = IntegrationProposal.objects.get()
        self.assertIs(proposal.expected_issue_open, True)
        self.assertIsNone(proposal.expected_change_id)
        reviewer = get_user_model().objects.create_superuser(
            username="retry-editor", email="", password="testing-only"
        )
        bulk_update_ticket_status(
            Issue.objects.filter(pk=self.ticket.pk), False, reviewer
        )
        self.assertEqual(self.post().status_code, 200)
        proposal.refresh_from_db()
        self.assertTrue(proposal.expected_issue_open)
        self.assertIsNone(proposal.expected_change_id)
        self.assertFalse(review_integration_proposal(proposal.pk, reviewer, approve=True))
