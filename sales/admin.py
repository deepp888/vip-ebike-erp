from django.contrib import admin
from .models import Invoice, Payment, Sale, SaleItem


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'final_amount', 'payment_method', 'payment_status', 'sale_date')
    list_filter = ('payment_status', 'payment_method')
    search_fields = ('customer__full_name', 'customer__phone_number', 'invoice__invoice_number')
    inlines = [SaleItemInline, PaymentInline]


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('invoice_number', 'sale', 'generated_at')
    search_fields = ('invoice_number',)