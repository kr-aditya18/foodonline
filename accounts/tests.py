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


class RegistrationMessageTests(TestCase):
    DATA = {'first_name': 'A', 'last_name': 'B', 'username': 'abc', 'email': 'abc@example.com',
            'password': 'Pass12345!', 'confirm_password': 'Pass12345!'}

    def test_register_message_says_to_check_email(self):
        from django.urls import reverse
        r = self.client.post(reverse('registerUser'), self.DATA, follow=True)
        text = ' '.join(str(m) for m in r.context['messages'])
        self.assertIn('activation link to abc@example.com', text)
        self.assertNotIn('registered successfully', text)

    def test_register_message_when_email_fails(self):
        from django.urls import reverse
        with mock.patch('accounts.views.send_verification_email', return_value=False):
            r = self.client.post(reverse('registerUser'), dict(self.DATA, username='xyz', email='xyz@example.com'), follow=True)
        self.assertIn('could not send the activation email', ' '.join(str(m) for m in r.context['messages']))

    def test_activation_message_tells_user_to_log_in(self):
        from django.contrib.auth.tokens import default_token_generator
        from django.urls import reverse
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode
        u = User.objects.create_user(first_name='A', last_name='B', username='act', email='act@example.com', password='Pass12345!')
        u.role = User.CUSTOMER
        u.is_active = False
        u.save()
        url = reverse('activate', args=[urlsafe_base64_encode(force_bytes(u.pk)), default_token_generator.make_token(u)])
        r = self.client.get(url, follow=True)
        self.assertEqual(r.redirect_chain[-1][0], reverse('login'))
        self.assertIn('Please log in', ' '.join(str(m) for m in r.context['messages']))
        u.refresh_from_db()
        self.assertTrue(u.is_active)

    def test_bad_activation_link_message(self):
        from django.urls import reverse
        r = self.client.get(reverse('activate', args=['abc', 'bad-token']), follow=True)
        self.assertIn('invalid or has expired', ' '.join(str(m) for m in r.context['messages']))
