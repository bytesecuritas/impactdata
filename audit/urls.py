from django.urls import path

from . import views

app_name = 'audit'

urlpatterns = [
    path('journal/', views.audit_log_list, name='log_list'),
    path('parametres-globaux/', views.global_params, name='global_params'),
]
