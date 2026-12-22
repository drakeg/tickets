"""Real localhost HTTP contract check; no Paperclip installation required."""
import hashlib

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import LiveServerTestCase
from django.utils import timezone

from scripts.servdesk_integration_probe import ProbeError, probe
from .models import IntegrationCredential, IntegrationProposal, Issue, Priority


class IntegrationHttpProbeTests(LiveServerTestCase):
    def setUp(self):
        self.account = get_user_model().objects.create_user(username="probe-reader")
        grant = Permission.objects.get(
            content_type__app_label="issues",
            content_type__model="issue",
            codename="view_issue",
        )
        self.account.user_permissions.add(grant)
        self.secret = "sd1_" + "E" * 43
        self.credential = IntegrationCredential.objects.create(
            name="Probe", user=self.account,
            token_hash=hashlib.sha256(self.secret.encode()).hexdigest(),
        )
        self.issue = Issue.objects.create(
            requestor_name="Synthetic requester",
            summary="Synthetic probe ticket",
            description="Only synthetic data",
            priority=Priority.objects.create(name="Normal"),
            pub_date=timezone.now(),
            issue_open=True,
        )

    def test_real_http_roundtrip_only_reads(self):
        result = probe(self.live_server_url, self.secret, allow_http=True)
        self.assertTrue(result["anonymous_access_denied"])
        self.assertTrue(result["authenticated_read"])
        self.assertEqual(result["checked_ticket_id"], self.issue.pk)
        self.assertFalse(result["write_actions_executed"])
        self.issue.refresh_from_db()
        self.assertTrue(self.issue.issue_open)
        self.assertFalse(IntegrationProposal.objects.exists())

    def test_rejected_invalid_token_does_not_echo_secret(self):
        invalid = "sd1_" + "F" * 43
        try:
            probe(self.live_server_url, invalid, allow_http=True)
        except ProbeError as error:
            self.assertNotIn(invalid, str(error))
        else:
            self.fail("Unknown token must fail")

    def test_refuses_plaintext_http_without_explicit_operator_flag(self):
        with self.assertRaises(ProbeError):
            probe(self.live_server_url, self.secret)
        with self.assertRaises(ProbeError):
            probe("http://user:password@localhost:1234", self.secret, allow_http=True)

    def test_revocation_blocks_real_http_connection(self):
        self.credential.is_active = False
        self.credential.save(update_fields=["is_active"])
        with self.assertRaises(ProbeError):
            probe(self.live_server_url, self.secret, allow_http=True)
