# finance_dashboard/urls.py
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    # Add this line to include all of Django's auth views
    path('accounts/', include('django.contrib.auth.urls')), 
    # Keep our dashboard app at the root
    path('', include('dashboard.urls')),
]