from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from accounts.models import User


class Wallet(models.Model):
    """FoodOnline wallet. Balance is only ever changed through promotions.wallet (with a ledger row)."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='wallet')
    balance = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'),
                                  validators=[MinValueValidator(Decimal('0'))])
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.email}: {self.balance}'


class WalletTransaction(models.Model):
    SIGNUP_BONUS = 'signup_bonus'
    ORDER_PAYMENT = 'order_payment'     # points used on an order
    ORDER_RELEASE = 'order_release'     # unpaid order abandoned, points returned
    ORDER_REFUND = 'order_refund'       # paid order cancelled, points returned
    ADMIN_ADJUST = 'admin_adjust'
    REASONS = [
        (SIGNUP_BONUS, 'Signup bonus'), (ORDER_PAYMENT, 'Used on an order'),
        (ORDER_RELEASE, 'Returned (order not completed)'), (ORDER_REFUND, 'Returned (order cancelled)'),
        (ADMIN_ADJUST, 'Adjustment by FoodOnline'),
    ]

    wallet = models.ForeignKey(Wallet, on_delete=models.CASCADE, related_name='transactions')
    amount = models.DecimalField(max_digits=10, decimal_places=2)   # + credit, - debit
    balance_after = models.DecimalField(max_digits=10, decimal_places=2)
    reason = models.CharField(max_length=20, choices=REASONS)
    order = models.ForeignKey('orders.Order', on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='wallet_transactions')
    order_number = models.CharField(max_length=20, blank=True)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            # One signup bonus per wallet, ever.
            models.UniqueConstraint(fields=['wallet'], condition=Q(reason='signup_bonus'),
                                    name='uniq_signup_bonus_per_wallet'),
            # An order's points can be returned only once.
            models.UniqueConstraint(fields=['order', 'reason'],
                                    condition=Q(reason__in=['order_release', 'order_refund']),
                                    name='uniq_wallet_return_per_order'),
        ]

    def __str__(self):
        return f'{self.wallet.user.email} {self.amount} ({self.reason})'


class Coupon(models.Model):
    PERCENT = 'percent'
    FLAT = 'flat'
    TYPES = [(PERCENT, 'Percent off the food subtotal'), (FLAT, 'Flat rupees off')]

    code = models.CharField(max_length=30, unique=True, help_text='Customers type this. Stored in capitals.')
    description = models.CharField(max_length=120, blank=True)
    discount_type = models.CharField(max_length=10, choices=TYPES, default=PERCENT)
    value = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    max_discount = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True,
                                       help_text='Upper limit in rupees (useful for percent coupons).')
    min_order = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0'),
                                    help_text='Minimum food subtotal in rupees.')
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_to = models.DateTimeField(null=True, blank=True)
    max_uses_total = models.PositiveIntegerField(null=True, blank=True, help_text='Empty = unlimited.')
    max_uses_per_user = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        self.code = (self.code or '').strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code


class CouponRedemption(models.Model):
    coupon = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name='redemptions')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    order = models.OneToOneField('orders.Order', on_delete=models.CASCADE, related_name='coupon_redemption')
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
