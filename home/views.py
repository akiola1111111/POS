from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .forms import ProductForm, EditItemForm, AddToSaleForm, SalesReportForm
from django.db.models import Sum, Count, Q, F, Avg
from django.http import JsonResponse
from django.views.decorators.http import require_POST, require_GET
from django.db import transaction 
from django.utils import timezone
from datetime import datetime, timedelta
from decimal import Decimal
from .models import Product, Sale, SaleItem


@login_required
def upload(request):
    if request.method == 'POST':       
        form = ProductForm(request.POST) 
        if form.is_valid():           
            product = form.save(commit=False)             
            product.created_by = request.user
            product.save()             
            messages.success(request, f'Product "{product.name}" has been added successfully! You can add another product below.')
            
            form = ProductForm()
        else:           
            messages.error(request, 'Please correct the errors below.')
    else:       
        form = ProductForm()

    context = {
        'form': form,
        'title': 'Add New Product'
    }
    return render(request, 'home.html', context)


@login_required
def list(request):   
    products = Product.objects.filter(created_by=request.user).order_by('-updated_at')
    return render(request, 'list.html', {
        'products': products,
    })


@login_required
def delete(request, pk):
    item = get_object_or_404(Product, pk=pk)
    item.delete()
    return redirect('list')


@login_required
def edit(request, pk):
    item = get_object_or_404(Product, pk=pk)

    if request.method == 'POST':
        form = EditItemForm(request.POST, request.FILES, instance=item)

        if form.is_valid():
            form.save()
            return redirect('list')
    else:
        form = EditItemForm(instance=item)

    return render(request, 'edit.html', {
        'form': form,
    })  


@login_required
def sales_view(request):
    current_sale_id = request.session.get('current_sale_id')
    current_sale = None
    
    if current_sale_id:
        try:
            # Look for sales that are pending or finalized but not completed
            current_sale = Sale.objects.get(
                id=current_sale_id, 
                sold_by=request.user,
                status__in=['pending', 'finalized']
            )
        except Sale.DoesNotExist:          
            current_sale = None

    if not current_sale:
        current_sale = Sale.objects.create(sold_by=request.user)
        request.session['current_sale_id'] = current_sale.id   
    
    sale_items = current_sale.items.all().order_by('product__name')   
    total_bill = sale_items.aggregate(Sum('subtotal'))['subtotal__sum'] or 0.00
    form = AddToSaleForm()

    context = {
        'current_sale': current_sale,
        'sale_items': sale_items,
        'total_bill': total_bill,
        'form': form,
    }
    return render(request, 'sales.html', context)


@login_required
@require_GET 
def search_product_ajax(request):   
    query = request.GET.get('q', '')
    if query:       
        # Show all products regardless of stock for search
        products = Product.objects.filter(
            name__icontains=query, 
            created_by=request.user
        )[:10]
        results = []
        for product in products:
            results.append({
                'id': product.id,
                'name': product.name,
                'price': float(product.price),
                'stock': product.quantity,
            })
        return JsonResponse({'products': results})
    return JsonResponse({'products': []}) 


@login_required
@require_POST

def add_item_to_sale_ajax(request):   
    current_sale_id = request.session.get('current_sale_id')
    if not current_sale_id:
        return JsonResponse({'success': False, 'message': 'No active sale. Please refresh.'})
    
    try:       
        # Allow adding to pending sales (which includes returned finalized sales)
        current_sale = Sale.objects.get(
            id=current_sale_id, 
            sold_by=request.user,
            status='pending'  # Only allow adding to pending sales
        )
    except Sale.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Sale is finalized. Click "Return to Edit" to make changes.'})

    form = AddToSaleForm(request.POST)
    if form.is_valid():
        product_id = form.cleaned_data['product_id']
        quantity_to_add = form.cleaned_data['quantity']

        try:
            product = Product.objects.get(id=product_id, created_by=request.user)
        except Product.DoesNotExist:
            return JsonResponse({'success': False, 'message': 'Product not found.'})

        if quantity_to_add <= 0:
            return JsonResponse({'success': False, 'message': 'Quantity must be positive.'})

        
        with transaction.atomic():            
            product = Product.objects.select_for_update().get(id=product.id)
          
            # Check available stock (considering items already in this sale)
            # Get total quantity already in this sale for this product
            existing_quantity = 0
            try:
                existing_item = SaleItem.objects.get(sale=current_sale, product=product)
                existing_quantity = existing_item.quantity_sold
            except SaleItem.DoesNotExist:
                existing_quantity = 0
            
            # Calculate effective available stock
            effective_available = product.quantity + existing_quantity
            
            if quantity_to_add > effective_available:
                return JsonResponse({'success': False, 'message': f'Not enough stock for {product.name}. Available: {effective_available}'})

            sale_item, created = SaleItem.objects.get_or_create(
                sale=current_sale,
                product=product,
                defaults={
                    'quantity_sold': quantity_to_add,
                    'price_at_sale': product.price
                }
            )

            if not created:               
                sale_item.quantity_sold += quantity_to_add              
                sale_item.save()
           
            # TEMPORARILY deduct stock (will be restored if sale is not completed)
            product.quantity -= quantity_to_add
            product.save() 
           
            current_sale.total_amount = current_sale.items.aggregate(Sum('subtotal'))['subtotal__sum'] or 0.00
            current_sale.save() 

           
            item_data = {
                'id': sale_item.id,
                'product_name': product.name,
                'quantity_sold': sale_item.quantity_sold,
                'price_at_sale': float(sale_item.price_at_sale),
                'subtotal': float(sale_item.subtotal),
                'remaining_stock': product.quantity,
            }
            return JsonResponse({'success': True, 'item': item_data, 'total_bill': float(current_sale.total_amount)})
    else:
        return JsonResponse({'success': False, 'message': 'Invalid form data.', 'errors': form.errors})

@login_required
@require_POST

def remove_item_from_sale_ajax(request, item_id):
    current_sale_id = request.session.get('current_sale_id')
    if not current_sale_id:
        return JsonResponse({'success': False, 'message': 'No active sale.'})
    
    try:
        # Allow removing from pending sales (which includes returned finalized sales)
        current_sale = Sale.objects.get(
            id=current_sale_id, 
            sold_by=request.user,
            status='pending'  # Only allow removing from pending sales
        )
    except Sale.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Sale is finalized. Click "Return to Edit" to make changes.'})
    
    try:
        sale_item = SaleItem.objects.get(id=item_id, sale=current_sale)
    except SaleItem.DoesNotExist:
        return JsonResponse({'success': False, 'message': 'Sale item not found in current sale.'})
    
    with transaction.atomic():       
        product = Product.objects.select_for_update().get(id=sale_item.product.id)       
        # Restore stock when item is removed
        product.quantity += sale_item.quantity_sold
        product.save()      
        sale_item.delete()
      
        current_sale.total_amount = current_sale.items.aggregate(Sum('subtotal'))['subtotal__sum'] or 0.00
        current_sale.save()

    return JsonResponse({'success': True, 'total_bill': float(current_sale.total_amount)})

@login_required
@require_POST
def finalize_sale_view(request):   
    current_sale_id = request.session.get('current_sale_id')
    if not current_sale_id:
        messages.error(request, "No active sale to finalize.")
        return redirect('sales')
    
    try:
        current_sale = Sale.objects.get(
            id=current_sale_id, 
            sold_by=request.user,
            status='pending'
        )
    except Sale.DoesNotExist:
        messages.error(request, "Active sale not found or already finalized.")
        return redirect('sales')
    
    if not current_sale.items.exists():
        messages.warning(request, "Cannot finalize an empty sale.")
        return redirect('sales')
    
    with transaction.atomic():
        # Change status to finalized (ready for printing)
        # RESTORE ALL STOCK because sale is not completed yet
        for sale_item in current_sale.items.all():
            product = sale_item.product
            product.quantity += sale_item.quantity_sold
            product.save()
        
        current_sale.status = 'finalized'
        current_sale.save()
    
    messages.success(request, f"Sale {current_sale.sale_id} finalized! Ready for printing.")   
    return redirect('sales_receipt_view', sale_id=current_sale.id)


@login_required
def sales_receipt_view(request, sale_id):  
    sale = get_object_or_404(Sale, id=sale_id, sold_by=request.user)
    sale_items = sale.items.all().order_by('product__name') 
    
    context = {
        'sale': sale,
        'sale_items': sale_items,
    }
    return render(request, 'receipt.html', context)


@login_required
@require_POST
def mark_sale_as_completed(request, sale_id):
    """Mark sale as completed after printing - PERMANENTLY deduct stock"""
    sale = get_object_or_404(Sale, id=sale_id, sold_by=request.user, status='finalized')
    
    with transaction.atomic():
        # PERMANENTLY deduct stock for completed sale
        for sale_item in sale.items.all():
            product = sale_item.product
            # Stock was already restored when finalized, so deduct it now
            product.quantity -= sale_item.quantity_sold
            product.save()
        
        sale.status = 'completed'
        sale.is_completed = True
        sale.save()
        
        # Clear the session sale ID if it matches this sale
        current_sale_id = request.session.get('current_sale_id')
        if current_sale_id == sale_id:
            del request.session['current_sale_id']
    
    messages.success(request, f"Sale {sale.sale_id} marked as completed! Stock has been permanently deducted.")
    return redirect('sales_dashboard')

@login_required
def return_to_sales_view(request, sale_id):
    """Return to a finalized but not completed sale"""
    sale = get_object_or_404(Sale, id=sale_id, sold_by=request.user, status='finalized')
    
    with transaction.atomic():
        # Change status back to pending so we can edit it
        sale.status = 'pending'
        sale.save()
        
        # IMPORTANT: Since stock was restored when sale was finalized,
        # we need to temporarily deduct it again for accurate stock display
        for sale_item in sale.items.all():
            product = sale_item.product
            product.quantity -= sale_item.quantity_sold
            product.save()
        
        # Set this as the current sale in session
        request.session['current_sale_id'] = sale.id
    
    messages.info(request, f"Returned to sale {sale.sale_id}. You can now make changes.")
    return redirect('sales')

@login_required
def sales_dashboard(request):
    # Get completed sales only
    completed_sales = Sale.objects.filter(
        sold_by=request.user,
        status='completed'
    ).order_by('-sale_date')
    
    # Get today's sales
    today = timezone.now().date()
    today_sales = completed_sales.filter(sale_date__date=today)
    
    # Get yesterday's sales
    yesterday = today - timedelta(days=1)
    yesterday_sales = completed_sales.filter(sale_date__date=yesterday)
    
    # Calculate metrics
    total_revenue = completed_sales.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    total_sales_count = completed_sales.count()
    
    # Today's metrics
    today_revenue = today_sales.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    today_sales_count = today_sales.count()
    
    # Get total items sold
    total_items_sold = SaleItem.objects.filter(
        sale__sold_by=request.user,
        sale__status='completed'
    ).aggregate(Sum('quantity_sold'))['quantity_sold__sum'] or 0
    
    # Today's items sold
    today_items_sold = SaleItem.objects.filter(
        sale__sold_by=request.user,
        sale__status='completed',
        sale__sale_date__date=today
    ).aggregate(Sum('quantity_sold'))['quantity_sold__sum'] or 0
    
    # Yesterday's revenue and items sold
    yesterday_revenue = yesterday_sales.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    yesterday_items_sold = SaleItem.objects.filter(
        sale__sold_by=request.user,
        sale__status='completed',
        sale__sale_date__date=yesterday
    ).aggregate(Sum('quantity_sold'))['quantity_sold__sum'] or 0
    yesterday_sales_count = yesterday_sales.count()
    
    # Get today's product sales with quantities and total prices
    today_product_sales = SaleItem.objects.filter(
        sale__sold_by=request.user,
        sale__status='completed',
        sale__sale_date__date=today
    ).values('product__name', 'product__id').annotate(
        total_quantity=Sum('quantity_sold'),
        total_revenue=Sum('subtotal'),
        average_price=Avg('price_at_sale')
    ).order_by('-total_quantity')
    
    # Get current stock for today's products
    today_products_with_stock = []
    for product_data in today_product_sales:
        try:
            product_obj = Product.objects.get(id=product_data['product__id'], created_by=request.user)
            product_data['stock_remaining'] = product_obj.quantity
            product_data['original_price'] = product_obj.price
        except Product.DoesNotExist:
            product_data['stock_remaining'] = 0
            product_data['original_price'] = 0
        today_products_with_stock.append(product_data)
    
    # Get this week's product sales (last 7 days)
    week_ago = today - timedelta(days=7)
    weekly_product_sales = SaleItem.objects.filter(
        sale__sold_by=request.user,
        sale__status='completed',
        sale__sale_date__date__gte=week_ago
    ).values('product__name', 'product__id').annotate(
        total_quantity=Sum('quantity_sold'),
        total_revenue=Sum('subtotal'),
        average_price=Avg('price_at_sale')
    ).order_by('-total_quantity')[:10]
    
    # Get sales by category
    category_sales = SaleItem.objects.filter(
        sale__sold_by=request.user,
        sale__status='completed'
    ).values('product__category').annotate(
        total_sold=Sum('quantity_sold'),
        total_revenue=Sum('subtotal')
    ).order_by('-total_revenue')
    
    # Calculate average values
    average_sale_value = total_revenue / total_sales_count if total_sales_count > 0 else Decimal('0')
    average_items_per_sale = total_items_sold / total_sales_count if total_sales_count > 0 else 0
    
    # Get last 7 days sales trend
    last_7_days = []
    for i in range(6, -1, -1):
        date = today - timedelta(days=i)
        day_sales = completed_sales.filter(sale_date__date=date)
        day_revenue = day_sales.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
        day_count = day_sales.count()
        day_items = SaleItem.objects.filter(
            sale__sold_by=request.user,
            sale__status='completed',
            sale__sale_date__date=date
        ).aggregate(Sum('quantity_sold'))['quantity_sold__sum'] or 0
        
        day_top_product_qs = SaleItem.objects.filter(
            sale__sold_by=request.user,
            sale__status='completed',
            sale__sale_date__date=date
        ).values('product__name').annotate(
            total_sold=Sum('quantity_sold')
        ).order_by('-total_sold').first()
        
        last_7_days.append({
            'date': date,
            'revenue': day_revenue,
            'count': day_count,
            'items': day_items,
            'top_product': day_top_product_qs['product__name'] if day_top_product_qs else 'No sales'
        })
    
    # Get recent sales (last 10 sales)
    recent_sales = completed_sales[:10]
    
    context = {
        'total_revenue': total_revenue,
        'total_sales_count': total_sales_count,
        'total_items_sold': total_items_sold,
        'today_revenue': today_revenue,
        'today_sales_count': today_sales_count,
        'today_items_sold': today_items_sold,
        'yesterday_revenue': yesterday_revenue,
        'yesterday_items_sold': yesterday_items_sold,
        'yesterday_sales_count': yesterday_sales_count,
        'recent_sales': recent_sales,
        'today_product_sales': today_products_with_stock,
        'weekly_product_sales': weekly_product_sales,
        'category_sales': category_sales,
        'last_7_days': last_7_days,
        'average_sale_value': average_sale_value,
        'average_items_per_sale': average_items_per_sale,
        'today': today,
        'yesterday': yesterday,
    }
    
    return render(request, 'sales_dashboard.html', context)


@login_required
def sales_report_view(request):
    form = SalesReportForm(request.GET or None)
    
    # Default to completed sales only
    sales = Sale.objects.filter(
        sold_by=request.user,
        status='completed'
    ).order_by('-sale_date')
    
    start_date = None
    end_date = None
    
    if form.is_valid():
        date_range = form.cleaned_data.get('date_range', 'today')
        category_filter = form.cleaned_data.get('category', '')
        
        today = timezone.now().date()
        
        if date_range == 'today':
            sales = sales.filter(sale_date__date=today)
        elif date_range == 'yesterday':
            yesterday = today - timedelta(days=1)
            sales = sales.filter(sale_date__date=yesterday)
        elif date_range == 'this_week':
            start_of_week = today - timedelta(days=today.weekday())
            sales = sales.filter(sale_date__date__gte=start_of_week)
            end_date = today
            start_date = start_of_week
        elif date_range == 'last_week':
            start_of_last_week = today - timedelta(days=today.weekday() + 7)
            end_of_last_week = start_of_last_week + timedelta(days=6)
            sales = sales.filter(sale_date__date__range=[start_of_last_week, end_of_last_week])
            start_date = start_of_last_week
            end_date = end_of_last_week
        elif date_range == 'this_month':
            start_of_month = today.replace(day=1)
            sales = sales.filter(sale_date__date__gte=start_of_month)
            start_date = start_of_month
            end_date = today
        elif date_range == 'last_month':
            if today.month == 1:
                last_month_year = today.year - 1
                last_month = 12
            else:
                last_month_year = today.year
                last_month = today.month - 1
            start_of_last_month = today.replace(year=last_month_year, month=last_month, day=1)
            if last_month == 12:
                end_of_last_month = today.replace(year=last_month_year, month=last_month, day=31)
            else:
                end_of_last_month = today.replace(year=last_month_year, month=last_month + 1, day=1) - timedelta(days=1)
            sales = sales.filter(sale_date__date__range=[start_of_last_month, end_of_last_month])
            start_date = start_of_last_month
            end_date = end_of_last_month
        elif date_range == 'custom':
            start_date = form.cleaned_data.get('start_date')
            end_date = form.cleaned_data.get('end_date')
            if start_date and end_date:
                sales = sales.filter(sale_date__date__range=[start_date, end_date])
        
        if category_filter:
            sales = sales.filter(items__product__category__icontains=category_filter).distinct()
    
    total_revenue = sales.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    total_items = SaleItem.objects.filter(sale__in=sales).aggregate(Sum('quantity_sold'))['quantity_sold__sum'] or 0
    average_sale_value = total_revenue / sales.count() if sales.count() > 0 else Decimal('0')
    
    sale_items = SaleItem.objects.filter(sale__in=sales).select_related('product')
    
    sales_by_day = sales.values('sale_date__date').annotate(
        daily_revenue=Sum('total_amount'),
        daily_sales=Count('id'),
        daily_items=Sum('items__quantity_sold')
    ).order_by('sale_date__date')
    
    daily_breakdown = []
    for sale_day in sales_by_day:
        daily_breakdown.append({
            'date': sale_day['sale_date__date'],
            'revenue': sale_day['daily_revenue'] or Decimal('0'),
            'sales_count': sale_day['daily_sales'],
            'items_sold': sale_day['daily_items'] or 0
        })
    
    top_products_period = SaleItem.objects.filter(
        sale__in=sales
    ).values('product__name').annotate(
        total_sold=Sum('quantity_sold'),
        total_revenue=Sum('subtotal')
    ).order_by('-total_sold')[:10]
    
    context = {
        'form': form,
        'sales': sales,
        'sale_items': sale_items,
        'total_revenue': total_revenue,
        'total_items': total_items,
        'total_sales': sales.count(),
        'average_sale_value': average_sale_value,
        'sales_by_day': sales_by_day,
        'daily_breakdown': daily_breakdown,
        'top_products_period': top_products_period,
        'start_date': start_date,
        'end_date': end_date,
    }
    
    return render(request, 'sales_report.html', context)


@login_required
def sale_detail_view(request, sale_id):
    sale = get_object_or_404(Sale, id=sale_id, sold_by=request.user)
    sale_items = sale.items.all()
    
    context = {
        'sale': sale,
        'sale_items': sale_items,
    }
    
    return render(request, 'sale_detail.html', context)


@login_required
def daily_sales_detail(request, date_str):
    """View to see detailed sales for a specific day"""
    try:
        date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        messages.error(request, "Invalid date format")
        return redirect('sales_dashboard')
    
    # Get sales for that specific day
    daily_sales = Sale.objects.filter(
        sold_by=request.user,
        status='completed',
        sale_date__date=date_obj
    ).order_by('-sale_date')
    
    # Calculate totals for the day
    daily_revenue = daily_sales.aggregate(Sum('total_amount'))['total_amount__sum'] or Decimal('0')
    daily_items = SaleItem.objects.filter(
        sale__sold_by=request.user,
        sale__status='completed',
        sale__sale_date__date=date_obj
    ).aggregate(Sum('quantity_sold'))['quantity_sold__sum'] or 0
    
    # Get top products for the day
    daily_top_products = SaleItem.objects.filter(
        sale__sold_by=request.user,
        sale__status='completed',
        sale__sale_date__date=date_obj
    ).values('product__name').annotate(
        total_sold=Sum('quantity_sold'),
        total_revenue=Sum('subtotal')
    ).order_by('-total_sold')[:10]
    
    context = {
        'date': date_obj,
        'daily_sales': daily_sales,
        'daily_revenue': daily_revenue,
        'daily_items': daily_items,
        'daily_top_products': daily_top_products,
        'sales_count': daily_sales.count(),
    }
    
    return render(request, 'daily_sales_detail.html', context)