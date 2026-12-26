import copy

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse


def _v2_templates():
    t = copy.deepcopy(settings.TEMPLATES)
    t[0]['DIRS'] = ['templates_v2'] + [d for d in t[0]['DIRS'] if d != 'templates_v2']
    return t


@override_settings(TEMPLATES=_v2_templates())
class NewUIFoundationTests(TestCase):
    """The new base layout renders on public pages and keeps the ids the JS relies on."""

    def test_home_uses_new_base(self):
        r = self.client.get(reverse('home'))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        for needle in ('ui/ui.css', 'id="main"', 'rel="canonical"', 'name="description"',
                       'prefers-color-scheme', 'id="nav-location-input"', 'id="nav-hamburger"',
                       'id="foi-fab"', 'id="home-search-form"'):
            self.assertTrue(needle in html, needle)
        self.assertNotIn('bootstrap', html.lower())

    def test_theme_follows_system_by_default(self):
        html = self.client.get(reverse('home')).content.decode()
        self.assertNotIn('data-theme="dark"', html.split('<script>')[0])
        css = open('foodonline_main/static/ui/ui.css').read()
        self.assertIn('@media (prefers-color-scheme: dark){:root:not([data-theme="light"])', css)

    def test_other_public_pages_render(self):
        for name in ('marketplace', 'reels', 'login', 'registerUser', 'registerVendor'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)


class OldUIUnchangedTests(TestCase):
    def test_default_templates_are_old_site(self):
        html = self.client.get(reverse('home')).content.decode()
        self.assertNotIn('ui/ui.css', html)


@override_settings(TEMPLATES=_v2_templates())
class NewHomeTests(TestCase):
    def test_home_has_search_contract_and_seo(self):
        html = self.client.get(reverse('home')).content.decode()
        for needle in ('id="home-search-form"', 'name="rest_name"', 'id="id_search_location"',
                       'id="id_search_lat"', 'id="id_search_lng"', 'id="id_search_city"',
                       'id="radius"', 'id="home-detect-btn"', 'id="radius-warning"',
                       'application/ld+json', '<h1'):
            self.assertTrue(needle in html, needle)
        self.assertEqual(html.count('<h1'), 1)

    def test_home_with_location_renders(self):
        self.assertEqual(self.client.get(reverse('home') + '?lat=12.9&lng=77.6').status_code, 200)


@override_settings(TEMPLATES=_v2_templates())
class NewMarketplaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from accounts.models import User, UserProfile
        from vendor.models import Vendor
        from menu.models import Category, FoodItem
        cls.cust = User.objects.create_user(first_name='C', last_name='U', username='cust1', email='c@x.com', password='pass12345!x')
        cls.cust.role = 2; cls.cust.is_active = True; cls.cust.save()
        vu = User.objects.create_user(first_name='V', last_name='U', username='vend1', email='v@x.com', password='pass12345!x')
        vu.role = 1; vu.is_active = True; vu.save()
        vp, _ = UserProfile.objects.get_or_create(user=vu)
        cls.vendor = Vendor.objects.create(user=vu, user_profile=vp, vendor_name='Test Kitchen', vendor_slug='test-kitchen', is_approved=True, vendor_license='x.jpg')
        cat = Category.objects.create(vendor=cls.vendor, category_name='Mains', slug='mains')
        cls.food = FoodItem.objects.create(vendor=cls.vendor, category=cat, food_title='Paneer Tikka', slug='paneer-tikka', price=180, is_available=True)

    def test_listing_search_detail(self):
        self.assertContains(self.client.get(reverse('marketplace')), 'Test Kitchen')
        r = self.client.get(reverse('search') + '?rest_name=paneer')
        self.assertContains(r, 'Paneer Tikka')
        r = self.client.get(reverse('vendor_detail', args=['test-kitchen']))
        html = r.content.decode()
        for needle in ('class="add_to_cart"', 'id="qty-%d"' % self.food.id, 'cartQuantities', 'application/ld+json', 'id="menu-item-list-6272"'):
            self.assertTrue(needle in html, needle)

    def test_cart_summary_and_panel(self):
        import json
        r = self.client.get(reverse('cart_summary'))
        self.assertFalse(json.loads(r.content)['authenticated'])
        self.client.force_login(self.cust)
        from marketplace.models import Cart
        Cart.objects.create(user=self.cust, fooditems=self.food, quantity=2)
        d = json.loads(self.client.get(reverse('cart_summary')).content)
        self.assertTrue(d['authenticated'])
        self.assertEqual(d['lines'][0]['qty'], 2)
        self.assertTrue('payable' in d and 'subtotal' in d and 'nudge' in d)
        html = self.client.get(reverse('vendor_detail', args=['test-kitchen'])).content.decode()
        self.assertTrue('id="order-panel"' in html)

    def test_cart_checkout_place_order_render(self):
        self.client.force_login(self.cust)
        from marketplace.models import Cart
        Cart.objects.create(user=self.cust, fooditems=self.food, quantity=2)
        r = self.client.get(reverse('cart'))
        for needle in ('id="subtotal"', 'id="grand_total"', 'id="empty-cart"', 'class="delete_cart', 'id="cart-item-'):
            self.assertTrue(needle in r.content.decode(), needle)
        r = self.client.get(reverse('checkout'))
        html = r.content.decode()
        for needle in ('id="checkout-form"', 'id="id_address"', 'id="delivery_lat"', 'id="paypal"', 'id="razorpay"', 'id="payment-method-error"'):
            self.assertTrue(needle in html, needle)
        self.assertEqual(self.client.get(reverse('place_order')).status_code in (200, 302), True)


@override_settings(TEMPLATES=_v2_templates())
class NewAuthTests(TestCase):
    def test_auth_pages(self):
        for name, needles in (('login', ['name="email"', 'name="password"']),
                              ('registerUser', ['id="id_password"', 'id="pwd-criteria"', 'id="confirm-match-msg"', 'id="id_confirm_password"']),
                              ('registerVendor', ['id="id_vendor_name"', 'id="id_vendor_license"', 'enctype="multipart/form-data"', 'id="pwd-criteria"']),
                              ('forgot_password', ['name="email"'])):
            html = self.client.get(reverse(name)).content.decode()
            for n in needles:
                self.assertTrue(n in html, name + ' ' + n)

    def test_login_flow_still_works(self):
        from accounts.models import User
        u = User.objects.create_user(first_name='A', last_name='B', username='aa', email='a@b.com', password='pass12345!x')
        u.is_active = True; u.role = 2; u.save()
        r = self.client.post(reverse('login'), {'email': 'a@b.com', 'password': 'pass12345!x'})
        self.assertEqual(r.status_code, 302)


@override_settings(TEMPLATES=_v2_templates())
class NewVendorAreaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from accounts.models import User, UserProfile
        from vendor.models import Vendor
        from menu.models import Category, FoodItem
        u = User.objects.create_user(first_name='V', last_name='U', username='vv', email='vv@x.com', password='pass12345!x')
        u.role = 1; u.is_active = True; u.save()
        vp, _ = UserProfile.objects.get_or_create(user=u)
        cls.u = u
        cls.vendor = Vendor.objects.create(user=u, user_profile=vp, vendor_name='Area Kitchen', vendor_slug='area-kitchen', is_approved=True, vendor_license='x.jpg')
        cls.cat = Category.objects.create(vendor=cls.vendor, category_name='Mains', slug='mains')
        cls.food = FoodItem.objects.create(vendor=cls.vendor, category=cls.cat, food_title='Dal', slug='dal', price=100, is_available=True)

    def test_vendor_pages_render(self):
        self.client.force_login(self.u)
        urls = [reverse('vendordashboard'), reverse('vprofile'), reverse('menu_builder'), reverse('opening_hours'),
                reverse('vendor_my_orders'), reverse('add_category'), reverse('add_food'),
                reverse('edit_category', args=[self.cat.id]), reverse('edit_food', args=[self.food.id]),
                reverse('fooditems_by_category', args=[self.cat.id])]
        for u in urls:
            r = self.client.get(u)
            self.assertEqual(r.status_code, 200, u)
            self.assertTrue('Log out' in r.content.decode(), u)

    def test_dashboard_keeps_status_endpoint(self):
        self.client.force_login(self.u)
        html = self.client.get(reverse('vendordashboard')).content.decode()
        self.assertTrue(reverse('update_order_status') in html)

    def test_customer_profile_renders(self):
        from accounts.models import User
        c = User.objects.create_user(first_name='C', last_name='U', username='cc', email='cc@x.com', password='pass12345!x')
        c.role = 2; c.is_active = True; c.save()
        self.client.force_login(c)
        r = self.client.get(reverse('cprofile'))
        self.assertEqual(r.status_code, 200)
        self.assertTrue('id="pin-map"' in r.content.decode())


class NotificationTests(TestCase):
    def test_notify_never_raises_and_feed_works(self):
        import json
        from accounts.models import User, Notification
        from accounts.notify import notify
        self.assertIsNone(notify(None, 'x'))
        u = User.objects.create_user(first_name='N', last_name='U', username='nn', email='nn@x.com', password='pass12345!x')
        u.is_active = True; u.save()
        notify(u, 'Order #1: Accepted', 'ok', '/x/')
        self.client.force_login(u)
        d = json.loads(self.client.get(reverse('notifications_feed')).content)
        self.assertEqual(d['unread'], 1)
        self.assertEqual(d['items'][0]['title'], 'Order #1: Accepted')
        self.assertEqual(self.client.post(reverse('notifications_read')).status_code, 200)
        self.assertEqual(Notification.objects.filter(user=u, is_read=False).count(), 0)
        with override_settings(TEMPLATES=_v2_templates()):
            self.assertEqual(self.client.get(reverse('notifications')).status_code, 200)
            self.assertTrue('id="bell-btn"' in self.client.get(reverse('home')).content.decode())

    def test_status_update_creates_notification_and_keeps_flow(self):
        import json
        from accounts.models import User, UserProfile, Notification
        from vendor.models import Vendor
        from orders.models import Order
        c = User.objects.create_user(first_name='C', last_name='U', username='c9', email='c9@x.com', password='pass12345!x'); c.role = 2; c.is_active = True; c.save()
        vu = User.objects.create_user(first_name='V', last_name='U', username='v9', email='v9@x.com', password='pass12345!x'); vu.role = 1; vu.is_active = True; vu.save()
        vp, _ = UserProfile.objects.get_or_create(user=vu)
        v = Vendor.objects.create(user=vu, user_profile=vp, vendor_name='N Kitchen', vendor_slug='n-kitchen', is_approved=True, vendor_license='x.jpg')
        o = Order.objects.create(user=c, order_number='N1', first_name='C', last_name='U', email='c9@x.com', address='a', city='b', pin_code='1', total=100, subtotal=100, total_tax=0, tax_data={}, payment_method='PayPal', status='Accepted', is_ordered=True)
        o.vendors.add(v)
        self.client.force_login(vu)
        r = self.client.post(reverse('update_order_status'), json.dumps({'order_number': 'N1', 'status': 'Preparing'}), content_type='application/json')
        self.assertTrue(json.loads(r.content)['success'])
        self.assertEqual(Notification.objects.filter(user=c).count(), 1)


class SeoTests(TestCase):
    def test_robots_and_sitemap(self):
        r = self.client.get('/robots.txt')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(b'Sitemap:' in r.content and b'Disallow: /admin/' in r.content)
        r = self.client.get('/sitemap.xml')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(b'<urlset' in r.content)


import tempfile


class SeedDemoTests(TestCase):
    def test_seed_is_idempotent_and_removable(self):
        from django.core.management import call_command
        from vendor.models import Vendor
        from menu.models import FoodItem
        with override_settings(MEDIA_ROOT=tempfile.mkdtemp()):
            call_command('seed_demo_restaurants', verbosity=0)
            n = Vendor.objects.filter(vendor_slug__startswith='demo-').count()
            self.assertEqual(n, 25)
            call_command('seed_demo_restaurants', verbosity=0)
            self.assertEqual(Vendor.objects.filter(vendor_slug__startswith='demo-').count(), 25)
            self.assertTrue(FoodItem.objects.filter(vendor__vendor_slug='demo-noida-dosa-plaza').exists())
            self.assertContains(self.client.get(reverse('marketplace')), 'Noida Dosa Plaza')
            call_command('seed_demo_restaurants', '--remove', verbosity=0)
            self.assertEqual(Vendor.objects.filter(vendor_slug__startswith='demo-').count(), 0)
