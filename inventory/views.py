from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import F, Q, Sum
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.permissions import role_required
from .forms import BrandForm, EBikeForm, StockAdjustmentForm
from .models import Brand, EBike, InventoryTransaction


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES, User.Role.SERVICE)
def ebike_list(request):
    query = request.GET.get('q', '').strip()
    brand_id = request.GET.get('brand', '').strip()
    availability = request.GET.get('availability', 'active').strip()
    min_price = request.GET.get('min_price', '').strip()
    max_price = request.GET.get('max_price', '').strip()

    bikes = EBike.objects.select_related('brand').all()

    # Availability & Archive filter
    if availability == 'archived':
        bikes = bikes.filter(is_archived=True)
    else:
        bikes = bikes.filter(is_archived=False)
        if availability == 'in_stock':
            bikes = bikes.filter(stock_quantity__gt=settings.LOW_STOCK_THRESHOLD)
        elif availability == 'low_stock':
            bikes = bikes.filter(stock_quantity__gt=0, stock_quantity__lte=settings.LOW_STOCK_THRESHOLD)
        elif availability == 'out_of_stock':
            bikes = bikes.filter(stock_quantity=0)

    # Search by model name, model number, brand, or chassis number
    if query:
        bikes = bikes.filter(
            Q(model_name__icontains=query)
            | Q(model_number__icontains=query)
            | Q(brand__name__icontains=query)
            | Q(chassis_number__icontains=query)
            | Q(color__icontains=query)
        )

    # Brand filter
    if brand_id.isdigit():
        bikes = bikes.filter(brand_id=int(brand_id))

    # Price range filter
    if min_price:
        try:
            bikes = bikes.filter(selling_price__gte=Decimal(min_price))
        except InvalidOperation:
            pass

    if max_price:
        try:
            bikes = bikes.filter(selling_price__lte=Decimal(max_price))
        except InvalidOperation:
            pass

    # Live Inventory Summary Metrics
    active_qs = EBike.objects.filter(is_archived=False)
    total_models = active_qs.count()
    total_units = active_qs.aggregate(total=Sum('stock_quantity'))['total'] or 0
    low_stock_count = active_qs.filter(stock_quantity__lte=settings.LOW_STOCK_THRESHOLD).count()
    stock_valuation = active_qs.aggregate(
        val=Sum(F('selling_price') * F('stock_quantity'))
    )['val'] or Decimal('0.00')

    brands = Brand.objects.filter(is_active=True)

    context = {
        'bikes': bikes,
        'brands': brands,
        'total_models': total_models,
        'total_units': total_units,
        'low_stock_count': low_stock_count,
        'stock_valuation': stock_valuation,
        'low_stock_threshold': settings.LOW_STOCK_THRESHOLD,
        'filters': {
            'q': query,
            'brand': brand_id,
            'availability': availability,
            'min_price': min_price,
            'max_price': max_price,
        },
        'can_manage_inventory': request.user.is_admin_role or request.user.is_manager_role,
    }
    return render(request, 'inventory/ebike_list.html', context)


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def ebike_create(request):
    if not Brand.objects.filter(is_active=True).exists():
        messages.info(request, "Please create at least one E-Bike Brand before adding a vehicle.")
        return redirect('inventory:brand_list')

    if request.method == 'POST':
        form = EBikeForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                ebike = form.save()
                if ebike.stock_quantity > 0:
                    InventoryTransaction.objects.create(
                        ebike=ebike,
                        transaction_type=InventoryTransaction.TransactionType.STOCK_IN,
                        quantity_change=ebike.stock_quantity,
                        previous_stock=0,
                        new_stock=ebike.stock_quantity,
                        note="Initial opening stock added",
                        performed_by=request.user,
                    )
            messages.success(request, f"{ebike.brand.name} {ebike.model_name} added to inventory.")
            return redirect('inventory:detail', pk=ebike.pk)
        else:
            messages.error(request, "Please fix the highlighted errors below.")
    else:
        form = EBikeForm()

    return render(request, 'inventory/ebike_form.html', {
        'form': form,
        'title': 'Add New E-Bike to Inventory',
        'is_edit': False,
    })


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def ebike_edit(request, pk):
    ebike = get_object_or_404(EBike, pk=pk)
    old_stock = ebike.stock_quantity

    if request.method == 'POST':
        form = EBikeForm(request.POST, request.FILES, instance=ebike)
        if form.is_valid():
            with transaction.atomic():
                updated_bike = form.save()
                new_stock = updated_bike.stock_quantity
                if new_stock != old_stock:
                    InventoryTransaction.objects.create(
                        ebike=updated_bike,
                        transaction_type=InventoryTransaction.TransactionType.ADJUSTMENT,
                        quantity_change=new_stock - old_stock,
                        previous_stock=old_stock,
                        new_stock=new_stock,
                        note="Stock updated via E-Bike edit form",
                        performed_by=request.user,
                    )
            messages.success(request, f"Updated {updated_bike.brand.name} {updated_bike.model_name}.")
            return redirect('inventory:detail', pk=updated_bike.pk)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = EBikeForm(instance=ebike)

    return render(request, 'inventory/ebike_form.html', {
        'form': form,
        'title': f'Edit {ebike.brand.name} {ebike.model_name}',
        'is_edit': True,
        'ebike': ebike,
    })


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES, User.Role.SERVICE)
def ebike_detail(request, pk):
    ebike = get_object_or_404(EBike.objects.select_related('brand'), pk=pk)
    transactions = ebike.transactions.select_related('performed_by').all()[:25]
    can_manage = request.user.is_admin_role or request.user.is_manager_role

    if request.method == 'POST' and can_manage:
        adj_form = StockAdjustmentForm(request.POST)
        if adj_form.is_valid():
            action_type = adj_form.cleaned_data['action_type']
            qty = adj_form.cleaned_data['quantity']
            note = adj_form.cleaned_data['note'].strip()

            with transaction.atomic():
                locked_bike = EBike.objects.select_for_update().get(pk=ebike.pk)
                prev_stock = locked_bike.stock_quantity

                if action_type == 'IN':
                    if qty <= 0:
                        messages.error(request, "Stock In quantity must be greater than 0.")
                        return redirect('inventory:detail', pk=ebike.pk)
                    new_stock = prev_stock + qty
                    change = qty
                    tx_type = InventoryTransaction.TransactionType.STOCK_IN
                    default_note = f"Added {qty} unit(s) to showroom stock"
                else:
                    new_stock = qty
                    change = new_stock - prev_stock
                    tx_type = InventoryTransaction.TransactionType.ADJUSTMENT
                    default_note = f"Stock count adjusted from {prev_stock} to {new_stock}"

                if change != 0:
                    locked_bike.stock_quantity = new_stock
                    locked_bike.save(update_fields=['stock_quantity', 'updated_at'])
                    InventoryTransaction.objects.create(
                        ebike=locked_bike,
                        transaction_type=tx_type,
                        quantity_change=change,
                        previous_stock=prev_stock,
                        new_stock=new_stock,
                        note=note or default_note,
                        performed_by=request.user,
                    )
                    messages.success(request, f"Inventory updated: {prev_stock} → {new_stock} units.")
                else:
                    messages.info(request, "No change in stock quantity.")

            return redirect('inventory:detail', pk=ebike.pk)
    else:
        adj_form = StockAdjustmentForm()

    return render(request, 'inventory/ebike_detail.html', {
        'ebike': ebike,
        'transactions': transactions,
        'adj_form': adj_form,
        'can_manage_inventory': can_manage,
    })


@require_POST
@role_required(User.Role.ADMIN, User.Role.MANAGER)
def ebike_toggle_archive(request, pk):
    ebike = get_object_or_404(EBike, pk=pk)
    ebike.is_archived = not ebike.is_archived
    ebike.save(update_fields=['is_archived', 'updated_at'])
    state_label = "archived" if ebike.is_archived else "restored to active inventory"
    messages.success(request, f"{ebike.brand.name} {ebike.model_name} has been {state_label}.")
    return redirect('inventory:list')


@require_POST
@role_required(User.Role.ADMIN)
def ebike_delete(request, pk):
    ebike = get_object_or_404(EBike, pk=pk)
    name = f"{ebike.brand.name} {ebike.model_name}"
    try:
        ebike.delete()
        messages.success(request, f"Permanently deleted {name}.")
    except ProtectedError:
        messages.error(
            request,
            f"Cannot delete {name} because it is linked to existing Sales or Service records. Use 'Archive' instead.",
        )
    return redirect('inventory:list')


@role_required(User.Role.ADMIN, User.Role.MANAGER)
def brand_list(request):
    if request.method == 'POST':
        form = BrandForm(request.POST)
        if form.is_valid():
            brand = form.save()
            messages.success(request, f"Brand '{brand.name}' added successfully.")
            return redirect('inventory:brand_list')
    else:
        form = BrandForm()

    brands = Brand.objects.all().order_by('name')
    return render(request, 'inventory/brand_list.html', {
        'brands': brands,
        'form': form,
    })