# Orders App: Business Logic

## What it does
Turns a customer's purchase into a tracked order, from creation to delivery or cancellation.
Orders does not own users, products or payments; it uses them.

## Data (conceptual)
- **Order**: customer, status, total_amount, shipping details, created_at, updated_at
- **OrderItem**: order, product, quantity, unit_price, line_total
- **OrderStatusHistory** (optional): order, from_status, to_status, changed_by, changed_at

## Statuses
| Status     | Meaning                         |
|------------|---------------------------------|
| pending    | Created, awaiting payment       |
| paid       | Payment confirmed               |
| processing | Being prepared                  |
| shipped    | Dispatched                      |
| delivered  | Completed                       |
| cancelled  | Cancelled before shipping       |
| refunded   | Money returned after payment    |

## Allowed transitions
| From       | To                    | Who                  |
|------------|-----------------------|----------------------|
| pending    | paid                  | system (payments)    |
| pending    | cancelled             | customer, admin      |
| paid       | processing            | admin                |
| paid       | cancelled             | admin                |
| processing | shipped               | admin                |
| shipped    | delivered             | admin                |
| cancelled  | refunded (if paid)    | admin                |

Any other transition is rejected with HTTP 400.

## Flow
1. Customer sends items -> validate products and quantities -> compute total
   -> create Order + OrderItems as `pending`.
2. Payment happens (Payments app) -> order becomes `paid`.
3. Admin moves the order through processing -> shipped -> delivered.
4. Cancel allowed only while pending or paid (not yet shipped).

## Permissions
- Customer: create, list own, view own, cancel own pending order.
- Admin: view all, change status, cancel.

## Endpoints ( not implemented yet )
| Method | URL                          | Auth        | Purpose            |
|--------|------------------------------|-------------|--------------------|
| POST   | /api/orders/                 | customer    | Create order       |
| GET    | /api/orders/                 | customer    | List own (admin: all) |
| GET    | /api/orders/{id}/            | owner/admin | Order detail       |
| PATCH  | /api/orders/{id}/status/     | admin       | Change status      |
| POST   | /api/orders/{id}/cancel/     | owner/admin | Cancel order       |

## Assumptions (to confirm later)
- Customer is identified by the logged-in user.
- Product price and stock come from the Products app.
- Payments app will notify Orders when payment succeeds.
- Prices are copied into OrderItem at purchase time so later price changes don't alter old orders.