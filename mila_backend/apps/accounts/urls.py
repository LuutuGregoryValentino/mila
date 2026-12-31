from django.urls import path

from .views import AccountRegistrationView


app_name = 'accounts'

urlpatterns = [
    path('register/', AccountRegistrationView.as_view(), name='register'),
]
