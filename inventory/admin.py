from django.contrib import admin
from .models import Brand, EBike, InventoryTransaction


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active', 'created_at')
    search_fields = ('name',)


@admin.register(EBike)
class EBikeAdmin(admin.ModelAdmin):
    list_display = ('brand', 'model_name', 'chassis_number', 'selling_price', 'stock_quantity', 'is_archived')
    list_filter = ('brand', 'is_archived')
    search_fields = ('model_name', 'model_number', 'chassis_number')


@admin.register(InventoryTransaction)
class InventoryTransactionAdmin(admin.ModelAdmin):
    list_display = ('ebike', 'transaction_type', 'quantity_change', 'previous_stock', 'new_stock', 'performed_by', 'created_at')
    list_filter = ('transaction_type',)