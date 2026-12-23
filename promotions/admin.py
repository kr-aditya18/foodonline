from django.contrib import admin

from .models import Coupon, CouponRedemption, Wallet, WalletTransaction


class TxInline(admin.TabularInline):
    model = WalletTransaction
    extra = 0
    can_delete = False
    readonly_fields = ('amount', 'balance_after', 'reason', 'order_number', 'note', 'created_at')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ('user', 'balance', 'updated_at')
    search_fields = ('user__email',)
    readonly_fields = ('user', 'balance')
    inlines = [TxInline]

    def has_add_permission(self, request):
        return False


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ('code', 'discount_type', 'value', 'max_discount', 'min_order', 'is_active', 'valid_to')
    list_filter = ('is_active', 'discount_type')
    search_fields = ('code',)


@admin.register(CouponRedemption)
class CouponRedemptionAdmin(admin.ModelAdmin):
    list_display = ('coupon', 'user', 'order', 'amount', 'created_at')
    readonly_fields = ('coupon', 'user', 'order', 'amount', 'created_at')
