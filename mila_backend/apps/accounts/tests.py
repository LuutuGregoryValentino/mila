from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase


class AccountRegistrationTests(APITestCase):
    def test_registration_creates_customer_with_hashed_password(self):
        response = self.client.post(
            '/api/accounts/register/',
            {
                'username': 'mila-customer',
                'email': 'customer@example.com',
                'password': 'A-strong-password-123!',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = get_user_model().objects.get(username='mila-customer')
        self.assertTrue(user.check_password('A-strong-password-123!'))
        self.assertFalse(user.is_staff)
        self.assertNotIn('password', response.data)

    def test_registration_rejects_duplicate_email(self):
        get_user_model().objects.create_user(
            username='existing-customer',
            email='customer@example.com',
            password='A-strong-password-123!',
        )

        response = self.client.post(
            '/api/accounts/register/',
            {
                'username': 'new-customer',
                'email': 'CUSTOMER@example.com',
                'password': 'A-different-password-123!',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(get_user_model().objects.filter(username='new-customer').exists())

    def test_registration_rejects_weak_password(self):
        response = self.client.post(
            '/api/accounts/register/',
            {
                'username': 'mila-customer',
                'email': 'customer@example.com',
                'password': 'password',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(get_user_model().objects.filter(username='mila-customer').exists())
