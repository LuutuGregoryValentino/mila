from django.test import SimpleTestCase

from . import services
from .services import (
    ADMIN, CUSTOMER, SYSTEM,
    PENDING, PAID, PROCESSING, SHIPPED, DELIVERED, CANCELLED, REFUNDED,
    InvalidTransition, validate_transition,
)


class StatusTransitionTests(SimpleTestCase):
    def test_every_allowed_transition_works_for_its_roles(self):
        for (current, new), roles in services.ALLOWED_TRANSITIONS.items():
            for role in roles:
                validate_transition(current, new, role)  # must not raise

    def test_customer_can_cancel_pending_order(self):
        validate_transition(PENDING, CANCELLED, CUSTOMER)

    def test_customer_cannot_cancel_paid_order(self):
        with self.assertRaises(InvalidTransition):
            validate_transition(PAID, CANCELLED, CUSTOMER)

    def test_customer_cannot_mark_order_shipped(self):
        with self.assertRaises(InvalidTransition):
            validate_transition(PROCESSING, SHIPPED, CUSTOMER)

    def test_only_system_can_mark_paid(self):
        validate_transition(PENDING, PAID, SYSTEM)
        with self.assertRaises(InvalidTransition):
            validate_transition(PENDING, PAID, ADMIN)

    def test_cannot_skip_steps(self):
        with self.assertRaises(InvalidTransition):
            validate_transition(PENDING, DELIVERED, ADMIN)

    def test_cannot_go_backwards(self):
        with self.assertRaises(InvalidTransition):
            validate_transition(SHIPPED, PROCESSING, ADMIN)

    def test_delivered_is_final(self):
        for target in (PENDING, PAID, PROCESSING, SHIPPED, CANCELLED, REFUNDED):
            with self.assertRaises(InvalidTransition):
                validate_transition(DELIVERED, target, ADMIN)