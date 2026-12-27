# dashboard/urls.py
from django.urls import path
from . import views

urlpatterns = [
    # This will be the homepage of your site
    path('', views.index, name='index'),
    path('register/', views.register, name='register'),
    path('transaction/add/', views.add_transaction, name='add_transaction'),
    path('categories/', views.manage_categories, name='manage_categories'),
    path('categories/delete/<int:category_id>/', views.delete_category, name='delete_category'),
    path('transactions/delete/<int:transaction_id>/', views.delete_transaction, name='delete_transaction'),
    path('transactions/edit/<int:transaction_id>/', views.edit_transaction, name='edit_transaction'),
    path('chart-data/', views.get_chart_data, name='chart-data'),
    path('budgets/', views.manage_budgets, name='manage_budgets'),
    path('budgets/delete/<int:budget_id>/', views.delete_budget, name='delete_budget'),
]