from django.contrib.sitemaps import Sitemap
from django.urls import reverse


class StaticPages(Sitemap):
    changefreq = 'daily'
    priority = 0.8

    def items(self):
        return ['home', 'marketplace', 'reels', 'for_restaurants']

    def location(self, name):
        return reverse(name)


class RestaurantPages(Sitemap):
    changefreq = 'daily'
    priority = 0.7

    def items(self):
        from vendor.models import Vendor
        return Vendor.objects.filter(is_approved=True).order_by('vendor_name')

    def location(self, vendor):
        return reverse('vendor_detail', args=[vendor.vendor_slug])


SITEMAPS = {'pages': StaticPages, 'restaurants': RestaurantPages}
