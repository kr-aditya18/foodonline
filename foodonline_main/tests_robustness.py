from decimal import Decimal

from django.contrib.gis.geos import Point
from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse

from accounts.models import User, UserProfile
from accounts.utils import get_client_ip
from ai_assistant.utils import check_rate_limit
from orders.views import to_paise
from vendor.models import Vendor
from vendor.utils import vendors_by_distance


class MoneyTests(SimpleTestCase):
    def test_to_paise_is_exact(self):
        self.assertEqual(to_paise(Decimal('880.00')), 88000)
        self.assertEqual(to_paise(880.0), 88000)
        self.assertEqual(to_paise(Decimal('19.99')), 1999)
        self.assertEqual(to_paise('0.285'), 29)  # half-up, no float surprise
        self.assertEqual(to_paise(1.15), 115)    # float 1.15*100 = 114.99999...


class ClientIpTests(SimpleTestCase):
    def test_uses_rightmost_trusted_entry_not_spoofable_left(self):
        req = RequestFactory().get('/', HTTP_X_FORWARDED_FOR='6.6.6.6, 203.0.113.9')
        self.assertEqual(get_client_ip(req), '203.0.113.9')

    def test_falls_back_to_remote_addr(self):
        req = RequestFactory().get('/', REMOTE_ADDR='10.1.2.3')
        self.assertEqual(get_client_ip(req), '10.1.2.3')


def make_vendor(name, lng, lat):
    user = User.objects.create_user(
        first_name='V', last_name=name, username=name, email=f'{name}@example.com', password='pass12345!x')
    user.role = User.VENDOR
    user.is_active = True
    user.save()
    profile = UserProfile.objects.get(user=user)
    profile.location = Point(lng, lat, srid=4326)
    profile.save()
    # profile.save() rebuilds location from lat/lng strings when present
    UserProfile.objects.filter(pk=profile.pk).update(location=Point(lng, lat, srid=4326))
    return Vendor.objects.create(
        user=user, user_profile=profile, vendor_name=name,
        vendor_slug=f'{name}-{user.id}', is_approved=True)


class GeoSearchTests(TestCase):
    def setUp(self):
        # Delhi centre, ~5 km away, ~1,150 km away (Mumbai)
        self.near = make_vendor('near', 77.2090, 28.6139)
        self.mid = make_vendor('mid', 77.2500, 28.6500)
        self.far = make_vendor('far', 72.8777, 19.0760)

    def test_sorted_nearest_first_with_distance(self):
        result = vendors_by_distance(Vendor.objects.all(), 28.6139, 77.2090)
        self.assertEqual([v.vendor_name for v in result], ['near', 'mid', 'far'])
        self.assertLess(result[0].distance_km, 0.1)
        self.assertGreater(result[2].distance_km, 1000)

    def test_radius_filters(self):
        result = vendors_by_distance(Vendor.objects.all(), 28.6139, 77.2090, radius_km=10)
        self.assertEqual([v.vendor_name for v in result], ['near', 'mid'])

    def test_home_and_search_pages_work_with_coordinates(self):
        self.assertEqual(self.client.get('/', {'lat': 28.6139, 'lng': 77.2090}).status_code, 200)
        r = self.client.get(reverse('search'), {'lat': 28.6139, 'lng': 77.2090, 'radius': 10})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['vendor_count'], 2)


class LoginThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user(first_name='A', last_name='B', username='ab',
                                 email='ab@example.com', password='Right-pass-123')

    def _login(self, pw):
        return self.client.post(reverse('login'), {'email': 'ab@example.com', 'password': pw})

    def test_locks_after_five_failures_even_with_right_password(self):
        for _ in range(5):
            self._login('wrong')
        r = self._login('Right-pass-123')
        self.assertEqual(r.status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)


class RateLimitTests(TestCase):
    def test_guest_limit_counts_atomically(self):
        for i in range(20):
            self.assertTrue(check_rate_limit(ip='9.9.9.9')[0], i)
        self.assertFalse(check_rate_limit(ip='9.9.9.9')[0])
