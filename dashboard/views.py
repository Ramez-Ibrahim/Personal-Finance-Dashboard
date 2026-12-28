# dashboard/views.py

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models.deletion import RestrictedError
from django.urls import reverse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.decorators import login_required # Import the decorator
from .models import Transaction, Category, Budget, UsedSubmission
from .forms import TransactionForm, CategoryForm, BudgetForm
from django.db import DatabaseError, IntegrityError, transaction as db_transaction
from django.db.models import F, Sum, Case, When, DecimalField
from decimal import Decimal
from django.http import JsonResponse
from django.db.models.functions import Abs, TruncMonth
from django.utils import timezone


def reporting_transactions(history, today):
    """Use the expense type for direction and preserve the original stored amount."""
    return history.filter(date__lte=today).annotate(
        counted_amount=Case(
            When(type='EXPENSE', then=Abs('amount')),
            default=F('amount'),
            output_field=DecimalField(),
        )
    )


# Protect the index view
@login_required
def index(request):
    """The main dashboard view with budget progress."""
    user = request.user
    
    current_date = timezone.localdate()
    history = Transaction.objects.filter(user=user)
    user_transactions = reporting_transactions(history, current_date)
    income_result = user_transactions.filter(type='INCOME').aggregate(total=Sum('counted_amount'))
    expense_result = user_transactions.filter(type='EXPENSE').aggregate(total=Sum('counted_amount'))
    total_income = income_result['total'] or Decimal('0.00')
    total_expenses = expense_result['total'] or Decimal('0.00')
    net_balance = total_income - total_expenses
    history = history.select_related('category').order_by('-date', '-pk')
    transactions = Paginator(history, 20).get_page(request.GET.get('page'))

    # --- Budget Calculation Logic ---
    # Get all budgets for the current month
    budgets = Budget.objects.filter(
        user=user, 
        month__year=current_date.year,
        month__month=current_date.month
    )

    budget_progress_list = []
    for budget in budgets:
        # Get total expenses for the budget's category in the current month
        spent = user_transactions.filter(
            type='EXPENSE',
            category=budget.category,
            date__year=current_date.year,
            date__month=current_date.month
        ).aggregate(total_spent=Sum('counted_amount'))['total_spent'] or Decimal('0.00')
        
        remaining = budget.amount - spent
        # A percentage is undefined for legacy budgets without a positive limit.
        progress_percent = round(spent / budget.amount * 100, 2) if budget.amount > 0 else None
        
        budget_progress_list.append({
            'category_name': budget.category.name,
            'budget_amount': budget.amount,
            'spent': spent,
            'remaining': remaining,
            'progress_percent': progress_percent,
        })

    context = {
        'transactions': transactions,
        'today': current_date,
        'total_income': total_income,
        'total_expenses': total_expenses,
        'net_balance': net_balance,
        'budget_progress_list': budget_progress_list, # Add to context
    }
    return render(request, 'dashboard/index.html', context)

# Registration View
def register(request):
    """Register a new user."""
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            new_user = form.save()
            login(request, new_user) # Log the user in immediately
            return redirect('index') # Redirect to the dashboard
    else:
        form = UserCreationForm()
    
    context = {'form': form}
    return render(request, 'registration/register.html', context)

@login_required
def add_transaction(request):
    """Add a new transaction."""
    if request.method == 'POST':
        form = TransactionForm(request.POST, user=request.user)
        if form.is_valid():
            token = form.cleaned_data['submission_id']
            entry = form.save(commit=False)
            entry.user = request.user
            entry.submission_id = token
            try:
                with db_transaction.atomic():
                    UsedSubmission.objects.create(pk=token)
                    entry.save()
            except IntegrityError:
                if not UsedSubmission.objects.filter(pk=token).exists():
                    raise
                saved = Transaction.objects.filter(user=request.user, submission_id=token).first()
                if saved and all(getattr(saved, key) == getattr(entry, key) for key in form.Meta.fields):
                    return redirect('index')
                form.add_error(None, 'This form was already submitted. Open Add Transaction for a new entry.')
            else:
                return redirect('index')
    else:
        form = TransactionForm(user=request.user)

    context = {'form': form}
    return render(request, 'dashboard/transaction_form.html', context)

@login_required
def manage_categories(request):
    """View to list and add new categories."""
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            _, created = Category.objects.get_or_create(
                user=request.user, name=form.cleaned_data['name']
            )
            if created:
                return redirect('manage_categories')
            form.add_error('name', 'You already have a category with this name.')
    else:
        form = CategoryForm()

    # Get categories for the current user
    categories = Category.objects.filter(user=request.user).order_by('name')
    context = {
        'form': form,
        'categories': categories,
    }
    return render(request, 'dashboard/manage_categories.html', context)

@login_required
def delete_category(request, category_id):
    if request.method == 'POST':
        category = get_object_or_404(Category, pk=category_id, user=request.user)
        try:
            category.delete()
        except RestrictedError:
            messages.warning(request, f'Cannot delete “{category.name}” because a transaction or budget still uses it. No records were changed.')
    return redirect('manage_categories')


def history_redirect(request):
    page = request.GET.get('page', '')
    if page.isdecimal():
        return redirect(f"{reverse('index')}?page={page}#transactions")
    return redirect('index')


@login_required
def edit_transaction(request, transaction_id):
    """View to edit an existing transaction."""
    # Get the specific transaction, ensuring it belongs to the logged-in user
    transaction = get_object_or_404(Transaction, id=transaction_id, user=request.user)
    
    if request.method == 'POST':
        # Pass the instance to the form to pre-fill it with existing data
        form = TransactionForm(request.POST, user=request.user, instance=transaction)
        if form.is_valid():
            # Compare and increment in one SQL statement so only one editor wins.
            updated = Transaction.objects.filter(
                pk=transaction.pk, user=request.user, revision=form.cleaned_data['revision']
            ).update(revision=F('revision') + 1, **{
                key: getattr(form.instance, key) for key in form.Meta.fields
            })
            if updated:
                return history_redirect(request)
            form.add_error(None, 'This transaction changed after you opened it. Your changes were not saved. Reopen it to review the latest values.')
    else:
        # On GET, create a form pre-filled with the transaction's data
        form = TransactionForm(user=request.user, instance=transaction)
    
    context = {
        'form': form,
        'transaction': transaction, # Pass transaction to use its pk in the template if needed
    }
    # We reuse the same template as the "add" view!
    return render(request, 'dashboard/transaction_form.html', context)


@login_required
def delete_transaction(request, transaction_id):
    """View to delete a transaction."""
    # Get the transaction, ensuring it belongs to the user
    transaction = get_object_or_404(Transaction, id=transaction_id, user=request.user)
    
    if request.method == 'POST':
        if request.POST.get('revision') == str(transaction.revision):
            # Include the revision in the DELETE itself to protect concurrent edits.
            removed, _ = Transaction.objects.filter(
                pk=transaction.pk, user=request.user, revision=transaction.revision
            ).delete()
            if removed:
                return history_redirect(request)
        transaction = get_object_or_404(Transaction, pk=transaction_id, user=request.user)
        return render(request, 'dashboard/transaction_confirm_delete.html',
                      {'transaction': transaction, 'conflict': True}, status=409)
    return render(request, 'dashboard/transaction_confirm_delete.html', {'transaction': transaction})


@login_required
def get_chart_data(request):
    """
    API endpoint to fetch data for charts.
    Returns data in JSON format.
    """
    user_transactions = reporting_transactions(
        Transaction.objects.filter(user=request.user), timezone.localdate()
    )

    # --- Data for Pie Chart (Expenses by Category) ---
    expense_by_category = (
        user_transactions.filter(type='EXPENSE')
        .values('category__name')
        .annotate(total=Sum('counted_amount'))
        .order_by('-total')
    )
    
    pie_chart_labels = [item['category__name'] for item in expense_by_category]
    pie_chart_data = [item['total'] for item in expense_by_category]

    # --- Data for Bar Chart (Income vs Expense Over Time) ---
    # Group by month and calculate sums for income and expenses
    monthly_summary = (
        user_transactions
        .annotate(month=TruncMonth('date'))
        .values('month')
        .annotate(
            total_income=Sum(Case(When(type='INCOME', then='counted_amount'), default=Decimal(0), output_field=DecimalField())),
            total_expense=Sum(Case(When(type='EXPENSE', then='counted_amount'), default=Decimal(0), output_field=DecimalField()))
        )
        .order_by('month')
    )
    
    bar_chart_labels = [item['month'].strftime('%b %Y') for item in monthly_summary]
    income_data = [item['total_income'] for item in monthly_summary]
    expense_data = [item['total_expense'] for item in monthly_summary]

    return JsonResponse({
        'pieChart': {
            'labels': pie_chart_labels,
            'data': pie_chart_data,
        },
        'barChart': {
            'labels': bar_chart_labels,
            'incomeData': income_data,
            'expenseData': expense_data,
        }
    })

@login_required
def manage_budgets(request):
    """View to list and add new budgets."""
    if request.method == 'POST':
        form = BudgetForm(request.POST, user=request.user)
        if form.is_valid():
            try:
                with db_transaction.atomic():
                    _, created = Budget.objects.get_or_create(
                        user=request.user,
                        category=form.cleaned_data['category'],
                        month=form.cleaned_data['month'].replace(day=1),
                        defaults={'amount': form.cleaned_data['amount']},
                    )
            except DatabaseError:
                form.add_error(None, 'Could not save the budget. Please try again.')
            else:
                if created:
                    return redirect('manage_budgets')
                form.add_error(None, 'A budget already exists for this category and month.')
    else:
        form = BudgetForm(user=request.user)

    # Fetch all budgets for the user, ordered by most recent month first
    budgets = Budget.objects.filter(user=request.user).order_by('-month', 'category__name')
    
    context = {
        'form': form,
        'budgets': budgets,
    }
    return render(request, 'dashboard/manage_budgets.html', context)
@login_required
def delete_budget(request, budget_id):
    """View to delete a budget."""
    budget = get_object_or_404(Budget, id=budget_id, user=request.user)
    if request.method == 'POST':
        budget.delete()
    return redirect('manage_budgets')