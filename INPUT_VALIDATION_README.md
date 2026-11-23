# Section 7 — Server-side input validation

This update builds on the Section 6 booking-status version.

## Updated files
- `app.py`: checks JSON length syntax, malformed UTF-8 and JSON, duplicate JSON keys, NaN/Infinity, and unexpected login/MFA fields. Account email validation is shared with booking validation.
- `booking.py`: validates identifier types before regular expressions, rejects invalid data containers, validates category/status types and transfer recipient email.
- `test_input_validation.py`: eight focused validation tests.

The existing validation already enforces booking quantity 1–6, event capacity 1–100000, price in euros to two decimal places, event category/status allowlists, date parsing and local Dublin time validity, text lengths, and exact request field sets for protected operations. The backend calculates event price, ownership, hold expiry, and booking state from database records.

## Installation
Back up the current project and database. Replace only `app.py` and `booking.py`, and add `test_input_validation.py`. Do not delete or replace the existing SQLite database. Keep the frontend files as they are.

Run:

```
python -m unittest -v test_input_validation.py test_booking_holds.py
```

## Notes
These tests cover validator logic; test browser flows and API error responses locally as well. The API returns JSON errors with HTTP 400 for malformed input and 409 for conflicts. Use the browser's Network tab to inspect responses. Never accept client-supplied price, ownership, expiry, or booking status.
