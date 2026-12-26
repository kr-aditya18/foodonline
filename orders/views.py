from django.contrib import messages
from django.http import JsonResponse
from django.urls import reverse
from django.shortcuts import render, redirect
from marketplace.views import Cart
from marketplace.context_processors import get_cart_amounts
from .forms import OrderForm
from .models import Order, Payment, OrderedFood
from menu.models import FoodItem
from decimal import Decimal
from .utils import generate_order_number
import requests
import razorpay
import hmac
import hashlib
import json
from django.conf import settings
from django.views.decorators.http import require_POST
from django.db import transaction
import logging
from django.contrib.auth.decorators import login_required
from django.core.mail import EmailMessage
from django.template.loader import render_to_string


# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────

def to_paise(amount):
    """Rupees (Decimal/float/str) -> integer paise, rounded half-up, no float error."""
    from decimal import ROUND_HALF_UP
    return int((Decimal(str(amount)) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def make_serializable(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: make_serializable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [make_serializable(i) for i in obj]
    return obj


def send_notification(mail_subject, mail_template, context):
    message = render_to_string(mail_template, context)
    to_email = context.get('to_email')
    mail = EmailMessage(mail_subject, message, to=[to_email])
    mail.content_subtype = 'html'
    mail.send()


# ─────────────────────────────────────────────
# PayPal helpers
# ─────────────────────────────────────────────

def get_paypal_access_token():
    client_id     = settings.PAYPAL_CLIENT_ID
    client_secret = settings.PAYPAL_SECRET
    mode          = getattr(settings, 'PAYPAL_MODE', 'sandbox')
    base_url = (
        "https://api-m.sandbox.paypal.com"
        if mode == 'sandbox'
        else "https://api-m.paypal.com"
    )
    response = requests.post(
        f"{base_url}/v1/oauth2/token",
        headers={"Accept": "application/json", "Accept-Language": "en_US"},
        auth=(client_id, client_secret),
        data={"grant_type": "client_credentials"},
    )
    data = response.json()
    if 'access_token' not in data:
        raise Exception(f"Could not get PayPal access token: {data}")
    return data['access_token']


def get_paypal_base_url():
    mode = getattr(settings, 'PAYPAL_MODE', 'sandbox')
    return (
        "https://api-m.sandbox.paypal.com"
        if mode == 'sandbox'
        else "https://api-m.paypal.com"
    )


# ─────────────────────────────────────────────
# Razorpay helper
# ─────────────────────────────────────────────

def get_razorpay_client():
    return razorpay.Client(
        auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
    )


# ─────────────────────────────────────────────
# place_order
# ─────────────────────────────────────────────

def _delivery_area_error(request, cart_items):
    """Friendly message if any restaurant in the cart does not deliver to the chosen point.

    Unknown location (no pin anywhere) never blocks an order.
    """
    if not getattr(settings, 'DELIVERY_RADIUS_ENFORCED', True):
        return None
    from vendor.geo import parse_point, delivery_check
    point = parse_point(request.POST.get('delivery_lat'), request.POST.get('delivery_lng'))
    if not point:
        # Address typed by hand (no map pick): fall back to the pin saved on the profile.
        try:
            from accounts.models import UserProfile
            prof = UserProfile.objects.get(user=request.user)
            point = parse_point(prof.latitude, prof.longitude)
        except Exception:
            point = None
    if not point:
        return None
    problems, seen = [], set()
    for item in cart_items:
        vendor = item.fooditems.vendor
        if vendor.pk in seen:
            continue
        seen.add(vendor.pk)
        ok, dist, radius = delivery_check(vendor, point)
        if not ok:
            problems.append('%s is about %.1f km away and delivers within %d km' % (vendor.vendor_name, dist, radius))
    if not problems:
        return None
    return ('Sorry, we cannot deliver this order to that address: ' + '; '.join(problems) +
            '. Please pick a closer address or remove those items.')


@login_required(login_url='login')
def place_order(request):
    cart_items = Cart.objects.filter(user=request.user).order_by('created_at')
    if cart_items.count() <= 0:
        return redirect('marketplace')

    # Opening this URL directly (back button, refresh, typed address) must never
    # show a second blank details form. Send the user to the one checkout page and
    # pre-fill it from the pending order so nothing has to be typed again.
    if request.method == 'GET':
        old_order = None
        if 'order_number' in request.session:
            old_order = Order.objects.filter(
                order_number=request.session['order_number'],
                user=request.user, is_ordered=False,
            ).first()
        if old_order:
            request.session['billing_data'] = {
                'first_name':     old_order.first_name,
                'last_name':      old_order.last_name,
                'phone':          old_order.phone,
                'email':          old_order.email,
                'address':        old_order.address,
                'country':        old_order.country,
                'state':          old_order.state,
                'city':           old_order.city,
                'pin_code':       old_order.pin_code,
                'payment_method': old_order.payment_method,
            }
        return redirect('checkout')

    from promotions.views import pricing_for_cart, pricing_json
    from promotions import wallet as promo_wallet

    cart_amounts = get_cart_amounts(request)
    subtotal    = cart_amounts['subtotal']
    total_tax   = cart_amounts['tax']
    tax_data    = cart_amounts['tax_dict']
    promo_wallet.sweep_stale_holds(request.user)
    if request.method == 'POST':
        # A new attempt replaces the previous unpaid one. Give its wallet points back FIRST so the
        # new bill sees the full balance.
        stale = request.session.pop('order_number', None)
        if stale:
            for old in Order.objects.filter(order_number=stale, user=request.user, is_ordered=False):
                promo_wallet.return_order_points(old, 'order_release')
                old.delete()
    pricing     = pricing_for_cart(request)
    grand_total = pricing['payable']          # what the customer actually pays

    if request.method == 'POST':
        form = OrderForm(request.POST)
        area_error = _delivery_area_error(request, cart_items) if form.is_valid() else None
        if area_error:
            form.add_error(None, area_error)
        if form.is_valid():
            order                = Order()
            order.first_name     = form.cleaned_data['first_name']
            order.last_name      = form.cleaned_data['last_name']
            order.phone          = form.cleaned_data['phone']
            order.email          = form.cleaned_data['email']
            order.address        = form.cleaned_data['address']
            order.country        = form.cleaned_data['country']
            order.city           = form.cleaned_data['city']
            order.pin_code       = form.cleaned_data['pin_code']
            order.user           = request.user
            order.total          = Decimal(grand_total).quantize(Decimal('0.01'))
            order.subtotal       = Decimal(subtotal).quantize(Decimal('0.01'))
            order.offer_discount = pricing['offer_amount']
            order.offer_label    = pricing['offer_label'][:80]
            order.coupon_code    = pricing['coupon'].code if pricing['coupon'] else ''
            order.wallet_used    = pricing['wallet_used']
            order.tax_data       = make_serializable(tax_data)
            order.total_tax      = Decimal(total_tax).quantize(Decimal('0.01'))
            order.payment_method = request.POST.get('payment_method', 'PayPal')
            with transaction.atomic():
                order.save()
                order.order_number   = generate_order_number(order.id)
                order.save()
                if order.wallet_used > 0:
                    try:
                        promo_wallet.hold_for_order(request.user, order, order.wallet_used)
                    except promo_wallet.InsufficientBalance:
                        transaction.set_rollback(True)
                        messages.error(request, 'Your wallet balance changed. Please check the bill and try again.')
                        return redirect('checkout')

            request.session['order_number'] = order.order_number

            cart_items_display = []
            for item in cart_items:
                cart_items_display.append({
                    'food_title': item.fooditems.food_title,
                    'price':      item.fooditems.price,
                    'quantity':   item.quantity,
                    'amount':     item.fooditems.price * item.quantity,
                })

            context = {
                'order':       order,
                'cart_items':  cart_items_display,
                'subtotal':    subtotal,
                'total_tax':   total_tax,
                'grand_total': grand_total,
                'pricing':     pricing,
                'tax_dict':    tax_data,
            }
            return render(request, 'orders/place_order.html', context)
        # Invalid details: go back to the SAME checkout page with the errors shown
        # and everything the user typed still filled in.
        return render(request, 'marketplace/checkout.html', {
            'form':        form,
            'cart_items':  cart_items,
            'subtotal':    subtotal,
            'tax_dict':    tax_data,
            'grand_total': grand_total,
            'form_errors': True,
            'selected_payment': request.POST.get('payment_method', ''),
            'delivery_lat': request.POST.get('delivery_lat', ''),
            'delivery_lng': request.POST.get('delivery_lng', ''),
            'pricing':     pricing,
            'pricing_json': json.dumps(pricing_json(pricing)),
            'promo_coupon': request.session.get('promo_choice', {}).get('coupon', ''),
            'promo_wallet': request.session.get('promo_choice', {}).get('wallet', False),
        })

    return redirect('checkout')


# ─────────────────────────────────────────────
# Shared helpers for payment flows
# ─────────────────────────────────────────────

logger = logging.getLogger('orders')


def _current_order(request):
    """The logged-in user's pending order from the session, or None."""
    order_number = request.session.get('order_number')
    if not order_number:
        return None
    return Order.objects.filter(
        order_number=order_number, user=request.user, is_ordered=False
    ).first()


def _usd_amount(order):
    """Order total (INR) converted to a USD string for PayPal."""
    usd = (Decimal(str(order.total)) / Decimal(str(settings.INR_PER_USD)))
    usd = usd.quantize(Decimal('0.01'))
    return str(max(usd, Decimal('0.01')))


def _safe_send(mail_subject, mail_template, context):
    """Email failures must never undo a payment that already succeeded."""
    try:
        send_notification(mail_subject, mail_template, context)
    except Exception:
        logger.exception('Order email failed: %s', mail_subject)


def _finalize_order(request, order, payment):
    """Mark the order paid, create line items, notify customer and vendors."""
    with transaction.atomic():
        order.payment    = payment
        order.is_ordered = True
        order.status     = 'Accepted'
        order.save()

        cart_items   = Cart.objects.filter(user=request.user)
        vendors_seen = set()

        for item in cart_items:
            ordered_food          = OrderedFood()
            ordered_food.order    = order
            ordered_food.payment  = payment
            ordered_food.user     = request.user
            ordered_food.fooditem = item.fooditems
            ordered_food.quantity = item.quantity
            ordered_food.price    = item.fooditems.price
            ordered_food.amount   = item.fooditems.price * item.quantity
            ordered_food.save()
            vendors_seen.add(item.fooditems.vendor)

        order.vendors.set(vendors_seen)
        cart_items.delete()
        try:
            from promotions.pricing import record_coupon_use
            record_coupon_use(order)
        except Exception:
            logger.exception('coupon redemption not recorded for %s', order.order_number)

    request.session.pop('order_number', None)
    request.session.pop('promo_choice', None)

    from accounts.notify import notify
    notify(request.user, 'Order #%s placed' % order.order_number, 'We have sent it to the restaurant.', reverse('my_orders'))
    for _v in vendors_seen:
        notify(_v.user, 'New order #%s' % order.order_number, '%s, %s' % (order.name, order.created_at.strftime('%d %b %H:%M')), reverse('vendor_order_detail', args=[order.order_number]))

    ordered_food_to_customer = OrderedFood.objects.filter(order=order)
    _safe_send(
        'Your Order Has Been Placed',
        'orders/emails/order_confirmation.html',
        {
            'user':         request.user,
            'order':        order,
            'payment':      payment,
            'ordered_food': ordered_food_to_customer,
            'to_email':     order.email,
        }
    )
    for vendor in vendors_seen:
        vendor_food = OrderedFood.objects.filter(order=order, fooditem__vendor=vendor)
        _safe_send(
            'You Have Received a New Order',
            'orders/emails/order_received_vendor.html',
            {
                'order':        order,
                'payment':      payment,
                'ordered_food': vendor_food,
                'vendor':       vendor,
                'to_email':     vendor.user.email,
            }
        )


# ─────────────────────────────────────────────
# PayPal — create order
# ─────────────────────────────────────────────

@login_required(login_url='login')
@require_POST
def create_order(request):
    try:
        order = _current_order(request)
        if order is None:
            return JsonResponse({"error": "No order found"}, status=400)

        access_token = get_paypal_access_token()
        base_url     = get_paypal_base_url()

        order_res = requests.post(
            f"{base_url}/v2/checkout/orders",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type":  "application/json",
            },
            json={
                "intent": "CAPTURE",
                "purchase_units": [{
                    "reference_id": order.order_number,
                    "amount": {
                        "currency_code": "USD",
                        "value": _usd_amount(order),
                    }
                }]
            },
            timeout=30,
        )

        order_data = order_res.json()
        if 'id' not in order_data:
            logger.error('PayPal create failed: %s', order_res.status_code)
            return JsonResponse({"error": "Failed to create PayPal order"}, status=502)

        # Remember which PayPal order belongs to this checkout.
        request.session['paypal_order_id'] = order_data['id']
        return JsonResponse({"id": order_data['id']})

    except Exception:
        logger.exception('PayPal create error')
        return JsonResponse({"error": "Payment could not be started"}, status=500)


# ─────────────────────────────────────────────
# PayPal — capture order
# ─────────────────────────────────────────────

@login_required(login_url='login')
@require_POST
def capture_order(request, order_id):
    try:
        order = _current_order(request)
        if order is None:
            return JsonResponse({"error": "No order found"}, status=400)

        # The PayPal order being captured must be the one created for this checkout.
        if order_id != request.session.get('paypal_order_id'):
            return JsonResponse({"error": "Payment does not match this order"}, status=400)

        access_token = get_paypal_access_token()
        base_url     = get_paypal_base_url()

        capture_res = requests.post(
            f"{base_url}/v2/checkout/orders/{order_id}/capture",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type":  "application/json",
            },
            timeout=30,
        )
        capture_data = capture_res.json()

        if capture_data.get('status') != 'COMPLETED':
            return JsonResponse({"error": "Payment was not completed"}, status=400)

        transaction_data = capture_data['purchase_units'][0]['payments']['captures'][0]
        amount   = transaction_data['amount']

        if amount.get('currency_code') != 'USD' or amount.get('value') != _usd_amount(order):
            logger.error('PayPal amount mismatch for order %s', order.order_number)
            return JsonResponse({"error": "Payment amount does not match the order"}, status=400)

        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)
            if locked.is_ordered or Payment.objects.filter(transaction_id=transaction_data['id']).exists():
                return JsonResponse({"error": "This payment was already processed"}, status=409)
            payment = Payment.objects.create(
                user=request.user,
                transaction_id=transaction_data['id'],
                payment_method='PayPal',
                amount=amount['value'],
                status=transaction_data['status'],
            )
            _finalize_order(request, locked, payment)

        request.session.pop('paypal_order_id', None)
        return JsonResponse({
            "status":       "COMPLETED",
            "order_number": order.order_number,
            "payment_id":   payment.transaction_id,
        })

    except Exception:
        logger.exception('PayPal capture error')
        return JsonResponse({"error": "Payment could not be completed"}, status=500)


# ─────────────────────────────────────────────
# Razorpay — create order
# ─────────────────────────────────────────────

@login_required(login_url='login')
@require_POST
def razorpay_create_order(request):
    try:
        order = _current_order(request)
        if order is None:
            return JsonResponse({"error": "No order found"}, status=400)

        client       = get_razorpay_client()
        amount_paise = to_paise(order.total)

        rzp_order = client.order.create({
            "amount":          amount_paise,
            "currency":        "INR",
            "receipt":         order.order_number,
            "payment_capture": 1,
        })

        return JsonResponse({
            "razorpay_key":      settings.RAZORPAY_KEY_ID,
            "razorpay_order_id": rzp_order['id'],
            "amount":            amount_paise,
            "currency":          "INR",
        })

    except Exception:
        logger.exception('Razorpay create error')
        return JsonResponse({"error": "Payment could not be started"}, status=500)


# ─────────────────────────────────────────────
# Razorpay — capture / verify payment
# ─────────────────────────────────────────────

@login_required(login_url='login')
@require_POST
def razorpay_capture_order(request):
    try:
        data = json.loads(request.body)

        razorpay_payment_id = str(data.get('razorpay_payment_id', ''))
        razorpay_order_id   = str(data.get('razorpay_order_id', ''))
        razorpay_signature  = str(data.get('razorpay_signature', ''))

        key_secret = settings.RAZORPAY_KEY_SECRET.encode('utf-8')
        message    = f"{razorpay_order_id}|{razorpay_payment_id}".encode('utf-8')
        generated  = hmac.new(key_secret, message, hashlib.sha256).hexdigest()

        if not hmac.compare_digest(generated, razorpay_signature):
            return JsonResponse({"error": "Invalid payment signature."}, status=400)

        order = _current_order(request)
        if order is None:
            return JsonResponse({"error": "No order found"}, status=400)

        client      = get_razorpay_client()
        rzp_payment = client.payment.fetch(razorpay_payment_id)
        rzp_order   = client.order.fetch(razorpay_order_id)

        expected_paise = to_paise(order.total)
        if (
            rzp_order.get('receipt') != order.order_number
            or rzp_payment.get('order_id') != razorpay_order_id
            or rzp_payment.get('currency') != 'INR'
            or rzp_payment.get('amount') != expected_paise
            or rzp_payment.get('status') != 'captured'
        ):
            logger.error('Razorpay verification mismatch for order %s', order.order_number)
            return JsonResponse({"error": "Payment does not match the order"}, status=400)

        with transaction.atomic():
            locked = Order.objects.select_for_update().get(pk=order.pk)
            if locked.is_ordered or Payment.objects.filter(transaction_id=razorpay_payment_id).exists():
                return JsonResponse({"error": "This payment was already processed"}, status=409)
            payment = Payment.objects.create(
                user=request.user,
                transaction_id=razorpay_payment_id,
                payment_method='RazorPay',
                amount=Decimal(expected_paise) / 100,
                status='COMPLETED',
            )
            _finalize_order(request, locked, payment)

        return JsonResponse({
            "order_number": order.order_number,
            "payment_id":   payment.transaction_id,
        })

    except (ValueError, KeyError):
        return JsonResponse({"error": "Invalid request"}, status=400)
    except Exception:
        logger.exception('Razorpay capture error')
        return JsonResponse({"error": "Payment could not be completed"}, status=500)



# ─────────────────────────────────────────────
# Order complete page
# ─────────────────────────────────────────────

@login_required(login_url='login')
def order_complete(request):
    order_number = request.GET.get('order_number')
    payment_id   = request.GET.get('payment_id')

    try:
        order        = Order.objects.get(order_number=order_number, is_ordered=True, user=request.user)
        payment      = Payment.objects.get(transaction_id=payment_id, user=request.user)
        ordered_food = OrderedFood.objects.filter(order=order)
        subtotal     = sum(item.amount for item in ordered_food)

        context = {
            'order':        order,
            'payment':      payment,
            'ordered_food': ordered_food,
            'subtotal':     subtotal,
        }
        return render(request, 'orders/order_complete.html', context)
    except Exception:
        return redirect('home')
    
    
def _return_points_safely(order):
    """A cancelled order gives its wallet points back. Never blocks the cancellation."""
    try:
        from promotions.wallet import return_order_points
        return_order_points(order, 'order_refund')
    except Exception:
        logger.exception('wallet points not returned for %s', order.order_number)


# ─────────────────────────────────────────────
# Vendor — update order status (AJAX)
# ─────────────────────────────────────────────

ALLOWED_TRANSITIONS = {
    'New':              ('Accepted', 'Cancelled'),
    'Accepted':         ('Preparing', 'Out for Delivery', 'Completed', 'Cancelled'),
    'Preparing':        ('Out for Delivery', 'Completed', 'Cancelled'),
    'Out for Delivery': ('Completed', 'Cancelled'),
    'Completed':        (),
    'Cancelled':        (),
}


@login_required(login_url='login')
def update_order_status(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST required'}, status=405)

    try:
        from vendor.models import Vendor
        vendor = Vendor.objects.get(user=request.user)
    except Exception:
        return JsonResponse({'success': False, 'error': 'Vendor not found'}, status=403)

    try:
        data         = json.loads(request.body)
        order_number = data.get('order_number', '').strip()
        new_status   = data.get('status', '').strip()
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({'success': False, 'error': 'Invalid JSON'}, status=400)

    valid_statuses = ['New', 'Accepted', 'Preparing', 'Out for Delivery', 'Completed', 'Cancelled']
    if new_status not in valid_statuses:
        return JsonResponse({'success': False, 'error': 'Invalid status'}, status=400)

    try:
        # Security: vendor can only update orders that contain their items
        order = Order.objects.get(order_number=order_number, vendors=vendor)
    except Order.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Order not found or access denied'}, status=404)

    if new_status != order.status and new_status not in ALLOWED_TRANSITIONS.get(order.status, ()):
        return JsonResponse({
            'success': False,
            'error': f'Cannot change status from {order.status} to {new_status}',
        }, status=400)

    order.status = new_status
    order.save(update_fields=['status', 'updated_at'])
    if new_status == 'Cancelled':
        _return_points_safely(order)
    if order.user_id:
        from accounts.notify import notify
        notify(order.user, 'Order #%s: %s' % (order.order_number, new_status), 'Status updated by the restaurant.', reverse('order_detail', args=[order.order_number]))

    return JsonResponse({'success': True, 'status': new_status})