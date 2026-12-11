from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from .forms import (
    CustomLoginForm,
    CustomPasswordChangeForm,
    ProfileUpdateForm,
    StaffCreateForm,
    StaffUpdateForm,
)
from .models import User
from .permissions import role_required


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard:index')

    if request.method == 'POST':
        form = CustomLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_full_name() or user.username}!")
            next_url = request.GET.get('next')
            return redirect(next_url or 'dashboard:index')
        else:
            messages.error(request, "Invalid username or password. Please try again.")
    else:
        form = CustomLoginForm()

    return render(request, 'accounts/login.html', {'form': form})


@login_required
def logout_view(request):
    logout(request)
    messages.info(request, "You have been securely logged out.")
    return redirect('accounts:login')


@login_required
def profile_view(request):
    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile has been updated successfully.")
            return redirect('accounts:profile')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = ProfileUpdateForm(instance=request.user)

    return render(request, 'accounts/profile.html', {'form': form})


@login_required
def change_password_view(request):
    if request.method == 'POST':
        form = CustomPasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Password changed successfully!")
            return redirect('accounts:profile')
        else:
            messages.error(request, "Please fix the password errors below.")
    else:
        form = CustomPasswordChangeForm(user=request.user)

    return render(request, 'accounts/change_password.html', {'form': form})


@role_required(User.Role.ADMIN)
def staff_list_view(request):
    staff_members = User.objects.all().order_by('-date_joined')
    return render(request, 'accounts/staff_list.html', {'staff_members': staff_members})


@role_required(User.Role.ADMIN)
def staff_create_view(request):
    if request.method == 'POST':
        form = StaffCreateForm(request.POST)
        if form.is_valid():
            new_user = form.save()
            messages.success(request, f"Staff account '{new_user.username}' created as {new_user.get_role_display()}.")
            return redirect('accounts:staff_list')
    else:
        form = StaffCreateForm()

    return render(request, 'accounts/staff_form.html', {
        'form': form,
        'title': 'Add New Showroom Staff',
        'is_edit': False,
    })


@role_required(User.Role.ADMIN)
def staff_edit_view(request, pk):
    staff_user = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        form = StaffUpdateForm(request.POST, instance=staff_user)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated account for '{staff_user.username}'.")
            return redirect('accounts:staff_list')
    else:
        form = StaffUpdateForm(instance=staff_user)

    return render(request, 'accounts/staff_form.html', {
        'form': form,
        'title': f'Edit Staff: {staff_user.username}',
        'is_edit': True,
        'staff_user': staff_user,
    })