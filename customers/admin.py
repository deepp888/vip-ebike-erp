from django.contrib import admin
from .models import Customer


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'phone_number', 'email', 'city', 'registration_date')
    search_fields = ('full_name', 'phone_number', 'email', 'city')
    list_filter = ('city',)