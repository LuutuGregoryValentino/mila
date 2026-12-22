import requests
from django.conf import settings
from datetime import datetime, timezone


class PesapalError(Exception):
    """Raised when Pesapal configuration, transport, or API responses fail."""


class PesapalClient:
    TIMEOUT = (5, 20)
    BASE_URLS = {
        'sandbox': 'https://cybqa.pesapal.com/pesapalv3',
        'live': 'https://pay.pesapal.com/v3',
    }

    def __init__(self):
        env = settings.PESAPAL_ENVIRONMENT
        if env not in self.BASE_URLS:
            raise PesapalError("PESAPAL_ENVIRONMENT must be 'sandbox' or 'live'.")
        self.base_url = self.BASE_URLS[env]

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
        return token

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
