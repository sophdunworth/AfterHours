# AfterHours — Section 6: Booking status enforcement

## Installation

1. Back up `data/after-hours.sqlite3` and your existing source files.
2. Replace **only** `app.py`, `booking.py`, and `test_booking_holds.py` with the supplied files. Keep your database and frontend files.
3. Install dependencies using `python -m pip install -r requirements.txt` if needed.
4. Run `python -m unittest -v test_booking_holds.py`.
5. Run `python app.py` (with `AH_LOCAL_HTTP=1` for local HTTP testing).

## State transitions

| Entity | Supported transitions | Terminal states |
|---|---|---|
| Hold | active -> confirmed/cancelled/expired | confirmed, cancelled, expired |
| Booking | confirmed -> cancelled | cancelled |
| Transfer | pending -> accepted/cancelled/expired | accepted, cancelled, expired |
| Check-in | 0 -> 1 (confirmed booking only) | 1 |
| Event | draft -> published/cancelled; published -> cancelled | cancelled |

Booking confirmation retries are a deliberate exception to rejecting repeated irreversible operations: the original booking ID is returned without a second mutation, using the existing idempotency logic. Repeated cancellations and check-ins are rejected. Holds cancelled/expired by a user may return a successful no-op for repeated cancellation as a documented API compatibility exception.

## Atomicity and history

API routes use `BEGIN IMMEDIATE` and conditional updates. Database triggers reject invalid changes to state, even if a future API route attempts one. Event cancellation cancels active holds and non-admitted confirmed bookings, while retaining booking history. Accepted transfers change ownership, not event capacity. Check-in does not change capacity.

## Legacy migration

`booking.migrate` adds `status`, `checked_in` and `unit_price` to older `bookings` tables when absent, with compatible defaults. It preserves existing booking rows and IDs and creates state-protection triggers without rebuilding or deleting the database. Unknown legacy booking statuses are rejected with an explanatory error rather than silently rewritten. Always back up your database before running a schema migration.

## Tests

26 tests cover the previous hold, race-condition and idempotency scenarios plus lifecycle transitions, event cancellation, transfer acceptance, check-in and a legacy schema migration. Tested in an isolated environment with a **test-only pyotp stand-in**, since `pyotp` is not installed in that environment. Run tests with the real dependencies on Windows before considering this verified in your deployment.
