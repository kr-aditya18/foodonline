import hashlib
import hmac
import json
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: F401
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User, UserProfile
from marketplace.models import Cart
from menu.models import Category, FoodItem
from orders.models import Order, OrderedFood, Payment
from vendor.models import Vendor

RZP_SECRET = 'test-secret'


def make_user(email, **extra):
    user = User.objects.create_user(
        first_name='T', last_name='User', username=email.split('@')[0],
        email=email, password='pass12345',
    )
    user.is_active = True
    for key, value in extra.items():
        setattr(user, key, value)
    user.save()
    return user


class OrderTestBase(TestCase):
    def setUp(self):
        self.vendor_user = make_user('vendor@example.com', role=User.VENDOR)
        profile = UserProfile.objects.get(user=self.vendor_user)
        self.vendor = Vendor.objects.create(
            user=self.vendor_user, user_profile=profile, vendor_name='Tasty',
            vendor_slug='tasty', vendor_license='vendor/license/x.jpg',
        )
        category = Category.objects.create(vendor=self.vendor, category_name='Main', slug='main')
        self.food = FoodItem.objects.create(
            vendor=self.vendor, category=category, food_title='Curry',
            slug='curry', price=500,
        )
        self.customer = make_user('cust@example.com', role=User.CUSTOMER)
        self.other = make_user('other@example.com', role=User.CUSTOMER)
        Cart.objects.create(user=self.customer, fooditems=self.food, quantity=1)

        self.order = Order.objects.create(
            user=self.customer, order_number='ORD1', first_name='A', last_name='B',
            email='cust@example.com', address='x', city='y', pin_code='1',
            total=880.0, tax_data={}, total_tax=0, payment_method='RazorPay',
        )
        self.client.force_login(self.customer)
        session = self.client.session
        session['order_number'] = 'ORD1'
        session.save()


@override_settings(RAZORPAY_KEY_SECRET=RZP_SECRET, RAZORPAY_KEY_ID='key', INR_PER_USD=88)
class RazorpayTests(OrderTestBase):
    url = '/orders/api/razorpay/order/capture/'

    def _post(self, signature=None, order_id='order_1', payment_id='pay_1'):
        if signature is None:
            signature = hmac.new(
                RZP_SECRET.encode(), f'{order_id}|{payment_id}'.encode(), hashlib.sha256
            ).hexdigest()
        return self.client.post(
            self.url,
            data=json.dumps({
                'razorpay_payment_id': payment_id,
                'razorpay_order_id': order_id,
                'razorpay_signature': signature,
            }),
            content_type='application/json',
        )

    def _client_mock(self, amount=88000, status='captured', receipt='ORD1'):
        client = mock.MagicMock()
        client.payment.fetch.return_value = {
            'order_id': 'order_1', 'currency': 'INR', 'amount': amount, 'status': status,
        }
        client.order.fetch.return_value = {'receipt': receipt}
        return client

    def test_invalid_signature_rejected(self):
        response = self._post(signature='bad')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Payment.objects.exists())

    def test_amount_mismatch_rejected(self):
        with mock.patch('orders.views.get_razorpay_client', return_value=self._client_mock(amount=100)):
            response = self._post()
        self.assertEqual(response.status_code, 400)
        self.order.refresh_from_db()
        self.assertFalse(self.order.is_ordered)

    def test_receipt_mismatch_rejected(self):
        with mock.patch('orders.views.get_razorpay_client', return_value=self._client_mock(receipt='OTHER')):
            response = self._post()
        self.assertEqual(response.status_code, 400)

    def test_success_then_duplicate(self):
        with mock.patch('orders.views.get_razorpay_client', return_value=self._client_mock()):
            first = self._post()
            second = self._post()
        self.assertEqual(first.status_code, 200)
        self.assertNotEqual(second.status_code, 200)
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(OrderedFood.objects.filter(order=self.order).count(), 1)
        self.order.refresh_from_db()
        self.assertTrue(self.order.is_ordered)
        self.assertFalse(Cart.objects.filter(user=self.customer).exists())
        self.assertIn(self.vendor, self.order.vendors.all())

    def test_requires_login_and_post(self):
        self.client.logout()
        self.assertEqual(self._post().status_code, 302)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(self.url).status_code, 405)


@override_settings(INR_PER_USD=88)
class PayPalTests(OrderTestBase):
    def _prime(self, paypal_id='PP1'):
        session = self.client.session
        session['paypal_order_id'] = paypal_id
        session.save()

    def _capture_response(self, value='10.00', currency='USD'):
        response = mock.MagicMock()
        response.json.return_value = {
            'status': 'COMPLETED',
            'purchase_units': [{'payments': {'captures': [{
                'id': 'CAP1', 'status': 'COMPLETED',
                'amount': {'currency_code': currency, 'value': value},
            }]}}],
        }
        return response

    def test_capture_of_foreign_paypal_order_rejected(self):
        self._prime('PP1')
        response = self.client.post('/orders/api/paypal/order/SOMETHING_ELSE/capture/')
        self.assertEqual(response.status_code, 400)

    def test_amount_mismatch_rejected(self):
        self._prime()
        with mock.patch('orders.views.get_paypal_access_token', return_value='t'), \
                mock.patch('orders.views.requests.post', return_value=self._capture_response('0.50')):
            response = self.client.post('/orders/api/paypal/order/PP1/capture/')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Payment.objects.exists())

    def test_wrong_currency_rejected(self):
        self._prime()
        with mock.patch('orders.views.get_paypal_access_token', return_value='t'), \
                mock.patch('orders.views.requests.post', return_value=self._capture_response('10.00', 'EUR')):
            response = self.client.post('/orders/api/paypal/order/PP1/capture/')
        self.assertEqual(response.status_code, 400)

    def test_success_uses_usd_conversion(self):
        self._prime()
        # 880 INR / 88 = 10.00 USD
        with mock.patch('orders.views.get_paypal_access_token', return_value='t'), \
                mock.patch('orders.views.requests.post', return_value=self._capture_response('10.00')):
            response = self.client.post('/orders/api/paypal/order/PP1/capture/')
        self.assertEqual(response.status_code, 200)
        self.order.refresh_from_db()
        self.assertTrue(self.order.is_ordered)
        self.assertEqual(Payment.objects.get().transaction_id, 'CAP1')

    def test_create_requests_converted_amount(self):
        create_response = mock.MagicMock()
        create_response.json.return_value = {'id': 'PP9'}
        with mock.patch('orders.views.get_paypal_access_token', return_value='t'), \
                mock.patch('orders.views.requests.post', return_value=create_response) as post:
            response = self.client.post('/orders/api/paypal/order/create/')
        self.assertEqual(response.status_code, 200)
        sent = post.call_args.kwargs['json']['purchase_units'][0]['amount']
        self.assertEqual(sent, {'currency_code': 'USD', 'value': '10.00'})


class OrderAccessTests(OrderTestBase):
    def test_other_user_cannot_view_completed_order(self):
        payment = Payment.objects.create(
            user=self.customer, transaction_id='T1', payment_method='RazorPay',
            amount='880', status='COMPLETED',
        )
        self.order.is_ordered = True
        self.order.payment = payment
        self.order.save()
        url = reverse('order_complete') + '?order_number=ORD1&payment_id=T1'

        self.assertEqual(self.client.get(url).status_code, 200)

        self.client.force_login(self.other)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('home'))

    def test_vendor_cannot_update_status_of_foreign_order(self):
        other_vendor_user = make_user('v2@example.com', role=User.VENDOR)
        profile = UserProfile.objects.get(user=other_vendor_user)
        Vendor.objects.create(
            user=other_vendor_user, user_profile=profile, vendor_name='Other',
            vendor_slug='other', vendor_license='vendor/license/y.jpg',
        )
        self.order.vendors.add(self.vendor)
        self.client.force_login(other_vendor_user)
        response = self.client.post(
            reverse('update_order_status'),
            data=json.dumps({'order_number': 'ORD1', 'status': 'Completed'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 404)


class OrderStatusTransitionTests(OrderTestBase):
    def _set(self, status):
        return self.client.post(
            reverse('update_order_status'),
            data=json.dumps({'order_number': 'ORD1', 'status': status}),
            content_type='application/json',
        )

    def setUp(self):
        super().setUp()
        self.order.vendors.add(self.vendor)
        self.client.force_login(self.vendor.user)

    def test_valid_forward_transition(self):
        self.order.status = 'New'
        self.order.save()
        self.assertEqual(self._set('Accepted').status_code, 200)

    def test_completed_order_cannot_go_back(self):
        self.order.status = 'Completed'
        self.order.save()
        self.assertEqual(self._set('New').status_code, 400)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, 'Completed')

    def test_cancelled_order_cannot_be_completed(self):
        self.order.status = 'Cancelled'
        self.order.save()
        self.assertEqual(self._set('Completed').status_code, 400)
