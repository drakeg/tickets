"""Operator review workspace: real session/CSRF/RBAC and audited actions."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import IntegrationCredential, IntegrationProposal, Issue, IssueChange, Priority
from .services import bulk_update_ticket_status


class AgentReviewWorkspaceTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.requester = User.objects.create_user(username="external-service")
        self.reviewer = User.objects.create_user(
            username="delegated-reviewer", is_staff=True
        )
        self.reviewer.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="issues",
            codename__in=("view_issue", "change_issue", "change_integrationproposal"),
        ))
        self.credential = IntegrationCredential.objects.create(
            name="Synthetic Paperclip", user=self.requester,
            token_hash="f" * 64, can_propose=True,
        )
        self.issue = Issue.objects.create(
            requestor_name="Synthetic",
            summary="Please check network",
            description="Synthetic test description",
            priority=Priority.objects.create(name="Normal"),
            pub_date=timezone.now(), issue_open=True,
        )
        self.proposal = IntegrationProposal.objects.create(
            issue=self.issue, credential=self.credential,
            external_ref="test-org:paperclip-issue-1",
            action="close", rationale="Tested synthetic service and found it healthy.",
            expected_issue_open=True, expected_change_id=None,
        )
        self.queue_url = reverse("issues:review_queue")
        self.decision_url = reverse("issues:review_decision", args=[self.proposal.pk])
        self.strict_client = Client(enforce_csrf_checks=True)

    def test_anonymous_redirects_to_login_and_bearer_key_cannot_open(self):
        response = self.client.get(self.queue_url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])
        self.assertEqual(self.client.post(self.decision_url, {"decision": "approve"}).status_code, 302)
        response = self.client.get(self.queue_url, HTTP_AUTHORIZATION="Bearer sd1_" + "X" * 43)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.issue.issue_open)

    def test_non_staff_and_missing_review_permissions_are_forbidden(self):
        self.client.force_login(self.requester)
        self.assertEqual(self.client.get(self.queue_url).status_code, 403)
        self.assertEqual(self.client.post(self.decision_url, {"decision": "approve"}).status_code, 403)
        self.reviewer.user_permissions.clear()
        self.client.force_login(self.reviewer)
        self.assertEqual(self.client.get(self.queue_url).status_code, 403)
        self.assertEqual(self.client.post(self.decision_url, {"decision": "approve"}).status_code, 403)

    def test_review_queue_displays_context_and_filter_with_no_cache(self):
        self.client.force_login(self.reviewer)
        response = self.client.get(self.queue_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Agent reviews")
        self.assertContains(response, self.issue.summary)
        self.assertContains(response, self.proposal.rationale)
        self.assertContains(response, "Approve proposal")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(self.client.get(self.queue_url + "?status=invalid").status_code, 400)
        self.assertContains(self.client.get(self.queue_url + "?status=stale"), "No stale agent proposals")
        self.assertNotContains(self.client.get(self.queue_url + "?status=approved"), self.issue.summary)

    def test_approve_requires_post_csrf_and_audits_human_actor(self):
        self.strict_client.force_login(self.reviewer)
        self.assertEqual(self.strict_client.get(self.decision_url).status_code, 405)
        self.assertEqual(
            self.strict_client.post(self.decision_url, {"decision": "approve"}).status_code, 403
        )
        self.assertTrue(self.issue.issue_open)
        self.client.force_login(self.reviewer)
        response = self.client.post(self.decision_url, {"decision": "approve"})
        self.assertRedirects(response, self.queue_url)
        self.issue.refresh_from_db()
        self.assertFalse(self.issue.issue_open)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.status, "approved")
        self.assertEqual(self.proposal.reviewed_by, self.reviewer)
        self.assertEqual(IssueChange.objects.get().actor, self.reviewer)
        self.assertNotContains(self.client.get(self.queue_url), self.proposal.rationale)
        self.assertContains(self.client.get(self.queue_url + "?status=approved"), self.issue.summary)
        self.client.post(self.decision_url, {"decision": "approve"})
        self.assertEqual(IssueChange.objects.count(), 1)

    def test_reject_and_invalid_action_do_not_change_ticket(self):
        self.client.force_login(self.reviewer)
        self.assertEqual(self.client.post(self.decision_url, {"decision": "unexpected"}).status_code, 400)
        response = self.client.post(self.decision_url, {"decision": "reject"})
        self.assertRedirects(response, self.queue_url)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.status, "rejected")
        self.issue.refresh_from_db()
        self.assertTrue(self.issue.issue_open)
        self.assertFalse(IssueChange.objects.exists())

    def test_stale_review_never_overwrites_new_ticket_state(self):
        self.client.force_login(self.reviewer)
        bulk_update_ticket_status(Issue.objects.filter(pk=self.issue.pk), False, self.reviewer)
        response = self.client.post(self.decision_url, {"decision": "approve"})
        self.assertRedirects(response, self.queue_url)
        self.proposal.refresh_from_db()
        self.assertEqual(self.proposal.status, "stale")
        self.assertEqual(IssueChange.objects.count(), 1)
        self.assertContains(self.client.get(self.queue_url + "?status=stale"), "Please check network")

    def test_missing_proposal_returns_404_only_to_authorized_reviewer(self):
        self.client.force_login(self.reviewer)
        self.assertEqual(self.client.post(
            reverse("issues:review_decision", args=[999999]), {"decision": "approve"}
        ).status_code, 404)
