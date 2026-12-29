from unittest.mock import Mock, patch
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json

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

    def order_payload(self):
        return {
            'id': 'MILA-ORDER-123', 'currency': 'UGX', 'amount': 25000,
            'description': 'MILA order payment', 'callback_url': 'https://mila.example/return',
            'notification_id': 'ipn-123',
            'billing_address': {'email_address': 'buyer@example.test', 'first_name': 'Test'},
        }

    @patch('apps.payments.services.pesapal.requests.get')
    def test_transaction_status_request_and_all_documented_outcomes(self, get):
        client = PesapalClient()
        response_data = {
            'status': '200', 'error': None, 'order_tracking_id': 'tracking-123',
            'merchant_reference': 'MILA-1', 'payment_status_description': 'Pending',
            'confirmation_code': None, 'amount': 100, 'currency': 'UGX',
            'payment_method': None, 'description': None, 'status_code': 0,
        }
        with patch.object(client, 'get_valid_token', return_value='token-marker') as get_token:
            for status_code in (0, 1, 2, 3):
                response_data['status_code'] = status_code
                get.return_value = self.response(response_data.copy())
                result = client.get_transaction_status('tracking-123')
                self.assertEqual(result['status_code'], status_code)
                self.assertEqual(result['order_tracking_id'], 'tracking-123')
            self.assertEqual(get_token.call_count, 4)
            get_token.assert_called_with()
        self.assertEqual(get.call_count, 4)
        get.assert_called_with(
            'https://cybqa.pesapal.com/pesapalv3/api/Transactions/GetTransactionStatus',
            params={'orderTrackingId': 'tracking-123'},
            headers={'Authorization': 'Bearer token-marker', 'Accept': 'application/json'},
            timeout=(5, 20),
        )

    @patch('apps.payments.services.pesapal.requests.get')
    def test_transaction_status_rejects_invalid_tracking_input_without_request(self, get):
        client = PesapalClient()
        with patch.object(client, 'get_valid_token') as get_token:
            for value in ('', '   ', None, 123):
                with self.subTest(value=value), self.assertRaises(PesapalError):
                    client.get_transaction_status(value)
            get_token.assert_not_called()
        get.assert_not_called()

    @patch('apps.payments.services.pesapal.requests.get')
    def test_transaction_status_rejects_malformed_or_invalid_responses(self, get):
        client = PesapalClient()
        invalid_responses = (
            [],
            {'status': '200', 'error': None, 'status_code': 1},
            {'status': '200', 'error': None, 'order_tracking_id': 'different-id', 'status_code': 1},
            {'status': '200', 'error': None, 'order_tracking_id': 'tracking-123'},
            {'status': '200', 'error': None, 'order_tracking_id': 'tracking-123', 'status_code': '1'},
            {'status': '200', 'error': None, 'order_tracking_id': 'tracking-123', 'status_code': 4},
            {'status': '500', 'error': {'message': 'invalid tracking id'}, 'status_code': 0},
        )
        with patch.object(client, 'get_valid_token', return_value='token-marker'):
            for body in invalid_responses:
                get.return_value = self.response(body)
                with self.subTest(body=body), self.assertRaises(PesapalError):
                    client.get_transaction_status('tracking-123')
            malformed = self.response({})
            malformed.json.side_effect = ValueError('bad json')
            get.return_value = malformed
            with self.assertRaisesMessage(PesapalError, 'malformed JSON'):
                client.get_transaction_status('tracking-123')

    @patch('apps.payments.services.pesapal.requests.get')
    def test_transaction_status_http_timeout_and_connection_errors(self, get):
        client = PesapalClient()
        with patch.object(client, 'get_valid_token', return_value='token-marker'):
            get.return_value = self.response({'status': '200'}, status=503)
            with self.assertRaises(PesapalError) as raised:
                client.get_transaction_status('tracking-123')
            self.assertNotIn('token-marker', str(raised.exception))
            for failure in (requests.Timeout('token-marker'), requests.ConnectionError('token-marker')):
                get.side_effect = failure
                with self.subTest(error=type(failure).__name__), self.assertRaises(PesapalError) as raised:
                    client.get_transaction_status('tracking-123')
                self.assertNotIn('token-marker', str(raised.exception))

    @override_settings(PESAPAL_ENVIRONMENT='sandbox')
    @patch('apps.payments.services.pesapal.requests.post')
    def test_submit_order_uses_api_3_payload_and_valid_token(self, post):
        client = PesapalClient()
        with patch.object(client, 'get_valid_token', return_value='token-marker') as get_token:
            result = {'status': '200', 'error': None, 'order_tracking_id': 'tracking-123', 'redirect_url': 'https://pesapal.example/pay'}
            post.return_value = self.response(result)
            self.assertEqual(client.submit_order(self.order_payload()), result)
        get_token.assert_called_once_with()
        post.assert_called_once_with(
            'https://cybqa.pesapal.com/pesapalv3/api/Transactions/SubmitOrderRequest',
            data=json.dumps(self.order_payload()),
            headers={'Authorization': 'Bearer token-marker', 'Accept': 'application/json', 'Content-Type': 'application/json'},
            timeout=(5, 20),
        )

    @patch('apps.payments.services.pesapal.requests.post')
    def test_submit_order_serializes_decimal_as_exact_json_number(self, post):
        client = PesapalClient()
        payload = self.order_payload()
        payload['amount'] = Decimal('1234567890.12345678901234567890')
        post.return_value = self.response({'status': '200', 'error': None, 'order_tracking_id': 'track', 'redirect_url': 'https://pay.test'})
        with patch.object(client, 'get_valid_token', return_value='token-marker'):
            client.submit_order(payload)
        body = post.call_args.kwargs['data']
        self.assertIn('"amount": 1234567890.12345678901234567890', body)
        self.assertNotIn('"amount": "1234567890.12345678901234567890"', body)
        self.assertEqual(json.loads(body, parse_float=Decimal)['amount'], payload['amount'])

    @patch('apps.payments.services.pesapal.requests.post')
    def test_submit_order_serialization_failure_raises_pesapal_error(self, post):
        client = PesapalClient()
        payload = self.order_payload()
        payload['unsupported'] = object()
        with patch.object(client, 'get_valid_token', return_value='token-marker'):
            with self.assertRaisesMessage(PesapalError, 'could not be serialized'):
                client.submit_order(payload)
        post.assert_not_called()

    @patch('apps.payments.services.pesapal.requests.post')
    def test_submit_order_rejects_invalid_required_fields_without_request(self, post):
        payload = self.order_payload()
        invalid_payloads = []
        for field, value in (
            ('id', ''), ('id', 'x' * 51), ('currency', ''), ('description', ''),
            ('description', 'x' * 101), ('callback_url', ''), ('notification_id', ''),
            ('billing_address', {'first_name': 'No contact'}),
        ):
            invalid = payload.copy()
            invalid[field] = value
            invalid_payloads.append(invalid)
        for amount in (0, -1, '10', float('nan'), float('inf'), True):
            invalid = payload.copy()
            invalid['amount'] = amount
            invalid_payloads.append(invalid)
        invalid_payloads.append(None)
        client = PesapalClient()
        with patch.object(client, 'get_valid_token') as get_token:
            for invalid in invalid_payloads:
                with self.subTest(payload=invalid), self.assertRaises(PesapalError):
                    client.submit_order(invalid)
            get_token.assert_not_called()
        post.assert_not_called()

    @patch('apps.payments.services.pesapal.requests.post')
    def test_submit_order_rejects_incomplete_or_failed_responses(self, post):
        client = PesapalClient()
        for body in (
            {'status': '200', 'error': None, 'redirect_url': 'https://pesapal.example/pay'},
            {'status': '200', 'error': None, 'order_tracking_id': 'tracking-123'},
            {'status': '500', 'error': {'message': 'submission failed'}},
        ):
            post.return_value = self.response(body)
            with patch.object(client, 'get_valid_token', return_value='token-marker'):
                with self.subTest(body=body), self.assertRaises(PesapalError):
                    client.submit_order(self.order_payload())

    @patch('apps.payments.services.pesapal.requests.post')
    def test_submit_order_http_and_transport_errors_are_sanitized(self, post):
        client = PesapalClient()
        with patch.object(client, 'get_valid_token', return_value='token-marker'):
            post.return_value = self.response({'status': '500'}, status=500)
            with self.assertRaises(PesapalError) as raised:
                client.submit_order(self.order_payload())
            self.assertNotIn('token-marker', str(raised.exception))
            for failure in (requests.Timeout('token-marker'), requests.ConnectionError('token-marker')):
                post.side_effect = failure
                with self.subTest(error=type(failure).__name__), self.assertRaises(PesapalError) as raised:
                    client.submit_order(self.order_payload())
                self.assertNotIn('token-marker', str(raised.exception))

    @override_settings(PESAPAL_CONSUMER_KEY='test-key', PESAPAL_CONSUMER_SECRET='test-secret')
    @patch('apps.payments.services.pesapal.requests.post')
    def test_get_valid_token_authenticates_and_stores_token(self, post):
        post.return_value = self.response({'token': 'token-one', 'expiryDate': '2030-01-01T00:10:00Z', 'status': '200', 'error': None})
        client = PesapalClient()
        self.assertEqual(client.get_valid_token(), 'token-one')
        self.assertEqual(client.get_valid_token(), 'token-one')
        self.assertEqual(client._access_token, 'token-one')
        self.assertEqual(client._token_expires_at, datetime(2030, 1, 1, 0, 10, tzinfo=timezone.utc))
        post.assert_called_once()

    @override_settings(PESAPAL_CONSUMER_KEY='test-key', PESAPAL_CONSUMER_SECRET='test-secret')
    @patch('apps.payments.services.pesapal.requests.post')
    def test_expired_and_near_expiry_tokens_reauthenticate(self, post):
        post.side_effect = [
            self.response({'token': 'token-one', 'expiryDate': '2099-01-01T00:00:20Z', 'status': '200', 'error': None}),
            self.response({'token': 'token-two', 'expiryDate': '2099-01-01T00:10:00Z', 'status': '200', 'error': None}),
        ]
        client = PesapalClient()
        client._access_token = 'expired-token'
        client._token_expires_at = datetime(2000, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(client.get_valid_token(), 'token-one')
        client._token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=10)
        self.assertEqual(client.get_valid_token(), 'token-two')
        self.assertEqual(post.call_count, 2)

    @override_settings(PESAPAL_CONSUMER_KEY='test-key', PESAPAL_CONSUMER_SECRET='test-secret')
    @patch('apps.payments.services.pesapal.requests.post')
    def test_failed_reauthentication_raises_pesapal_error(self, post):
        client = PesapalClient()
        client._access_token = 'expired-token'
        client._token_expires_at = datetime(2000, 1, 1, tzinfo=timezone.utc)
        post.side_effect = requests.Timeout('timeout')
        with self.assertRaises(PesapalError):
            client.get_valid_token()

    @override_settings(PESAPAL_CONSUMER_KEY='test-key', PESAPAL_CONSUMER_SECRET='test-secret')
    @patch('apps.payments.services.pesapal.requests.post')
    def test_invalid_expiry_does_not_store_token(self, post):
        post.return_value = self.response({'token': 'token-one', 'expiryDate': None, 'status': '200', 'error': None})
        client = PesapalClient()
        with self.assertRaises(PesapalError):
            client.authenticate()
        self.assertIsNone(client._access_token)
        self.assertIsNone(client._token_expires_at)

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
