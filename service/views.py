import json
from decimal import Decimal

from django.contrib import messages
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.permissions import role_required
from inventory.models import EBike
from .forms import ServiceRequestForm, ServiceStatusUpdateForm
from .models import ServiceRequest


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SERVICE)
def service_list(request):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    tech_filter = request.GET.get('technician', '').strip()

    services = ServiceRequest.objects.select_related(
        'customer',
        'ebike__brand',
        'assigned_technician',
    ).order_by('-service_date', '-created_at')

    # Search by Job ID number, Customer Name, Phone, E-Bike Model or Chassis Number
    if query:
        clean_id = query.upper().replace('#SRV-', '').replace('SRV-', '').lstrip('0')
        q_filter = (
            Q(customer__full_name__icontains=query)
            | Q(customer__phone_number__icontains=query)
            | Q(ebike__model_name__icontains=query)
            | Q(ebike__brand__name__icontains=query)
            | Q(chassis_number__icontains=query)
            | Q(problem_description__icontains=query)
        )
        if clean_id.isdigit():
            q_filter |= Q(id=int(clean_id))
        services = services.filter(q_filter)

    # Status Filter (supports 'PENDING_ALL' shortcut + exact statuses)
    if status_filter == 'PENDING_ALL':
        services = services.filter(
            status__in=[ServiceRequest.Status.REQUESTED, ServiceRequest.Status.IN_PROGRESS]
        )
    elif status_filter in dict(ServiceRequest.Status.choices):
        services = services.filter(status=status_filter)

    if tech_filter.isdigit():
        services = services.filter(assigned_technician_id=int(tech_filter))

    # Live Workshop KPIs from MySQL
    all_jobs = ServiceRequest.objects.all()
    total_jobs = all_jobs.count()
    pending_count = all_jobs.filter(
        status__in=[ServiceRequest.Status.REQUESTED, ServiceRequest.Status.IN_PROGRESS]
    ).count()
    completed_ready_count = all_jobs.filter(status=ServiceRequest.Status.COMPLETED).count()
    service_revenue = (
        all_jobs.filter(status__in=[ServiceRequest.Status.COMPLETED, ServiceRequest.Status.DELIVERED])
        .aggregate(total=Sum('service_charges'))['total']
        or Decimal('0.00')
    )

    technicians = User.objects.filter(
        is_active=True,
        role__in=[User.Role.SERVICE, User.Role.MANAGER, User.Role.ADMIN],
    ).order_by('first_name', 'username')

    context = {
        'services': services,
        'total_jobs': total_jobs,
        'pending_count': pending_count,
        'completed_ready_count': completed_ready_count,
        'service_revenue': service_revenue,
        'status_choices': ServiceRequest.Status.choices,
        'technicians': technicians,
        'filters': {
            'q': query,
            'status': status_filter,
            'technician': tech_filter,
        },
    }
    return render(request, 'service/service_list.html', context)


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SERVICE)
def service_create(request):
    ebikes = EBike.objects.select_related('brand').all()
    chassis_map = {str(b.id): b.chassis_number for b in ebikes}

    if request.method == 'POST':
        form = ServiceRequestForm(request.POST)
        if form.is_valid():
            srv = form.save()
            messages.success(request, f"Service job #SRV-{srv.id:04d} booked successfully.")
            return redirect('service:detail', pk=srv.pk)
        else:
            messages.error(request, "Please fix the errors highlighted below.")
    else:
        initial = {}
        cust_id = request.GET.get('customer')
        if cust_id and cust_id.isdigit():
            initial['customer'] = int(cust_id)
        if request.user.is_service_role:
            initial['assigned_technician'] = request.user.pk
        form = ServiceRequestForm(initial=initial)

    return render(request, 'service/service_form.html', {
        'form': form,
        'title': 'Book New Service Request',
        'is_edit': False,
        'chassis_map_json': json.dumps(chassis_map),
    })


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SERVICE)
def service_detail(request, pk):
    srv = get_object_or_404(
        ServiceRequest.objects.select_related('customer', 'ebike__brand', 'assigned_technician'),
        pk=pk,
    )
    status_form = ServiceStatusUpdateForm(instance=srv)

    return render(request, 'service/service_detail.html', {
        'srv': srv,
        'status_form': status_form,
    })


@require_POST
@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SERVICE)
def service_update_status(request, pk):
    srv = get_object_or_404(ServiceRequest, pk=pk)
    form = ServiceStatusUpdateForm(request.POST, instance=srv)
    if form.is_valid():
        updated = form.save()
        messages.success(
            request,
            f"Job #SRV-{updated.id:04d} updated to '{updated.get_status_display()}'.",
        )
    else:
        messages.error(request, "Could not update service status. Please check the values entered.")
    return redirect('service:detail', pk=srv.pk)


@role_required(User.Role.ADMIN, User.Role.MANAGER, User.Role.SERVICE)
def service_edit(request, pk):
    srv = get_object_or_404(ServiceRequest, pk=pk)
    ebikes = EBike.objects.select_related('brand').all()
    chassis_map = {str(b.id): b.chassis_number for b in ebikes}

    if request.method == 'POST':
        form = ServiceRequestForm(request.POST, instance=srv)
        if form.is_valid():
            updated = form.save()
            messages.success(request, f"Service job #SRV-{updated.id:04d} updated.")
            return redirect('service:detail', pk=updated.pk)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = ServiceRequestForm(instance=srv)

    return render(request, 'service/service_form.html', {
        'form': form,
        'title': f'Edit Service Job #SRV-{srv.id:04d}',
        'is_edit': True,
        'srv': srv,
        'chassis_map_json': json.dumps(chassis_map),
    })


@require_POST
@role_required(User.Role.ADMIN)
def service_delete(request, pk):
    srv = get_object_or_404(ServiceRequest, pk=pk)
    job_code = f"#SRV-{srv.id:04d}"
    srv.delete()
    messages.success(request, f"Service record {job_code} deleted.")
    return redirect('service:list')