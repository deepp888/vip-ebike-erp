from django.db import models

# Create your models here.
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Brand(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class EBike(models.Model):
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name='ebikes')
    model_name = models.CharField(max_length=150)
    model_number = models.CharField(max_length=100)
    chassis_number = models.CharField(max_length=100, unique=True, db_index=True)

    # Technical Specifications
    battery_capacity = models.CharField(max_length=80, help_text="e.g., 3.2 kWh Lithium-Ion")
    range_km = models.PositiveIntegerField(help_text="Range in km per charge")
    motor_power = models.CharField(max_length=80, help_text="e.g., 2500W BLDC Hub Motor")
    max_speed = models.PositiveIntegerField(help_text="Maximum speed in km/h")
    color = models.CharField(max_length=50)

    # Pricing & Stock
    purchase_price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    selling_price = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    stock_quantity = models.PositiveIntegerField(default=0)

    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='bikes/', blank=True, null=True)
    is_archived = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'E-Bike'
        verbose_name_plural = 'E-Bikes'

    def __str__(self):
        return f"{self.brand.name} {self.model_name} ({self.chassis_number})"

    @property
    def is_low_stock(self):
        return self.stock_quantity <= settings.LOW_STOCK_THRESHOLD

    @property
    def profit_margin(self):
        return self.selling_price - self.purchase_price


class InventoryTransaction(models.Model):
    class TransactionType(models.TextChoices):
        STOCK_IN = 'IN', 'Stock In'
        STOCK_OUT = 'OUT', 'Stock Out (Sale)'
        ADJUSTMENT = 'ADJUST', 'Manual Adjustment'

    ebike = models.ForeignKey(EBike, on_delete=models.CASCADE, related_name='transactions')
    transaction_type = models.CharField(max_length=10, choices=TransactionType.choices)
    quantity_change = models.IntegerField(help_text="Positive for additions, negative for deductions")
    previous_stock = models.PositiveIntegerField()
    new_stock = models.PositiveIntegerField()
    note = models.CharField(max_length=255, blank=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.ebike.model_name} | {self.get_transaction_type_display()} ({self.quantity_change})"