import json
from decimal import Decimal
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from accounts.models import User, UserProfile
from ai_assistant.models import FoodReview, SupportTicket
from menu.models import Category, FoodItem
from orders.models import Order, OrderedFood, Payment
from vendor.models import Vendor

PW = 'pass12345!x'


def make_user(email, role=User.CUSTOMER):
    u = User.objects.create_user(first_name='T', last_name='U', username=email.split('@')[0],
                                 email=email, password=PW)
    u.role = role
    u.is_active = True
    u.save()
    UserProfile.objects.get_or_create(user=u)
    return u


def make_vendor(email, name):
    u = make_user(email, User.VENDOR)
    v = Vendor.objects.create(user=u, user_profile=UserProfile.objects.get(user=u), vendor_name=name,
                              vendor_slug=f'{name}-{u.id}', is_approved=True)
    return u, v


def make_order(user, vendor, number, status='New', paid=True, food=None):
    pay = Payment.objects.create(user=user, transaction_id='tx' + number, payment_method='RazorPay',
                                 amount=Decimal('100'), status='Success') if paid else None
    o = Order.objects.create(user=user, order_number=number, first_name='A', last_name='B', email='a@b.com',
                             address='x', city='c', pin_code='1', total=Decimal('100'), total_tax=Decimal('0'),
                             tax_data={}, payment_method='RazorPay', status=status, is_ordered=True, payment=pay)
    o.vendors.add(vendor)
    if food:
        OrderedFood.objects.create(order=o, user=user, fooditem=food, quantity=1, price=food.price, amount=food.price)
    return o


class AgentBase(TestCase):
    def setUp(self):
        self.vu, self.vendor = make_vendor('v@example.com', 'spice')
        self.vu2, self.vendor2 = make_vendor('v2@example.com', 'other')
        self.cust = make_user('c@example.com')
        self.cust2 = make_user('c2@example.com')
        cat = Category.objects.create(vendor=self.vendor, category_name='Mains', slug='mains')
        cat2 = Category.objects.create(vendor=self.vendor2, category_name='Mains', slug='mains2')
        self.paneer = FoodItem.objects.create(vendor=self.vendor, category=cat, food_title='Paneer Tikka',
                                              slug='paneer', price=180)
        self.chicken = FoodItem.objects.create(vendor=self.vendor, category=cat, food_title='Chicken Biryani',
                                               slug='cb', price=250)
        self.dal = FoodItem.objects.create(vendor=self.vendor2, category=cat2, food_title='Dal Makhani',
                                           slug='dal', price=120)
        o = make_order(self.cust, self.vendor, 'ORD1', paid=True, food=self.paneer)
        FoodReview.objects.create(customer=self.cust, food_item=self.paneer, order=o,
                                  order_item=OrderedFood.objects.get(order=o), rating=Decimal('4.5'))

    def chat(self, user, text, **extra):
        self.client.force_login(user)
        r = self.client.post(reverse('ai_chat'), json.dumps({'message': text, **extra}),
                             content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def act(self, user, token):
        self.client.force_login(user)
        return self.client.post(reverse('ai_agent_action'), json.dumps({'token': token}),
                                content_type='application/json')


class FoodFinderTests(AgentBase):
    def test_asks_one_question_at_a_time_then_shows_cards(self):
        d = self.chat(self.cust, 'I am hungry')
        self.assertIn('veg', d['reply'].lower())
        self.assertTrue(d['in_flow'])
        d = self.chat(self.cust, 'veg')
        self.assertIn('craving', d['reply'].lower())
        d = self.chat(self.cust, 'paneer')
        self.assertIn('location', d['reply'].lower())
        d = self.chat(self.cust, 'skip')
        titles = [c['title'] for c in d['cards']['items']]
        self.assertIn('Paneer Tikka', titles)
        self.assertNotIn('Chicken Biryani', titles)

    def test_all_in_one_sentence_skips_questions(self):
        d = self.chat(self.cust, 'veg paneer under 200', location={'lat': 12.9, 'lng': 77.6})
        titles = [c['title'] for c in d['cards']['items']]
        self.assertEqual(titles[0], 'Paneer Tikka')
        self.assertEqual(d['cards']['items'][0]['rating'], 4.5)

    def test_rated_first_unrated_fill_and_budget(self):
        d = self.chat(self.cust, 'any diet, surprise me under 150', location={'lat': 1, 'lng': 1})
        items = d['cards']['items']
        self.assertTrue(all(i['price'] <= 150 for i in items))
        self.assertEqual([i['title'] for i in items], ['Dal Makhani'])
        self.assertEqual(items[0]['tag'], 'New')

    def test_non_veg_filter(self):
        d = self.chat(self.cust, 'non veg biryani', location={'lat': 1, 'lng': 1})
        self.assertEqual([i['title'] for i in d['cards']['items']], ['Chicken Biryani'])

    def test_guest_gets_no_agent(self):
        r = self.client.post(reverse('ai_chat'), json.dumps({'message': 'I am hungry'}),
                             content_type='application/json')
        self.assertNotIn('cards', r.json())


class SupportTests(AgentBase):
    def test_cancel_new_paid_order_creates_refund_ticket(self):
        d = self.chat(self.cust, 'cancel my order')
        self.assertTrue(d['actions'])
        d2 = self.act(self.cust, d['actions'][0]['token']).json()
        self.assertIn('cancelled', d2['reply'])
        self.assertEqual(Order.objects.get(order_number='ORD1').status, 'Cancelled')
        self.assertTrue(SupportTicket.objects.filter(customer=self.cust, category='cancelled').exists())

    def test_paid_accepted_order_can_still_be_cancelled_before_cooking(self):
        Order.objects.filter(order_number='ORD1').update(status='Accepted')
        d = self.chat(self.cust, 'cancel my order')
        self.act(self.cust, d['actions'][0]['token'])
        self.assertEqual(Order.objects.get(order_number='ORD1').status, 'Cancelled')
        self.assertTrue(SupportTicket.objects.filter(category='cancelled').exists())

    def test_cannot_cancel_order_being_prepared(self):
        Order.objects.filter(order_number='ORD1').update(status='Preparing')
        d = self.chat(self.cust, 'cancel my order')
        self.assertIn("can't cancel", d['reply'])
        d2 = self.act(self.cust, d['actions'][0]['token']).json()
        self.assertIn('Ticket', d2['reply'])
        self.assertEqual(Order.objects.get(order_number='ORD1').status, 'Preparing')

    def test_token_is_single_use_and_user_bound(self):
        d = self.chat(self.cust, 'cancel my order')
        token = d['actions'][0]['token']
        self.assertIn('expired', self.act(self.cust2, token).json()['reply'])
        self.act(self.cust, token)
        self.assertIn('expired', self.act(self.cust, token).json()['reply'])

    def test_cannot_touch_other_users_order(self):
        d = self.chat(self.cust2, 'cancel my order')
        self.assertIn("can't see any paid orders", d['reply'])
        self.assertEqual(Order.objects.get(order_number='ORD1').status, 'New')

    def test_complaint_ticket(self):
        d = self.chat(self.cust, 'my food was cold and late')
        d2 = self.act(self.cust, d['actions'][0]['token']).json()
        self.assertEqual(SupportTicket.objects.count(), 1)
        self.assertIn('TKT-', d2['reply'])
        self.assertIn('TKT-', self.chat(self.cust, 'my tickets')['reply'])


class VendorAgentTests(AgentBase):
    def test_vendor_sees_only_own_orders_and_advances(self):
        Order.objects.filter(order_number='ORD1').update(status='Accepted')
        make_order(self.cust, self.vendor2, 'ORD2', food=self.dal)
        d = self.chat(self.vu, 'show pending orders')
        nums = [i['order_number'] for i in d['cards']['items']]
        self.assertEqual(nums, ['ORD1'])
        accept = d['cards']['items'][0]['actions'][0]
        self.act(self.vu, accept['token'])
        self.assertEqual(Order.objects.get(order_number='ORD1').status, 'Preparing')

    def test_customer_cannot_use_vendor_token(self):
        d = self.chat(self.vu, 'show pending orders')
        token = d['cards']['items'][0]['actions'][0]['token']
        self.assertIn('expired', self.act(self.cust, token).json()['reply'])
        self.assertEqual(Order.objects.get(order_number='ORD1').status, 'New')

    def test_sold_out(self):
        d = self.chat(self.vu, 'mark paneer sold out')
        self.act(self.vu, d['actions'][0]['token'])
        self.paneer.refresh_from_db()
        self.assertFalse(self.paneer.is_available)

    def test_cannot_mark_other_vendors_item(self):
        d = self.chat(self.vu, 'mark dal sold out')
        self.assertFalse(d['actions'])
        self.dal.refresh_from_db()
        self.assertTrue(self.dal.is_available)

    def test_sales(self):
        self.assertIn('₹180', self.chat(self.vu, 'my sales today')['reply'])


class CheckoutFlowTests(AgentBase):
    def test_get_place_order_redirects_to_checkout(self):
        from marketplace.models import Cart
        Cart.objects.create(user=self.cust, fooditems=self.paneer, quantity=1)
        self.client.force_login(self.cust)
        r = self.client.get(reverse('place_order'))
        self.assertRedirects(r, reverse('checkout'), fetch_redirect_response=False)

    def test_invalid_form_returns_to_checkout_with_errors(self):
        from marketplace.models import Cart
        Cart.objects.create(user=self.cust, fooditems=self.paneer, quantity=1)
        self.client.force_login(self.cust)
        r = self.client.post(reverse('place_order'), {'first_name': 'Aa', 'payment_method': 'RazorPay'})
        self.assertEqual(r.status_code, 200)
        self.assertTemplateUsed(r, 'marketplace/checkout.html')
        self.assertContains(r, 'Please fix the following')
        self.assertContains(r, 'value="Aa"')
