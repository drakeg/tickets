"""HTTP and credential security contract for Paperclip/third-party ticket consumers."""
import hashlib
import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import IntegrationCredential, Issue, Priority


class IntegrationApiTests(TestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.operator = User.objects.create_user(
            username="integration-reader", password="safe-test-only-password"
        )
        grant = Permission.objects.get(
            content_type__app_label="issues",
            content_type__model="issue",
            codename="view_issue",
        )
        self.operator.user_permissions.add(grant)
        self.token = "sd1_" + ("A" * 43)
        self.key = IntegrationCredential.objects.create(
            name="Paperclip test", user=self.operator,
            token_hash=hashlib.sha256(self.token.encode("ascii")).hexdigest(),
        )
        self.priority = Priority.objects.create(name="Normal")
        self.first = Issue.objects.create(
            summary="First issue", description="Private description",
            requestor_name="Requester", priority=self.priority,
            pub_date=timezone.now(), issue_open=True,
        )
        self.second = Issue.objects.create(
            summary="Second issue", description="Private second",
            requestor_name="Requester", priority=self.priority,
            pub_date=timezone.now(), issue_open=False,
        )
        self.list_url = reverse("integration_api:tickets")
        self.detail_url = reverse("integration_api:ticket", args=[self.first.pk])

    def get(self, path, token=None, **data):
        headers = {} if token is None else {"HTTP_AUTHORIZATION": f"Bearer {token}"}
        return self.client.get(path, data, **headers)

    def test_health_is_public_but_not_customer_data(self):
        response = self.get(reverse("integration_api:health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["capabilities"], ["tickets.read", "tickets.propose", "tickets.events"])
        self.assertNotIn("First issue", response.content.decode())

    def test_auth_required_and_no_cookie_session_fallback(self):
        self.assertEqual(self.get(self.list_url).status_code, 401)
        self.assertEqual(self.get(self.list_url, "sd1_" + "B" * 43).status_code, 401)
        self.assertEqual(self.get(self.list_url, "invalid").status_code, 401)
        self.assertTrue(self.client.login(username="integration-reader", password="safe-test-only-password"))
        self.assertEqual(self.get(self.list_url).status_code, 401)

    def test_list_is_minimal_and_id_paginated(self):
        response = self.get(self.list_url, self.token, limit="1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response.json()["items"][0]["id"], self.second.pk)
        self.assertNotIn("description", response.json()["items"][0])
        cursor = response.json()["next_cursor"]
        self.assertEqual(cursor, str(self.second.pk))
        follow = self.get(self.list_url, self.token, limit="1", before_id=cursor)
        self.assertEqual([row["id"] for row in follow.json()["items"]], [self.first.pk])
        self.assertIsNone(follow.json()["next_cursor"])
        self.assertEqual(
            [row["id"] for row in self.get(self.list_url, self.token, status="open").json()["items"]],
            [self.first.pk],
        )

    def test_detail_requires_permission_and_returns_expected_fields(self):
        response = self.get(self.detail_url, self.token)
        self.assertEqual(response.status_code, 200)
        ticket = response.json()["ticket"]
        self.assertEqual(ticket["external_id"], f"servdesk:ticket:{self.first.pk}")
        self.assertEqual(ticket["description"], "Private description")
        self.assertEqual(ticket["requestor"], "Requester")
        self.assertEqual(self.get(reverse("integration_api:ticket", args=[999999]), self.token).status_code, 404)

    def test_revocation_expiration_deactivated_user_and_permission_change(self):
        self.key.is_active = False
        self.key.save(update_fields=["is_active"])
        self.assertEqual(self.get(self.list_url, self.token).status_code, 401)
        self.key.is_active = True
        self.key.expires_at = timezone.now() - timedelta(seconds=1)
        self.key.save(update_fields=["is_active", "expires_at"])
        self.assertEqual(self.get(self.list_url, self.token).status_code, 401)
        self.key.expires_at = None
        self.key.save(update_fields=["expires_at"])
        self.operator.user_permissions.clear()
        self.operator = get_user_model().objects.get(pk=self.operator.pk)
        self.assertEqual(self.get(self.list_url, self.token).status_code, 403)
        self.operator.is_active = False
        self.operator.save(update_fields=["is_active"])
        self.assertEqual(self.get(self.list_url, self.token).status_code, 403)

    def test_superuser_credential_is_always_rejected(self):
        self.operator.is_superuser = True
        self.operator.save(update_fields=["is_superuser"])
        self.assertEqual(self.get(self.list_url, self.token).status_code, 403)

    def test_rejects_bad_filters_and_mutations(self):
        for data in ({"limit": "0"}, {"limit": "101"}, {"limit": "abc"},
                     {"before_id": "-1"}, {"before_id": "9" * 30}):
            self.assertEqual(self.get(self.list_url, self.token, **data).status_code, 400)
        self.assertEqual(self.get(self.list_url, self.token, status="invalid").status_code, 400)
        self.assertEqual(self.client.post(
            self.list_url, data={"summary": "Injected"},
            HTTP_AUTHORIZATION="Bearer " + self.token,
        ).status_code, 405)
        self.assertEqual(Issue.objects.count(), 2)

    @override_settings(SERVICEDESK_API_REQUESTS_PER_MINUTE=1)
    def test_rate_limit(self):
        self.assertEqual(self.get(self.list_url, self.token).status_code, 200)
        response = self.get(self.list_url, self.token)
        self.assertEqual(response.status_code, 429)
        self.assertIn("Retry-After", response)

    def test_admin_issues_key_once_without_persisting_plaintext(self):
        admin = get_user_model().objects.create_superuser(
            username="administrator", email="", password="admin-test-password"
        )
        self.client.force_login(admin)
        response = self.client.post(
            reverse("admin:issues_integrationcredential_add"),
            {"name": "New connector", "user": self.operator.pk, "is_active": "on"},
        )
        self.assertEqual(response.status_code, 200)
        match = re.search(r"sd1_[A-Za-z0-9_-]{43}", response.content.decode())
        self.assertIsNotNone(match, response.content.decode()[:3000])
        secret = match.group()
        created = IntegrationCredential.objects.get(name="New connector")
        self.assertEqual(created.token_hash, hashlib.sha256(secret.encode()).hexdigest())
        self.assertNotIn(secret, created.token_hash)
        self.assertEqual(self.get(self.list_url, secret).status_code, 200)
