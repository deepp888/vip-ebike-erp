from django.contrib import admin
from .models import ServiceRequest


@admin.register(ServiceRequest)
class ServiceRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'ebike', 'chassis_number', 'service_date', 'status', 'assigned_technician', 'service_charges')
    list_filter = ('status', 'service_date', 'assigned_technician')
    search_fields = ('customer__full_name', 'customer__phone_number', 'chassis_number', 'ebike__model_name')