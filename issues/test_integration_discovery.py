"""Incremental new-ticket discovery for Paperclip, without CDC migrations."""
import hashlib

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import IntegrationCredential, Issue, IssueChange, Priority


class IncrementalTicketDiscoveryTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="ticket-discovery")
        user.user_permissions.add(Permission.objects.get(
            content_type__app_label="issues",
            content_type__model="issue",
            codename="view_issue",
        ))
        self.secret = "sd1_" + "H" * 43
        self.credential = IntegrationCredential.objects.create(
            name="Ticket discovery", user=user,
            token_hash=hashlib.sha256(self.secret.encode()).hexdigest(),
        )
        self.priority = Priority.objects.create(name="Normal")
        self.url = reverse("integration_api:tickets")

    def ticket(self, name, is_open=True):
        return Issue.objects.create(
            summary=name, description="Private synthetic test content",
            requestor_name="Synthetic", priority=self.priority,
            pub_date=timezone.now(), issue_open=is_open,
        )

    def get(self, **params):
        return self.client.get(
            self.url, params, HTTP_AUTHORIZATION="Bearer " + self.secret,
        )

    def test_new_ticket_discovery_paginates_ascending_and_resumes(self):
        first = self.ticket("First")
        second = self.ticket("Second")
        third = self.ticket("Third")
        response = self.get(after_id="0", limit="2")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            [item["id"] for item in payload["items"]], [first.pk, second.pk]
        )
        self.assertTrue(payload["has_more"])
        self.assertEqual(payload["next_cursor"], str(second.pk))
        tail = self.get(after_id=payload["next_cursor"], limit="2").json()
        self.assertEqual([row["id"] for row in tail["items"]], [third.pk])
        self.assertFalse(tail["has_more"])
        self.assertEqual(tail["next_cursor"], str(third.pk))
        empty = self.get(after_id=tail["next_cursor"]).json()
        self.assertEqual(empty["items"], [])
        self.assertEqual(empty["next_cursor"], str(third.pk))
        self.assertFalse(empty["has_more"])
        later = self.ticket("New after last poll")
        next_page = self.get(after_id=empty["next_cursor"]).json()
        self.assertEqual([row["id"] for row in next_page["items"]], [later.pk])
        self.assertEqual(next_page["next_cursor"], str(later.pk))
        self.assertEqual(IssueChange.objects.count(), 0)

    def test_legacy_descending_mode_is_unchanged(self):
        first = self.ticket("First")
        second = self.ticket("Second")
        third = self.ticket("Third")
        page = self.get(limit="2").json()
        self.assertEqual([row["id"] for row in page["items"]], [third.pk, second.pk])
        self.assertTrue(page["has_more"])
        self.assertEqual(page["next_cursor"], str(second.pk))
        tail = self.get(before_id=page["next_cursor"], limit="2").json()
        self.assertEqual([row["id"] for row in tail["items"]], [first.pk])
        self.assertIsNone(tail["next_cursor"])
        self.assertFalse(tail["has_more"])

    def test_rejects_mixed_or_invalid_cursor_inputs(self):
        self.ticket("Safe")
        for params in (
            {"after_id": "1", "before_id": "2"},
            {"after_id": "-1"},
            {"after_id": ""},
            {"after_id": "abc"},
            {"after_id": "1" * 30},
            {"after_id": str(2**63)},
            {"before_id": str(2**63)},
            {"limit": "0", "after_id": "0"},
        ):
            self.assertEqual(self.get(**params).status_code, 400, params)

    def test_mode_stays_permissioned_read_only_and_minimal(self):
        first = self.ticket("Restricted", is_open=False)
        self.assertEqual(self.client.get(self.url, {"after_id": "0"}).status_code, 401)
        response = self.get(after_id="0", status="closed")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"][0]["id"], first.pk)
        self.assertNotIn("description", response.json()["items"][0])
        self.assertNotIn("requestor", response.json()["items"][0])
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.credential.is_active = False
        self.credential.save(update_fields=["is_active"])
        self.assertEqual(self.get(after_id="0").status_code, 401)
        self.assertEqual(self.client.post(self.url, {}).status_code, 405)

    def test_initial_empty_poll_resumes_from_zero(self):
        response = self.get(after_id="0")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["next_cursor"], "0")
        self.assertFalse(response.json()["has_more"])
