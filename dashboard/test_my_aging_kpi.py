"""Dashboard personal aging triage must scope by current user and permission."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from issues.models import Issue, Priority


class MyAgingDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.agent = get_user_model().objects.create_user(username='my-aging-agent')
        cls.colleague = get_user_model().objects.create_user(username='my-aging-colleague')
        cls.reader = get_user_model().objects.create_user(username='my-aging-no-role')
        cls.agent.user_permissions.add(Permission.objects.get(
            content_type__app_label='issues', codename='view_issue',
        ))
        priority = Priority.objects.create(name='Normal')
        now = timezone.now()
        for index, (days, is_open, assignee) in enumerate((
            (5, True, cls.agent),
            (9, True, cls.agent),
            (1, True, cls.agent),
            (10, False, cls.agent),
            (7, True, cls.colleague),
            (8, True, None),
        )):
            Issue.objects.create(
                requestor_name='Fixture', summary=f'Assigned age fixture {index}',
                description='Synthetic test ticket', pub_date=now - timedelta(days=days),
                priority=priority, assigned=assignee, issue_open=is_open,
            )

    def test_own_aging_card_matches_my_open_aged_queue(self):
        self.client.force_login(self.agent)
        response = self.client.get(reverse('dashboard:index'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['num_my_aging_3_days'], 2)
        self.assertContains(response, 'My open tickets over 3 days')
        self.assertContains(response, 'status=open&amp;age=3')
        listing = self.client.get(reverse('issues:my_issues'), {
            'status': 'open', 'age': '3',
        })
        self.assertEqual(listing.context['page_obj'].paginator.count, 2)

    def test_other_users_tickets_are_not_counted(self):
        self.client.force_login(self.agent)
        Issue.objects.filter(assigned=self.agent, issue_open=True).update(
            pub_date=timezone.now(),
        )
        response = self.client.get(reverse('dashboard:index'))
        self.assertEqual(response.context['num_my_aging_3_days'], 0)
        self.assertContains(response, 'My open tickets over 3 days')

    def test_users_without_ticket_permission_cannot_view_metric(self):
        self.client.force_login(self.reader)
        response = self.client.get(reverse('dashboard:index'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['num_my_aging_3_days'], 0)
        self.assertNotContains(response, 'My open tickets over 3 days')

    def test_anonymous_dashboard_does_not_query_user_assignments(self):
        response = self.client.get(reverse('dashboard:index'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['num_my_aging_3_days'], 0)
        self.assertNotContains(response, 'My open tickets over 3 days')
