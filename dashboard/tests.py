from datetime import date
from decimal import Decimal
from django.utils import timezone
from uuid import uuid4
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import DatabaseError
from django.test import TestCase

from .models import Budget, Category, Transaction


class DashboardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('sample')
        self.client.force_login(self.user)
        self.category = Category.objects.create(user=self.user, name='Food')
        self.budget = dict(category=self.category.pk, amount='50', month='2027-01')
        self.expense = dict(submission_id=uuid4(), revision=1, category=self.category.pk, amount='5', date=timezone.localdate().isoformat(), type='EXPENSE')

    def test_amounts(self):
        for url, data in [('/budgets/', self.budget), ('/transaction/add/', self.expense)]:
            for amount in ('0', '-10'):
                response = self.client.post(url, dict(data, amount=amount))
                self.assertContains(response, 'Amount must be greater than zero.')
        self.assertFalse(Transaction.objects.exists())
        self.assertFalse(Budget.objects.exists())
        self.assertEqual(self.client.post('/transaction/add/', self.expense).status_code, 302)
        entry = Transaction.objects.get()
        response = self.client.post(f'/transactions/edit/{entry.pk}/', dict(self.expense, amount='-1'))
        self.assertContains(response, 'Amount must be greater than zero.')
        entry.refresh_from_db()
        self.assertEqual(entry.amount, 5)

    def test_duplicate_category_is_per_user(self):
        response = self.client.post('/categories/', {'name': 'Food'})
        self.assertContains(response, 'already have a category')
        self.client.force_login(User.objects.create_user('other'))
        self.assertEqual(self.client.post('/categories/', {'name': 'Food'}).status_code, 302)
        self.assertEqual(Category.objects.count(), 2)

    def test_duplicate_budget_preserves_original(self):
        self.assertEqual(self.client.post('/budgets/', self.budget).status_code, 302)
        response = self.client.post('/budgets/', dict(self.budget, amount='99'))
        self.assertContains(response, 'budget already exists')
        self.assertEqual(Budget.objects.get().amount, 50)

    def test_failed_save(self):
        with patch.object(Budget, 'save', side_effect=DatabaseError):
            response = self.client.post('/budgets/', self.budget)
        self.assertContains(response, 'Could not save the budget')
        self.assertFalse(Budget.objects.exists())

    def test_category_deletion_preserves_linked_records(self):
        url = f'/categories/delete/{self.category.pk}/'
        self.client.post('/budgets/', self.budget)
        self.client.post('/budgets/', dict(self.budget, month='2027-02'))
        response = self.client.post(url, follow=True)
        self.assertContains(response, 'Cannot delete')
        self.assertEqual(Budget.objects.filter(category=self.category).count(), 2)
        self.client.post('/transaction/add/', self.expense)
        self.client.post(url)
        self.assertEqual(Budget.objects.count(), 2)
        Budget.objects.all().delete()
        self.assertContains(self.client.post(url, follow=True), 'Cannot delete')
        self.assertEqual(Transaction.objects.get().category, self.category)
        Transaction.objects.all().delete()
        self.client.post(url)
        self.assertFalse(Category.objects.exists())

    def test_full_history_and_totals(self):
        for i in range(22):
            self.client.post('/transaction/add/', dict(self.expense, submission_id=uuid4(), description=f'Entry {i}'))
        other = User.objects.create_user('other')
        Transaction.objects.create(user=other, type='INCOME', amount=75)
        first = self.client.get('/')
        second = self.client.get('/?page=2')
        self.assertContains(first, '?page=2#transactions')
        self.assertContains(second, 'Page 2 of 2')
        self.assertContains(second, '?page=1#transactions')
        self.assertEqual(second.context['net_balance'], -110)
        rows = list(first.context['transactions']) + list(second.context['transactions'])
        self.assertEqual(rows, list(Transaction.objects.filter(user=self.user).order_by('-pk')))
        self.assertEqual(len(first.context['transactions']), 20)
        self.assertEqual(len(second.context['transactions']), 2)
        for action in ('edit', 'delete'):
            link = f'/transactions/{action}/{rows[-1].pk}/?page=2'
            self.assertContains(second, link)
            revision = self.client.get(link).context['transaction'].revision
            response = self.client.post(link, dict(self.expense, amount='8', revision=revision))
            self.assertEqual(response.url, '/?page=2#transactions')
            total = -113 if action == 'edit' else -105
            self.assertEqual(self.client.get('/?page=2').context['net_balance'], total)
        self.assertContains(self.client.get('/?page=99'), 'Page 2 of 2')

    def test_retries_and_intentional_repeats(self):
        url = '/transaction/add/'
        for expected in (1, 2):
            form = self.client.get(url).context['form']
            token = form['submission_id'].value()
            data = dict(self.expense, submission_id=token)
            for _ in range(2):
                self.assertEqual(self.client.post(url, data).status_code, 302)
            self.assertEqual(Transaction.objects.count(), expected)
            self.assertEqual(self.client.get('/').context['net_balance'], -5 * expected)
        self.assertContains(self.client.post(url, dict(data, amount='12')), 'already submitted')
        self.assertEqual(Transaction.objects.count(), 2)

    def test_stale_edit(self):
        self.client.post('/transaction/add/', self.expense)
        entry = Transaction.objects.get()
        url = f'/transactions/edit/{entry.pk}/'
        first, second = [self.client.get(url).context['form']['revision'].value() for _ in range(2)]
        self.assertEqual(self.client.post(url, dict(self.expense, revision=first, amount='55')).status_code, 302)
        response = self.client.post(url, dict(self.expense, revision=second, description='Late'))
        self.assertContains(response, 'Your changes were not saved')
        entry.refresh_from_db()
        self.assertEqual(entry.amount, 55)
        self.assertNotEqual(entry.description, 'Late')
        self.assertEqual(entry.revision, 2)

    def test_amount_error_and_retry(self):
        url = '/transaction/add/'
        form = self.client.get(url).context['form']
        token = form['submission_id'].value()
        data = dict(self.expense, submission_id=token)
        response = self.client.post(url, dict(data, amount='100000000.00'))
        self.assertContains(response, 'Ensure that there are no more than 10 digits')
        self.assertContains(response, str(token))
        self.assertFalse(Transaction.objects.exists())
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(Transaction.objects.count(), 1)

    def test_stale_delete_requires_new_confirmation(self):
        self.client.post('/transaction/add/', self.expense)
        entry = Transaction.objects.get()
        url = f'/transactions/delete/{entry.pk}/'
        self.assertContains(self.client.get(url), 'name="revision" value="1"')
        self.client.post(f'/transactions/edit/{entry.pk}/', dict(self.expense, amount='55'))
        for data in ({}, {'revision': 1}):
            response = self.client.post(url, data)
            self.assertContains(response, 'Nothing was deleted', status_code=409)
            self.assertContains(response, '$55.00', status_code=409)
            self.assertEqual(Transaction.objects.get().amount, 55)
        self.assertEqual(self.client.post(url, {'revision': 2}).status_code, 302)
        self.assertFalse(Transaction.objects.exists())

    def test_retry_cannot_restore_deleted_entry(self):
        url = '/transaction/add/'
        self.client.post(url, self.expense)
        entry = Transaction.objects.get()
        self.client.post(f'/transactions/delete/{entry.pk}/', {'revision': entry.revision})
        self.assertContains(self.client.post(url, self.expense), 'already submitted')
        self.assertFalse(Transaction.objects.exists())
        self.client.post(url, dict(self.expense, submission_id=uuid4()))
        self.assertEqual(Transaction.objects.count(), 1)

    @patch('dashboard.views.timezone.localdate', return_value=date(2027, 1, 10))
    def test_legacy_expense_signs(self, clock):
        self.client.post('/budgets/', self.budget)
        for amount in ('-25.50', '10.25'):
            Transaction.objects.create(user=self.user, category=self.category,
                                       type='EXPENSE', amount=amount, date=clock.return_value)
        response = self.client.get('/')
        self.assertContains(response, 'Treated as spending')
        self.assertEqual(response.context['total_expenses'], Decimal('35.75'))
        self.assertEqual(response.context['net_balance'], Decimal('-35.75'))
        budget = response.context['budget_progress_list'][0]
        self.assertEqual(budget['remaining'], Decimal('14.25'))
        self.assertEqual(budget['progress_percent'], Decimal('71.50'))
        charts = self.client.get('/chart-data/').json()
        self.assertEqual(Decimal(charts['pieChart']['data'][0]), Decimal('35.75'))
        self.assertEqual(Decimal(charts['barChart']['expenseData'][0]), Decimal('35.75'))
        self.assertTrue(Transaction.objects.filter(amount='-25.50').exists())

    @patch('dashboard.views.timezone.localdate', return_value=date(2027, 1, 10))
    def test_scheduled_entries_only_count_when_due(self, clock):
        self.client.post('/budgets/', self.budget)
        for day, kind, amount in [('2027-01-09', 'INCOME', 100), ('2027-01-10', 'EXPENSE', 25),
                                  ('2027-01-11', 'EXPENSE', 30), ('2027-02-01', 'INCOME', 80)]:
            Transaction.objects.create(user=self.user, date=day, type=kind, amount=amount,
                                       category=self.category if kind == 'EXPENSE' else None)
        response = self.client.get('/')
        self.assertContains(response, 'Scheduled</span>', count=2)
        self.assertEqual(response.context['transactions'].paginator.count, 4)
        self.assertEqual(response.context['net_balance'], 75)
        self.assertEqual(response.context['budget_progress_list'][0]['spent'], 25)
        charts = self.client.get('/chart-data/').json()
        self.assertEqual(charts['barChart']['labels'], ['Jan 2027'])
        self.assertEqual(Decimal(charts['pieChart']['data'][0]), 25)
        clock.return_value = date(2027, 1, 11)
        response = self.client.get('/')
        self.assertEqual(response.context['net_balance'], 45)
        self.assertEqual(response.context['budget_progress_list'][0]['spent'], 55)
        clock.return_value = date(2027, 2, 1)
        self.assertEqual(self.client.get('/').context['net_balance'], 125)

    def test_legacy_zero_budget_shows_spending_without_percentage(self):
        today = timezone.localdate()
        budget = Budget.objects.create(user=self.user, category=self.category,
                                       month=today.replace(day=1), amount=0)
        response = self.client.get('/')
        self.assertContains(response, 'No spending yet.')
        self.assertNotContains(response, 'role="progressbar"')
        Transaction.objects.create(user=self.user, category=self.category,
                                   type='EXPENSE', date=today, amount=Decimal('25.50'))
        response = self.client.get('/')
        self.assertContains(response, '$25.50 over budget.')
        self.assertContains(response, 'Set a positive budget to see progress.')
        self.assertNotContains(response, 'role="progressbar"')
        self.assertIsNone(response.context['budget_progress_list'][0]['progress_percent'])
        self.assertEqual(response.context['net_balance'], Decimal('-25.50'))
        budget.refresh_from_db()
        self.assertEqual(budget.amount, 0)
        budget.amount = 50
        budget.save()
        response = self.client.get('/')
        self.assertContains(response, '51.00%')
        self.assertContains(response, 'role="progressbar"')
        self.assertNotContains(response, 'Set a positive budget')
