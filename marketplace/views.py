import json
from django.shortcuts import render, get_object_or_404, redirect
from accounts.models import UserProfile
from vendor.models import Vendor
from menu.models import Category, FoodItem
from django.db.models import Q, Prefetch
from django.http import JsonResponse
from .models import Cart
from .context_processors import get_cart_counter, get_cart_amounts
from django.contrib.auth.decorators import login_required
from vendor.utils import is_open_now, get_vendor_hours_context, vendors_by_distance
from vendor.stats import restaurant_stats
from orders.forms import OrderForm
from marketplace.context_processors import get_cart_amounts


# ─── VENDOR ROLE CHECK ──────────────────────────────────────────────────────
def _is_vendor(user):
    """Returns True if the logged-in user is a restaurant owner (role=1)."""
    return user.is_authenticated and user.role == 1


# ─── MARKETPLACE LISTING ────────────────────────────────────────────────────
def marketplace(request):
    vendors = Vendor.objects.filter(
        is_approved=True, user__is_active=True
    ).select_related('user_profile')

    from .cards import build_vendor_list
    vendor_list = build_vendor_list(vendors)

    return render(request, 'marketplace/listings.html', {
        'vendor_list' : vendor_list,
        'vendor_count': len(vendor_list),
    })


# ─── VENDOR DETAIL ──────────────────────────────────────────────────────────
def vendor_detail(request, vendor_slug):
    vendor = get_object_or_404(Vendor, vendor_slug=vendor_slug)

    categories = Category.objects.filter(vendor=vendor).prefetch_related(
        Prefetch('fooditems', queryset=FoodItem.objects.filter(is_available=True))
    )

    cart_quantities = {}
    if request.user.is_authenticated:
        cart_items = Cart.objects.filter(user=request.user).select_related('fooditems')
        cart_quantities = {item.fooditems.id: item.quantity for item in cart_items}

    hours_ctx = get_vendor_hours_context(vendor)

    food_ids = [f.id for c in categories for f in c.fooditems.all()]
    stats = restaurant_stats(vendor, food_ids)
    for c in categories:
        for f in c.fooditems.all():
            f.stat = stats['dishes'].get(f.id)
    loc = vendor.user_profile.location
    vendor_lat = loc.y if loc else None
    vendor_lng = loc.x if loc else None

    return render(request, 'marketplace/vendor_detail.html', {
        'vendor'              : vendor,
        'stats'               : stats,
        'vendor_lat'          : vendor_lat,
        'vendor_lng'          : vendor_lng,
        'categories'          : categories,
        'cart_quantities_json': json.dumps(cart_quantities),
        'today_slot'          : hours_ctx['today_slot'],
        'all_hours'           : hours_ctx['all_hours'],
        'is_open'             : hours_ctx['is_open'],
        'is_vendor'           : _is_vendor(request.user),  # used in template to hide add-to-cart
    })


# ─── ADD TO CART ────────────────────────────────────────────────────────────
def add_to_cart(request, food_id):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'login_required', 'message': 'Please login to continue'})

    # Block vendors from adding to cart
    if _is_vendor(request.user):
        return JsonResponse({'status': 'failed', 'message': 'Restaurant owners cannot place orders.'})

    if request.headers.get('x-requested-with') != 'XMLHttpRequest':
        return JsonResponse({'status': 'failed', 'message': 'Invalid request'})

    fooditem = get_object_or_404(FoodItem, id=food_id)

    # Restaurant closed check
    if not is_open_now(fooditem.vendor):
        return JsonResponse({
            'status': 'restaurant_closed',
            'message': 'This restaurant is currently closed.',
        })

    # Outside the restaurant's delivery radius: do not let the dish into the cart.
    area_msg = _delivery_area_message(request, fooditem.vendor)
    if area_msg:
        return JsonResponse({'status': 'failed', 'message': area_msg})

    cart_item, created = Cart.objects.get_or_create(
        user=request.user, fooditems=fooditem, defaults={'quantity': 1}
    )
    if not created:
        cart_item.quantity += 1
        cart_item.save()

    return JsonResponse({
        'status': 'success', 'message': 'Cart updated',
        'cart_counter': get_cart_counter(request),
        'qty': cart_item.quantity,
        'cart_amount': get_cart_amounts(request),
    })


def _delivery_area_message(request, vendor):
    """Message when the customer's known location is outside this restaurant's radius, else None.

    The location comes from the header location (?lat=&lng=) and falls back to the saved profile pin.
    An unknown location never blocks (same rule as place_order).
    """
    from django.conf import settings as _s
    if not getattr(_s, 'DELIVERY_RADIUS_ENFORCED', True):
        return None
    from vendor.geo import parse_point, delivery_check
    point = parse_point(request.GET.get('lat'), request.GET.get('lng'))
    if not point:
        try:
            prof = UserProfile.objects.get(user=request.user)
            point = parse_point(prof.latitude, prof.longitude)
        except UserProfile.DoesNotExist:
            point = None
    if not point:
        return None
    ok, dist, radius = delivery_check(vendor, point)
    if ok:
        return None
    return '%s delivers within %d km and you are about %.1f km away. Pick a restaurant closer to you.' % (
        vendor.vendor_name, radius, dist)


# ─── DECREASE CART ──────────────────────────────────────────────────────────
def decrease_cart(request, food_id):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'login_required', 'message': 'Please login to continue'})

    # Block vendors
    if _is_vendor(request.user):
        return JsonResponse({'status': 'failed', 'message': 'Restaurant owners cannot modify cart.'})

    if request.headers.get('x-requested-with') != 'XMLHttpRequest':
        return JsonResponse({'status': 'failed', 'message': 'Invalid request'})

    fooditem = get_object_or_404(FoodItem, id=food_id)
    try:
        cart_item = Cart.objects.get(user=request.user, fooditems=fooditem)
        if cart_item.quantity > 1:
            cart_item.quantity -= 1
            cart_item.save()
            qty = cart_item.quantity
        else:
            cart_item.delete()
            qty = 0
        return JsonResponse({
            'status': 'success', 'message': 'Cart updated',
            'cart_counter': get_cart_counter(request),
            'qty': qty,
            'cart_amount': get_cart_amounts(request),
        })
    except Cart.DoesNotExist:
        return JsonResponse({'status': 'failed', 'message': 'Item not found'})


# ─── DELETE CART ────────────────────────────────────────────────────────────
def delete_cart(request, cart_id):
    if not request.user.is_authenticated:
        return JsonResponse({'status': 'login_required', 'message': 'Please login to continue'})

    # Block vendors
    if _is_vendor(request.user):
        return JsonResponse({'status': 'failed', 'message': 'Restaurant owners cannot modify cart.'})

    if request.headers.get('x-requested-with') != 'XMLHttpRequest':
        return JsonResponse({'status': 'failed', 'message': 'Invalid Request'})

    try:
        cart_item = Cart.objects.get(user=request.user, id=cart_id)
        cart_item.delete()
        return JsonResponse({
            'status': 'success', 'message': 'Cart item removed',
            'cart_counter': get_cart_counter(request),
            'cart_amount': get_cart_amounts(request),
        })
    except Cart.DoesNotExist:
        return JsonResponse({'status': 'failed', 'message': 'Cart item not found'})


# ─── CART PAGE ──────────────────────────────────────────────────────────────
@login_required(login_url='login')
def cart(request):
    # Vendors are not allowed to access the cart page
    if _is_vendor(request.user):
        return redirect('vendordashboard')

    cart_items = (
        Cart.objects.filter(user=request.user)
        .select_related('fooditems__category__vendor')
        .order_by('created_at')
    )
    return render(request, 'marketplace/cart.html', {'cart_items': cart_items})


# ─── SEARCH ─────────────────────────────────────────────────────────────────
def search(request):
    keyword = request.GET.get('rest_name', '').strip()
    address = request.GET.get('address', '').strip()
    radius  = request.GET.get('radius', '').strip()
    city    = request.GET.get('city', '').strip()

    try:
        search_lat = float(request.GET.get('lat', ''))
        search_lng = float(request.GET.get('lng', ''))
        has_coords = True
    except (ValueError, TypeError):
        has_coords = False

    vendors = Vendor.objects.filter(
        is_approved=True, user__is_active=True
    ).select_related('user_profile')

    food_items = []
    if keyword:
        food_items = FoodItem.objects.filter(
            Q(food_title__icontains=keyword) | Q(description__icontains=keyword),
            is_available=True, vendor__is_approved=True, vendor__user__is_active=True,
        ).select_related('vendor', 'vendor__user_profile', 'category')

        vendor_ids_by_name = set(vendors.filter(vendor_name__icontains=keyword).values_list('id', flat=True))
        vendor_ids_by_food = set(food_items.values_list('vendor_id', flat=True))
        vendors = Vendor.objects.filter(
            id__in=vendor_ids_by_name | vendor_ids_by_food,
            is_approved=True, user__is_active=True,
        ).select_related('user_profile')

    if has_coords:
        try:
            radius_km = float(radius) if radius else None
        except ValueError:
            radius_km = None

        vendors = vendors_by_distance(vendors, search_lat, search_lng, radius_km)
        if food_items:
            vendor_ids_in_range = {v.id for v in vendors}
            food_items = [f for f in food_items if f.vendor_id in vendor_ids_in_range]

    elif city or address:
        location_query = city or address
        vendors = vendors.filter(
            Q(user_profile__city__icontains=location_query) |
            Q(user_profile__address__icontains=location_query) |
            Q(user_profile__state__icontains=location_query)
        )

    from .cards import build_vendor_list
    vendor_list = build_vendor_list(vendors)
    short_address = city or (address[:40] + '...' if len(address) > 40 else address)

    context = {
        'vendor_list'     : vendor_list,
        'keyword'         : keyword,
        'address'         : short_address,
        'radius'          : radius,
        'has_coords'      : has_coords,
        'vendor_count'    : len(vendor_list),
        'food_items'      : food_items,
        'food_item_count' : len(food_items) if isinstance(food_items, list) else food_items.count(),
    }
    return render(request, 'marketplace/search.html', context)


# ─── CHECKOUT ───────────────────────────────────────────────────────────────
@login_required(login_url='login')
def checkout(request):
    # Vendors are not allowed to checkout
    if _is_vendor(request.user):
        return redirect('vendordashboard')

    cart_items = Cart.objects.filter(user=request.user).order_by('created_at')
    if cart_items.count() <= 0:
        return redirect('marketplace')

    user_profile = UserProfile.objects.get(user=request.user)
    default_values = {
        'first_name' : request.user.first_name,
        'last_name'  : request.user.last_name,
        'phone'      : request.user.phone_number,
        'email'      : request.user.email,
        'address'    : user_profile.address,
        'country'    : user_profile.country,
        'state'      : user_profile.state,
        'city'       : user_profile.city,
        'pin_code'   : user_profile.pincode,
    }

    saved = request.session.pop('billing_data', None) or {}
    default_values.update({k: v for k, v in saved.items() if v and k != 'payment_method'})
    form = OrderForm(initial=default_values)
    cart_amounts = get_cart_amounts(request)
    from promotions.views import pricing_for_cart, pricing_json, selections
    from promotions.wallet import sweep_stale_holds
    sweep_stale_holds(request.user)
    pricing = pricing_for_cart(request)
    promo_coupon, promo_wallet = selections(request)

    context = {
        'form'        : form,
        'cart_items'  : cart_items,
        'subtotal'    : cart_amounts['subtotal'],
        'tax_dict'    : cart_amounts['tax_dict'],
        'grand_total' : pricing['payable'],
        'pricing'     : pricing,
        'pricing_json': json.dumps(pricing_json(pricing)),
        'promo_coupon': promo_coupon,
        'promo_wallet': promo_wallet,
        'selected_payment': saved.get('payment_method', ''),
        'delivery_lat': _profile_point(user_profile)[0],
        'delivery_lng': _profile_point(user_profile)[1],
    }
    return render(request, 'marketplace/checkout.html', context)


def _profile_point(user_profile):
    from vendor.geo import parse_point
    pt = parse_point(user_profile.latitude, user_profile.longitude)
    return pt if pt else ('', '')

# ─── CART SUMMARY (used by the side panel of the new restaurant page) ───────────
def cart_summary(request):
    """Read-only JSON of the current cart and bill. Nothing here changes any data."""
    if not request.user.is_authenticated:
        return JsonResponse({'authenticated': False, 'lines': []})
    from promotions.views import pricing_for_cart
    items = Cart.objects.filter(user=request.user).select_related('fooditems').order_by('created_at')
    lines = [{'id': i.fooditems_id, 'name': i.fooditems.food_title, 'qty': i.quantity,
              'amount': f'{i.fooditems.price * i.quantity:.2f}'} for i in items]
    out = {'authenticated': True, 'lines': lines, 'enabled': False}
    if not lines:
        return JsonResponse(out)
    try:
        p = pricing_for_cart(request)
        first = p.get('first_offer')
        nudge = None
        if first and first.get('too_small'):
            gap = first['min_order'] - p['subtotal']
            if gap > 0:
                nudge = f'{gap:.0f}'
        out.update({'enabled': bool(p['enabled']), 'subtotal': f"{p['subtotal']:.2f}", 'tax': f"{p['tax']:.2f}",
                    'offer_amount': f"{p['offer_amount']:.2f}", 'offer_label': p['offer_label'],
                    'payable': f"{p['payable']:.2f}", 'nudge': nudge})
    except Exception:
        amounts = get_cart_amounts(request)
        out.update({'subtotal': f"{amounts['subtotal']:.2f}", 'tax': f"{amounts['tax']:.2f}",
                    'offer_amount': '0.00', 'offer_label': '', 'payable': f"{amounts['grand_total']:.2f}", 'nudge': None})
    return JsonResponse(out)
