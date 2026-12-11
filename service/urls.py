from django.urls import path
from . import views

app_name = 'service'

urlpatterns = [
    path('', views.service_list, name='list'),
    path('book/', views.service_create, name='create'),
    path('<int:pk>/', views.service_detail, name='detail'),
    path('<int:pk>/edit/', views.service_edit, name='edit'),
    path('<int:pk>/status/', views.service_update_status, name='update_status'),
    path('<int:pk>/delete/', views.service_delete, name='delete'),
]