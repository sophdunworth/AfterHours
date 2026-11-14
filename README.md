# AfterHours — Ticket Transfer + Notifications

## Quick standalone test
1. Open a terminal in this folder.
2. Run `pip install -r requirements.txt`.
3. Run `python demo_app.py`.
4. Visit `http://127.0.0.1:5000` and select Alice. Open **My Tickets**, transfer ticket 1 to `bob@example.com`.
5. Return to `/`, select Bob and open **Notifications** and **My Tickets**.

**The demo login route is insecure by design and must NOT be copied into your real app.** The demo also uses a development-only secret; configure a random secret in production. Do not deploy Flask debug mode.

## Integrating with your existing Flask app
This is an adaptable starter, NOT a drop-in patch for an unknown schema.

1. Copy `ticket_transfer.py` next to your existing `app.py`.
2. Copy the three feature templates to `templates/`.
3. Merge the **notification bell** and flash-message sections of the included `base.html` into your existing `base.html` / `header.html` instead of replacing your layout. If your templates extend another file, change their `{% extends 'base.html' %}` line.
4. Copy `static/ticket_transfer.css` to your app's `static/` folder and link it in your existing layout.
5. Install `Flask-WTF` and set up CSRF protection on the Flask app:

```python
from flask_wtf.csrf import CSRFProtect
from ticket_transfer import transfer_bp, init_transfer_tables
CSRFProtect(app)
app.register_blueprint(transfer_bp)
# Set app.config['DATABASE'] to the SQLite file your app already uses.
# After users and tickets tables exist, run once inside app.app_context():
init_transfer_tables()
```

6. Adjust SQL in `ticket_transfer.py` to match your actual schema. This starter expects:

- `users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL)`
- `tickets(id INTEGER PRIMARY KEY, owner_id INTEGER, event_name TEXT, status TEXT)`
- `status='active'` for transferable tickets
- login stores `session['user_id']`

If your existing bookings are stored in a `bookings` table, update the SQL to transfer **one individual ticket** rather than an entire multi-ticket booking. Keep event capacity unchanged and preserve the ticket's unique ID / QR code so it cannot be redeemed twice. If your app uses SQLAlchemy or MySQL, rewrite the database layer accordingly.

7. **Do not run `demo_app.py` as your production app.** The demo database is separate and is not your real bookings database.

## Security notes
- Transfer is atomic (`BEGIN IMMEDIATE`) and checks current ownership, active status and authenticated session.
- All transfer forms use Flask-WTF CSRF tokens.
- Notification reads are scoped to the logged-in user.
- Audit records capture sender, recipient and UTC timestamp.
- In production, consider confirmation/acceptance, transfer expiry, rate limits, notifications without exposing account existence, and policies for already-used, refunded, cancelled or checked-in tickets.
- Test direct URL access, CSRF rejection, double-transfer attempts, invalid recipient, self-transfer, and ownership changes.
