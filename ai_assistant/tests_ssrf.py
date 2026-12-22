from unittest import mock

from django.test import SimpleTestCase

from ai_assistant.views import _host_is_public, safe_fetch_image


class SafeFetchTests(SimpleTestCase):
    def test_rejects_non_https_and_file_scheme(self):
        self.assertIsNone(safe_fetch_image('http://example.com/a.jpg'))
        self.assertIsNone(safe_fetch_image('file:///etc/passwd'))
        self.assertIsNone(safe_fetch_image('ftp://example.com/a.jpg'))

    def test_rejects_private_and_metadata_hosts(self):
        for host in ('127.0.0.1', '169.254.169.254', '10.0.0.5', '192.168.1.1', 'localhost'):
            self.assertFalse(_host_is_public(host), host)
        self.assertIsNone(safe_fetch_image('https://169.254.169.254/latest/meta-data/'))

    def test_redirect_to_private_host_is_blocked(self):
        resp = mock.Mock(is_redirect=True, status_code=302, headers={'Location': 'https://127.0.0.1/x'})
        with mock.patch('ai_assistant.views._host_is_public', side_effect=[True, False]), \
             mock.patch('requests.get', return_value=resp):
            self.assertIsNone(safe_fetch_image('https://example.com/a.jpg'))
