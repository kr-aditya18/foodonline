"""Public, read-only numbers shown on a restaurant page (ratings, orders, bestsellers)."""
import logging

from django.db.models import Avg, Count, Sum

logger = logging.getLogger(__name__)


def compact_count(n):
    """12 -> '12', 130 -> '100+', 1234 -> '1.2k+', 15000 -> '15k+'. Never overstates."""
    n = int(n or 0)
    if n < 100:
        return str(n)
    if n < 1000:
        return f'{n // 50 * 50}+'
    if n < 10000:
        return f'{n // 100 / 10:g}k+'
    return f'{n // 1000}k+'


def restaurant_stats(vendor, food_ids=()):
    """Return {'rating','reviews','orders','orders_label','badges', 'dishes': {food_id: {...}}}.

    Rating = average of visible reviews on the restaurant's dishes.
    Orders = paid orders that were not cancelled.
    """
    from ai_assistant.models import FoodReview
    from orders.models import Order, OrderedFood

    empty = {'rating': None, 'reviews': 0, 'orders': 0, 'orders_label': '', 'badges': [], 'dishes': {}}
    try:
        rv = FoodReview.objects.filter(food_item__vendor=vendor, is_visible=True) \
            .aggregate(avg=Avg('rating'), n=Count('id'))
        reviews = rv['n'] or 0
        rating = round(float(rv['avg']), 1) if reviews else None
        orders = Order.objects.filter(vendors=vendor, is_ordered=True).exclude(status='Cancelled').count()

        dishes = {}
        ids = list(food_ids)
        if ids:
            for row in FoodReview.objects.filter(food_item_id__in=ids, is_visible=True) \
                    .values('food_item_id').annotate(avg=Avg('rating'), n=Count('id')):
                dishes[row['food_item_id']] = {'rating': round(float(row['avg']), 1), 'reviews': row['n'],
                                               'sold': 0, 'sold_label': '', 'bestseller': False}
            for row in OrderedFood.objects.filter(fooditem_id__in=ids, order__is_ordered=True) \
                    .exclude(order__status='Cancelled').values('fooditem_id').annotate(q=Sum('quantity')):
                d = dishes.setdefault(row['fooditem_id'], {'rating': None, 'reviews': 0, 'sold': 0,
                                                           'sold_label': '', 'bestseller': False})
                d['sold'] = row['q'] or 0
                d['sold_label'] = compact_count(d['sold'])
            for d in dishes.values():
                d.setdefault('sold_label', '')
            best = max(dishes.values(), key=lambda d: d['sold'], default=None)
            if best and best['sold'] >= 10:
                best['bestseller'] = True

        badges = []
        if rating is not None and rating >= 4.3 and reviews >= 5:
            badges.append('Top rated')
        if orders >= 50:
            badges.append('Popular')
        if reviews == 0 and orders == 0:
            badges.append('New')
        return {'rating': rating, 'reviews': reviews, 'orders': orders,
                'orders_label': compact_count(orders) if orders else '', 'badges': badges, 'dishes': dishes}
    except Exception:
        logger.exception('[vendor stats] failed for vendor %s', getattr(vendor, 'pk', '?'))
        return empty
