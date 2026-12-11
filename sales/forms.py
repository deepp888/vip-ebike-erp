from decimal import Decimal, ROUND_HALF_UP
from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError

from customers.models import Customer
from inventory.models import EBike
from .models import Sale


class SaleCreateForm(forms.Form):
    customer = forms.ModelChoiceField(
        queryset=Customer.objects.all().order_by('full_name'),
        empty_label="-- Select Customer --",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_customer'}),
    )
    ebike = forms.ModelChoiceField(
        queryset=EBike.objects.select_related('brand').filter(is_archived=False, stock_quantity__gt=0).order_by('brand__name', 'model_name'),
        empty_label="-- Select Available E-Bike --",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_ebike'}),
    )
    quantity = forms.IntegerField(
        min_value=1,
        initial=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'id': 'id_quantity', 'min': '1'}),
    )
    discount = forms.DecimalField(
        min_value=Decimal('0.00'),
        max_digits=12,
        decimal_places=2,
        initial=Decimal('0.00'),
        required=False,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'id': 'id_discount', 'step': '0.01', 'min': '0'}),
    )
    gst_rate = forms.DecimalField(
        min_value=Decimal('0.00'),
        max_value=Decimal('28.00'),
        max_digits=5,
        decimal_places=2,
        initial=Decimal(str(settings.DEFAULT_GST_RATE)),
        widget=forms.NumberInput(attrs={'class': 'form-control', 'id': 'id_gst_rate', 'step': '0.01', 'min': '0', 'max': '28'}),
    )
    payment_method = forms.ChoiceField(
        choices=Sale.PaymentMethod.choices,
        initial=Sale.PaymentMethod.UPI,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_payment_method'}),
    )
    payment_status = forms.ChoiceField(
        choices=Sale.PaymentStatus.choices,
        initial=Sale.PaymentStatus.PAID,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_payment_status'}),
    )
    amount_paid = forms.DecimalField(
        min_value=Decimal('0.00'),
        max_digits=12,
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'id': 'id_amount_paid',
            'step': '0.01',
            'min': '0',
            'placeholder': 'Enter advance/partial amount received',
        }),
    )
    transaction_reference = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'UPI Ref / Card Auth / Bank UTR (Optional)',
        }),
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 2,
            'placeholder': 'Delivery notes, accessories included, insurance remarks...',
        }),
    )

    def clean(self):
        cleaned_data = super().clean()
        ebike = cleaned_data.get('ebike')
        quantity = cleaned_data.get('quantity')
        discount = cleaned_data.get('discount') or Decimal('0.00')
        gst_rate = cleaned_data.get('gst_rate') if cleaned_data.get('gst_rate') is not None else Decimal('0.00')
        payment_status = cleaned_data.get('payment_status')
        amount_paid = cleaned_data.get('amount_paid')

        if not ebike or not quantity:
            return cleaned_data

        if ebike.is_archived:
            raise ValidationError("Selected E-Bike model is archived and cannot be sold.")

        if quantity > ebike.stock_quantity:
            self.add_error(
                'quantity',
                f"Only {ebike.stock_quantity} unit(s) available in stock. Cannot sell {quantity}.",
            )
            return cleaned_data

        subtotal = (ebike.selling_price * quantity).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        if discount > subtotal:
            self.add_error('discount', f"Discount (₹{discount}) cannot exceed Subtotal (₹{subtotal}).")
            return cleaned_data

        taxable_amount = subtotal - discount
        gst_amount = (taxable_amount * gst_rate / Decimal('100')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        final_amount = (taxable_amount + gst_amount).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        if payment_status == Sale.PaymentStatus.PAID:
            cleaned_data['resolved_amount_paid'] = final_amount
        elif payment_status == Sale.PaymentStatus.PENDING:
            cleaned_data['resolved_amount_paid'] = Decimal('0.00')
        elif payment_status == Sale.PaymentStatus.PARTIAL:
            if amount_paid is None or amount_paid <= Decimal('0.00'):
                self.add_error('amount_paid', "Please enter the partial payment amount received (must be > ₹0).")
            elif amount_paid >= final_amount:
                self.add_error(
                    'amount_paid',
                    f"Partial amount must be less than Final Amount (₹{final_amount}). Select 'Paid' for full payment.",
                )
            else:
                cleaned_data['resolved_amount_paid'] = amount_paid.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        cleaned_data['calc_subtotal'] = subtotal
        cleaned_data['calc_discount'] = discount
        cleaned_data['calc_gst_amount'] = gst_amount
        cleaned_data['calc_final_amount'] = final_amount
        return cleaned_data


class RecordPaymentForm(forms.Form):
    amount_paid = forms.DecimalField(
        min_value=Decimal('1.00'),
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '1'}),
    )
    payment_method = forms.ChoiceField(
        choices=Sale.PaymentMethod.choices,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    transaction_reference = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'UPI / Bank Ref / Receipt No.'}),
    )