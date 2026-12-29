"""Wallet ledger. The only code that changes Wallet.balance."""
import logging
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction

from .models import Wallet, WalletTransaction

logger = logging.getLogger(__name__)
CENT = Decimal('0.01')


class InsufficientBalance(Exception):
    pass


def money(v):
    return Decimal(str(v)).quantize(CENT)


def get_wallet(user, lock=False):
    wallet, _ = Wallet.objects.get_or_create(user=user)
    if lock:
        wallet = Wallet.objects.select_for_update().get(pk=wallet.pk)
    return wallet


def balance_of(user):
    w = Wallet.objects.filter(user=user).only('balance').first()
    return w.balance if w else Decimal('0.00')


def _apply(user, amount, reason, order=None, note=''):
    amount = money(amount)
    with transaction.atomic():
        wallet = get_wallet(user, lock=True)
        new_balance = wallet.balance + amount
        if new_balance < 0:
            raise InsufficientBalance()
        wallet.balance = new_balance
        wallet.save(update_fields=['balance', 'updated_at'])
        return WalletTransaction.objects.create(
            wallet=wallet, amount=amount, balance_after=new_balance, reason=reason, order=order,
            order_number=order.order_number if order else '', note=note[:200])


def grant_signup_bonus(user):
    """Give the signup points once. Safe to call many times. Returns the transaction or None."""
    bonus = money(getattr(settings, 'WALLET_SIGNUP_BONUS', 0))
    if not getattr(settings, 'PROMOS_ENABLED', True) or bonus <= 0:
        return None
    if WalletTransaction.objects.filter(wallet__user=user, reason=WalletTransaction.SIGNUP_BONUS).exists():
        return None
    try:
        return _apply(user, bonus, WalletTransaction.SIGNUP_BONUS, note='Welcome to FoodOnline')
    except IntegrityError:
        return None


def hold_for_order(user, order, amount):
    """Take points for an unpaid order. Raises InsufficientBalance if the balance changed."""
    return _apply(user, -money(amount), WalletTransaction.ORDER_PAYMENT, order=order,
                  note=f'Order {order.order_number}')


def return_order_points(order, reason):
    """Give back the points an order used. Idempotent; returns the amount returned (0 if none)."""
    used = money(order.wallet_used or 0)
    if used <= 0 or order.user_id is None:
        return Decimal('0.00')
    took = WalletTransaction.objects.filter(order=order, reason=WalletTransaction.ORDER_PAYMENT).exists()
    if not took:
        return Decimal('0.00')
    try:
        _apply(order.user, used, reason, order=order, note=f'Order {order.order_number}')
    except IntegrityError:
        return Decimal('0.00')
    return used


STALE_MINUTES = 30


def sweep_stale_holds(user):
    """Unpaid orders older than 30 minutes give their points back and are removed."""
    from datetime import timedelta

    from django.utils import timezone

    from orders.models import Order
    cutoff = timezone.now() - timedelta(minutes=STALE_MINUTES)
    for order in Order.objects.filter(user=user, is_ordered=False, wallet_used__gt=0, created_at__lt=cutoff):
        return_order_points(order, WalletTransaction.ORDER_RELEASE)
        order.delete()
