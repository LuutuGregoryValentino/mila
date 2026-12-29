from django.test import SimpleTestCase

from . import services
from .serializers import CreateOrderSerializer
from .services import (
    ADMIN, CUSTOMER, SYSTEM,
    PENDING, PAID, PROCESSING, SHIPPED, DELIVERED, CANCELLED, REFUNDED,
    InvalidTransition, validate_transition,
)

# Written independently of services.py on purpose: if a rule is removed or
# added by accident in ALLOWED_TRANSITIONS, these tests will notice.
EXPECTED_TRANSITIONS = {
    (PENDING, PAID): {SYSTEM},
    (PENDING, CANCELLED): {CUSTOMER, ADMIN},
    (PAID, PROCESSING): {ADMIN},
    (PAID, REFUNDED): {ADMIN},
    (PROCESSING, SHIPPED): {ADMIN},
    (PROCESSING, REFUNDED): {ADMIN},
    (SHIPPED, DELIVERED): {ADMIN},
}


class StatusTransitionTests(SimpleTestCase):
    def test_transition_table_matches_expected_rules(self):
        self.assertEqual(services.ALLOWED_TRANSITIONS, EXPECTED_TRANSITIONS)

    def test_every_expected_transition_is_accepted(self):
        for (current, new), roles in EXPECTED_TRANSITIONS.items():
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

    def test_unpaid_orders_cannot_be_refunded(self):
        for current in (PENDING, CANCELLED):
            with self.assertRaises(InvalidTransition):
                validate_transition(current, REFUNDED, ADMIN)

    def test_delivered_is_final(self):
        for target in (PENDING, PAID, PROCESSING, SHIPPED, CANCELLED, REFUNDED):
            with self.assertRaises(InvalidTransition):
                validate_transition(DELIVERED, target, ADMIN)


class CreateOrderSerializerTests(SimpleTestCase):
    def valid_data(self, **overrides):
        data = {
            "items": [{"product_id": 1, "quantity": 2}],
            "shipping_address": "Plot 5, Kampala Road",
            "phone": "0700000000",
        }
        data.update(overrides)
        return data

    def test_valid_order_passes(self):
        s = CreateOrderSerializer(data=self.valid_data())
        self.assertTrue(s.is_valid(), s.errors)

    def test_empty_items_rejected(self):
        s = CreateOrderSerializer(data=self.valid_data(items=[]))
        self.assertFalse(s.is_valid())
        self.assertIn("items", s.errors)

    def test_zero_quantity_rejected(self):
        s = CreateOrderSerializer(
            data=self.valid_data(items=[{"product_id": 1, "quantity": 0}])
        )
        self.assertFalse(s.is_valid())

    def test_duplicate_product_rejected(self):
        items = [{"product_id": 1, "quantity": 1}, {"product_id": 1, "quantity": 2}]
        s = CreateOrderSerializer(data=self.valid_data(items=items))
        self.assertFalse(s.is_valid())

    def test_missing_address_rejected(self):
        data = self.valid_data()
        del data["shipping_address"]
        s = CreateOrderSerializer(data=data)
        self.assertFalse(s.is_valid())
        self.assertIn("shipping_address", s.errors)