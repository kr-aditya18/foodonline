"""
One-time admin bootstrap.

Render's free plan has no shell, so start.sh runs this only when the
BOOTSTRAP_ADMIN=true environment variable is set. Set it for the first deploy,
then switch it back to false. The command is idempotent: it never changes or
duplicates an existing account.
"""
import os

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = 'Create the first superuser from DJANGO_SUPERUSER_* environment variables.'

    def handle(self, *args, **options):
        email = os.environ.get('DJANGO_SUPERUSER_EMAIL', '').strip()
        password = os.environ.get('DJANGO_SUPERUSER_PASSWORD', '')
        username = os.environ.get('DJANGO_SUPERUSER_USERNAME', '').strip()
        if not (email and password and username):
            raise CommandError(
                'DJANGO_SUPERUSER_EMAIL, DJANGO_SUPERUSER_USERNAME and '
                'DJANGO_SUPERUSER_PASSWORD must all be set.'
            )

        if User.objects.filter(email__iexact=email).exists():
            self.stdout.write('Admin already exists; nothing changed.')
            return

        User.objects.create_superuser(
            first_name=os.environ.get('DJANGO_SUPERUSER_FIRST_NAME', ''),
            last_name=os.environ.get('DJANGO_SUPERUSER_LAST_NAME', ''),
            username=username,
            email=email,
            password=password,
        )
        self.stdout.write('Admin created.')
