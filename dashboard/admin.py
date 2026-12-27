# dashboard/admin.py
from django.contrib import admin
from .models import Budget, Category, Transaction

# Register your models here so you can view and manage them in the admin panel.
admin.site.register(Category)
admin.site.register(Transaction)
admin.site.register(Budget)