"""Food reels: a swipeable feed of customers' review photos."""
from django.shortcuts import render

from ai_assistant.models import FoodReview
from vendor.models import Vendor
from vendor.utils import is_open_now, vendors_by_distance

MAX_REELS = 30


def _coords(request):
    try:
        lat = float(request.GET.get('lat', ''))
        lng = float(request.GET.get('lng', ''))
    except ValueError:
        return None
    if -90 <= lat <= 90 and -180 <= lng <= 180:
        return lat, lng
    return None


def reels(request):
    reviews = (FoodReview.objects
               .filter(is_visible=True,
                       food_item__is_available=True,
                       food_item__vendor__is_approved=True,
                       food_item__vendor__user__is_active=True)
               .exclude(image='')
               .exclude(image__isnull=True)
               .select_related('customer', 'food_item__vendor')
               .order_by('-created_at'))

    coords = _coords(request)
    distances = {}
    if coords:
        nearby = vendors_by_distance(
            Vendor.objects.filter(pk__in=reviews.values('food_item__vendor_id')), *coords)
        distances = {v.pk: v.distance_km for v in nearby}
        # Nearest restaurants first, newest first within each; unknown locations last.
        ranked = sorted(
            reviews.values_list('pk', 'food_item__vendor_id'),
            key=lambda row: distances.get(row[1], float('inf')))
        ids = [pk for pk, _ in ranked[:MAX_REELS]]
        by_id = reviews.in_bulk(ids)
        page = [by_id[pk] for pk in ids]
    else:
        page = list(reviews[:MAX_REELS])

    open_cache = {}
    items = []
    for review in page:
        vendor = review.food_item.vendor
        if vendor.pk not in open_cache:
            open_cache[vendor.pk] = is_open_now(vendor)
        items.append({
            'review': review,
            'food': review.food_item,
            'vendor': vendor,
            'is_open': open_cache[vendor.pk],
            'distance_km': distances.get(vendor.pk),
        })

    return render(request, 'marketplace/reels.html',
                  {'reels': items, 'has_location': bool(coords)})
