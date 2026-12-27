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
        self.expense = dict(category=self.category.pk, amount='5', date='2027-01-01', type='EXPENSE')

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
