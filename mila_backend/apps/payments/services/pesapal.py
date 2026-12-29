from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import requests
import simplejson
from django.conf import settings


class PesapalError(Exception):
    """Raised when Pesapal configuration, transport, or API responses fail."""


class PesapalClient:
    TIMEOUT = (5, 20)
    TOKEN_EXPIRY_SAFETY_MARGIN = 30
    BASE_URLS = {
        'sandbox': 'https://cybqa.pesapal.com/pesapalv3',
        'live': 'https://pay.pesapal.com/v3',
    }

    def __init__(self):
        env = settings.PESAPAL_ENVIRONMENT
        if env not in self.BASE_URLS:
            raise PesapalError("PESAPAL_ENVIRONMENT must be 'sandbox' or 'live'.")
        self.base_url = self.BASE_URLS[env]
        self._access_token = None
        self._token_expires_at = None

    @staticmethod
    def _credentials():
        key = settings.PESAPAL_CONSUMER_KEY
        secret = settings.PESAPAL_CONSUMER_SECRET
        if not key or not secret:
            raise PesapalError('PESAPAL_CONSUMER_KEY and PESAPAL_CONSUMER_SECRET are required.')
        return key, secret

    @staticmethod
    def _json(response, operation):
        try:
            data = response.json()
        except (ValueError, TypeError) as exc:
            raise PesapalError(f'Pesapal {operation} returned malformed JSON.') from exc
        if not isinstance(data, dict):
            raise PesapalError(f'Pesapal {operation} returned an unexpected response.')
        if not response.ok:
            raise PesapalError(f'Pesapal {operation} HTTP error ({response.status_code}).')
        if data.get('status') != '200' or data.get('error'):
            error = data.get('error') or {}
            message = error.get('message') if isinstance(error, dict) else None
            raise PesapalError(f'Pesapal {operation} failed: {message or data.get("message") or "unknown API error"}')
        return data

    def authenticate(self):
        key, secret = self._credentials()
        try:
            response = requests.post(
                f'{self.base_url}/api/Auth/RequestToken',
                json={'consumer_key': key, 'consumer_secret': secret},
                headers={'Accept': 'application/json', 'Content-Type': 'application/json'},
                timeout=self.TIMEOUT,
            )
        except requests.RequestException as exc:
            raise PesapalError('Could not connect to Pesapal during authentication.') from exc
        data = self._json(response, 'authentication')
        token = data.get('token')
        expiry = data.get('expiryDate')
        if not isinstance(token, str) or not token.strip():
            raise PesapalError('Pesapal authentication response did not include a usable token.')
        if not isinstance(expiry, str) or not expiry.strip():
            raise PesapalError('Pesapal authentication response did not include a valid expiryDate.')
        try:
            expiry_at = datetime.fromisoformat(expiry.replace('Z', '+00:00'))
            if expiry_at.tzinfo is None or expiry_at <= datetime.now(timezone.utc):
                raise ValueError
        except ValueError as exc:
            raise PesapalError('Pesapal authentication response did not include a valid expiryDate.') from exc
        self._access_token = token
        self._token_expires_at = expiry_at
        return token

    def get_valid_token(self):
        """Return this client's token, refreshing it before its expiry margin."""
        now = datetime.now(timezone.utc)
        if (
            self._access_token
            and self._token_expires_at
            and now < self._token_expires_at - timedelta(seconds=self.TOKEN_EXPIRY_SAFETY_MARGIN)
        ):
            return self._access_token
        return self.authenticate()

    def register_ipn(self, url, token):
        if not url:
            raise PesapalError('PESAPAL_IPN_URL is required.')
        try:
            response = requests.post(
                f'{self.base_url}/api/URLSetup/RegisterIPN',
                json={'url': url, 'ipn_notification_type': 'GET'},
                headers={'Authorization': f'Bearer {token}', 'Accept': 'application/json', 'Content-Type': 'application/json'},
                timeout=self.TIMEOUT,
            )
        except requests.RequestException as exc:
            raise PesapalError('Could not connect to Pesapal during IPN registration.') from exc
        data = self._json(response, 'IPN registration')
        ipn_id = data.get('ipn_id')
        if not isinstance(ipn_id, str) or not ipn_id.strip():
            raise PesapalError('Pesapal IPN registration response did not include an ipn_id.')
        if data.get('ipn_status') != 1:
            raise PesapalError('Pesapal IPN registration response did not confirm an active IPN.')
        return ipn_id

    def submit_order(self, payload):
        """Submit a validated order request and return Pesapal's response."""
        if not isinstance(payload, dict):
            raise PesapalError('Order payload must be an object.')
        required = ('id', 'currency', 'amount', 'description', 'callback_url', 'notification_id', 'billing_address')
        missing = [field for field in required if field not in payload or payload[field] is None]
        if missing:
            raise PesapalError(f'Order payload is missing required field(s): {", ".join(missing)}.')

        merchant_reference = payload['id']
        if not isinstance(merchant_reference, str) or not merchant_reference.strip() or len(merchant_reference) > 50:
            raise PesapalError('Order id must be a non-empty string of at most 50 characters.')
        description = payload['description']
        if not isinstance(description, str) or not description.strip() or len(description) > 100:
            raise PesapalError('Order description must be a non-empty string of at most 100 characters.')
        if not isinstance(payload['currency'], str) or not payload['currency'].strip():
            raise PesapalError('Order currency must be a non-empty ISO currency code.')
        if not isinstance(payload['callback_url'], str) or not payload['callback_url'].strip():
            raise PesapalError('Order callback_url must be a non-empty URL.')
        if not isinstance(payload['notification_id'], str) or not payload['notification_id'].strip():
            raise PesapalError('Order notification_id must be a non-empty IPN ID.')
        billing = payload['billing_address']
        if not isinstance(billing, dict) or not any(
            isinstance(billing.get(field), str) and billing[field].strip()
            for field in ('email_address', 'phone_number')
        ):
            raise PesapalError('Billing address must include an email_address or phone_number.')
        amount = payload['amount']
        if isinstance(amount, bool) or not isinstance(amount, (int, float, Decimal)):
            raise PesapalError('Order amount must be a positive number.')
        try:
            numeric_amount = Decimal(str(amount))
        except (InvalidOperation, ValueError):
            raise PesapalError('Order amount must be a positive number.') from None
        if not numeric_amount.is_finite() or numeric_amount <= 0:
            raise PesapalError('Order amount must be a positive number.')

        token = self.get_valid_token()
        try:
            serialized_payload = simplejson.dumps(payload, use_decimal=True)
            response = requests.post(
                f'{self.base_url}/api/Transactions/SubmitOrderRequest',
                data=serialized_payload,
                headers={'Authorization': f'Bearer {token}', 'Accept': 'application/json', 'Content-Type': 'application/json'},
                timeout=self.TIMEOUT,
            )
        except (TypeError, ValueError) as exc:
            raise PesapalError('Order payload could not be serialized as JSON.') from exc
        except requests.RequestException as exc:
            raise PesapalError('Could not connect to Pesapal during order submission.') from exc
        data = self._json(response, 'order submission')
        tracking_id = data.get('order_tracking_id')
        redirect_url = data.get('redirect_url')
        if not isinstance(tracking_id, str) or not tracking_id.strip():
            raise PesapalError('Pesapal order response did not include an order_tracking_id.')
        if not isinstance(redirect_url, str) or not redirect_url.strip():
            raise PesapalError('Pesapal order response did not include a redirect_url.')
        return data

    def get_transaction_status(self, order_tracking_id):
        """Retrieve a transaction's Pesapal status without deciding its outcome."""
        if not isinstance(order_tracking_id, str) or not order_tracking_id.strip():
            raise PesapalError('order_tracking_id must be a non-empty string.')

        token = self.get_valid_token()
        try:
            response = requests.get(
                f'{self.base_url}/api/Transactions/GetTransactionStatus',
                params={'orderTrackingId': order_tracking_id},
                headers={'Authorization': f'Bearer {token}', 'Accept': 'application/json'},
                timeout=self.TIMEOUT,
            )
        except requests.RequestException as exc:
            raise PesapalError('Could not connect to Pesapal during transaction status lookup.') from exc

        data = self._json(response, 'transaction status lookup')
        returned_tracking_id = data.get('order_tracking_id')
        if not isinstance(returned_tracking_id, str) or not returned_tracking_id.strip():
            raise PesapalError('Pesapal status response did not include an order_tracking_id.')
        if returned_tracking_id != order_tracking_id:
            raise PesapalError('Pesapal status response returned a different order_tracking_id.')

        status_code = data.get('status_code')
        if isinstance(status_code, bool) or not isinstance(status_code, int) or status_code not in {0, 1, 2, 3}:
            raise PesapalError('Pesapal status response included an invalid status_code.')
        return data
