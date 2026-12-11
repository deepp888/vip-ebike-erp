import os
from django import forms
from django.core.exceptions import ValidationError
from .models import Brand, EBike


class BrandForm(forms.ModelForm):
    class Meta:
        model = Brand
        fields = ['name', 'description', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Ather, Ola Electric, TVS, VIP Custom'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Optional brand details...'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        qs = Brand.objects.filter(name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A brand with this name already exists.")
        return name


class EBikeForm(forms.ModelForm):
    class Meta:
        model = EBike
        fields = [
            'brand',
            'model_name',
            'model_number',
            'chassis_number',
            'battery_capacity',
            'range_km',
            'motor_power',
            'max_speed',
            'color',
            'purchase_price',
            'selling_price',
            'stock_quantity',
            'description',
            'image',
        ]
        widgets = {
            'brand': forms.Select(attrs={'class': 'form-select'}),
            'model_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 450X Gen 3 / S1 Pro'}),
            'model_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., VIP-EV-2026'}),
            'chassis_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Unique Chassis / VIN Number'}),
            'battery_capacity': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 3.7 kWh Li-Ion'}),
            'range_km': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'placeholder': 'e.g., 145'}),
            'motor_power': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 3000W BLDC Hub'}),
            'max_speed': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'placeholder': 'e.g., 85'}),
            'color': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Stealth Black / Pearl White'}),
            'purchase_price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0', 'placeholder': '0.00'}),
            'selling_price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0', 'placeholder': '0.00'}),
            'stock_quantity': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'placeholder': '0'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Key highlights, warranty info, charger specs...'}),
            'image': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/png,image/jpeg,image/webp'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['brand'].queryset = Brand.objects.filter(is_active=True)

    def clean_chassis_number(self):
        chassis = self.cleaned_data['chassis_number'].strip().upper()
        qs = EBike.objects.filter(chassis_number__iexact=chassis)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("Duplicate Chassis Number! This chassis number is already registered in inventory.")
        return chassis

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if image and hasattr(image, 'size'):
            if image.size > 5 * 1024 * 1024:
                raise ValidationError("Image size must be under 5 MB.")
            ext = os.path.splitext(image.name)[1].lower()
            if ext not in ['.jpg', '.jpeg', '.png', '.webp']:
                raise ValidationError("Only JPG, PNG, and WEBP image formats are allowed.")
        return image

    def clean(self):
        cleaned_data = super().clean()
        purchase = cleaned_data.get('purchase_price')
        selling = cleaned_data.get('selling_price')
        if purchase is not None and selling is not None and selling < purchase:
            self.add_error('selling_price', 'Warning: Selling price cannot be lower than purchase price.')
        return cleaned_data


class StockAdjustmentForm(forms.Form):
    ADJUSTMENT_CHOICES = [
        ('IN', 'Add New Stock (Stock In)'),
        ('ADJUST', 'Set Exact Physical Stock Count'),
    ]
    action_type = forms.ChoiceField(
        choices=ADJUSTMENT_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    quantity = forms.IntegerField(
        min_value=0,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Enter units'}),
    )
    note = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., New shipment batch #12 / Physical audit'}),
    )