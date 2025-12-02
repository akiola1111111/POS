from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
import random
import string

class Product(models.Model):
    name = models.CharField(max_length=100)    
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.IntegerField()   
    category = models.CharField(max_length=50, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE)

    def __str__(self):
        return self.name


class Sale(models.Model):
    PENDING = 'pending'
    FINALIZED = 'finalized'
    COMPLETED = 'completed'
    
    STATUS_CHOICES = [
        (PENDING, 'Pending'),
        (FINALIZED, 'Finalized - Ready to Print'),
        (COMPLETED, 'Completed - Printed'),
    ]
    
    sold_by = models.ForeignKey(User, on_delete=models.CASCADE)
    sale_date = models.DateTimeField(auto_now_add=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    sale_id = models.CharField(max_length=20, unique=True, editable=False)
    is_completed = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=PENDING)
    
    def save(self, *args, **kwargs):
        if not self.sale_id:
            # Generate a unique sale ID
            timestamp = timezone.now().strftime('%Y%m%d%H%M%S')
            random_str = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
            self.sale_id = f'SALE-{timestamp}-{random_str}'
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"{self.sale_id} - GH₵{self.total_amount}"


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity_sold = models.IntegerField()
    price_at_sale = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, editable=False)

    def save(self, *args, **kwargs):
        self.subtotal = self.quantity_sold * self.price_at_sale
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.quantity_sold} x {self.product.name} in Sale {self.sale.sale_id}"


class DailySalesReport(models.Model):
    date = models.DateField(unique=True)
    total_sales = models.IntegerField(default=0)
    total_revenue = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    total_items_sold = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Sales Report for {self.date}"
    
    class Meta:
        ordering = ['-date']