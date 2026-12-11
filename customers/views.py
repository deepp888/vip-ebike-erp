from decimal import Decimal

from django.contrib import messages
from django.db.models import Count, DecimalField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.permissions import role_required
from sales.models import Sale, SaleItem
from .forms import CustomerForm
from .models import Customer


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES, User.Role.SERVICE)
def customer_list(request):
    query = request.GET.get('q', '').strip()
    city_filter = request.GET.get('city', '').strip()

    # Subquery to compute exact lifetime spend per customer without join multiplication
    sales_total_sq = (
        Sale.objects.filter(customer=OuterRef('pk'))
        .values('customer')
        .annotate(total=Sum('final_amount'))
        .values('total')[:1]
    )

    customers = Customer.objects.annotate(
        purchase_count=Count('sales', distinct=True),
        service_count=Count('service_requests', distinct=True),
        total_spent=Coalesce(
            Subquery(sales_total_sq, output_field=DecimalField(max_digits=12, decimal_places=2)),
            Value(Decimal('0.00')),
        ),
    ).order_by('-registration_date')

    if query:
        customers = customers.filter(
            Q(full_name__icontains=query)
            | Q(phone_number__icontains=query)
            | Q(email__icontains=query)
            | Q(city__icontains=query)
        )

    if city_filter:
        customers = customers.filter(city__iexact=city_filter)

    # Live CRM KPI Metrics
    now = timezone.localtime(timezone.now())
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    total_customers = Customer.objects.count()
    new_this_month = Customer.objects.filter(registration_date__gte=month_start).count()
    repeat_or_active_buyers = Customer.objects.filter(sales__isnull=False).distinct().count()
    total_customer_revenue = Sale.objects.aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')

    cities = (
        Customer.objects.exclude(city='')
        .values_list('city', flat=True)
        .distinct()
        .order_by('city')
    )

    can_edit_customers = (
        request.user.is_admin_role
        or request.user.is_manager_role
        or request.user.is_sales_role
    )

    context = {
        'customers': customers,
        'cities': cities,
        'total_customers': total_customers,
        'new_this_month': new_this_month,
        'active_buyers': repeat_or_active_buyers,
        'total_customer_revenue': total_customer_revenue,
        'filters': {
            'q': query,
            'city': city_filter,
        },
        'can_edit_customers': can_edit_customers,
    }
    return render(request, 'customers/customer_list.html', context)


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES)
def customer_create(request):
    next_url = request.GET.get('next', '').strip()

    if request.method == 'POST':
        form = CustomerForm(request.POST)
        if form.is_valid():
            customer = form.save()
            messages.success(request, f"Customer '{customer.full_name}' registered successfully.")
            if next_url:
                return redirect(next_url)
            return redirect('customers:detail', pk=customer.pk)
        else:
            messages.error(request, "Please fix the errors highlighted below.")
    else:
        form = CustomerForm()

    return render(request, 'customers/customer_form.html', {
        'form': form,
        'title': 'Register New Customer',
        'is_edit': False,
    })


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES)
def customer_edit(request, pk):
    customer = get_object_or_404(Customer, pk=pk)

    if request.method == 'POST':
        form = CustomerForm(request.POST, instance=customer)
        if form.is_valid():
            updated_customer = form.save()
            messages.success(request, f"Updated profile for '{updated_customer.full_name}'.")
            return redirect('customers:detail', pk=updated_customer.pk)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = CustomerForm(instance=customer)

    return render(request, 'customers/customer_form.html', {
        'form': form,
        'title': f'Edit Customer: {customer.full_name}',
        'is_edit': True,
        'customer': customer,
    })


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES, User.Role.SERVICE)
def customer_detail(request, pk):
    customer = get_object_or_404(Customer, pk=pk)

    sales_history = (
        customer.sales.select_related('invoice', 'sold_by')
        .prefetch_related('items__ebike__brand')
        .order_by('-sale_date')
    )

    service_history = (
        customer.service_requests.select_related('ebike__brand', 'assigned_technician')
        .order_by('-service_date', '-created_at')
    )

    total_spent = sales_history.aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
    total_bikes_bought = (
        SaleItem.objects.filter(sale__customer=customer).aggregate(qty=Sum('quantity'))['qty'] or 0
    )
    total_service_charges = (
        service_history.aggregate(total=Sum('service_charges'))['total'] or Decimal('0.00')
    )

    can_edit_customers = (
        request.user.is_admin_role
        or request.user.is_manager_role
        or request.user.is_sales_role
    )

    context = {
        'customer': customer,
        'sales_history': sales_history,
        'service_history': service_history,
        'total_spent': total_spent,
        'total_bikes_bought': total_bikes_bought,
        'total_service_charges': total_service_charges,
        'can_edit_customers': can_edit_customers,
    }
    return render(request, 'customers/customer_detail.html', context)


@require_POST
@role_required(User.Role.ADMIN)
def customer_delete(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    name = customer.full_name
    try:
        customer.delete()
        messages.success(request, f"Customer '{name}' has been deleted.")
    except ProtectedError:
        messages.error(
            request,
            f"Cannot delete '{name}' because they have existing Sales Invoices or Service History.",
        )
    return redirect('customers:list')