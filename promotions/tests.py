import json
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ai_assistant.tests_agent import AgentBase, make_order
from marketplace.models import Cart, Tax
from orders.models import Order, Payment
from promotions.models import Coupon, CouponRedemption, Wallet, WalletTransaction
from promotions.pricing import compute_pricing
from promotions.wallet import grant_signup_bonus, hold_for_order, InsufficientBalance, \
    return_order_points, sweep_stale_holds, balance_of

D = Decimal


class Base(AgentBase):
    def setUp(self):
        super().setUp()
        # a customer with no previous orders
        from ai_assistant.tests_agent import make_user
        self.new = make_user('new@example.com')
        Tax.objects.create(tax_type='GST', tax_percentage=D('5'))


class WalletTests(Base):
    def test_signup_bonus_once(self):
        self.assertIsNotNone(grant_signup_bonus(self.new))
        self.assertIsNone(grant_signup_bonus(self.new))
        self.assertEqual(balance_of(self.new), D('200'))
        self.assertEqual(WalletTransaction.objects.filter(reason='signup_bonus').count(), 1)

    @override_settings(PROMOS_ENABLED=False)
    def test_kill_switch(self):
        self.assertIsNone(grant_signup_bonus(self.new))
        p = compute_pricing(self.new, D('300'), D('15'), '', True)
        self.assertEqual((p['offer_amount'], p['wallet_used'], p['payable']), (D('0.00'), D('0.00'), D('315.00')))

    def test_cannot_overspend_and_points_return_once(self):
        grant_signup_bonus(self.new)
        o = make_order(self.new, self.vendor, 'W1', paid=False)
        o.wallet_used = D('120')
        o.is_ordered = False
        o.save()
        hold_for_order(self.new, o, D('120'))
        self.assertEqual(balance_of(self.new), D('80'))
        with self.assertRaises(InsufficientBalance):
            hold_for_order(self.new, o, D('500'))
        self.assertEqual(return_order_points(o, 'order_refund'), D('120.00'))
        self.assertEqual(return_order_points(o, 'order_refund'), D('0.00'))
        self.assertEqual(balance_of(self.new), D('200'))

    def test_stale_unpaid_orders_release_points(self):
        grant_signup_bonus(self.new)
        o = make_order(self.new, self.vendor, 'W2', paid=False)
        Order.objects.filter(pk=o.pk).update(is_ordered=False, wallet_used=D('100'),
                                             created_at=timezone.now() - timedelta(minutes=45))
        hold_for_order(self.new, Order.objects.get(pk=o.pk), D('100'))
        sweep_stale_holds(self.new)
        self.assertEqual(balance_of(self.new), D('200'))
        self.assertFalse(Order.objects.filter(pk=o.pk).exists())


class PricingTests(Base):
    def test_first_order_offer_capped_and_min_order(self):
        p = compute_pricing(self.new, D('300'), D('15'))
        self.assertEqual(p['offer_amount'], D('100.00'))            # 50% of 300 = 150, capped at 100
        self.assertEqual(p['payable'], D('215.00'))
        p = compute_pricing(self.new, D('120'), D('6'))
        self.assertEqual(p['offer_amount'], D('0.00'))              # below the Rs 149 minimum
        self.assertTrue(p['first_offer']['too_small'])
        p = compute_pricing(self.new, D('160'), D('8'))
        self.assertEqual(p['offer_amount'], D('80.00'))

    def test_offer_stops_after_three_orders_and_cancelled_do_not_count(self):
        for i in range(3):
            make_order(self.new, self.vendor, f'F{i}', status='Completed')
        self.assertEqual(compute_pricing(self.new, D('300'), D('15'))['offer_amount'], D('0.00'))
        Order.objects.filter(order_number='F0').update(status='Cancelled')
        self.assertEqual(compute_pricing(self.new, D('300'), D('15'))['offer_amount'], D('100.00'))

    def test_wallet_capped_at_half_and_whole_points(self):
        grant_signup_bonus(self.new)
        p = compute_pricing(self.new, D('300'), D('15'), '', True)
        # gross 315, offer 100 -> 215, wallet cap 50% = 107.50 -> 107 whole points
        self.assertEqual(p['wallet_used'], D('107.00'))
        self.assertEqual(p['payable'], D('108.00'))
        for i in range(3):
            make_order(self.new, self.vendor, f'X{i}')
        p = compute_pricing(self.new, D('100'), D('5'), '', True)
        self.assertEqual(p['wallet_used'], D('52.00'))              # 50% of 105
        self.assertGreaterEqual(p['payable'], D('1'))

    def test_coupon_rules(self):
        Coupon.objects.create(code='save50', discount_type='flat', value=D('50'), min_order=D('200'))
        for i in range(3):
            make_order(self.new, self.vendor, f'C{i}')
        p = compute_pricing(self.new, D('300'), D('15'), 'SAVE50')
        self.assertEqual((p['offer_kind'], p['offer_amount']), ('coupon', D('50.00')))
        p = compute_pricing(self.new, D('150'), D('7.5'), 'save50')
        self.assertIn('Add food worth', p['coupon_message'])
        p = compute_pricing(self.new, D('300'), D('15'), 'NOPE')
        self.assertEqual(p['coupon_message'], 'This coupon code is not valid.')

    def test_better_of_first_offer_and_coupon_no_stacking(self):
        Coupon.objects.create(code='SMALL', discount_type='flat', value=D('20'))
        Coupon.objects.create(code='BIG', discount_type='flat', value=D('150'))
        p = compute_pricing(self.new, D('300'), D('15'), 'SMALL')
        self.assertEqual((p['offer_kind'], p['offer_amount']), ('first_order', D('100.00')))
        self.assertIn('better', p['coupon_message'])
        p = compute_pricing(self.new, D('300'), D('15'), 'BIG')
        self.assertEqual((p['offer_kind'], p['offer_amount']), ('coupon', D('150.00')))

    def test_coupon_limits(self):
        c = Coupon.objects.create(code='ONCE', discount_type='percent', value=D('10'), max_uses_total=1)
        o = make_order(self.cust2, self.vendor, 'R1')
        CouponRedemption.objects.create(coupon=c, user=self.cust2, order=o, amount=D('10'))
        for i in range(3):
            make_order(self.new, self.vendor, f'L{i}')
        self.assertIn('fully used', compute_pricing(self.new, D('300'), D('15'), 'ONCE')['coupon_message'])
        Coupon.objects.create(code='PAST', discount_type='flat', value=D('10'),
                              valid_to=timezone.now() - timedelta(days=1))
        self.assertIn('not active', compute_pricing(self.new, D('300'), D('15'), 'PAST')['coupon_message'])


class NudgeJsonTests(Base):
    def test_small_cart_json_has_numbers_for_the_nudge(self):
        from promotions.views import pricing_json
        j = pricing_json(compute_pricing(self.new, D('60'), D('3')))
        f = j['first_offer']
        self.assertTrue(f['too_small'])
        self.assertEqual((f['percent'], f['max_discount'], f['min_order']), ('50', '100', '149.00'))
        self.assertEqual(j['subtotal'], '60.00')


class CheckoutFlowTests(Base):
    def _cart(self, user, item, qty=2):
        Cart.objects.create(user=user, fooditems=item, quantity=qty)

    FORM = {'first_name': 'Ann', 'last_name': 'Lee', 'phone': '9999999999', 'email': 'a@b.com',
            'address': '1 Main St', 'country': 'India', 'state': 'KA', 'city': 'Blr', 'pin_code': '560001',
            'payment_method': 'RazorPay'}

    def post_json(self, url, data):
        return self.client.post(url, json.dumps(data), content_type='application/json')

    def test_preview_checkout_and_order_amounts(self):
        grant_signup_bonus(self.new)
        self._cart(self.new, self.chicken, 2)                  # 500 food, tax 25
        self.client.force_login(self.new)
        r = self.client.get(reverse('checkout'))
        self.assertContains(r, 'Offers &amp; wallet')
        d = self.post_json(reverse('promo_preview'), {'coupon': '', 'use_wallet': True}).json()['pricing']
        self.assertEqual(d['offer_amount'], '100.00')
        self.assertEqual(d['wallet_used'], '200.00')           # 50% of 425 is 212, but the balance is 200
        self.assertEqual(d['payable'], '225.00')
        r = self.client.post(reverse('place_order'), self.FORM)
        self.assertEqual(r.status_code, 200)
        o = Order.objects.get(user=self.new, is_ordered=False)
        self.assertEqual((o.subtotal, o.offer_discount, o.wallet_used, o.total),
                         (D('500.00'), D('100.00'), D('200.00'), D('225.00')))
        self.assertEqual(balance_of(self.new), D('0'))

    def test_wallet_never_exceeds_balance(self):
        grant_signup_bonus(self.new)
        self._cart(self.new, self.chicken, 4)                  # 1000 food, tax 50 -> 50% cap far above 200
        self.client.force_login(self.new)
        d = self.post_json(reverse('promo_preview'), {'use_wallet': True}).json()['pricing']
        self.assertEqual(d['wallet_used'], '200.00')
        self.client.post(reverse('place_order'), self.FORM)
        self.assertEqual(balance_of(self.new), D('0'))
        o = Order.objects.get(user=self.new, is_ordered=False)
        self.assertEqual(o.total, D('1050') - D('100') - D('200'))

    def test_new_attempt_returns_old_hold_and_cancel_returns_points(self):
        grant_signup_bonus(self.new)
        self._cart(self.new, self.chicken, 2)
        self.client.force_login(self.new)
        self.post_json(reverse('promo_preview'), {'use_wallet': True})
        self.client.post(reverse('place_order'), self.FORM)
        self.assertEqual(balance_of(self.new), D('0'))
        self.client.post(reverse('place_order'), self.FORM)    # second attempt replaces first
        self.assertEqual(Order.objects.filter(user=self.new, is_ordered=False).count(), 1)
        self.assertEqual(balance_of(self.new), D('0'))
        # pay it, then cancel through the assistant: points come back
        o = Order.objects.get(user=self.new, is_ordered=False)
        pay = Payment.objects.create(user=self.new, transaction_id='tx9', payment_method='RazorPay',
                                     amount=o.total, status='COMPLETED')
        Order.objects.filter(pk=o.pk).update(is_ordered=True, status='Accepted', payment=pay)
        self.client.post(reverse('ai_chat'), json.dumps({'message': 'cancel my order'}),
                         content_type='application/json')
        d = self.client.post(reverse('ai_chat'), json.dumps({'message': 'cancel my order'}),
                             content_type='application/json').json()
        self.client.post(reverse('ai_agent_action'), json.dumps({'token': d['actions'][0]['token']}),
                         content_type='application/json')
        self.assertEqual(balance_of(self.new), D('200'))

    def test_bad_form_keeps_offers_and_nothing_is_taken(self):
        grant_signup_bonus(self.new)
        self._cart(self.new, self.chicken, 2)
        self.client.force_login(self.new)
        self.post_json(reverse('promo_preview'), {'use_wallet': True})
        r = self.client.post(reverse('place_order'), {'first_name': 'A', 'payment_method': 'RazorPay'})
        self.assertContains(r, 'Please fix the following')
        self.assertContains(r, 'Offers &amp; wallet')
        self.assertEqual(balance_of(self.new), D('200'))
        self.assertFalse(Order.objects.filter(user=self.new, is_ordered=False).exists())

    def test_vendor_revenue_is_full_amount(self):
        from orders.models import OrderedFood
        o = make_order(self.new, self.vendor, 'V1', food=self.chicken)
        Order.objects.filter(pk=o.pk).update(offer_discount=D('100'), total=D('50'))
        total = sum(i.amount for i in OrderedFood.objects.filter(order=o, fooditem__vendor=self.vendor))
        self.assertEqual(total, D('250'))

    def test_wallet_page_and_assistant(self):
        grant_signup_bonus(self.new)
        self.client.force_login(self.new)
        self.assertContains(self.client.get(reverse('wallet')), '200')
        d = self.client.post(reverse('ai_chat'), json.dumps({'message': 'what is my wallet balance'}),
                             content_type='application/json').json()
        self.assertIn('200 points', d['reply'])
        self.assertIn('3 first-order offers left', d['reply'])

    def test_signup_bonus_on_activation(self):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode
        self.new.is_active = False
        self.new.save()
        url = reverse('activate', args=[urlsafe_base64_encode(force_bytes(self.new.pk)),
                                        default_token_generator.make_token(self.new)])
        self.client.get(url)
        self.client.get(url)       # a second click must not give a second bonus
        self.assertEqual(balance_of(self.new), D('200'))
