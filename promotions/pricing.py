"""One place that decides what a customer pays. Checkout preview, order creation and payment all use it."""
from decimal import ROUND_DOWN, Decimal

from django.conf import settings
from django.utils import timezone

from .models import Coupon, CouponRedemption
from .wallet import balance_of, money

ZERO = Decimal('0.00')


def _s(name, default):
    return getattr(settings, name, default)


def completed_order_count(user):
    from orders.models import Order
    return Order.objects.filter(user=user, is_ordered=True).exclude(status='Cancelled').count()


def validate_coupon(user, code, subtotal):
    """Return (coupon, discount, error)."""
    code = (code or '').strip().upper()
    if not code:
        return None, ZERO, ''
    coupon = Coupon.objects.filter(code=code).first()
    if not coupon or not coupon.is_active:
        return None, ZERO, 'This coupon code is not valid.'
    now = timezone.now()
    if (coupon.valid_from and now < coupon.valid_from) or (coupon.valid_to and now > coupon.valid_to):
        return None, ZERO, 'This coupon is not active right now.'
    if subtotal < coupon.min_order:
        return None, ZERO, f'Add food worth ₹{coupon.min_order:.0f} or more to use this coupon.'
    if coupon.max_uses_total is not None and coupon.redemptions.count() >= coupon.max_uses_total:
        return None, ZERO, 'This coupon has been fully used.'
    if coupon.redemptions.filter(user=user).count() >= coupon.max_uses_per_user:
        return None, ZERO, 'You have already used this coupon.'
    if coupon.discount_type == Coupon.PERCENT:
        disc = subtotal * coupon.value / 100
    else:
        disc = coupon.value
    if coupon.max_discount is not None:
        disc = min(disc, coupon.max_discount)
    disc = min(money(disc), subtotal)
    return coupon, disc, ''


def compute_pricing(user, subtotal, tax, coupon_code='', use_wallet=False):
    """Pure calculation (no writes). All money values are Decimal with 2 places.

    payable = subtotal + tax - offer - wallet. Tax is charged on the full food value, because the
    restaurant is paid in full; FoodOnline funds the offer and the wallet points.
    """
    subtotal, tax = money(subtotal), money(tax)
    gross = subtotal + tax
    out = {
        'subtotal': subtotal, 'tax': tax, 'gross': gross,
        'offer_amount': ZERO, 'offer_kind': '', 'offer_label': '', 'coupon': None, 'coupon_code': '',
        'coupon_message': '', 'first_offer': None, 'wallet_balance': ZERO, 'wallet_used': ZERO,
        'wallet_max_percent': _s('WALLET_MAX_PERCENT', 50), 'payable': gross, 'enabled': False,
    }
    if not _s('PROMOS_ENABLED', True) or user is None or not getattr(user, 'is_authenticated', False):
        return out
    out['enabled'] = True

    # 1) First-orders offer
    n_free = int(_s('FIRST_ORDERS_COUNT', 3))
    done = completed_order_count(user)
    pct = Decimal(str(_s('FIRST_ORDERS_PERCENT', 50)))
    cap = Decimal(str(_s('FIRST_ORDERS_MAX_DISCOUNT', 100)))
    min_order = Decimal(str(_s('FIRST_ORDERS_MIN_ORDER', 149)))
    first = None
    if done < n_free:
        if subtotal >= min_order:
            amt = min(money(subtotal * pct / 100), money(cap))
            first = {'amount': amt, 'index': done + 1, 'of': n_free, 'min_order': min_order,
                     'label': f'First-order offer ({done + 1} of {n_free}): {pct:g}% off'}
        out['first_offer'] = first or {'amount': ZERO, 'index': done + 1, 'of': n_free, 'min_order': min_order,
                                       'label': '', 'too_small': True}

    # 2) Coupon (cannot be combined with the first-orders offer; the better one wins)
    coupon, c_disc, c_err = validate_coupon(user, coupon_code, subtotal)
    out['coupon_code'] = (coupon_code or '').strip().upper()
    if c_err:
        out['coupon_message'] = c_err
    best_kind, best_amt, best_label = '', ZERO, ''
    if first and first['amount'] > 0:
        best_kind, best_amt, best_label = 'first_order', first['amount'], first['label']
    if coupon and c_disc > best_amt:
        best_kind, best_amt, best_label = 'coupon', c_disc, f'Coupon {coupon.code}'
        out['coupon'] = coupon
        out['coupon_message'] = 'Coupon applied.'
    elif coupon:
        out['coupon_message'] = ('Not applied: the first-order offer is better and offers cannot be combined.'
                                 if best_kind == 'first_order' else 'This coupon gives no discount on this order.')
    out.update(offer_amount=best_amt, offer_kind=best_kind, offer_label=best_label)

    after_offer = gross - best_amt

    # 3) Wallet points
    balance = balance_of(user)
    out['wallet_balance'] = balance
    if use_wallet and balance > 0:
        cap_w = money(after_offer * Decimal(str(out['wallet_max_percent'])) / 100)
        used = min(balance, cap_w).quantize(Decimal('1'), rounding=ROUND_DOWN)  # whole points
        used = money(used)
        payable = after_offer - used
        if ZERO < payable < Decimal('1.00'):         # payment gateways need at least Rs 1
            used = max(ZERO, money(used - (Decimal('1.00') - payable)))
        out['wallet_used'] = used
    out['payable'] = max(ZERO, after_offer - out['wallet_used'])
    return out


def record_coupon_use(order):
    """Called when an order is paid."""
    if not order.coupon_code or not order.offer_discount:
        return
    coupon = Coupon.objects.filter(code=order.coupon_code).first()
    if coupon:
        CouponRedemption.objects.get_or_create(order=order, defaults={
            'coupon': coupon, 'user': order.user, 'amount': order.offer_discount})
