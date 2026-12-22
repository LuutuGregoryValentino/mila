from django.contrib.auth import get_user_model
from rest_framework import generics
from rest_framework.permissions import AllowAny

from .serializers import AccountRegistrationSerializer


class AccountRegistrationView(generics.CreateAPIView):
    queryset = get_user_model().objects.all()
    serializer_class = AccountRegistrationSerializer
    permission_classes = (AllowAny,)
    authentication_classes = ()
