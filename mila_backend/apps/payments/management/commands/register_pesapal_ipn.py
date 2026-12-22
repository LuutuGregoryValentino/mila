from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.payments.services.pesapal import PesapalClient, PesapalError


class Command(BaseCommand):
    help = 'Register the configured Pesapal IPN URL once during integration setup.'

    def handle(self, *args, **options):
        if settings.PESAPAL_IPN_ID:
            raise CommandError(
                f'PESAPAL_IPN_ID is already configured ({settings.PESAPAL_IPN_ID}); '
                'registration was not repeated. Clear/update it deliberately only when appropriate.'
            )
        if not settings.PESAPAL_IPN_URL:
            raise CommandError('PESAPAL_IPN_URL is required.')
        try:
            client = PesapalClient()
            token = client.authenticate()
            ipn_id = client.register_ipn(settings.PESAPAL_IPN_URL, token)
        except PesapalError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f'IPN registered. Save this ID as PESAPAL_IPN_ID: {ipn_id}'))
        self.stdout.write('This is a one-time setup operation per IPN URL, not a per-payment command.')
