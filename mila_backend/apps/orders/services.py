"""Business rules for the Orders app. No database code here."""

# Status names
PENDING = "pending"        # created, awaiting payment
PAID = "paid"              # payment confirmed
PROCESSING = "processing"  # being prepared
SHIPPED = "shipped"        # dispatched
DELIVERED = "delivered"    # completed (final)
CANCELLED = "cancelled"    # cancelled before payment (final)
REFUNDED = "refunded"      # paid, then cancelled; money returned (final)

# Roles
CUSTOMER = "customer"
ADMIN = "admin"
SYSTEM = "system"

# (from_status, to_status) -> roles allowed to make that change.
# Anything not listed here is rejected.
ALLOWED_TRANSITIONS = {
    (PENDING, PAID): {SYSTEM},
    (PENDING, CANCELLED): {CUSTOMER, ADMIN},   # unpaid: no refund involved
    (PAID, PROCESSING): {ADMIN},
    (PAID, REFUNDED): {ADMIN},                 # cancelling a paid order = refund
    (PROCESSING, SHIPPED): {ADMIN},
    (PROCESSING, REFUNDED): {ADMIN},
    (SHIPPED, DELIVERED): {ADMIN},
}


class InvalidTransition(Exception):
    """Raised when a status change is not allowed."""


def validate_transition(current_status, new_status, role):
    """Raise InvalidTransition unless `role` may move the order
    from current_status to new_status."""
    allowed_roles = ALLOWED_TRANSITIONS.get((current_status, new_status))
    if allowed_roles is None:
        raise InvalidTransition(
            f"Cannot change status from '{current_status}' to '{new_status}'."
        )
    if role not in allowed_roles:
        raise InvalidTransition(
            f"A {role} is not allowed to change '{current_status}' to '{new_status}'."
        )