import csv
import json
from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, F, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from accounts.models import User
from accounts.permissions import role_required
from customers.models import Customer
from inventory.models import EBike
from sales.models import Payment, Sale, SaleItem
from service.models import ServiceRequest
from .pdf_utils import generate_report_pdf_buffer

REPORT_TYPES = [
    ('daily_sales', 'Daily Sales', 'fa-calendar-day'),
    ('weekly_sales', 'Weekly Sales', 'fa-calendar-week'),
    ('monthly_sales', 'Monthly Sales', 'fa-calendar-alt'),
    ('yearly_sales', 'Yearly Sales', 'fa-calendar'),
    ('revenue', 'Revenue Report', 'fa-indian-rupee-sign'),
    ('inventory', 'Inventory Report', 'fa-motorcycle'),
    ('customers', 'Customer Report', 'fa-users'),
    ('service', 'Service Report', 'fa-screwdriver-wrench'),
    ('top_models', 'Most Sold E-Bikes', 'fa-trophy'),
]


def _fmt_currency(amount):
    val = Decimal(amount or 0)
    return f"₹{val:,.2f}"


def _parse_date_range(request, report_type):
    today = timezone.localdate()

    # Smart default date window based on report type
    if report_type == 'daily_sales':
        default_start = today - timedelta(days=13)
    elif report_type == 'weekly_sales':
        default_start = today - timedelta(days=55)
    elif report_type == 'yearly_sales':
        default_start = today.replace(year=today.year - 2, month=1, day=1)
    else:
        default_start = today.replace(day=1)

    start_str = request.GET.get('start_date', '').strip()
    end_str = request.GET.get('end_date', '').strip()

    try:
        start_date = datetime.strptime(start_str, '%Y-%m-%d').date() if start_str else default_start
    except ValueError:
        start_date = default_start

    try:
        end_date = datetime.strptime(end_str, '%Y-%m-%d').date() if end_str else today
    except ValueError:
        end_date = today

    if start_date > end_date:
        start_date, end_date = end_date, start_date

    tz = timezone.get_current_timezone()
    start_dt = timezone.make_aware(datetime.combine(start_date, time.min), tz)
    end_dt = timezone.make_aware(datetime.combine(end_date, time.max), tz)
    return start_date, end_date, start_dt, end_dt


def _build_report_payload(report_type, start_date, end_date, start_dt, end_dt):
    """
    Selected report type aur date range ke liye MySQL database se real metrics,
    table headers/rows, aur Chart.js series taiyaar karta hai.
    """
    valid_types = {r[0]: r[1] for r in REPORT_TYPES}
    if report_type not in valid_types:
        report_type = 'daily_sales'

    report_title = valid_types[report_type]
    date_label = f"Period: {start_date.strftime('%d %b %Y')} to {end_date.strftime('%d %b %Y')}"

    # 1. DAILY / WEEKLY / MONTHLY / YEARLY SALES REPORTS
    if report_type in {'daily_sales', 'weekly_sales', 'monthly_sales', 'yearly_sales'}:
        sales_qs = (
            Sale.objects.select_related('customer', 'invoice')
            .prefetch_related('items')
            .filter(sale_date__range=(start_dt, end_dt))
            .order_by('sale_date')
        )

        buckets = defaultdict(lambda: {'orders': 0, 'units': 0, 'subtotal': Decimal('0.00'), 'gst': Decimal('0.00'), 'revenue': Decimal('0.00')})
        bucket_sort_keys = {}

        for sale in sales_qs:
            local_dt = timezone.localtime(sale.sale_date)
            if report_type == 'daily_sales':
                label = local_dt.strftime('%d %b %Y')
                sort_k = local_dt.strftime('%Y-%m-%d')
            elif report_type == 'weekly_sales':
                week_start = (local_dt - timedelta(days=local_dt.weekday())).date()
                week_end = week_start + timedelta(days=6)
                label = f"{week_start.strftime('%d %b')} - {week_end.strftime('%d %b %Y')}"
                sort_k = week_start.strftime('%Y-%m-%d')
            elif report_type == 'monthly_sales':
                label = local_dt.strftime('%b %Y')
                sort_k = local_dt.strftime('%Y-%m')
            else:
                label = local_dt.strftime('%Y')
                sort_k = local_dt.strftime('%Y')

            bucket_sort_keys[label] = sort_k
            units = sum(item.quantity for item in sale.items.all())
            buckets[label]['orders'] += 1
            buckets[label]['units'] += units
            buckets[label]['subtotal'] += sale.subtotal
            buckets[label]['gst'] += sale.gst_amount
            buckets[label]['revenue'] += sale.final_amount

        sorted_labels = sorted(buckets.keys(), key=lambda lbl: bucket_sort_keys[lbl])

        total_orders = sum(buckets[k]['orders'] for k in sorted_labels)
        total_units = sum(buckets[k]['units'] for k in sorted_labels)
        total_rev = sum((buckets[k]['revenue'] for k in sorted_labels), Decimal('0.00'))
        avg_order = (total_rev / total_orders) if total_orders > 0 else Decimal('0.00')

        kpi_cards = [
            {'label': 'Total Sales Revenue', 'value': _fmt_currency(total_rev), 'meta': 'Billed value in period', 'featured': True},
            {'label': 'Total Orders', 'value': f"{total_orders:,}", 'meta': 'Confirmed tax invoices'},
            {'label': 'E-Bikes Sold', 'value': f"{total_units:,}", 'meta': 'Total units delivered'},
            {'label': 'Average Order Value', 'value': _fmt_currency(avg_order), 'meta': 'Revenue per invoice'},
        ]

        headers = ['Period', 'Orders', 'Units Sold', 'Subtotal', 'GST Collected', 'Total Revenue']
        rows = [
            [
                lbl,
                buckets[lbl]['orders'],
                buckets[lbl]['units'],
                _fmt_currency(buckets[lbl]['subtotal']),
                _fmt_currency(buckets[lbl]['gst']),
                _fmt_currency(buckets[lbl]['revenue']),
            ]
            for lbl in reversed(sorted_labels)
        ]

        chart_config = {
            'type': 'bar',
            'title': f'{report_title} Trend (INR)',
            'labels': sorted_labels,
            'datasetLabel': 'Revenue (₹)',
            'values': [float(buckets[lbl]['revenue']) for lbl in sorted_labels],
            'isCurrency': True,
        }

    # 2. REVENUE & PROFITABILITY REPORT
    elif report_type == 'revenue':
        sales_qs = (
            Sale.objects.select_related('customer', 'invoice')
            .prefetch_related('items__ebike')
            .filter(sale_date__range=(start_dt, end_dt))
            .order_by('-sale_date')
        )
        payments_qs = Payment.objects.filter(payment_date__range=(start_dt, end_dt))
        service_qs = ServiceRequest.objects.filter(
            service_date__range=(start_date, end_date),
            status__in=[ServiceRequest.Status.COMPLETED, ServiceRequest.Status.DELIVERED],
        )

        sales_rev = sales_qs.aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
        total_discount = sales_qs.aggregate(total=Sum('discount'))['total'] or Decimal('0.00')
        total_gst = sales_qs.aggregate(total=Sum('gst_amount'))['total'] or Decimal('0.00')
        collected_amt = payments_qs.aggregate(total=Sum('amount_paid'))['total'] or Decimal('0.00')
        service_rev = service_qs.aggregate(total=Sum('service_charges'))['total'] or Decimal('0.00')

        # Estimated gross margin on vehicles sold (Taxable Sales - Purchase Cost)
        cogs = Decimal('0.00')
        for s in sales_qs:
            for item in s.items.all():
                cogs += (item.ebike.purchase_price * item.quantity)
        taxable_sales = sum(((s.subtotal - s.discount) for s in sales_qs), Decimal('0.00'))
        est_vehicle_profit = taxable_sales - cogs
        combined_revenue = sales_rev + service_rev

        kpi_cards = [
            {'label': 'Combined Revenue', 'value': _fmt_currency(combined_revenue), 'meta': 'Vehicle sales + workshop income', 'featured': True},
            {'label': 'Vehicle Sales (Incl. GST)', 'value': _fmt_currency(sales_rev), 'meta': f'GST: {_fmt_currency(total_gst)} | Disc: {_fmt_currency(total_discount)}'},
            {'label': 'Payments Collected', 'value': _fmt_currency(collected_amt), 'meta': 'Actual receipts in period'},
            {'label': 'Est. Vehicle Profit', 'value': _fmt_currency(est_vehicle_profit), 'meta': f'Service Income: {_fmt_currency(service_rev)}'},
        ]

        headers = ['Date', 'Invoice No.', 'Customer', 'Subtotal', 'Discount', 'GST', 'Final Amount', 'Status']
        rows = [
            [
                timezone.localtime(s.sale_date).strftime('%d %b %Y'),
                s.invoice.invoice_number if hasattr(s, 'invoice') else f"#SALE-{s.id}",
                s.customer.full_name,
                _fmt_currency(s.subtotal),
                _fmt_currency(s.discount),
                _fmt_currency(s.gst_amount),
                _fmt_currency(s.final_amount),
                s.get_payment_status_display(),
            ]
            for s in sales_qs
        ]

        # Breakdown by payment method for chart
        method_totals = defaultdict(Decimal)
        method_names = dict(Sale.PaymentMethod.choices)
        for s in sales_qs:
            method_totals[method_names.get(s.payment_method, s.payment_method)] += s.final_amount

        chart_config = {
            'type': 'bar',
            'title': 'Revenue by Payment Method (INR)',
            'labels': list(method_totals.keys()),
            'datasetLabel': 'Billed Amount (₹)',
            'values': [float(v) for v in method_totals.values()],
            'isCurrency': True,
        }

    # 3. INVENTORY REPORT (CURRENT LIVE STOCK VALUATION)
    elif report_type == 'inventory':
        date_label = f"Snapshot as of {timezone.localtime(timezone.now()).strftime('%d %b %Y, %I:%M %p')}"
        bikes = EBike.objects.select_related('brand').filter(is_archived=False).order_by('stock_quantity', 'brand__name')

        total_units = sum(b.stock_quantity for b in bikes)
        retail_val = sum((b.selling_price * b.stock_quantity for b in bikes), Decimal('0.00'))
        cost_val = sum((b.purchase_price * b.stock_quantity for b in bikes), Decimal('0.00'))
        potential_profit = retail_val - cost_val

        kpi_cards = [
            {'label': 'Retail Stock Value', 'value': _fmt_currency(retail_val), 'meta': 'Total showroom floor value', 'featured': True},
            {'label': 'Purchase Cost Value', 'value': _fmt_currency(cost_val), 'meta': 'Invested inventory capital'},
            {'label': 'Projected Margin', 'value': _fmt_currency(potential_profit), 'meta': 'Estimated profit on current stock'},
            {'label': 'Total E-Bikes on Floor', 'value': f"{total_units:,} Units", 'meta': f'Across {bikes.count()} active models'},
        ]

        headers = ['Brand & Model', 'Chassis No.', 'Specs', 'Stock', 'Purchase Price', 'Selling Price', 'Stock Value']
        rows = [
            [
                f"{b.brand.name} {b.model_name} ({b.color})",
                b.chassis_number,
                f"{b.battery_capacity} / {b.range_km}km",
                f"{b.stock_quantity} units",
                _fmt_currency(b.purchase_price),
                _fmt_currency(b.selling_price),
                _fmt_currency(b.selling_price * b.stock_quantity),
            ]
            for b in bikes
        ]

        brand_stock = defaultdict(int)
        for b in bikes:
            brand_stock[b.brand.name] += b.stock_quantity

        chart_config = {
            'type': 'bar',
            'title': 'Available Stock Units by Brand',
            'labels': list(brand_stock.keys()),
            'datasetLabel': 'Units in Stock',
            'values': list(brand_stock.values()),
            'isCurrency': False,
        }

    # 4. CUSTOMER REPORT
    elif report_type == 'customers':
        customers_qs = (
            Customer.objects.prefetch_related('sales', 'service_requests')
            .filter(registration_date__range=(start_dt, end_dt))
            .order_by('-registration_date')
        )

        total_new_cust = customers_qs.count()
        buyers_count = sum(1 for c in customers_qs if c.sales.exists())
        lifetime_rev = Decimal('0.00')
        total_orders = 0

        headers = ['Customer Name', 'Phone Number', 'City', 'Joined Date', 'Orders', 'Services', 'Total Spent']
        rows = []
        city_counts = defaultdict(int)

        for c in customers_qs:
            c_orders = c.sales.count()
            c_services = c.service_requests.count()
            c_spent = sum((s.final_amount for s in c.sales.all()), Decimal('0.00'))
            total_orders += c_orders
            lifetime_rev += c_spent
            city_counts[c.city] += 1

            rows.append([
                c.full_name,
                c.phone_number,
                c.city,
                timezone.localtime(c.registration_date).strftime('%d %b %Y'),
                c_orders,
                c_services,
                _fmt_currency(c_spent),
            ])

        kpi_cards = [
            {'label': 'Customers Registered', 'value': f"{total_new_cust:,}", 'meta': 'In selected date range', 'featured': True},
            {'label': 'Converted Buyers', 'value': f"{buyers_count:,}", 'meta': 'Customers with E-Bike purchases'},
            {'label': 'Total Orders Placed', 'value': f"{total_orders:,}", 'meta': 'Invoices by these customers'},
            {'label': 'Customer Spend', 'value': _fmt_currency(lifetime_rev), 'meta': 'Cumulative order value'},
        ]

        chart_config = {
            'type': 'bar',
            'title': 'Customer Distribution by City',
            'labels': list(city_counts.keys()),
            'datasetLabel': 'Customers',
            'values': list(city_counts.values()),
            'isCurrency': False,
        }

    # 5. SERVICE & MAINTENANCE REPORT
    elif report_type == 'service':
        services_qs = (
            ServiceRequest.objects.select_related('customer', 'ebike__brand', 'assigned_technician')
            .filter(service_date__range=(start_date, end_date))
            .order_by('-service_date', '-created_at')
        )

        total_jobs = services_qs.count()
        completed_jobs = services_qs.filter(
            status__in=[ServiceRequest.Status.COMPLETED, ServiceRequest.Status.DELIVERED]
        ).count()
        open_jobs = services_qs.filter(
            status__in=[ServiceRequest.Status.REQUESTED, ServiceRequest.Status.IN_PROGRESS]
        ).count()
        total_charges = services_qs.aggregate(total=Sum('service_charges'))['total'] or Decimal('0.00')

        kpi_cards = [
            {'label': 'Total Service Billing', 'value': _fmt_currency(total_charges), 'meta': 'Workshop charges in period', 'featured': True},
            {'label': 'Total Job Cards', 'value': f"{total_jobs:,}", 'meta': 'All service bookings'},
            {'label': 'Completed / Delivered', 'value': f"{completed_jobs:,}", 'meta': 'Successfully serviced bikes'},
            {'label': 'Open / In Progress', 'value': f"{open_jobs:,}", 'meta': 'Pending workshop completion'},
        ]

        headers = ['Job ID', 'Date', 'Customer', 'E-Bike & Chassis', 'Technician', 'Status', 'Charges']
        rows = [
            [
                f"#SRV-{srv.id:04d}",
                srv.service_date.strftime('%d %b %Y'),
                srv.customer.full_name,
                f"{srv.ebike.brand.name} {srv.ebike.model_name} ({srv.chassis_number})",
                srv.assigned_technician.get_full_name() or srv.assigned_technician.username if srv.assigned_technician else 'Unassigned',
                srv.get_status_display(),
                _fmt_currency(srv.service_charges),
            ]
            for srv in services_qs
        ]

        status_counts = defaultdict(int)
        status_labels = dict(ServiceRequest.Status.choices)
        for srv in services_qs:
            status_counts[status_labels.get(srv.status, srv.status)] += 1

        chart_config = {
            'type': 'doughnut',
            'title': 'Service Jobs by Status',
            'labels': list(status_counts.keys()),
            'datasetLabel': 'Jobs',
            'values': list(status_counts.values()),
            'isCurrency': False,
        }

    # 6. MOST SOLD E-BIKES REPORT
    else:
        top_items = (
            SaleItem.objects.filter(sale__sale_date__range=(start_dt, end_dt))
            .values(
                'ebike__brand__name',
                'ebike__model_name',
                'ebike__model_number',
                'ebike__color',
                'ebike__stock_quantity',
            )
            .annotate(
                units_sold=Sum('quantity'),
                orders_count=Count('sale', distinct=True),
                revenue_generated=Sum('total_price'),
            )
            .order_by('-units_sold', '-revenue_generated')
        )

        top_list = list(top_items)
        total_units = sum(item['units_sold'] for item in top_list)
        total_rev = sum((item['revenue_generated'] for item in top_list), Decimal('0.00'))
        best_seller = (
            f"{top_list[0]['ebike__brand__name']} {top_list[0]['ebike__model_name']}"
            if top_list else "No Sales Yet"
        )

        kpi_cards = [
            {'label': 'Best-Selling Model', 'value': best_seller, 'meta': 'Highest units sold in period', 'featured': True},
            {'label': 'Total Units Sold', 'value': f"{total_units:,}", 'meta': 'Across all E-Bike models'},
            {'label': 'Models Sold', 'value': f"{len(top_list):,}", 'meta': 'Distinct SKUs purchased'},
            {'label': 'Ex-Showroom Sales', 'value': _fmt_currency(total_rev), 'meta': 'Pre-GST model sales value'},
        ]

        headers = ['Rank', 'Brand & Model', 'Color', 'Units Sold', 'Invoices', 'Ex-Showroom Revenue', 'Remaining Stock']
        rows = [
            [
                f"#{idx}",
                f"{item['ebike__brand__name']} {item['ebike__model_name']} ({item['ebike__model_number']})",
                item['ebike__color'],
                item['units_sold'],
                item['orders_count'],
                _fmt_currency(item['revenue_generated']),
                f"{item['ebike__stock_quantity']} units",
            ]
            for idx, item in enumerate(top_list, start=1)
        ]

        chart_config = {
            'type': 'bar',
            'title': 'Units Sold by E-Bike Model',
            'labels': [f"{i['ebike__brand__name']} {i['ebike__model_name']}" for i in top_list[:8]],
            'datasetLabel': 'Units Sold',
            'values': [i['units_sold'] for i in top_list[:8]],
            'isCurrency': False,
        }

    return {
        'report_type': report_type,
        'report_title': report_title,
        'date_label': date_label,
        'kpi_cards': kpi_cards,
        'headers': headers,
        'rows': rows,
        'chart_config': chart_config,
    }


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def report_index(request):
    report_type = request.GET.get('type', 'daily_sales').strip()
    start_date, end_date, start_dt, end_dt = _parse_date_range(request, report_type)
    payload = _build_report_payload(report_type, start_date, end_date, start_dt, end_dt)

    today = timezone.localdate()
    presets = {
        'today': (today.strftime('%Y-%m-%d'), today.strftime('%Y-%m-%d')),
        'week': ((today - timedelta(days=6)).strftime('%Y-%m-%d'), today.strftime('%Y-%m-%d')),
        'month': (today.replace(day=1).strftime('%Y-%m-%d'), today.strftime('%Y-%m-%d')),
        'year': (today.replace(month=1, day=1).strftime('%Y-%m-%d'), today.strftime('%Y-%m-%d')),
    }

    context = {
        'report_types': REPORT_TYPES,
        'active_type': payload['report_type'],
        'report_title': payload['report_title'],
        'date_label': payload['date_label'],
        'kpi_cards': payload['kpi_cards'],
        'headers': payload['headers'],
        'rows': payload['rows'],
        'chart_config_json': json.dumps(payload['chart_config']),
        'start_date': start_date.strftime('%Y-%m-%d'),
        'end_date': end_date.strftime('%Y-%m-%d'),
        'presets': presets,
    }
    return render(request, 'reports/report_index.html', context)


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def export_csv(request):
    report_type = request.GET.get('type', 'daily_sales').strip()
    start_date, end_date, start_dt, end_dt = _parse_date_range(request, report_type)
    payload = _build_report_payload(report_type, start_date, end_date, start_dt, end_dt)

    filename = f"VIP_EBIKE_{payload['report_type']}_{start_date}_to_{end_date}.csv"
    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response.write('\ufeff')  # UTF-8 BOM for clean Excel display

    writer = csv.writer(response)
    writer.writerow([f"VIP E-BIKE SHOWROOM - {payload['report_title'].upper()}"])
    writer.writerow([payload['date_label']])
    writer.writerow([])
    writer.writerow(payload['headers'])
    for row in payload['rows']:
        writer.writerow(row)

    return response


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def export_pdf(request):
    report_type = request.GET.get('type', 'daily_sales').strip()
    start_date, end_date, start_dt, end_dt = _parse_date_range(request, report_type)
    payload = _build_report_payload(report_type, start_date, end_date, start_dt, end_dt)

    pdf_buffer = generate_report_pdf_buffer(
        report_title=payload['report_title'],
        subtitle=payload['date_label'],
        kpi_cards=payload['kpi_cards'],
        headers=payload['headers'],
        rows=payload['rows'],
    )

    filename = f"VIP_EBIKE_{payload['report_type']}_{start_date}_to_{end_date}.pdf"
    response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response