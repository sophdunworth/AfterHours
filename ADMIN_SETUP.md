# Admin dashboard setup

Copy the project files into your existing AfterHours folder **after making a backup**. Keep your existing `data/after-hours.sqlite3` database; it is not included in this package. If you have made local changes, compare files before overwriting.

Run `python -m unittest -v test_app.py`, then `python app.py`, and open `http://127.0.0.1:8740/admin`.

Seeded demo administrator (only if using a freshly initialised development database): `admin@afterhours.local` / `AfterHours2026!`. Never use these credentials in a deployed system.

Admin-only API endpoints already existed and enforce the admin role. The dashboard is a separate HTML template loaded by the existing JavaScript router. Public access to template markup is not a privilege bypass; protected user data and actions remain behind the admin-only API.
