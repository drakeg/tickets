"""API event feed uses stable audit-event IDs without credential leakage."""
import hashlib

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import IntegrationCredential, Issue, IssueChange, Priority


class IntegrationEventFeedTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="event-reader")
        user.user_permissions.add(Permission.objects.get(
            content_type__app_label="issues",
            content_type__model="issue",
            codename="view_issue",
        ))
        self.secret = "sd1_" + "G" * 43
        IntegrationCredential.objects.create(
            name="Event reader", user=user,
            token_hash=hashlib.sha256(self.secret.encode()).hexdigest(),
        )
        self.issue = Issue.objects.create(
            requestor_name="Synthetic",
            summary="Needs review", description="Not public",
            priority=Priority.objects.create(name="Standard"),
            pub_date=timezone.now(), issue_open=True,
        )
        self.path = reverse("integration_api:events")
        self.first = IssueChange.objects.create(
            issue=self.issue, actor=user, actor_name="Private actor",
            before={"status": "Open"}, after={"status": "Closed"},
        )
        self.second = IssueChange.objects.create(
            issue=self.issue, actor=user, actor_name="Private actor",
            before={"status": "Closed"}, after={"status": "Open"},
        )

    def get(self, **filters):
        return self.client.get(self.path, filters,
                               HTTP_AUTHORIZATION="Bearer " + self.secret)

    def test_order_and_cursor_survive_repeated_polling(self):
        first = self.get(limit="1")
        self.assertEqual(first.status_code, 200)
        body = first.json()
        self.assertEqual([e["event_id"] for e in body["events"]], [self.first.pk])
        self.assertEqual(body["next_cursor"], str(self.first.pk))
        self.assertTrue(body["has_more"])
        second = self.get(after_id=body["next_cursor"], limit="1")
        self.assertEqual([e["event_id"] for e in second.json()["events"]], [self.second.pk])
        self.assertFalse(second.json()["has_more"])
        empty = self.get(after_id=second.json()["next_cursor"])
        self.assertEqual(empty.json()["events"], [])
        self.assertEqual(empty.json()["next_cursor"], str(self.second.pk))
        new = IssueChange.objects.create(
            issue=self.issue, actor=None, actor_name="System",
            before={"status": "Open"}, after={"status": "Closed"},
        )
        follow = self.get(after_id=empty.json()["next_cursor"])
        self.assertEqual(follow.json()["events"][0]["event_id"], new.pk)

    def test_contract_minimizes_event_actor_data(self):
        response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response.json()["contract"], "integration.v1")
        item = response.json()["events"][0]
        self.assertEqual(item["type"], "ticket.updated")
        self.assertEqual(item["ticket_id"], self.issue.pk)
        self.assertEqual(item["before"]["status"], "Open")
        self.assertEqual(item["after"]["status"], "Closed")
        self.assertNotIn("actor", item)
        self.assertNotIn("Private actor", response.content.decode())

    def test_invalid_cursor_and_unauthorized_caller(self):
        self.assertEqual(self.client.get(self.path).status_code, 401)
        for arg in ({"after_id": "-1"}, {"after_id": "bad"},
                    {"after_id": "9" * 30}, {"limit": "0"},
                    {"limit": "101"}):
            self.assertEqual(self.get(**arg).status_code, 400)
        self.assertEqual(self.client.post(
            self.path, data={}, HTTP_AUTHORIZATION="Bearer " + self.secret
        ).status_code, 405)
        self.assertEqual(IssueChange.objects.count(), 2)
