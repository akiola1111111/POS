from django import forms
from django.contrib.auth.forms import AuthenticationForm
from .models import Product, Sale, SaleItem
import datetime

INPUT_CLASSES = 'w-full py-4 px-6 rounded-xl border'

class LoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={
        'class': 'form-control',
        'placeholder': 'Username'
    }))
    password = forms.CharField(widget=forms.PasswordInput(attrs={
        'class': 'form-control',
        'placeholder': 'Password'
    }))


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name', 'price', 'quantity', 'category'] 
     
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter product name'}),
            'price': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 99.99', 'step': '0.01'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 10'}),
            'category': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Electronics, Books'}),
        }


class EditItemForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ('name', 'price', 'quantity', 'category')
        widgets = {
            'name': forms.TextInput(attrs={
                'class': INPUT_CLASSES
            }),
            'price': forms.TextInput(attrs={
                'class': INPUT_CLASSES
            }),
            'quantity': forms.TextInput(attrs={
                'class': INPUT_CLASSES
            }),
            'category': forms.TextInput(attrs={
                'class': INPUT_CLASSES
            })
        }


class AddToSaleForm(forms.Form):
    product_id = forms.IntegerField(
        widget=forms.HiddenInput(attrs={'id': 'id_product_id'}) # Hidden, but essential
    )
   
    product_name = forms.CharField(
        max_length=100,
        required=False, # Not required as JS fills it
        widget=forms.TextInput(attrs={
            'readonly': 'readonly',
            'class': INPUT_CLASSES + ' bg-gray-100',
            'id': 'id_product_name'
        })
    )
    
    price = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False, # Not required as JS fills it
        widget=forms.NumberInput(attrs={
            'readonly': 'readonly',
            'class': INPUT_CLASSES + ' bg-gray-100',
            'id': 'id_price'
        })
    )
   
    quantity = forms.IntegerField(
        min_value=1,
        initial=1,
        widget=forms.NumberInput(attrs={
            'class': INPUT_CLASSES,
            'id': 'id_quantity', # Add an ID for JS
            'oninput': 'calculateLineTotal()' # Trigger JS on change
        })
    )


class SalesReportForm(forms.Form):
    date_range = forms.ChoiceField(
        choices=[
            ('today', 'Today'),
            ('yesterday', 'Yesterday'),
            ('this_week', 'This Week'),
            ('last_week', 'Last Week'),
            ('this_month', 'This Month'),
            ('last_month', 'Last Month'),
            ('custom', 'Custom Date Range')
        ],
        widget=forms.Select(attrs={
            'class': 'w-full py-2 px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
            'id': 'date-range-select'
        })
    )
    
    start_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'w-full py-2 px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
            'id': 'start-date'
        })
    )
    
    end_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'w-full py-2 px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
            'id': 'end-date'
        })
    )
    
    category = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'w-full py-2 px-3 border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500',
            'placeholder': 'Filter by category (optional)'
        })
    )