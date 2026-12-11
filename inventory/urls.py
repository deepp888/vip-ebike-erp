from django.urls import path
from . import views

app_name = 'inventory'

urlpatterns = [
    path('', views.ebike_list, name='list'),
    path('add/', views.ebike_create, name='create'),
    path('brands/', views.brand_list, name='brand_list'),
    path('<int:pk>/', views.ebike_detail, name='detail'),
    path('<int:pk>/edit/', views.ebike_edit, name='edit'),
    path('<int:pk>/archive/', views.ebike_toggle_archive, name='toggle_archive'),
    path('<int:pk>/delete/', views.ebike_delete, name='delete'),
]