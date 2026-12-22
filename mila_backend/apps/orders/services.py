"""Business rules for the Orders app. No database code here."""

# Status names
PENDING = "pending"
PAID = "paid"
PROCESSING = "processing"
SHIPPED = "shipped"
DELIVERED = "delivered"
CANCELLED = "cancelled"
REFUNDED = "refunded"

# Roles
CUSTOMER = "customer"
ADMIN = "admin"
SYSTEM = "system"

# (from_status, to_status) -> roles allowed to make that change
ALLOWED_TRANSITIONS = {
    (PENDING, PAID): {SYSTEM},
    (PENDING, CANCELLED): {CUSTOMER, ADMIN},
    (PAID, PROCESSING): {ADMIN},
    (PAID, CANCELLED): {ADMIN},
    (PROCESSING, SHIPPED): {ADMIN},
    (SHIPPED, DELIVERED): {ADMIN},
    (CANCELLED, REFUNDED): {ADMIN},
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