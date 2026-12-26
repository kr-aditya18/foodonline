from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.forms import UserProfileForm
from ai_assistant.tests_agent import AgentBase, make_user
from marketplace.models import Cart
from vendor import geo
from vendor.forms import VendorForm


class GeoHelpers(TestCase):
    def test_parse_point(self):
        self.assertEqual(geo.parse_point('12.5', '77.5'), (12.5, 77.5))
        for bad in [(None, None), ('abc', '1'), ('91', '10'), ('10', '181'), ('0', '0'), ('nan', '1'), ('', '')]:
            self.assertIsNone(geo.parse_point(*bad), bad)

    def test_haversine(self):
        # Delhi -> Mumbai is about 1150 km straight line
        d = geo.haversine_km(28.6139, 77.2090, 19.0760, 72.8777)
        self.assertTrue(1100 < d < 1200, d)
        self.assertAlmostEqual(geo.haversine_km(10, 10, 10, 10), 0, places=6)


class ProfileValidation(TestCase):
    def base(self, **kw):
        d = {'address': 'x', 'country': 'India', 'state': 's', 'city': 'c', 'pincode': '1',
             'latitude': '', 'longitude': ''}
        d.update(kw)
        return d

    def form(self, **kw):
        f = UserProfileForm(self.base(**kw))
        f.fields['profile_picture'].required = False
        f.fields['cover_photo'].required = False
        return f

    def test_empty_ok(self):
        self.assertTrue(self.form().is_valid())

    def test_valid_normalised(self):
        f = self.form(latitude='12.9715987', longitude='77.5945627')
        self.assertTrue(f.is_valid(), f.errors)
        self.assertEqual(f.cleaned_data['latitude'], '12.971599')

    def test_out_of_range_and_half_pair_rejected(self):
        self.assertFalse(self.form(latitude='999', longitude='77').is_valid())
        self.assertFalse(self.form(latitude='12.9', longitude='').is_valid())
        self.assertFalse(self.form(latitude='abc', longitude='77').is_valid())


class RadiusForm(TestCase):
    def test_bounds(self):
        for v, ok in ((10, True), (1, True), (50, True), (0, False), (51, False)):
            f = VendorForm({'vendor_name': 'n', 'delivery_radius_km': v})
            f.fields['vendor_license'].required = False
            self.assertEqual(f.is_valid(), ok, (v, f.errors))


FORM = {'first_name': 'A', 'last_name': 'B', 'phone': '9999999999', 'email': 'a@b.com',
        'address': 'Somewhere', 'country': 'India', 'state': 'KA', 'city': 'Blr', 'pin_code': '560001',
        'payment_method': 'RazorPay'}


class CheckoutRadius(AgentBase):
    def setUp(self):
        super().setUp()
        p = self.vendor.user_profile
        p.latitude, p.longitude = '12.971600', '77.594600'      # Bengaluru centre
        p.save()
        self.vendor.delivery_radius_km = 5
        self.vendor.save()
        Cart.objects.create(user=self.cust, fooditems=self.paneer, quantity=1)
        self.client.force_login(self.cust)

    def post(self, lat='', lng=''):
        return self.client.post(reverse('place_order'), {**FORM, 'delivery_lat': lat, 'delivery_lng': lng})

    def test_inside_radius_allowed(self):
        r = self.post('12.9800', '77.6000')               # ~1 km
        self.assertEqual(r.status_code, 200)
        self.assertTemplateUsed(r, 'orders/place_order.html')

    def test_outside_radius_blocked_with_message(self):
        r = self.post('13.2000', '77.7000')               # ~28 km
        self.assertTemplateUsed(r, 'marketplace/checkout.html')
        self.assertContains(r, 'delivers within 5 km')
        self.assertContains(r, 'value="13.2000"')          # kept for retry

    def test_unknown_location_never_blocks(self):
        self.assertTemplateUsed(self.post(), 'orders/place_order.html')
        self.assertTemplateUsed(self.post('junk', 'junk'), 'orders/place_order.html')

    def test_vendor_without_pin_never_blocks(self):
        p = self.vendor.user_profile
        p.latitude = p.longitude = ''
        p.save()
        self.assertTemplateUsed(self.post('13.2', '77.7'), 'orders/place_order.html')

    def test_handwritten_address_uses_saved_profile_pin(self):
        p = self.cust.userprofile
        p.latitude, p.longitude = '13.2000', '77.7000'     # ~28 km away
        p.save()
        r = self.post()                                     # no map pick posted
        self.assertTemplateUsed(r, 'marketplace/checkout.html')
        self.assertContains(r, 'delivers within 5 km')

    def test_add_to_cart_blocked_outside_radius(self):
        from unittest import mock
        Cart.objects.all().delete()
        url = reverse('add_to_cart', args=[self.paneer.id])
        hdr = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        with mock.patch('marketplace.views.is_open_now', return_value=True):
            far = self.client.get(url + '?lat=13.2&lng=77.7', **hdr).json()
            self.assertEqual(far['status'], 'failed')
            self.assertIn('delivers within 5 km', far['message'])
            self.assertEqual(Cart.objects.count(), 0)
            near = self.client.get(url + '?lat=12.98&lng=77.6', **hdr).json()
            self.assertEqual(near['status'], 'success')
            Cart.objects.all().delete()
            unknown = self.client.get(url, **hdr).json()      # nothing known: never blocks
            self.assertEqual(unknown['status'], 'success')

    @override_settings(DELIVERY_RADIUS_ENFORCED=False)
    def test_switch_off(self):
        self.assertTemplateUsed(self.post('13.2', '77.7'), 'orders/place_order.html')

    def test_checkout_prefills_profile_point(self):
        p = self.cust.userprofile
        p.latitude, p.longitude = '12.9', '77.5'
        p.save()
        r = self.client.get(reverse('checkout'))
        self.assertContains(r, 'name="delivery_lat" id="delivery_lat" value="12.9"')

    def test_profile_pages_render_map(self):
        r = self.client.get(reverse('cprofile'))
        self.assertContains(r, 'id="pin-map"')
        self.client.force_login(self.vu)
        r = self.client.get(reverse('vprofile'))
        self.assertContains(r, 'id="pin-map"')
        self.assertContains(r, 'name="delivery_radius_km"')


class AgentRadius(AgentBase):
    def test_agent_skips_restaurants_that_do_not_deliver_there(self):
        p = self.vendor.user_profile
        p.latitude, p.longitude = '12.9716', '77.5946'
        p.save()
        d = self.chat(self.cust, 'veg paneer under 200', location={'lat': 12.98, 'lng': 77.60})
        self.assertTrue(any(c['title'] == 'Paneer Tikka' for c in d['cards']['items']), d)
        self.vendor.delivery_radius_km = 1
        self.vendor.save()
        d = self.chat(self.cust, 'veg paneer under 200', location={'lat': 13.30, 'lng': 77.90})
        self.assertFalse(any(c['title'] == 'Paneer Tikka' for c in (d.get('cards') or {}).get('items', [])), d)
