# dashboard/models.py

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from django.core.exceptions import ValidationError


def validate_amount(amount):
    if amount is not None and amount <= 0:
        raise ValidationError("Amount must be greater than zero.")

# A model for transaction categories (e.g., Groceries, Rent, Salary)
class Category(models.Model):
    # Each category is linked to a specific user
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)

    class Meta:
        # Ensures that a user cannot have two categories with the same name
        unique_together = ('user', 'name')
        verbose_name_plural = "Categories" # Corrects the pluralization in the admin panel

    def __str__(self):
        # How the object is represented as a string (e.g., in the admin panel)
        return self.name


# The main model for storing financial transactions
class Transaction(models.Model):
    TRANSACTION_TYPE_CHOICES = [
        ('INCOME', 'Income'),
        ('EXPENSE', 'Expense'),
    ]

    # Each transaction belongs to a single user
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    
    # Existing entries have no originating form submission.
    submission_id = models.UUIDField(null=True, unique=True, editable=False)
    revision = models.PositiveIntegerField(default=1, editable=False)

    # The type of transaction: Income or Expense
    type = models.CharField(max_length=7, choices=TRANSACTION_TYPE_CHOICES)
    
    # We use DecimalField for money to avoid floating point precision issues
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    
    # The date the transaction occurred, defaults to the current time
    date = models.DateField(default=timezone.now)
    
    # Keep existing category assignments when a category is in use.
    category = models.ForeignKey(Category, on_delete=models.RESTRICT, null=True, blank=True)

    # An optional description for the transaction
    description = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.user.username} - {self.type} - {self.amount} on {self.date}"

    # Validation to ensure expense transactions always have a category
    def clean(self):
        validate_amount(self.amount)
        if self.type == 'EXPENSE' and self.category is None:
            raise ValidationError('Expenses must have a category.')
        if self.type == 'INCOME' and self.category is not None:
            # Optional: you might decide income doesn't need a category
            # For simplicity, we can clear it.
            self.category = None

class Budget(models.Model):
    # A budget is tied to a user and a specific category
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    category = models.ForeignKey(Category, on_delete=models.RESTRICT)
    
    # The budget amount for the month
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    
    def clean(self):
        validate_amount(self.amount)

    # We'll use a specific month and year for the budget
    # For simplicity, we'll store just the first day of the month.
    month = models.DateField()

    class Meta:
        # Ensures a user can only have one budget per category per month
        unique_together = ('user', 'category', 'month')

    def __str__(self):
        return f"{self.user.username}'s budget for {self.category.name} in {self.month.strftime('%B %Y')}"


class UsedSubmission(models.Model):
    """Keep only the form identifier after a transaction is deleted."""
    id = models.UUIDField(primary_key=True, editable=False)
