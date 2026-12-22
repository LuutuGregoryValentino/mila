from unittest.mock import Mock, patch

import requests
from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, override_settings

from apps.payments.services.pesapal import PesapalClient, PesapalError


class PesapalClientTests(SimpleTestCase):
    def response(self, body, status=200):
        response = Mock()
        response.ok = 200 <= status < 400
        response.status_code = status
        response.json.return_value = body
        return response

    @override_settings(PESAPAL_ENVIRONMENT='sandbox', PESAPAL_CONSUMER_KEY='key-secret-marker', PESAPAL_CONSUMER_SECRET='secret-marker')
    @patch('apps.payments.services.pesapal.requests.post')
    def test_authentication_success_uses_api_3_request(self, post):
        post.return_value = self.response({'token': 'bearer-marker', 'expiryDate': '2099-12-15T11:05:00Z', 'status': '200', 'error': None})
        self.assertEqual(PesapalClient().authenticate(), 'bearer-marker')
        post.assert_called_once_with(
            'https://cybqa.pesapal.com/pesapalv3/api/Auth/RequestToken',
            json={'consumer_key': 'key-secret-marker', 'consumer_secret': 'secret-marker'},
            headers={'Accept': 'application/json', 'Content-Type': 'application/json'},
            timeout=(5, 20),
        )

    @override_settings(PESAPAL_CONSUMER_KEY='key-marker', PESAPAL_CONSUMER_SECRET='secret-marker')
    @patch('apps.payments.services.pesapal.requests.post')
    def test_authentication_api_failure_does_not_expose_credentials(self, post):
        post.return_value = self.response({'status': '500', 'error': {'message': 'invalid credentials'} })
        with self.assertRaises(PesapalError) as raised:
            PesapalClient().authenticate()
        self.assertNotIn('key-marker', str(raised.exception))
        self.assertNotIn('secret-marker', str(raised.exception))

    @override_settings(PESAPAL_CONSUMER_KEY='', PESAPAL_CONSUMER_SECRET='secret-marker')
    @patch('apps.payments.services.pesapal.requests.post')
    def test_missing_credentials(self, post):
        with self.assertRaisesMessage(PesapalError, 'PESAPAL_CONSUMER_KEY'):
            PesapalClient().authenticate()
        post.assert_not_called()

    @override_settings(PESAPAL_ENVIRONMENT='live')
    @patch('apps.payments.services.pesapal.requests.post')
    def test_ipn_registration_success_uses_api_3_format(self, post):
        post.return_value = self.response({'status': '200', 'ipn_id': 'ipn-123', 'ipn_status': 1, 'error': None})
        client = PesapalClient()
        self.assertEqual(client.register_ipn('https://example.test/ipn', 'token-marker'), 'ipn-123')
        post.assert_called_once_with(
            'https://pay.pesapal.com/v3/api/URLSetup/RegisterIPN',
            json={'url': 'https://example.test/ipn', 'ipn_notification_type': 'GET'},
            headers={'Authorization': 'Bearer token-marker', 'Accept': 'application/json', 'Content-Type': 'application/json'},
            timeout=(5, 20),
        )

    @patch('apps.payments.services.pesapal.requests.post')
    def test_ipn_registration_api_failure_does_not_expose_token(self, post):
        post.return_value = self.response({'status': '500', 'error': {'message': 'invalid token'}})
        with self.assertRaises(PesapalError) as raised:
            PesapalClient().register_ipn('https://example.test/ipn', 'token-marker')
        self.assertNotIn('token-marker', str(raised.exception))

    @patch('apps.payments.services.pesapal.requests.post')
    def test_unexpected_and_malformed_responses(self, post):
        for body in (
            [], {'status': '200'},
            {'status': '200', 'token': 'x'},
            {'status': '200', 'token': 'x', 'expiryDate': 'not-a-date'},
            {'status': '200', 'token': 'x', 'expiryDate': '2000-01-01T00:00:00Z'},
            {'status': '200', 'token': '   ', 'expiryDate': '2099-12-15T11:05:00Z'},
        ):
            post.return_value = self.response(body)
            with self.subTest(body=body), self.assertRaises(PesapalError):
                PesapalClient().authenticate()
        post.return_value.json.side_effect = ValueError('not json')
        with self.assertRaisesMessage(PesapalError, 'malformed JSON'):
            PesapalClient().authenticate()

    @patch('apps.payments.services.pesapal.requests.post')
    def test_ipn_registration_rejects_incomplete_or_inactive_success(self, post):
        for body in (
            {'status': '200', 'ipn_id': 'ipn-123'},
            {'status': '200', 'ipn_id': 'ipn-123', 'ipn_status': 0},
            {'status': '200', 'ipn_id': '   ', 'ipn_status': 1},
        ):
            post.return_value = self.response(body)
            with self.subTest(body=body), self.assertRaises(PesapalError):
                PesapalClient().register_ipn('https://example.test/ipn', 'token-marker')

    @override_settings(PESAPAL_CONSUMER_KEY='key-marker', PESAPAL_CONSUMER_SECRET='secret-marker')
    @patch('apps.payments.services.pesapal.requests.post')
    def test_timeout_and_connection_errors_are_sanitized(self, post):
        for failure in (requests.Timeout('secret-marker'), requests.ConnectionError('key-marker')):
            post.side_effect = failure
            with self.subTest(error=type(failure).__name__), self.assertRaises(PesapalError) as raised:
                PesapalClient().authenticate()
            self.assertNotIn('secret-marker', str(raised.exception))
            self.assertNotIn('key-marker', str(raised.exception))


class RegisterPesapalIPNCommandTests(SimpleTestCase):
    @override_settings(PESAPAL_IPN_ID='existing-id')
    @patch('apps.payments.management.commands.register_pesapal_ipn.PesapalClient')
    def test_refuses_existing_ipn_id_without_http_call(self, client_class):
        with self.assertRaisesMessage(CommandError, 'registration was not repeated'):
            call_command('register_pesapal_ipn')
        client_class.assert_not_called()
