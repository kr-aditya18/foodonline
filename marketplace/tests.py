from django.test import TestCase
from django.urls import reverse

from accounts.models import User, UserProfile
from ai_assistant.models import FoodReview
from menu.models import Category, FoodItem
from orders.models import Order, OrderedFood
from vendor.models import Vendor


class ReelsTests(TestCase):
    def setUp(self):
        self.customer = self._user('cust', User.CUSTOMER)

    def _user(self, name, role):
        user = User.objects.create_user('Asha', 'T', name, f'{name}@example.com', 'pass12345!')
        user.role, user.is_active = role, True
        user.save()
        return user

    def _review(self, name, lat=26.85, lng=80.95, image='review_images/a.jpg',
                approved=True, available=True, visible=True):
        owner = self._user(name, User.VENDOR)
        profile, _ = UserProfile.objects.get_or_create(user=owner)
        profile.latitude, profile.longitude = str(lat), str(lng)
        profile.save()
        vendor = Vendor.objects.create(user=owner, user_profile=profile, vendor_name=name,
                                       vendor_slug=name, is_approved=approved)
        category = Category.objects.create(vendor=vendor, category_name='Main', slug=f'{name}-c')
        food = FoodItem.objects.create(vendor=vendor, category=category, food_title=f'{name} dish',
                                       slug=f'{name}-f', price=100, is_available=available)
        order = Order.objects.create(user=self.customer, order_number=name, first_name='A',
                                     last_name='T', email='a@example.com', address='x', city='x',
                                     pin_code='1', total=100, tax_data={}, total_tax=0,
                                     payment_method='RazorPay', is_ordered=True)
        line = OrderedFood.objects.create(order=order, user=self.customer, fooditem=food,
                                          quantity=1, price=100, amount=100)
        return FoodReview.objects.create(customer=self.customer, food_item=food, order=order,
                                         order_item=line, rating=4, image=image, is_visible=visible)

    def _names(self, query=''):
        response = self.client.get(reverse('reels') + query)
        self.assertEqual(response.status_code, 200)
        return [item['vendor'].vendor_name for item in response.context['reels']]

    def test_only_public_photo_reviews_are_listed(self):
        self._review('good')
        self._review('nophoto', image='')
        self._review('hidden', visible=False)
        self._review('soldout', available=False)
        self._review('unapproved', approved=False)
        self.assertEqual(self._names(), ['good'])

    def test_nearest_first_when_location_given(self):
        self._review('near')
        self._review('far', lat=28.61, lng=77.20)
        self.assertEqual(self._names(), ['far', 'near'])
        self.assertEqual(self._names('?lat=26.85&lng=80.95'), ['near', 'far'])

    def test_bad_coordinates_and_empty_feed(self):
        self.assertEqual(self._names('?lat=abc&lng=999'), [])
        self.assertContains(self.client.get(reverse('reels')), 'No food photos yet')
