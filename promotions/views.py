import json
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from marketplace.context_processors import get_cart_amounts
from marketplace.models import Cart

from .models import WalletTransaction
from .pricing import compute_pricing
from .wallet import sweep_stale_holds

SESSION_KEY = 'promo_choice'


def selections(request):
    c = request.session.get(SESSION_KEY) or {}
    return c.get('coupon', ''), bool(c.get('wallet'))


def pricing_for_cart(request):
    """The bill for the current cart using the customer's saved coupon / wallet choice."""
    amounts = get_cart_amounts(request)
    coupon, wallet = selections(request)
    return compute_pricing(request.user, amounts['subtotal'], amounts['tax'], coupon, wallet)


def pricing_json(p):
    f = lambda v: f'{v:.2f}'  # noqa: E731
    first = p.get('first_offer')
    return {
        'enabled': p['enabled'], 'subtotal': f(p['subtotal']), 'tax': f(p['tax']),
        'offer_amount': f(p['offer_amount']), 'offer_kind': p['offer_kind'], 'offer_label': p['offer_label'],
        'coupon_code': p['coupon_code'], 'coupon_message': p['coupon_message'],
        'coupon_applied': p['offer_kind'] == 'coupon',
        'wallet_balance': f(p['wallet_balance']), 'wallet_used': f(p['wallet_used']),
        'wallet_max_percent': p['wallet_max_percent'], 'payable': f(p['payable']),
        'first_offer': None if not first else {
            'index': first['index'], 'of': first['of'], 'min_order': f(first['min_order']),
            'amount': f(first['amount']), 'too_small': bool(first.get('too_small')),
            'percent': f'{Decimal(str(getattr(settings, "FIRST_ORDERS_PERCENT", 50))):g}',
            'max_discount': f'{Decimal(str(getattr(settings, "FIRST_ORDERS_MAX_DISCOUNT", 100))):.0f}'},
    }


@login_required(login_url='login')
@require_POST
def preview(request):
    """Update the coupon / wallet choice and return the new bill. Nothing is charged here."""
    if not Cart.objects.filter(user=request.user).exists():
        return JsonResponse({'success': False, 'error': 'Your cart is empty.'}, status=400)
    try:
        body = json.loads(request.body or '{}')
        coupon = str(body.get('coupon', ''))[:30].strip().upper()
        wallet = bool(body.get('use_wallet'))
    except (json.JSONDecodeError, ValueError):
        return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)
    request.session[SESSION_KEY] = {'coupon': coupon, 'wallet': wallet}
    p = pricing_for_cart(request)
    if coupon and not p['coupon'] and p['offer_kind'] != 'first_order':
        request.session[SESSION_KEY] = {'coupon': '', 'wallet': wallet}   # do not keep a bad code
    return JsonResponse({'success': True, 'pricing': pricing_json(p)})


@login_required(login_url='login')
def wallet_page(request):
    sweep_stale_holds(request.user)
    from .wallet import balance_of
    txs = WalletTransaction.objects.filter(wallet__user=request.user)[:50]
    return render(request, 'promotions/wallet.html', {
        'balance': balance_of(request.user), 'transactions': txs,
        'max_percent': settings.WALLET_MAX_PERCENT,
    })
