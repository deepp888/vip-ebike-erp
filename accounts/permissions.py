from functools import wraps
from django.contrib.auth.decorators import login_required
from django.shortcuts import render


def role_required(*allowed_roles):
    """
    Decorator jo check karta hai ki logged-in user ka role allowed hai ya nahi.
    Admin (ya Superuser) ko hamesha full access milega.
    """
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            user = request.user
            if user.is_admin_role or user.role in allowed_roles:
                return view_func(request, *args, **kwargs)
            return render(
                request,
                'accounts/access_denied.html',
                {'allowed_roles': allowed_roles},
                status=403,
            )
        return _wrapped_view
    return decorator