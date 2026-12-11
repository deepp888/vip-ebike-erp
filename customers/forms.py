import re
from django import forms
from django.core.exceptions import ValidationError
from .models import Customer


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ['full_name', 'phone_number', 'email', 'city', 'address']
        widgets = {
            'full_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Aarav Patel',
            }),
            'phone_number': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., +91 98765 43210 or 9876543210',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'customer@example.com (Optional)',
            }),
            'city': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., Ahmedabad, Mehsana, Surat',
            }),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'House/Flat No., Street, Landmark, Pincode...',
            }),
        }

    def clean_full_name(self):
        return self.cleaned_data['full_name'].strip()

    def clean_phone_number(self):
        raw_phone = self.cleaned_data['phone_number'].strip()
        digits_only = re.sub(r'\D', '', raw_phone)
        if len(digits_only) < 10 or len(digits_only) > 13:
            raise ValidationError("Please enter a valid 10 to 13 digit phone number.")

        qs = Customer.objects.filter(phone_number__iexact=raw_phone)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A customer with this phone number is already registered.")
        return raw_phone

    def clean_city(self):
        return self.cleaned_data['city'].strip().title()