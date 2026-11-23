# Section 8 — SQL injection prevention

## Changes
- Reviewed SQL construction in `app.py`, `booking.py`, `security.py`, and migration code in the Section 7 project snapshot.
- Database values use SQLite `?` parameters, including IDs, ownership, timestamps, email addresses and state values.
- Replaced the role-dependent query-string concatenation in the host/admin event listing with two complete, fixed SQL statements.
- Hardened `booking.transition`: table/column identifiers come only from the fixed server mapping; additional SQL conditions are restricted to an exact internal allowlist (including checked-in guards). All values are bound as parameters.
- The shared `OCCUPANCY` and `PENDING` expressions and schema migration/trigger statements are static application-owned SQL, not constructed from request data.
- Added five SQL-injection regression tests and fixed the Windows SQLite connection cleanup in the legacy migration test.

## Run
`python -m unittest -v test_booking_holds.py test_input_validation.py test_sql_injection.py`

Expected total: 39 tests. Do not treat a passing suite as proof that every possible injection is prevented. Repeat review when queries or migrations change.

## Installation
Back up your project and `data/after-hours.sqlite3` first. Copy `app.py`, `booking.py`, `test_booking_holds.py`, and `test_sql_injection.py` from this package into the current project. Keep your real database, `security.py`, UI assets and `test_input_validation.py` (if already installed). The ZIP is a complete Section 7-based project snapshot; avoid overwriting newer unrelated changes without comparing files.
