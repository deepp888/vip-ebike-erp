from decimal import Decimal
from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import User
from customers.models import Customer
from inventory.models import EBike
from .models import ServiceRequest


class ServiceRequestForm(forms.ModelForm):
    class Meta:
        model = ServiceRequest
        fields = [
            'customer',
            'ebike',
            'chassis_number',
            'service_date',
            'next_service_date',
            'assigned_technician',
            'status',
            'service_charges',
            'problem_description',
        ]
        widgets = {
            'customer': forms.Select(attrs={'class': 'form-select', 'id': 'id_customer'}),
            'ebike': forms.Select(attrs={'class': 'form-select', 'id': 'id_ebike'}),
            'chassis_number': forms.TextInput(attrs={
                'class': 'form-control',
                'id': 'id_chassis_number',
                'placeholder': 'Enter or verify vehicle chassis number',
            }),
            'service_date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'next_service_date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'assigned_technician': forms.Select(attrs={'class': 'form-select'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'service_charges': forms.NumberInput(attrs={
                'class': 'form-control',
                'id': 'id_service_charges',
                'step': '0.01',
                'min': '0',
                'placeholder': '0.00',
            }),
            'problem_description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Describe customer complaint, battery check, brake pad replacement, motor diagnostics...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['customer'].queryset = Customer.objects.all().order_by('full_name')
        self.fields['ebike'].queryset = EBike.objects.select_related('brand').all().order_by('brand__name', 'model_name')
        self.fields['assigned_technician'].queryset = User.objects.filter(
            is_active=True,
            role__in=[User.Role.SERVICE, User.Role.MANAGER, User.Role.ADMIN],
        ).order_by('first_name', 'username')
        self.fields['assigned_technician'].empty_label = "-- Unassigned (Assign Later) --"
        if not self.instance.pk:
            self.fields['service_date'].initial = timezone.localdate()

    def clean_chassis_number(self):
        return self.cleaned_data['chassis_number'].strip().upper()

    def clean(self):
        cleaned_data = super().clean()
        service_date = cleaned_data.get('service_date')
        next_service_date = cleaned_data.get('next_service_date')

        if service_date and next_service_date and next_service_date < service_date:
            self.add_error('next_service_date', "Next service date cannot be earlier than the service date.")
        return cleaned_data


class ServiceStatusUpdateForm(forms.ModelForm):
    class Meta:
        model = ServiceRequest
        fields = ['status', 'assigned_technician', 'service_charges', 'next_service_date']
        widgets = {
            'status': forms.Select(attrs={'class': 'form-select'}),
            'assigned_technician': forms.Select(attrs={'class': 'form-select'}),
            'service_charges': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'next_service_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['assigned_technician'].queryset = User.objects.filter(
            is_active=True,
            role__in=[User.Role.SERVICE, User.Role.MANAGER, User.Role.ADMIN],
        ).order_by('first_name', 'username')
        self.fields['assigned_technician'].empty_label = "-- Unassigned --"