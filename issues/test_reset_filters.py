"""Clear filters resets only the current permitted ticket queue route."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from issues.models import Issue, Priority


class ClearTicketFiltersTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.agent = get_user_model().objects.create_user(username='clear-filter-agent')
        cls.restricted = get_user_model().objects.create_user(username='clear-filter-restricted')
        cls.agent.user_permissions.add(Permission.objects.get(
            content_type__app_label='issues', codename='view_issue',
        ))
        priority = Priority.objects.create(name='Normal')
        cls.mine = Issue.objects.create(
            requestor_name='Requester', summary='My VPN ticket',
            description='Needs attention', priority=priority, assigned=cls.agent,
            issue_open=True, pub_date=timezone.now(),
        )
        cls.other = Issue.objects.create(
            requestor_name='Requester', summary='Unassigned printer case',
            description='Fixed', priority=priority, assigned=None,
            issue_open=False, pub_date=timezone.now(),
        )

    def setUp(self):
        self.client.force_login(self.agent)

    def test_reset_control_uses_current_path_without_stale_query(self):
        for name in ('index', 'my_issues', 'unassigned_issues', 'search'):
            url = reverse('issues:' + name)
            response = self.client.get(url, {
                'q': 'VPN', 'status': 'closed', 'age': '7',
                'assignee': 'unassigned', 'sort': 'oldest', 'priority': 999,
                'page': 42, 'export': 'ignored',
            })
            self.assertEqual(response.status_code, 200)
            self.assertContains(
                response, f'href="{url}" aria-label="Clear ticket filters"'
            )
            self.assertNotContains(response, f'href="{url}?status=')

    def test_reset_preserves_scope_of_my_and_unassigned_queues(self):
        mine_url = reverse('issues:my_issues')
        mine = self.client.get(mine_url, {'status': 'closed'})
        self.assertEqual(mine.context['page_obj'].paginator.count, 0)
        cleared_mine = self.client.get(mine_url)
        self.assertEqual(
            [issue.pk for issue in cleared_mine.context['issue_list']],
            [self.mine.pk],
        )
        unassigned_url = reverse('issues:unassigned_issues')
        unassigned = self.client.get(unassigned_url, {'status': 'open'})
        self.assertEqual(unassigned.context['page_obj'].paginator.count, 0)
        cleared_unassigned = self.client.get(unassigned_url)
        self.assertEqual(
            [issue.pk for issue in cleared_unassigned.context['issue_list']],
            [self.other.pk],
        )

    def test_search_clear_does_not_expose_unfiltered_tickets(self):
        response = self.client.get(reverse('issues:search'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['page_obj'].paginator.count, 0)

    def test_permission_boundary_remains_in_place(self):
        self.client.force_login(self.restricted)
        self.assertEqual(
            self.client.get(reverse('issues:index')).status_code, 403,
        )
        self.client.logout()
        self.assertEqual(
            self.client.get(reverse('issues:index')).status_code, 302,
        )
