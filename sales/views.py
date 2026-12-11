import json
from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.permissions import role_required
from inventory.models import EBike, InventoryTransaction
from .forms import RecordPaymentForm, SaleCreateForm
from .models import Invoice, Payment, Sale, SaleItem
from .pdf_utils import generate_invoice_pdf_buffer


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES)
def sale_list(request):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    method_filter = request.GET.get('method', '').strip()

    sales = (
        Sale.objects.select_related('customer', 'invoice', 'sold_by')
        .prefetch_related('items__ebike__brand', 'payments')
        .order_by('-sale_date')
    )

    if query:
        sales = sales.filter(
            Q(invoice__invoice_number__icontains=query)
            | Q(customer__full_name__icontains=query)
            | Q(customer__phone_number__icontains=query)
            | Q(items__ebike__model_name__icontains=query)
            | Q(items__ebike__chassis_number__icontains=query)
        ).distinct()

    if status_filter in dict(Sale.PaymentStatus.choices):
        sales = sales.filter(payment_status=status_filter)

    if method_filter in dict(Sale.PaymentMethod.choices):
        sales = sales.filter(payment_method=method_filter)

    all_sales = Sale.objects.all()
    total_billed = all_sales.aggregate(total=Sum('final_amount'))['total'] or Decimal('0.00')
    total_collected = Payment.objects.aggregate(total=Sum('amount_paid'))['total'] or Decimal('0.00')
    pending_balance = max(total_billed - total_collected, Decimal('0.00'))
    total_orders = all_sales.count()

    context = {
        'sales': sales,
        'total_billed': total_billed,
        'total_collected': total_collected,
        'pending_balance': pending_balance,
        'total_orders': total_orders,
        'payment_statuses': Sale.PaymentStatus.choices,
        'payment_methods': Sale.PaymentMethod.choices,
        'filters': {
            'q': query,
            'status': status_filter,
            'method': method_filter,
        },
    }
    return render(request, 'sales/sale_list.html', context)


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES)
def sale_create(request):
    available_bikes = (
        EBike.objects.select_related('brand')
        .filter(is_archived=False, stock_quantity__gt=0)
        .order_by('brand__name', 'model_name')
    )

    bike_catalog = {
        str(b.id): {
            'name': f"{b.brand.name} {b.model_name} ({b.color})",
            'chassis': b.chassis_number,
            'price': float(b.selling_price),
            'stock': b.stock_quantity,
        }
        for b in available_bikes
    }

    if request.method == 'POST':
        form = SaleCreateForm(request.POST)
        if form.is_valid():
            customer = form.cleaned_data['customer']
            ebike = form.cleaned_data['ebike']
            quantity = form.cleaned_data['quantity']
            subtotal = form.cleaned_data['calc_subtotal']
            discount = form.cleaned_data['calc_discount']
            gst_rate = form.cleaned_data['gst_rate']
            gst_amount = form.cleaned_data['calc_gst_amount']
            final_amount = form.cleaned_data['calc_final_amount']
            payment_method = form.cleaned_data['payment_method']
            payment_status = form.cleaned_data['payment_status']
            amount_paid = form.cleaned_data['resolved_amount_paid']
            tx_ref = form.cleaned_data.get('transaction_reference', '').strip()
            notes = form.cleaned_data.get('notes', '').strip()

            try:
                with transaction.atomic():
                    locked_ebike = EBike.objects.select_for_update().get(pk=ebike.pk)

                    if locked_ebike.is_archived:
                        raise ValueError("This E-Bike model has been archived and cannot be sold.")

                    if quantity > locked_ebike.stock_quantity:
                        raise ValueError(
                            f"Insufficient stock! Only {locked_ebike.stock_quantity} unit(s) of "
                            f"{locked_ebike.brand.name} {locked_ebike.model_name} remaining."
                        )

                    sale = Sale.objects.create(
                        customer=customer,
                        sold_by=request.user,
                        subtotal=subtotal,
                        discount=discount,
                        gst_rate=gst_rate,
                        gst_amount=gst_amount,
                        final_amount=final_amount,
                        payment_method=payment_method,
                        payment_status=payment_status,
                        notes=notes,
                    )

                    SaleItem.objects.create(
                        sale=sale,
                        ebike=locked_ebike,
                        quantity=quantity,
                        unit_price=locked_ebike.selling_price,
                        total_price=subtotal,
                    )

                    inv_number = Invoice.generate_invoice_number()
                    Invoice.objects.create(sale=sale, invoice_number=inv_number)

                    if amount_paid > Decimal('0.00'):
                        Payment.objects.create(
                            sale=sale,
                            amount_paid=amount_paid,
                            payment_method=payment_method,
                            transaction_reference=tx_ref,
                            received_by=request.user,
                        )

                    prev_stock = locked_ebike.stock_quantity
                    new_stock = prev_stock - quantity
                    locked_ebike.stock_quantity = new_stock
                    locked_ebike.save(update_fields=['stock_quantity', 'updated_at'])

                    InventoryTransaction.objects.create(
                        ebike=locked_ebike,
                        transaction_type=InventoryTransaction.TransactionType.STOCK_OUT,
                        quantity_change=-quantity,
                        previous_stock=prev_stock,
                        new_stock=new_stock,
                        note=f"Sold via Invoice {inv_number} to {customer.full_name}",
                        performed_by=request.user,
                    )

                messages.success(
                    request,
                    f"Sale confirmed! Invoice {inv_number} generated and stock updated ({prev_stock} → {new_stock}).",
                )
                return redirect('sales:detail', pk=sale.pk)

            except ValueError as err:
                messages.error(request, str(err))
        else:
            messages.error(request, "Please fix the highlighted billing errors below.")
    else:
        initial_data = {}
        preselect_cust = request.GET.get('customer')
        if preselect_cust and preselect_cust.isdigit():
            initial_data['customer'] = int(preselect_cust)
        form = SaleCreateForm(initial=initial_data)

    return render(request, 'sales/sale_form.html', {
        'form': form,
        'bike_catalog_json': json.dumps(bike_catalog),
        'has_available_bikes': available_bikes.exists(),
    })


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES)
def sale_detail(request, pk):
    sale = get_object_or_404(
        Sale.objects.select_related('customer', 'invoice', 'sold_by')
        .prefetch_related('items__ebike__brand', 'payments__received_by'),
        pk=pk,
    )
    payment_form = RecordPaymentForm(initial={
        'amount_paid': sale.balance_due,
        'payment_method': sale.payment_method,
    })

    return render(request, 'sales/sale_detail.html', {
        'sale': sale,
        'payment_form': payment_form,
    })


@require_POST
@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES)
def sale_add_payment(request, pk):
    sale = get_object_or_404(Sale.objects.prefetch_related('payments'), pk=pk)
    balance = sale.balance_due

    if balance <= Decimal('0.00'):
        messages.info(request, "This invoice is already fully paid.")
        return redirect('sales:detail', pk=sale.pk)

    form = RecordPaymentForm(request.POST)
    if form.is_valid():
        amount = form.cleaned_data['amount_paid']
        if amount > balance:
            messages.error(request, f"Payment amount (₹{amount}) cannot exceed remaining balance due (₹{balance}).")
            return redirect('sales:detail', pk=sale.pk)

        with transaction.atomic():
            Payment.objects.create(
                sale=sale,
                amount_paid=amount,
                payment_method=form.cleaned_data['payment_method'],
                transaction_reference=form.cleaned_data.get('transaction_reference', '').strip(),
                received_by=request.user,
            )
            new_total_paid = sale.total_paid + amount
            if new_total_paid >= sale.final_amount:
                sale.payment_status = Sale.PaymentStatus.PAID
            else:
                sale.payment_status = Sale.PaymentStatus.PARTIAL
            sale.save(update_fields=['payment_status', 'updated_at'])

        messages.success(request, f"Payment of ₹{amount} recorded successfully.")
    else:
        messages.error(request, "Invalid payment details entered.")

    return redirect('sales:detail', pk=sale.pk)


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SALES)
def invoice_pdf(request, pk):
    sale = get_object_or_404(
        Sale.objects.select_related('customer', 'invoice', 'sold_by')
        .prefetch_related('items__ebike__brand', 'payments'),
        pk=pk,
    )
    if not hasattr(sale, 'invoice'):
        Invoice.objects.create(sale=sale, invoice_number=Invoice.generate_invoice_number())

    pdf_buffer = generate_invoice_pdf_buffer(sale)
    filename = f"{sale.invoice.invoice_number}.pdf"

    response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
    if request.GET.get('download') == '1':
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
    else:
        response['Content-Disposition'] = f'inline; filename="{filename}"'
    return response