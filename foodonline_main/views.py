from django.shortcuts import render
from vendor.models import Vendor



def home(request):
    # import here (lazy) to avoid circular import at module load time
    from vendor.utils import is_open_now

    vendors = Vendor.objects.filter(
        is_approved=True, user__is_active=True
    ).select_related('user_profile')

    try:
        user_lat = float(request.GET.get('lat', ''))
        user_lng = float(request.GET.get('lng', ''))
        has_location = True
    except (ValueError, TypeError):
        user_lat = user_lng = None
        has_location = False

    if has_location:
        from vendor.utils import vendors_by_distance
        vendor_objs = vendors_by_distance(vendors, user_lat, user_lng)[:8]
    else:
        vendor_objs = list(vendors[:8])

    # Build vendor_list with is_open status for each vendor
    from marketplace.cards import build_vendor_list, popular_dishes
    vendor_list = build_vendor_list(vendor_objs)

    context = {
        'vendor_list' : vendor_list,
        'vendors'     : vendor_objs,   # kept for the "Top Restaurants" logo strip
        'has_location': has_location,
        'popular_dishes': popular_dishes(),
    }
    # Newest paid order that is still in progress (shown as a banner by the new UI)
    if request.user.is_authenticated:
        try:
            from orders.models import Order
            context['active_order'] = (Order.objects
                .filter(user=request.user, is_ordered=True)
                .exclude(status__in=['Completed', 'Cancelled'])
                .order_by('-created_at').first())
        except Exception:
            pass
    return render(request, 'home.html', context)

def for_restaurants(request):
    """Landing page that explains the platform to restaurant owners.

    The page only exists in the new UI (templates_v2). With the old UI it simply
    sends people to the normal restaurant registration form.
    """
    from django.shortcuts import redirect
    from django.template import TemplateDoesNotExist
    try:
        return render(request, 'for_restaurants.html')
    except TemplateDoesNotExist:
        return redirect('registerVendor')
