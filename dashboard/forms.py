# dashboard/forms.py
from django import forms
from .models import Transaction, Category, Budget

class TransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        # Fields we want in the form
        fields = ['type', 'amount', 'date', 'category', 'description']
        # Use Bootstrap's date picker widget
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        # We need to get the user to filter categories
        user = kwargs.pop('user', None) 
        super(TransactionForm, self).__init__(*args, **kwargs)
        
        # If a user is passed in, filter the category queryset
        if user:
            self.fields['category'].queryset = Category.objects.filter(user=user)

class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name']

class BudgetForm(forms.ModelForm):
    # We use a MonthField for better user experience
    month = forms.DateField(
        widget=forms.DateInput(attrs={'type': 'month'}),
        label="Month",
        # THIS IS THE FIX: Tell Django to accept the 'YYYY-MM' format.
        input_formats=['%Y-%m']
    )

    class Meta:
        model = Budget
        fields = ['category', 'amount', 'month']

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super(BudgetForm, self).__init__(*args, **kwargs)
        if user:
            # Only show the user's own expense categories
            self.fields['category'].queryset = Category.objects.filter(user=user)
