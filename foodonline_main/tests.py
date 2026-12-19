import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.mail import EmailMessage
from django.test import SimpleTestCase, TestCase, override_settings

from foodonline_main.email_backend import BrevoAPIEmailBackend


class HealthTests(SimpleTestCase):
    def test_health_ok(self):
        response = self.client.get('/health/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})


@override_settings(BREVO_API_KEY='key', DEFAULT_FROM_EMAIL='FoodOnline <noreply@foodonline.online>')
class BrevoBackendTests(SimpleTestCase):
    def test_html_message_sent_via_https_api(self):
        message = EmailMessage('Hi', '<p>Hello</p>', to=['a@example.com'])
        message.content_subtype = 'html'
        with mock.patch('foodonline_main.email_backend.requests.post') as post:
            sent = BrevoAPIEmailBackend().send_messages([message])
        self.assertEqual(sent, 1)
        args, kwargs = post.call_args
        self.assertTrue(args[0].startswith('https://api.brevo.com/'))
        self.assertEqual(kwargs['headers']['api-key'], 'key')
        self.assertEqual(kwargs['json']['htmlContent'], '<p>Hello</p>')
        self.assertEqual(kwargs['json']['sender'], {'email': 'noreply@foodonline.online', 'name': 'FoodOnline'})
        self.assertEqual(kwargs['json']['to'], [{'email': 'a@example.com'}])

    @override_settings(BREVO_API_KEY='')
    def test_missing_key_raises_unless_silent(self):
        message = EmailMessage('Hi', 'x', to=['a@example.com'])
        with self.assertRaises(ValueError):
            BrevoAPIEmailBackend().send_messages([message])
        self.assertEqual(BrevoAPIEmailBackend(fail_silently=True).send_messages([message]), 0)


class ProductionSettingsTests(SimpleTestCase):
    """Import settings_render in a clean process so nothing leaks between tests."""

    def _run(self, extra_env):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('R2_', 'DATABASE_URL'))}
        env.update({'SECRET_KEY': 'x' * 50})
        env.update(extra_env)
        code = (
            'import foodonline_main.settings_render as s;'
            'print(s.STORAGES["default"]["BACKEND"], s.STORAGES["default"]["OPTIONS"]["querystring_auth"],'
            ' s.DATABASES["default"]["NAME"], s.DATABASES["default"]["OPTIONS"]["sslmode"],'
            ' "foodonline.online" in s.ALLOWED_HOSTS, s.SECURE_SSL_REDIRECT)'
        )
        return subprocess.run(
            [sys.executable, '-c', code], env=env, cwd=Path(settings.BASE_DIR),
            capture_output=True, text=True,
        )

    def test_media_uses_private_signed_r2_storage(self):
        result = self._run({
            'R2_ACCOUNT_ID': 'acc', 'R2_ACCESS_KEY_ID': 'k', 'R2_SECRET_ACCESS_KEY': 's',
            'DATABASE_URL': 'postgresql://u:p@host.neon.tech/neondb?sslmode=require',
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.split(),
            ['storages.backends.s3.S3Storage', 'True', 'neondb', 'require', 'True', 'True'],
        )

    def test_missing_r2_config_fails_instead_of_using_local_disk(self):
        result = self._run({})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('R2', result.stderr)


class PostGISTests(TestCase):
    def test_postgis_and_spatial_query(self):
        from django.contrib.gis.db.models.functions import Distance
        from django.contrib.gis.geos import Point
        from django.db import connection

        from accounts.models import User, UserProfile

        with connection.cursor() as cursor:
            cursor.execute('SELECT PostGIS_Version()')
            self.assertTrue(cursor.fetchone()[0])

        user = User.objects.create_user('A', 'B', 'geo', 'geo@example.com', 'pass12345')
        UserProfile.objects.filter(user=user).update(location=Point(77.2, 28.6, srid=4326))
        origin = Point(77.21, 28.61, srid=4326)
        profile = UserProfile.objects.annotate(
            distance=Distance('location', origin)
        ).get(user=user)
        self.assertLess(profile.distance.km, 5)


class HealthMiddlewareTests(SimpleTestCase):
    def test_health_ignores_host_validation(self):
        from django.test import Client
        from foodonline_main.middleware import HealthCheckMiddleware
        from django.test import RequestFactory
        from django.http import HttpResponse

        middleware = HealthCheckMiddleware(lambda request: HttpResponse('app', status=418))
        request = RequestFactory().get('/health/', HTTP_HOST='unknown.internal')
        self.assertEqual(middleware(request).status_code, 200)
        request = RequestFactory().get('/other/', HTTP_HOST='unknown.internal')
        self.assertEqual(middleware(request).status_code, 418)
