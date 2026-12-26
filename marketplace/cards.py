"""Extra, read-only facts for restaurant cards (rating, orders, cuisine, opening note).

Everything here is additive: views add keys to the dicts they already pass to templates,
so the old templates keep working unchanged.
"""
import logging

from django.db.models import Sum

from vendor.stats import restaurant_stats
from vendor.utils import get_vendor_hours_context, is_open_now

logger = logging.getLogger(__name__)


def _kind(vendor, limit=2):
    try:
        names = list(vendor.category_set.values_list('category_name', flat=True)[:limit]) \
            if hasattr(vendor, 'category_set') else []
        return ' and '.join(names)
    except Exception:
        return ''


def vendor_card(vendor, is_open=None):
    """Return the dict a template needs for one restaurant row."""
    if is_open is None:
        is_open = is_open_now(vendor)
    radius = getattr(vendor, 'delivery_radius_km', None) or 10
    outside = bool(getattr(vendor, 'outside_radius', False))
    note = ''
    try:
        hours = get_vendor_hours_context(vendor)
        slot = hours.get('today_slot')
        if outside:
            note = f'Delivers within {radius} km'
        elif is_open and slot:
            note = f'Until {slot.to_hour}'
        elif slot:
            note = f'Opens {slot.from_hour}'
        else:
            note = 'Closed today'
    except Exception:
        logger.exception('[card] hours failed for vendor %s', getattr(vendor, 'pk', '?'))
    if outside:
        state, tone = 'Outside delivery area', 'bad'
    elif is_open:
        state, tone = 'Open', 'ok'
    else:
        state, tone = 'Closed', 'muted'
    return {'vendor': vendor, 'is_open': is_open, 'stats': restaurant_stats(vendor), 'kind': _kind(vendor),
            'state': state, 'tone': tone, 'note': note, 'radius': radius, 'outside': outside}


def build_vendor_list(vendors):
    return [vendor_card(v) for v in vendors]


def popular_dishes(limit=4):
    """Dishes people keep ordering (paid, not cancelled). Empty when there is no history."""
    from menu.models import FoodItem
    from orders.models import OrderedFood
    try:
        rows = (OrderedFood.objects.filter(order__is_ordered=True, fooditem__is_available=True,
                                           fooditem__vendor__is_approved=True, fooditem__vendor__user__is_active=True)
                .exclude(order__status='Cancelled').values('fooditem_id').annotate(q=Sum('quantity')).order_by('-q')[:limit])
        ids = [r['fooditem_id'] for r in rows]
        sold = {r['fooditem_id']: r['q'] for r in rows}
        foods = {f.id: f for f in FoodItem.objects.filter(id__in=ids).select_related('vendor', 'category')}
        out = []
        for i in ids:
            if i in foods:
                f = foods[i]
                f.sold = sold[i]
                out.append(f)
        return out
    except Exception:
        logger.exception('[popular dishes] failed')
        return []
