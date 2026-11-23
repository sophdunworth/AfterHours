# Section 4: Duplicate booking prevention

## Installation
Copy `app.py`, `booking.py`, `app.js`, and `test_booking_holds.py` into your current AfterHours folder. Back up the project and database first. Do not overwrite your existing SQLite database. The `booking.migrate` routine creates `checkout_idempotency` on startup.

## API
`POST /api/holds/{hold_id}/confirm` now requires JSON `{"idempotency_key":"<16-128 URL-safe characters>"}`. The frontend sends the immutable hold ID as its stable idempotency key, so refreshes and repeated submissions reuse the same key. A different hold gets a different key.

The database primary key `(user_id, operation, request_key)` scopes retries. The `hold_id` UNIQUE constraint stops multiple idempotency records claiming one hold. A matching completed retry returns HTTP 200 and the original booking ID; a first confirmation returns 201; a conflicting key/hold combination returns 409. Booking and idempotency records commit in one `BEGIN IMMEDIATE` transaction.

The hold ID is an equivalent database-enforced purchase identifier for older direct callers; API clients must send the key. This application does not process real payments.

## Tests
Run `python -m unittest -v test_booking_holds.py` after installing requirements. The suite includes concurrent duplicate confirmations, retry replay, conflicts, user scoping, and separate purchases. Tests use a temporary database.
