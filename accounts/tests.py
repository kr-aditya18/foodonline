import os
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from accounts.models import User

ENV = {
    'DJANGO_SUPERUSER_EMAIL': 'admin@example.com',
    'DJANGO_SUPERUSER_USERNAME': 'admin',
    'DJANGO_SUPERUSER_PASSWORD': 'a-strong-pass-123',
}


class BootstrapAdminTests(TestCase):
    def test_creates_admin_once(self):
        with mock.patch.dict(os.environ, ENV):
            call_command('bootstrap_admin', stdout=StringIO())
            call_command('bootstrap_admin', stdout=StringIO())
        admins = User.objects.filter(email='admin@example.com')
        self.assertEqual(admins.count(), 1)
        self.assertTrue(admins.get().is_superuser)

    def test_requires_credentials(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for key in ENV:
                os.environ.pop(key, None)
            with self.assertRaises(CommandError):
                call_command('bootstrap_admin', stdout=StringIO())
