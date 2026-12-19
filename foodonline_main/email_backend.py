"""
Email backend that sends through Brevo's HTTPS API.

Render's free plan blocks outbound SMTP, so Django's SMTP backend cannot be
used there. This backend keeps the normal Django mail API
(EmailMessage / send_mail) working unchanged.

Required setting: BREVO_API_KEY
"""
import logging
from email.utils import parseaddr

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger('accounts.utils')

BREVO_ENDPOINT = 'https://api.brevo.com/v3/smtp/email'


def _address(raw):
    name, email = parseaddr(raw)
    entry = {'email': email}
    if name:
        entry['name'] = name
    return entry


class BrevoAPIEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        api_key = getattr(settings, 'BREVO_API_KEY', '')
        if not api_key:
            if not self.fail_silently:
                raise ValueError('BREVO_API_KEY is not configured.')
            return 0

        sent = 0
        for message in email_messages:
            if not message.recipients():
                continue
            payload = {
                'sender': _address(message.from_email or settings.DEFAULT_FROM_EMAIL),
                'to': [_address(r) for r in message.to],
                'subject': message.subject,
            }
            if message.cc:
                payload['cc'] = [_address(r) for r in message.cc]
            if message.bcc:
                payload['bcc'] = [_address(r) for r in message.bcc]

            html_body = None
            for alt_body, mimetype in getattr(message, 'alternatives', []):
                if mimetype == 'text/html':
                    html_body = alt_body
            if message.content_subtype == 'html':
                payload['htmlContent'] = message.body
            elif html_body:
                payload['htmlContent'] = html_body
                payload['textContent'] = message.body
            else:
                payload['textContent'] = message.body

            try:
                response = requests.post(
                    BREVO_ENDPOINT,
                    json=payload,
                    headers={'api-key': api_key, 'accept': 'application/json'},
                    timeout=15,
                )
                response.raise_for_status()
                sent += 1
            except requests.RequestException as exc:
                # Log the status only; never log the key or message body.
                logger.error('Brevo API send failed: %s', type(exc).__name__)
                if not self.fail_silently:
                    raise
        return sent
