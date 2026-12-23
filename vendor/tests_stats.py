from decimal import Decimal

from django.contrib.gis.geos import Point
from django.urls import reverse

from ai_assistant.models import FoodReview
from ai_assistant.tests_agent import AgentBase, make_order
from orders.models import OrderedFood
from vendor.stats import compact_count, restaurant_stats


class CompactCountTests(AgentBase):
    def test_labels_never_overstate(self):
        self.assertEqual([compact_count(n) for n in (0, 7, 99, 100, 149, 150, 999, 1000, 1234, 15999)],
                         ['0', '7', '99', '100+', '100+', '150+', '950+', '1k+', '1.2k+', '15k+'])


class RestaurantStatsTests(AgentBase):
    def test_numbers_come_from_paid_uncancelled_orders_and_visible_reviews(self):
        make_order(self.cust2, self.vendor, 'ORD2', status='Cancelled', food=self.paneer)
        make_order(self.cust2, self.vendor, 'ORD3', status='Completed', food=self.chicken)
        make_order(self.cust2, self.vendor2, 'ORD4', food=self.dal)       # other restaurant
        s = restaurant_stats(self.vendor, [self.paneer.id, self.chicken.id])
        self.assertEqual(s['orders'], 2)          # ORD1 + ORD3, cancelled one excluded
        self.assertEqual(s['rating'], 4.5)
        self.assertEqual(s['reviews'], 1)
        self.assertEqual(s['dishes'][self.paneer.id]['sold'], 1)
        self.assertEqual(s['dishes'][self.chicken.id]['sold'], 1)

    def test_hidden_review_ignored_and_new_badge(self):
        FoodReview.objects.update(is_visible=False)
        s = restaurant_stats(self.vendor2, [self.dal.id])
        self.assertEqual((s['rating'], s['reviews'], s['orders']), (None, 0, 0))
        self.assertIn('New', s['badges'])
        s1 = restaurant_stats(self.vendor, [self.paneer.id])
        self.assertIsNone(s1['rating'])

    def test_bestseller_needs_ten_sold(self):
        o = make_order(self.cust2, self.vendor, 'ORD9', food=None)
        OrderedFood.objects.create(order=o, user=self.cust2, fooditem=self.chicken, quantity=12,
                                   price=Decimal('250'), amount=Decimal('3000'))
        s = restaurant_stats(self.vendor, [self.paneer.id, self.chicken.id])
        self.assertTrue(s['dishes'][self.chicken.id]['bestseller'])
        self.assertFalse(s['dishes'][self.paneer.id]['bestseller'])


class RestaurantPageTests(AgentBase):
    def test_page_shows_capsules_to_guests(self):
        r = self.client.get(reverse('vendor_detail', args=[self.vendor.vendor_slug]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, '4.5')
        self.assertContains(r, '1 rating')
        self.assertContains(r, '1 order')
        self.assertContains(r, 'vd-cap')

    def test_new_restaurant_shows_new_capsule_and_no_distance_without_location(self):
        r = self.client.get(reverse('vendor_detail', args=[self.vendor2.vendor_slug]))
        self.assertContains(r, 'no ratings yet')
        self.assertNotContains(r, 'id="rd-distance"')

    def test_distance_capsule_data_when_vendor_has_location(self):
        prof = self.vendor.user_profile
        prof.latitude, prof.longitude = '12.971600', '77.594600'
        prof.save()
        r = self.client.get(reverse('vendor_detail', args=[self.vendor.vendor_slug]))
        self.assertContains(r, 'data-lat="12.971600"')
        self.assertContains(r, 'data-lng="77.594600"')

    def test_page_survives_database_error_in_stats(self):
        from unittest import mock
        with mock.patch('ai_assistant.models.FoodReview.objects') as m:
            m.filter.side_effect = RuntimeError('boom')
            r = self.client.get(reverse('vendor_detail', args=[self.vendor.vendor_slug]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Paneer Tikka')
