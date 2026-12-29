"""
URL configuration for foodonline_main project.

FIX APPLIED:
  Removed namespace='ai_assistant' from the ai/ include.
  The app_name = 'ai_assistant' inside ai_assistant/urls.py
  already registers the namespace. Declaring it in BOTH places
  causes Django to double-register and recurse infinitely when
  {% url 'ai_assistant:chat_api' %} is resolved during template
  rendering on every request.
"""
from django.contrib import admin
from django.urls import path, include
from django.http import JsonResponse
from . import views
from django.conf import settings
from django.conf.urls.static import static
from marketplace import views as MarketplaceViews
from marketplace.reels import reels
from django.contrib.sitemaps.views import sitemap as sitemap_view
from .sitemaps import SITEMAPS


def robots_txt(request):
    from django.http import HttpResponse
    lines = ['User-agent: *',
             'Disallow: /admin/', 'Disallow: /accounts/', 'Disallow: /cart/', 'Disallow: /checkout/',
             'Disallow: /orders/', 'Disallow: /ai/', 'Disallow: /marketplace/cart/',
             'Allow: /',
             'Sitemap: %s://%s/sitemap.xml' % (request.scheme, request.get_host())]
    return HttpResponse('\n'.join(lines) + '\n', content_type='text/plain')


def health_check(request):
    return JsonResponse({'status': 'ok'})


urlpatterns = [
    path('admin/', admin.site.urls),
    path('health/', health_check),
    path('robots.txt', robots_txt),
    path('sitemap.xml', sitemap_view, {'sitemaps': SITEMAPS}, name='sitemap'),
    path('', views.home, name='home'),
    path('for-restaurants/', views.for_restaurants, name='for_restaurants'),
    path('accounts/', include('accounts.urls')),
    path('vendor/', include('vendor.urls')),
    path('marketplace/', include('marketplace.urls')),

    # ── AI Assistant ──────────────────────────────────────────────────────────
    # DO NOT add namespace= here. app_name in ai_assistant/urls.py handles it.
    # Adding namespace= in both places = RecursionError on every page load.
    path('ai/', include('ai_assistant.urls')),

    path('reels/', reels, name='reels'),
    path('cart/', MarketplaceViews.cart, name='cart'),
    path('search/', MarketplaceViews.search, name='search'),
    path('checkout/', MarketplaceViews.checkout, name='checkout'),
    path('promotions/', include('promotions.urls')),
    path('orders/', include('orders.urls')),
    path('demo/checkout/', include('orders.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

if getattr(settings, 'SERVE_MEDIA_LOCALLY', False):
    from django.urls import re_path
    from django.views.static import serve as _serve_media
    urlpatterns += [re_path(r'^media/(?P<path>.*)$', _serve_media, {'document_root': settings.MEDIA_ROOT})]
