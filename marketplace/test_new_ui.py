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
            self.assertIn(needle, html, needle)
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
            self.assertIn(needle, html, needle)
        self.assertEqual(html.count('<h1'), 1)

    def test_home_with_location_renders(self):
        self.assertEqual(self.client.get(reverse('home') + '?lat=12.9&lng=77.6').status_code, 200)
