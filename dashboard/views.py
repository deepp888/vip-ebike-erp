import json
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.shortcuts import render
from django.utils import timezone

from customers.models import Customer
from inventory.models import EBike
from sales.models import Sale, SaleItem
from service.models import ServiceRequest


@login_required
def index(request):
    now = timezone.localtime(timezone.now())

    # 1. Core KPI Aggregations from MySQL
    revenue_agg = Sale.objects.aggregate(total=Sum('final_amount'))
    total_revenue = revenue_agg['total'] or Decimal('0.00')

    total_sales = Sale.objects.count()

    stock_agg = EBike.objects.filter(is_archived=False).aggregate(total=Sum('stock_quantity'))
    total_bikes_in_stock = stock_agg['total'] or 0

    total_customers = Customer.objects.count()

    pending_services = ServiceRequest.objects.filter(
        status__in=[ServiceRequest.Status.REQUESTED, ServiceRequest.Status.IN_PROGRESS]
    ).count()

    low_stock_bikes = EBike.objects.select_related('brand').filter(
        is_archived=False,
        stock_quantity__lte=settings.LOW_STOCK_THRESHOLD,
    ).order_by('stock_quantity')

    # 2. Recent Activity Lists
    recent_sales = Sale.objects.select_related('customer', 'invoice').order_by('-sale_date')[:5]
    recent_customers = Customer.objects.order_by('-registration_date')[:5]

    # 3. Most Popular E-Bike Models (Aggregated from SaleItems)
    popular_models = (
        SaleItem.objects.values(
            'ebike__id',
            'ebike__brand__name',
            'ebike__model_name',
            'ebike__color',
            'ebike__stock_quantity',
        )
        .annotate(
            units_sold=Sum('quantity'),
            revenue_generated=Sum('total_price'),
        )
        .order_by('-units_sold')[:5]
    )

    # 4. Monthly Revenue Chart (Last 6 Months from Database)
    month_keys = []
    month_labels = []
    year = now.year
    month = now.month
    for _ in range(6):
        month_keys.append((year, month))
        month_labels.append(timezone.datetime(year, month, 1).strftime('%b %Y'))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    month_keys.reverse()
    month_labels.reverse()

    start_year, start_month = month_keys[0]
    six_months_start = timezone.make_aware(timezone.datetime(start_year, start_month, 1))
    sales_window = Sale.objects.filter(sale_date__gte=six_months_start).values('sale_date', 'final_amount')

    monthly_totals = {key: 0.0 for key in month_keys}
    for row in sales_window:
        local_dt = timezone.localtime(row['sale_date'])
        key = (local_dt.year, local_dt.month)
        if key in monthly_totals:
            monthly_totals[key] += float(row['final_amount'] or 0)

    monthly_revenue_data = [round(monthly_totals[k], 2) for k in month_keys]

    # 5. Sales Performance Chart (Breakdown by Payment Method from Database)
    payment_breakdown = (
        Sale.objects.values('payment_method')
        .annotate(count=Count('id'), total=Sum('final_amount'))
        .order_by('-count')
    )
    method_display_map = dict(Sale.PaymentMethod.choices)
    perf_labels = [method_display_map.get(item['payment_method'], item['payment_method']) for item in payment_breakdown]
    perf_counts = [item['count'] for item in payment_breakdown]

    context = {
        'total_revenue': total_revenue,
        'total_sales': total_sales,
        'total_bikes_in_stock': total_bikes_in_stock,
        'total_customers': total_customers,
        'pending_services': pending_services,
        'low_stock_bikes': low_stock_bikes,
        'low_stock_count': low_stock_bikes.count(),
        'recent_sales': recent_sales,
        'recent_customers': recent_customers,
        'popular_models': popular_models,
        'monthly_labels_json': json.dumps(month_labels),
        'monthly_revenue_json': json.dumps(monthly_revenue_data),
        'perf_labels_json': json.dumps(perf_labels),
        'perf_counts_json': json.dumps(perf_counts),
    }
    return render(request, 'dashboard/index.html', context)