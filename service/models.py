from django.db import models

# Create your models here.
from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from customers.models import Customer
from inventory.models import EBike


class ServiceRequest(models.Model):
    class Status(models.TextChoices):
        REQUESTED = 'REQUESTED', 'Requested'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        COMPLETED = 'COMPLETED', 'Completed'
        DELIVERED = 'DELIVERED', 'Delivered'

    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='service_requests')
    ebike = models.ForeignKey(EBike, on_delete=models.PROTECT, related_name='service_requests')
    chassis_number = models.CharField(max_length=100, db_index=True)
    service_date = models.DateField(default=timezone.localdate)
    problem_description = models.TextField()
    service_charges = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(0)],
    )
    assigned_technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_services',
    )
    next_service_date = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.REQUESTED)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"SRV-{self.id:04d} | {self.customer.full_name} ({self.get_status_display()})"