# After Hours — Expanded Administration

## What's new
- Account search, user list and role changes
- Event moderation: host requests to publish become `pending`, admin can approve or reject
- Booking overview: most recent 500 bookings, no booking tokens exposed
- Audit trail: event create/edit, event approvals/rejections, and role changes (latest 200)
- Overview metrics for users, hosts, published/pending events and bookings

## Install
1. Back up your project, especially `data/after-hours.sqlite3`.
2. Copy the ZIP's files into the existing `AfterHours` directory. Do **not** delete or replace your existing `data` directory.
3. Run `python -m unittest -v test_app.py` and `python app.py` from the directory containing `app.py`.
4. Open `http://127.0.0.1:8740/admin` and sign in with an admin account.
5. Create an event as a host, select Published in the host editor, then visit the admin dashboard. The backend automatically stores the event as `pending` until an admin approves it.

## Database
The existing SQLite database is reused. On startup `init()` creates `audit_logs` if missing. Existing users, events and bookings remain unchanged. The database file is not included in the ZIP.

## Security notes
- Admin APIs check `role=admin` on the backend.
- Host attempts to publish new/edited events are changed to pending approval.
- All new database writes use parameterized SQL.
- Admin table values are HTML-escaped in JavaScript.
- This is still a local coursework prototype: audit records are stored in the same writable SQLite database and are **not tamper-proof**. There is no audit export, login-rate limiting, or full CSRF defense. Do not expose the development server publicly.
- Existing events that were already published are not automatically placed into moderation.
- Booking overview is capped at 500 records and audit log at 200 records.
