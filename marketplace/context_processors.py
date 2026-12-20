# context processors is used when we want global context for html pages for ex - if navbar is present in all pages and somehow we have cart which should be there in all pages then context_processors is needed
from decimal import Decimal
from django.db.models import Sum
from .models import Cart,Tax
from menu.models import FoodItem

def get_cart_counter(request):
    cart_count = 0
    if request.user.is_authenticated:
        try:
            cart_count = Cart.objects.filter(user = request.user).aggregate(
                total=Sum('quantity'))['total'] or 0
        except:
            cart_count = 0
    return dict(cart_count = cart_count)


# price calculation
def get_cart_amounts(request):
    subtotal = Decimal('0')
    tax = Decimal('0')
    grand_total = Decimal('0')
    tax_dict = {}
    if request.user.is_authenticated:
        cart_items = Cart.objects.filter(user = request.user).select_related('fooditems')

        for item in cart_items:
            subtotal += (item.fooditems.price * item.quantity)
        
        get_tax = Tax.objects.filter(is_active = True)
        for i in get_tax:
            tax_type = i.tax_type
            tax_percentage = i.tax_percentage
            tax_ammount = ((tax_percentage * subtotal) / 100).quantize(Decimal('0.01'))
            tax_dict.update({tax_type: {str(tax_percentage) : tax_ammount}})
        
        tax = Decimal('0')
        for key in tax_dict.values():
            for x in key.values():
                tax = tax + x 
                
        grand_total = subtotal + tax
        
    return dict(subtotal = subtotal, tax = tax, grand_total = grand_total,tax_dict=tax_dict)