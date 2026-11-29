"""Ticket detail status buttons reuse existing authenticated audit route."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from issues.models import Issue, IssueChange, Priority


class TicketDetailStatusActionsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.editor = get_user_model().objects.create_user(username='detail-status-editor')
        cls.viewer = get_user_model().objects.create_user(username='detail-status-viewer')
        cls.editor.user_permissions.add(*Permission.objects.filter(
            content_type__app_label='issues',
            codename__in=('view_issue', 'change_issue'),
        ))
        cls.viewer.user_permissions.add(Permission.objects.get(
            content_type__app_label='issues', codename='view_issue',
        ))
        cls.ticket = Issue.objects.create(
            requestor_name='Fixture', summary='VPN issue',
            description='VPN is unavailable', priority=Priority.objects.create(name='Normal'),
            assigned=None, issue_open=True, pub_date=timezone.now(),
        )

    def detail(self):
        return reverse('issues:issue', args=[self.ticket.pk])

    def status(self):
        return reverse('issues:issue_quick_status', args=[self.ticket.pk])

    def test_editor_sees_close_button_and_csrf_post_form(self):
        self.client.force_login(self.editor)
        response = self.client.get(self.detail())
        self.assertContains(response, 'Close this ticket')
        self.assertContains(response, 'name="action" value="close"')
        self.assertContains(response, self.status())
        self.assertContains(response, 'csrfmiddlewaretoken')
        self.assertNotContains(response, 'Reopen this ticket')

    def test_existing_status_route_closes_then_reopens_with_audit(self):
        self.client.force_login(self.editor)
        close = self.client.post(self.status(), {'action': 'close'})
        self.assertRedirects(close, self.detail())
        self.ticket.refresh_from_db()
        self.assertFalse(self.ticket.issue_open)
        response = self.client.get(self.detail())
        self.assertContains(response, 'Reopen this ticket')
        self.assertNotContains(response, 'Close this ticket')
        reopen = self.client.post(self.status(), {'action': 'reopen'})
        self.assertRedirects(reopen, self.detail())
        self.ticket.refresh_from_db()
        self.assertTrue(self.ticket.issue_open)
        self.assertEqual(IssueChange.objects.filter(issue=self.ticket).count(), 2)
        self.assertTrue(all(
            change.actor_id == self.editor.pk
            for change in IssueChange.objects.filter(issue=self.ticket)
        ))

    def test_viewer_cannot_see_or_invoke_action(self):
        self.client.force_login(self.viewer)
        response = self.client.get(self.detail())
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Close this ticket')
        self.assertNotContains(response, 'Reopen this ticket')
        self.assertEqual(
            self.client.post(self.status(), {'action': 'close'}).status_code, 403
        )
        self.assertTrue(Issue.objects.get(pk=self.ticket.pk).issue_open)

    def test_anonymous_user_cannot_read_or_post_to_actions(self):
        response = self.client.get(self.detail())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.client.post(self.status(), {'action': 'close'}).status_code, 302,
        )
        self.assertFalse(IssueChange.objects.filter(issue=self.ticket).exists())
