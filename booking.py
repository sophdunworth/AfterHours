"""SQLite operations for checkout, transfer and admission."""
import re
import secrets
import time
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from security import InputError, SecurityError, digest, manages_event

HOLD_SECONDS = 300
TRANSFER_SECONDS = 86400
DUBLIN = ZoneInfo('Europe/Dublin')
OCCUPANCY = """
    (SELECT COALESCE(SUM(quantity),0) FROM bookings
       WHERE event_id=e.id AND status='confirmed')
    + (SELECT COALESCE(SUM(quantity),0) FROM holds
       WHERE event_id=e.id AND state='active' AND expires>?)
"""
# Explicit lifecycle definitions. Legacy v0 bookings are confirmed by default.
HOLD_TRANSITIONS = {'active': frozenset({'confirmed', 'cancelled', 'expired'}),
                    'confirmed': frozenset(), 'cancelled': frozenset(), 'expired': frozenset()}
BOOKING_TRANSITIONS = {'confirmed': frozenset({'cancelled'}), 'cancelled': frozenset()}
TRANSFER_TRANSITIONS = {'pending': frozenset({'accepted', 'cancelled', 'expired'}),
                        'accepted': frozenset(), 'cancelled': frozenset(), 'expired': frozenset()}
CHECKIN_TRANSITIONS = {0: frozenset({1}), 1: frozenset()}


def transition(c, table, record_id, current, target, *, extra_where='', params=()):
    """Compare-and-swap a lifecycle state. Caller owns an IMMEDIATE transaction."""
    spec = {'holds': ('state', HOLD_TRANSITIONS),
            'bookings': ('status', BOOKING_TRANSITIONS),
            'transfers': ('state', TRANSFER_TRANSITIONS),
            'checkin': ('checked_in', CHECKIN_TRANSITIONS)}
    if table not in spec:
        raise ValueError('Unsupported lifecycle table')
    _, allowed = spec[table]
    if target not in allowed.get(current, frozenset()):
        raise SecurityError('Invalid or repeated state transition.', 409)
    # Identifiers come exclusively from the fixed mapping above. Never accept SQL fragments
    # from request data; only the pre-approved ownership condition is supported.
    if extra_where not in ('', ' AND checked_in=0', ' AND user_id=? AND checked_in=0'):
        raise ValueError('Unsupported transition condition')
    if extra_where and (table != 'bookings' or len(params) != (1 if 'user_id=?' in extra_where else 0)):
        raise ValueError('Invalid ownership condition parameters')
    if not extra_where and params:
        raise ValueError('Unexpected transition parameters')
    queries = {
        ('holds', ''): 'UPDATE holds SET state=? WHERE id=? AND state=?',
        ('bookings', ''): 'UPDATE bookings SET status=? WHERE id=? AND status=?',
        ('transfers', ''): 'UPDATE transfers SET state=? WHERE id=? AND state=?',
        ('checkin', ''): 'UPDATE bookings SET checked_in=? WHERE id=? AND checked_in=?',
        ('bookings', ' AND checked_in=0'):
            'UPDATE bookings SET status=? WHERE id=? AND status=? AND checked_in=0',
        ('bookings', ' AND user_id=? AND checked_in=0'):
            'UPDATE bookings SET status=? WHERE id=? AND status=? AND user_id=? AND checked_in=0',
    }
    sql = queries[(table, extra_where)]
    if c.execute(sql, (target, record_id, current, *params)).rowcount != 1:
        raise SecurityError('State changed during the operation.', 409)


PENDING = """
    EXISTS (SELECT 1 FROM transfers t WHERE t.booking_id=b.id
            AND t.state='pending' AND t.expires>?)
"""


def migrate(c):
    c.execute('BEGIN IMMEDIATE')
    if 'unit_price' not in {row['name'] for row in c.execute('PRAGMA table_info(bookings)')}:
        c.execute('ALTER TABLE bookings ADD COLUMN unit_price INTEGER CHECK(unit_price >= 0)')
        c.execute('UPDATE bookings SET unit_price=(SELECT price FROM events WHERE id=bookings.event_id)')
    # v0 databases may predate explicit lifecycle columns. Add them in place.
    booking_columns = {row['name'] for row in c.execute('PRAGMA table_info(bookings)')}
    if 'status' not in booking_columns:
        c.execute("ALTER TABLE bookings ADD COLUMN status TEXT NOT NULL DEFAULT 'confirmed'")
    if 'checked_in' not in booking_columns:
        c.execute('ALTER TABLE bookings ADD COLUMN checked_in INTEGER NOT NULL DEFAULT 0')
    # Preserve historical rows; normalize only missing lifecycle values.
    c.execute("UPDATE bookings SET status='confirmed' WHERE status IS NULL OR status=''")
    c.execute('UPDATE bookings SET checked_in=0 WHERE checked_in IS NULL')
    bad = c.execute("SELECT id FROM bookings WHERE status NOT IN ('confirmed','cancelled') OR checked_in NOT IN (0,1) LIMIT 1").fetchone()
    if bad:
        raise ValueError(f'Unsupported legacy booking state on booking {bad[0]}; migration aborted without deleting records')
    c.execute("""
        CREATE TABLE IF NOT EXISTS holds(
            id TEXT PRIMARY KEY NOT NULL,
            user_id INTEGER NOT NULL REFERENCES users(id),
            event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 6),
            unit_price INTEGER NOT NULL CHECK(unit_price >= 0),
            expires INTEGER NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('active','confirmed','cancelled','expired')),
            booking_id INTEGER UNIQUE REFERENCES bookings(id),
            CHECK ((state='confirmed') = (booking_id IS NOT NULL))
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS transfers(
            id INTEGER PRIMARY KEY,
            booking_id INTEGER NOT NULL REFERENCES bookings(id),
            sender_id INTEGER NOT NULL REFERENCES users(id),
            recipient_id INTEGER NOT NULL REFERENCES users(id),
            code_hash TEXT NOT NULL UNIQUE,
            expires INTEGER NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('pending','accepted','cancelled','expired')),
            CHECK(sender_id != recipient_id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS checkout_idempotency(
            user_id INTEGER NOT NULL REFERENCES users(id),
            operation TEXT NOT NULL CHECK(operation='confirm_hold'),
            request_key TEXT NOT NULL,
            hold_id TEXT NOT NULL,
            booking_id INTEGER NOT NULL REFERENCES bookings(id),
            PRIMARY KEY(user_id,operation,request_key),
            UNIQUE(hold_id)
        )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS holds_event ON holds(event_id,state,expires)")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS hold_per_user ON holds(user_id) WHERE state='active'")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_pending_transfer ON transfers(booking_id) WHERE state='pending'")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_accepted_transfer ON transfers(booking_id) WHERE state='accepted'")
    c.execute("CREATE INDEX IF NOT EXISTS bookings_event_status ON bookings(event_id,status)")
    c.execute("CREATE INDEX IF NOT EXISTS booking_state_checkin ON bookings(status,checked_in)")

    # Triggers protect state invariants even when a future route forgets a check.
    # They do not rewrite or delete legacy records.
    triggers = """
        CREATE TRIGGER IF NOT EXISTS guard_hold_state
        BEFORE UPDATE OF state ON holds
        WHEN NEW.state != OLD.state AND NOT (
            OLD.state='active' AND NEW.state IN ('confirmed','cancelled','expired'))
        BEGIN SELECT RAISE(ABORT,'Invalid hold state transition'); END;

        CREATE TRIGGER IF NOT EXISTS guard_booking_state
        BEFORE UPDATE OF status ON bookings
        WHEN NEW.status != OLD.status AND NOT (
            OLD.status='confirmed' AND NEW.status='cancelled')
        BEGIN SELECT RAISE(ABORT,'Invalid booking state transition'); END;

        CREATE TRIGGER IF NOT EXISTS guard_transfer_state
        BEFORE UPDATE OF state ON transfers
        WHEN NEW.state != OLD.state AND NOT (
            OLD.state='pending' AND NEW.state IN ('accepted','cancelled','expired'))
        BEGIN SELECT RAISE(ABORT,'Invalid transfer state transition'); END;

        CREATE TRIGGER IF NOT EXISTS guard_checkin_state
        BEFORE UPDATE OF checked_in ON bookings
        WHEN NEW.checked_in != OLD.checked_in AND NOT (
            OLD.checked_in=0 AND NEW.checked_in=1 AND OLD.status='confirmed')
        BEGIN SELECT RAISE(ABORT,'Invalid check-in state transition'); END;

        CREATE TRIGGER IF NOT EXISTS guard_event_state
        BEFORE UPDATE OF status ON events
        WHEN NEW.status != OLD.status AND NOT (
            OLD.status='draft' AND NEW.status IN ('published','cancelled')
            OR OLD.status='published' AND NEW.status='cancelled')
        BEGIN SELECT RAISE(ABORT,'Invalid event state transition'); END;
    """
    for statement in triggers.split("END;"):
        if statement.strip():
            c.execute(statement.strip() + "END;")

    c.execute("CREATE INDEX IF NOT EXISTS transfer_sender ON transfers(sender_id,id)")
    c.execute("CREATE INDEX IF NOT EXISTS transfer_recipient ON transfers(recipient_id,id)")
    c.commit()


def fields(data, *allowed):
    if not isinstance(data, dict) or set(data) != set(allowed):
        raise InputError('Check the submitted fields.')


def integer(value, minimum=1, maximum=2**53-1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise InputError(f'Enter a whole number between {minimum} and {maximum}.')
    return value


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[1-9][0-9]{0,15}', value):
        raise InputError('Invalid record identifier.')
    return integer(int(value))


def text(value, maximum):
    if (not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum
            or any(ord(ch) < 32 and ch not in '\n\t' or 0xD800 <= ord(ch) <= 0xDFFF for ch in value)):
        raise InputError(f'Enter text of up to {maximum} characters.')
    return value.strip()


def valid_email(value):
    """A conservative account-email format; no whitespace or control characters."""
    return (isinstance(value, str) and 3 <= len(value) <= 254
            and re.fullmatch(r'[^\s@\x00-\x1f\x7f]+@[^\s@\x00-\x1f\x7f]+', value) is not None
            and all(len(part) <= 63 for part in value.rsplit('@', 1)[-1].split('.')))


def event_start(value):
    dt = datetime.fromisoformat(value)
    return int(dt.replace(tzinfo=DUBLIN).timestamp()) if dt.tzinfo is None else int(dt.timestamp())


def event_values(data):
    fields(data, 'title', 'category', 'date', 'venue', 'price', 'capacity',
           'description', 'image', 'status')
    title, venue, description = (text(data[key], limit) for key, limit in
                                 [('title', 120), ('venue', 160), ('description', 4000)])
    category, status = data['category'], data['status']
    if (not isinstance(category, str) or not isinstance(status, str)
            or category not in ('music', 'cinema', 'comedy', 'social', 'arts')
            or status not in ('draft', 'published', 'cancelled')):
        raise InputError('Choose a valid event category and status.')
    date, image, price = data['date'], data['image'], data['price']
    if not isinstance(date, str) or not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}', date):
        raise InputError('Enter a valid event date and time.')
    try:
        start = event_start(date)
    except ValueError:
        raise InputError('Enter a valid event date and time.') from None
    if datetime.fromtimestamp(start, DUBLIN).strftime('%Y-%m-%dT%H:%M') != date:
        raise InputError('Choose a time that exists in Dublin on that date.')
    if not isinstance(image, str) or not re.fullmatch(r'photo-[A-Za-z0-9-]{1,80}', image):
        raise InputError('Choose a valid cover photo.')
    if not isinstance(price, str) or not re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,2})?', price):
        raise InputError('Enter a price from €0 to €99,999.99 with up to two decimal places.')
    return (title, category, date, venue, int(Decimal(price) * 100),
            integer(data['capacity'], 1, 100000), description, image, status)


def hold_details(c, uid, event_id, now):
    row = c.execute("""
        SELECT id,quantity,unit_price,expires,booking_id FROM holds
        WHERE user_id=? AND event_id=? AND state='active' AND expires>?
    """, (uid, event_id, now)).fetchone()
    other = c.execute("""
        SELECT event_id FROM holds WHERE user_id=? AND event_id!=? AND state='active' AND expires>?
    """, (uid, event_id, now)).fetchone()
    event = c.execute("""SELECT e.*, (SELECT COALESCE(SUM(quantity),0) FROM bookings
       WHERE event_id=e.id AND status='confirmed')
    + (SELECT COALESCE(SUM(quantity),0) FROM holds
       WHERE event_id=e.id AND state='active' AND expires>?)  AS reserved FROM events e WHERE e.id=?""",
                      (now, event_id)).fetchone()
    if not event or event['status'] != 'published':
        raise SecurityError('Event unavailable.', 404)
    previous = c.execute("""
        SELECT h.booking_id FROM holds h JOIN bookings b ON b.id=h.booking_id
        WHERE h.user_id=? AND h.event_id=? AND b.user_id=? ORDER BY b.id DESC LIMIT 1
    """, (uid, event_id, uid)).fetchone()
    return {
        'hold': dict(row) if row else None, 'server_time': now,
        'other_event': other['event_id'] if other else None,
        'available': max(0, event['capacity'] - event['reserved']) if now < event_start(event['date']) else 0,
        'price': event['price'], 'last_booking': previous['booking_id'] if previous else None,
    }


def reserve(c, uid, data, now):
    fields(data, 'event_id', 'quantity')
    event_id, quantity = integer(data['event_id']), integer(data['quantity'], 1, 6)
    details = hold_details(c, uid, event_id, now)
    if details['hold']:
        if quantity != details['hold']['quantity']:
            raise SecurityError('Release the current hold before changing quantity.', 409)
        return details
    c.execute("UPDATE holds SET state='expired' WHERE state='active' AND expires<=?", (now,))
    if c.execute("SELECT 1 FROM holds WHERE user_id=? AND state='active'", (uid,)).fetchone():
        raise SecurityError('You already have a hold for another event.', 409)
    if details['available'] < quantity:
        raise SecurityError('There are not enough places available.', 409)
    event = c.execute('SELECT date FROM events WHERE id=?', (event_id,)).fetchone()
    expires = min(now + HOLD_SECONDS, event_start(event['date']))
    c.execute("""
        INSERT INTO holds VALUES (?,?,?,?,?,?,'active',NULL)
    """, (secrets.token_urlsafe(24), uid, event_id, quantity, details['price'], expires))
    return hold_details(c, uid, event_id, now)


def change_hold(c, uid, hold_id, action, now, idempotency_key=None):
    # Called inside BEGIN IMMEDIATE; the idempotency record and booking commit together.
    if action == 'confirm' and idempotency_key is not None:
        if (not isinstance(idempotency_key, str)
                or not re.fullmatch(r'[A-Za-z0-9_-]{16,128}', idempotency_key)):
            raise InputError('Invalid idempotency key.')
        previous = c.execute("""
            SELECT hold_id, booking_id FROM checkout_idempotency
            WHERE user_id=? AND operation='confirm_hold' AND request_key=?
        """, (uid, idempotency_key)).fetchone()
        if previous:
            if previous['hold_id'] != hold_id:
                raise SecurityError('Idempotency key already used for a different checkout.', 409)
            return {'id': previous['booking_id']}, 200

    row = c.execute("""
        SELECT h.*, e.status AS event_status, e.date AS event_date FROM holds h JOIN events e ON e.id=h.event_id
        WHERE h.id=? AND h.user_id=?
    """, (hold_id, uid)).fetchone()
    if not row:
        raise PermissionError('Hold unavailable.')
    if action == 'confirm' and row['state'] == 'confirmed':
        # The hold itself is an immutable purchase identifier, including for older clients.
        # A different key must not claim the same completed purchase.
        if idempotency_key is not None:
            recorded = c.execute('SELECT request_key FROM checkout_idempotency WHERE hold_id=?',
                                 (hold_id,)).fetchone()
            if recorded and recorded['request_key'] != idempotency_key:
                raise SecurityError('Checkout was already confirmed with another key.', 409)
            if not recorded:
                c.execute("""INSERT INTO checkout_idempotency
                    (user_id,operation,request_key,hold_id,booking_id)
                    VALUES (?,'confirm_hold',?,?,?)""",
                    (uid, idempotency_key, hold_id, row['booking_id']))
        return {'id': row['booking_id']}, 200
    if action == 'cancel' and row['state'] in ('cancelled', 'expired'):
        return {'ok': True}, 200
    if action == 'cancel' and row['state'] == 'active' and row['expires'] <= now:
        transition(c, 'holds', hold_id, 'active', 'expired')
        return {'ok': True}, 200
    if (row['state'] != 'active' or row['expires'] <= now
            or row['event_status'] != 'published' or now >= event_start(row['event_date'])):
        raise SecurityError('This hold is no longer available.', 409)
    if action == 'cancel':
        transition(c, 'holds', hold_id, 'active', 'cancelled')
        return {'ok': True}, 200
    booking_id = c.execute("""
        INSERT INTO bookings(user_id,event_id,quantity,token,created,unit_price)
        VALUES (?,?,?,?,?,?)
    """, (uid, row['event_id'], row['quantity'], secrets.token_urlsafe(24),
          datetime.now(timezone.utc).isoformat(), row['unit_price'])).lastrowid
    updated = c.execute("""
        UPDATE holds SET state='confirmed', booking_id=?
        WHERE id=? AND user_id=? AND state='active' AND expires>?
    """, (booking_id, hold_id, uid, now)).rowcount
    if updated != 1:
        raise SecurityError('This hold is no longer available.', 409)
    if idempotency_key is not None:
        c.execute("""INSERT INTO checkout_idempotency
            (user_id,operation,request_key,hold_id,booking_id)
            VALUES (?,'confirm_hold',?,?,?)""",
            (uid, idempotency_key, hold_id, booking_id))
    return {'id': booking_id}, 201


def start_transfer(c, uid, booking_id, data, now):
    fields(data, 'email')
    email = text(data['email'], 254).lower()
    if not valid_email(email):
        raise InputError('Enter the recipient’s account email address.')
    row = c.execute("""
        SELECT b.status,b.checked_in,e.date,e.status AS event_status
          FROM bookings b JOIN events e ON e.id=b.event_id WHERE b.id=? AND b.user_id=?
    """, (booking_id, uid)).fetchone()
    if not row:
        raise PermissionError('Booking unavailable.')
    if (row['status'] != 'confirmed' or row['checked_in'] or row['event_status'] != 'published'
            or now >= event_start(row['date'])):
        raise SecurityError('This booking cannot be transferred.', 409)
    c.execute("UPDATE transfers SET state='expired' WHERE booking_id=? AND state='pending' AND expires<=?",
              (booking_id, now))
    if c.execute("SELECT 1 FROM transfers WHERE booking_id=? AND state IN ('pending','accepted')",
                 (booking_id,)).fetchone():
        raise SecurityError('This booking already has a pending or completed transfer.', 409)
    recipient = c.execute('SELECT id FROM users WHERE email=? AND id!=?', (email, uid)).fetchone()
    if not recipient:
        raise InputError('Choose another registered account.')
    code = secrets.token_urlsafe(24)
    transfer_id = c.execute("""
        INSERT INTO transfers(booking_id,sender_id,recipient_id,code_hash,expires,state)
        VALUES (?,?,?,?,?,'pending')
    """, (booking_id, uid, recipient['id'], digest(code),
          min(now + TRANSFER_SECONDS, event_start(row['date'])))).lastrowid
    return {'id': transfer_id, 'code': code}


def transfer_list(c, uid, now):
    return [dict(row) for row in c.execute("""
        SELECT t.id,t.booking_id,b.quantity,e.title,t.expires,
               CASE WHEN t.sender_id=? THEN 'sent' ELSE 'received' END AS direction,
               CASE WHEN t.state='pending' AND t.expires<=? THEN 'expired' ELSE t.state END AS state
        FROM transfers t JOIN bookings b ON b.id=t.booking_id JOIN events e ON e.id=b.event_id
        WHERE t.sender_id=? OR t.recipient_id=? ORDER BY t.id DESC
    """, (uid, now, uid, uid))]


def change_transfer(c, uid, transfer_id, action, data, now):
    if action == 'cancel':
        fields(data)
        if not c.execute("""
            UPDATE transfers SET state='cancelled'
            WHERE id=? AND sender_id=? AND state='pending' AND expires>?
        """, (transfer_id, uid, now)).rowcount:
            raise SecurityError('This transfer is no longer available.', 409)
        return {'ok': True}
    fields(data, 'code')
    code = data['code']
    if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32}', code):
        raise InputError('Enter the full transfer code.')
    row = c.execute("""
        SELECT t.booking_id,t.sender_id,e.date FROM transfers t
        JOIN bookings b ON b.id=t.booking_id JOIN events e ON e.id=b.event_id
        WHERE t.id=? AND t.recipient_id=? AND t.code_hash=? AND t.state='pending' AND t.expires>?
          AND b.user_id=t.sender_id AND b.status='confirmed' AND b.checked_in=0 AND e.status='published'
    """, (transfer_id, uid, digest(code), now)).fetchone()
    if not row or now >= event_start(row['date']):
        raise SecurityError('This transfer is no longer available or the code is incorrect.', 409)
    # The API begins an IMMEDIATE transaction before calling this function.
    # Both conditional updates must commit or roll back together.
    moved = c.execute("""
        UPDATE bookings SET user_id=?, token=?
        WHERE id=? AND user_id=? AND status='confirmed' AND checked_in=0
    """, (uid, secrets.token_urlsafe(24), row['booking_id'], row['sender_id'])).rowcount
    if moved != 1:
        raise SecurityError('This booking is no longer transferable.', 409)
    accepted = c.execute("""
        UPDATE transfers SET state='accepted'
        WHERE id=? AND recipient_id=? AND state='pending' AND expires>?
    """, (transfer_id, uid, now)).rowcount
    if accepted != 1:
        raise SecurityError('This transfer is no longer available.', 409)
    return {'id': row['booking_id']}


def checkin(c, user, data, now):
    fields(data, 'token')
    token = data['token']
    if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{24,32}', token.strip()):
        raise InputError('Enter the full ticket reference.')
    row = c.execute("""
        SELECT b.id,b.quantity,b.status,b.checked_in,e.host_id,e.date,e.status AS event_status,
    EXISTS (SELECT 1 FROM transfers t WHERE t.booking_id=b.id
    AND t.state='pending' AND t.expires>?)
    
        AS pending FROM bookings b JOIN events e ON e.id=b.event_id WHERE b.token=?
    """, (now, token.strip())).fetchone()
    if not row or not manages_event(user, row['host_id']):
        raise PermissionError('Ticket was not found for your events.')
    if row['status'] != 'confirmed' or row['event_status'] != 'published' or now >= event_start(row['date']) + 86400:
        raise SecurityError('This ticket is unavailable for admission.', 409)
    if row['pending'] or not c.execute("""
        UPDATE bookings SET checked_in=1 WHERE id=? AND status='confirmed' AND checked_in=0
    """, (row['id'],)).rowcount:
        raise SecurityError('This ticket is already used or has a pending transfer.', 409)
    return row
