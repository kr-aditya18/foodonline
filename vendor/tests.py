from django.test import TestCase
from django.urls import reverse

from accounts.models import User, UserProfile
from menu.models import Category, FoodItem
from vendor.models import Vendor


def make_vendor(email, name):
    user = User.objects.create_user(
        first_name='V', last_name=name, username=name, email=email, password='pass12345!x'
    )
    user.role = User.VENDOR
    user.is_active = True
    user.save()
    profile, _ = UserProfile.objects.get_or_create(user=user)
    vendor = Vendor.objects.create(
        user=user, user_profile=profile, vendor_name=name,
        vendor_slug=f'{name}-{user.id}', is_approved=True,
    )
    return user, vendor


class VendorOwnershipTests(TestCase):
    def setUp(self):
        self.user_a, self.vendor_a = make_vendor('a@example.com', 'alpha')
        self.user_b, self.vendor_b = make_vendor('b@example.com', 'bravo')
        self.cat_b = Category.objects.create(vendor=self.vendor_b, category_name='Mains', slug='mains-b')
        self.food_b = FoodItem.objects.create(
            vendor=self.vendor_b, category=self.cat_b, food_title='Biryani',
            slug='biryani', price=100,
        )
        self.client.force_login(self.user_a)

    def test_cannot_delete_other_vendors_category(self):
        r = self.client.post(reverse('delete_category', args=[self.cat_b.pk]))
        self.assertEqual(r.status_code, 404)
        self.assertTrue(Category.objects.filter(pk=self.cat_b.pk).exists())

    def test_cannot_delete_other_vendors_food(self):
        r = self.client.post(reverse('delete_food', args=[self.food_b.pk]))
        self.assertEqual(r.status_code, 404)
        self.assertTrue(FoodItem.objects.filter(pk=self.food_b.pk).exists())

    def test_cannot_edit_other_vendors_food_or_category(self):
        self.assertEqual(self.client.get(reverse('edit_food', args=[self.food_b.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('edit_category', args=[self.cat_b.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('fooditems_by_category', args=[self.cat_b.pk])).status_code, 404)

    def test_delete_requires_post(self):
        self.client.force_login(self.user_b)
        r = self.client.get(reverse('delete_food', args=[self.food_b.pk]))
        self.assertEqual(r.status_code, 405)
        self.assertTrue(FoodItem.objects.filter(pk=self.food_b.pk).exists())

    def test_owner_can_delete_with_post(self):
        self.client.force_login(self.user_b)
        r = self.client.post(reverse('delete_food', args=[self.food_b.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertFalse(FoodItem.objects.filter(pk=self.food_b.pk).exists())

    def test_same_dish_name_gets_unique_slug(self):
        from vendor.views import unique_food_slug
        self.assertEqual(unique_food_slug('Biryani'), 'biryani-1')
        self.assertEqual(unique_food_slug('Biryani', exclude_pk=self.food_b.pk), 'biryani')


class AccessTests(TestCase):
    def test_anonymous_customer_dashboard_redirects_to_login(self):
        r = self.client.get(reverse('custdashboard'))
        self.assertEqual(r.status_code, 302)
        self.assertIn('login', r['Location'])
