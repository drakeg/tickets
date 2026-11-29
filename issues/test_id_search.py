"""Exact ticket ID lookup is efficient, safe and authorization-preserving."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from issues.models import Issue, Priority


class TicketIDSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.reader = get_user_model().objects.create_user(username='ticket-id-reader')
        cls.no_access = get_user_model().objects.create_user(username='ticket-id-no-access')
        cls.reader.user_permissions.add(Permission.objects.get(
            content_type__app_label='issues', codename='view_issue',
        ))
        priority = Priority.objects.create(name='Normal')
        cls.first = Issue.objects.create(
            requestor_name='Jane', summary='Printer setup',
            description='Printer cannot connect', priority=priority,
            pub_date=timezone.now(), issue_open=True,
        )
        cls.second = Issue.objects.create(
            requestor_name='Jo', summary='VPN troubleshooting',
            description='Workstation reconnect', priority=priority,
            pub_date=timezone.now(), issue_open=False,
        )

    def setUp(self):
        self.client.force_login(self.reader)

    def matches(self, query, **params):
        response = self.client.get(reverse('issues:search'), {'q': query, **params})
        self.assertEqual(response.status_code, 200)
        return [issue.pk for issue in response.context['issue_list']], response

    def test_exact_ticket_id_can_be_found_even_when_text_does_not_match(self):
        for ticket in (self.first, self.second):
            ids, response = self.matches(str(ticket.pk))
            self.assertEqual(ids, [ticket.pk])
            self.assertContains(response, 'Search tickets by ID')

    def test_existing_text_search_still_works(self):
        ids, _ = self.matches('VPN')
        self.assertEqual(ids, [self.second.pk])
        ids, _ = self.matches('Jane')
        self.assertEqual(ids, [self.first.pk])

    def test_status_filter_does_not_allow_id_lookup_to_bypass_scope(self):
        ids, _ = self.matches(str(self.second.pk), status='open')
        self.assertEqual(ids, [])
        ids, _ = self.matches(str(self.second.pk), status='closed')
        self.assertEqual(ids, [self.second.pk])

    def test_large_numeric_ids_and_non_numeric_values_do_not_error(self):
        for query in ('9' * 500, '18446744073709551616000', '-1', '0'):
            ids, response = self.matches(query)
            self.assertEqual(ids, [])
            self.assertContains(response, 'No issues are available.')

    def test_blank_search_does_not_show_all_tickets(self):
        ids, _ = self.matches(' ')
        self.assertEqual(ids, [])

    def test_role_boundary_holds_for_id_lookup_and_csv(self):
        self.client.logout()
        self.assertEqual(
            self.client.get(reverse('issues:search'), {'q': str(self.first.pk)}).status_code,
            302,
        )
        self.client.force_login(self.no_access)
        for params in (
            {'q': str(self.first.pk)},
            {'q': str(self.first.pk), 'export': 'csv'},
        ):
            self.assertEqual(self.client.get(
                reverse('issues:search'), params,
            ).status_code, 403)
