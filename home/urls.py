from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path
from . import views

urlpatterns = [
    path('', LoginView.as_view(template_name='login.html'), name='login'),
    path('upload/', views.upload, name='home'),
    path('list/', views.list, name='list'),
    path('delete/<int:pk>/', views.delete, name='delete'),
    path('<int:pk>/edit/', views.edit, name='edit'),
    path('sales/', views.sales_view, name='sales'),
    path('sales/search/', views.search_product_ajax, name='search_product_ajax'),
    path('sales/add_item/', views.add_item_to_sale_ajax, name='add_item_to_sale_ajax'),
    path('sales/remove_item/<int:item_id>/', views.remove_item_from_sale_ajax, name='remove_item_from_sale_ajax'),
    path('sales/finalize/', views.finalize_sale_view, name='finalize_sale_view'),
    path('sales/receipt/<int:sale_id>/', views.sales_receipt_view, name='sales_receipt_view'),
    
    # NEW URLS for print confirmation system
    path('sales/complete/<int:sale_id>/', views.mark_sale_as_completed, name='mark_sale_completed'),
    path('sales/return/<int:sale_id>/', views.return_to_sales_view, name='return_to_sales'),
    
    # Dashboard and reports
    path('sales/dashboard/', views.sales_dashboard, name='sales_dashboard'),
    path('sales/reports/', views.sales_report_view, name='sales_reports'),
    path('sales/detail/<int:sale_id>/', views.sale_detail_view, name='sale_detail'),
    path('sales/daily/<str:date_str>/', views.daily_sales_detail, name='daily_sales_detail'),
]