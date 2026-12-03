#!/usr/bin/env python3
"""After Hours v2 coursework application."""
import argparse, getpass, hashlib, hmac, json, os, re, secrets, sqlite3, ssl, threading, time
from datetime import datetime, timedelta
from http import cookies
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import quote, urlparse

import booking
import pyotp
from config import validate_startup
from cryptography.fernet import InvalidToken

from security import (
    SESSIONS, InputError, SecurityError, audit, check_password, create_session, csrf_valid,
    digest, invalidate_user, manages_event, mfa_cipher, rate_limit, require_user,
)
ROOT = Path(__file__).parent
DB = ROOT / 'data' / 'after-hours.sqlite3'
LOCK = threading.RLock()

def connect():
    c = sqlite3.connect(DB, timeout=5.0)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    c.execute('PRAGMA busy_timeout=5000')
    return c

def password_hash(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.scrypt(p.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()

def verify(p, stored):
    return hmac.compare_digest(password_hash(p, stored.split(':')[0]), stored)

DUMMY_PASSWORD = password_hash(secrets.token_urlsafe(32))
COOKIE_SECURE = os.environ.get('AH_LOCAL_HTTP') != '1'
DEMO_ACCOUNTS = os.environ.get('AH_DEMO_ACCOUNTS') == '1'
DEMO_EMAILS = {'guest@afterhours.local', 'host@afterhours.local', 'admin@afterhours.local'}
DEMO_PASSWORD = os.environ.get("AH_DEMO_PASSWORD")

if not DEMO_PASSWORD:
    raise RuntimeError("AH_DEMO_PASSWORD environment variable is required.")


def init_security(c):
    c.executescript("""
        CREATE TABLE IF NOT EXISTS admin_mfa (
            user_id INTEGER PRIMARY KEY REFERENCES users(id),
            secret BLOB NOT NULL,
            last_step INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS admin_recovery (
            user_id INTEGER NOT NULL REFERENCES users(id),
            code_hash TEXT NOT NULL,
            PRIMARY KEY (user_id, code_hash)
        );
        CREATE TABLE IF NOT EXISTS admin_enrollment (
            user_id INTEGER PRIMARY KEY REFERENCES users(id),
            code_hash TEXT NOT NULL,
            expires INTEGER NOT NULL
        );
    """)


def init():
    DB.parent.mkdir(exist_ok=True)
    with connect() as c:
        c.executescript("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'guest');\nCREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,host_id INTEGER REFERENCES users(id),title TEXT NOT NULL,category TEXT NOT NULL,date TEXT NOT NULL,venue TEXT NOT NULL,price INTEGER NOT NULL,capacity INTEGER NOT NULL,description TEXT NOT NULL,image TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'published');\nCREATE TABLE IF NOT EXISTS saves(user_id INTEGER REFERENCES users(id),event_id INTEGER REFERENCES events(id) ON DELETE CASCADE,PRIMARY KEY(user_id,event_id));\nCREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),event_id INTEGER REFERENCES events(id),quantity INTEGER NOT NULL,token TEXT UNIQUE NOT NULL,status TEXT NOT NULL DEFAULT 'confirmed',created TEXT NOT NULL,checked_in INTEGER NOT NULL DEFAULT 0);")
        init_security(c)
        booking.migrate(c)
        if DEMO_ACCOUNTS and not c.execute('SELECT id FROM users LIMIT 1').fetchone():
            for name, email, role in [('Alex Reader', 'guest@afterhours.local', 'guest'), ('Jamie Host', 'host@afterhours.local', 'host'), ('Morgan Admin', 'admin@afterhours.local', 'admin')]:
                c.execute('INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)', (name, email, password_hash(DEMO_PASSWORD), role))
            rows = [('Velvet Sessions', 'music', '2026-11-06T20:00', 'The Red Room, Dublin', 1800, 60, 'Low lights, soulful voices and a room small enough to feel every note. Join our fictional house band for an intimate evening of neo-soul.', 'photo-1516280440614-37939bbacd81'), ('Cinema After Sundown', 'cinema', '2026-11-07T19:30', 'The Winter Garden, Dublin', 1400, 45, 'A little movie magic after dark. Settle in for a cosy independent film screening with blankets and something warm to sip.', 'photo-1478720568477-152d9b164e26'), ('Bad Decisions, Good Comedy', 'comedy', '2026-11-07T21:00', 'The Cherry Lounge, Dublin', 1200, 80, 'A small stage, big laughs and absolutely no promise of an early night. Meet a fictional line-up of new comedy voices.', 'photo-1516450360452-9312f5e86fc7'), ('One More Song', 'music', '2026-11-13T22:00', 'Studio Nine, Dublin', 2200, 120, 'An all-vinyl evening of disco, soul and dance-floor favourites. Bring your friends and your most questionable dance moves.', 'photo-1514525253161-7a46d19cd819'), ('Sunday Slowdown', 'social', '2026-11-15T17:00', 'The Listening Room, Dublin', 800, 30, 'Board games, good conversation and a gently spinning record. A relaxed evening for making plans and meeting new people.', 'photo-1511795409834-ef04bbd61622'), ('Poetry & Pinot', 'arts', '2026-11-20T19:00', 'The Little Parlour, Dublin', 1000, 35, 'An open-mic celebration of stories, spoken word and small brave performances. Listening is just as welcome as taking the mic.', 'photo-1516280440614-37939bbacd81')]
            demo_start = datetime.now(booking.DUBLIN).replace(hour=20, minute=0, second=0, microsecond=0)
            rows = [(row[0], row[1], (demo_start + timedelta(days=i + 7)).strftime('%Y-%m-%dT%H:%M'), *row[3:])
                    for i, row in enumerate(rows)]
            c.executemany('INSERT INTO events(host_id,title,category,date,venue,price,capacity,description,image) VALUES(2,?,?,?,?,?,?,?,?)', rows)

class App(BaseHTTPRequestHandler):

    timeout = 10

    def log_message(self, *args):
        pass

    def security_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        if getattr(self.server, 'tls_context', None) is not None:
            self.send_header('Strict-Transport-Security', 'max-age=300')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Permissions-Policy', 'camera=(), microphone=(), geolocation=()')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; script-src 'self'; connect-src 'self'; "
                         "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                         "font-src https://fonts.gstatic.com; img-src 'self' https://images.unsplash.com; "
                         "base-uri 'none'; object-src 'none'; form-action 'self'; frame-ancestors 'none'; upgrade-insecure-requests" if COOKIE_SECURE else
                         "default-src 'none'; script-src 'self'; connect-src 'self'; "
                         "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                         "font-src https://fonts.gstatic.com; img-src 'self' https://images.unsplash.com; "
                         "base-uri 'none'; object-src 'none'; form-action 'self'; frame-ancestors 'none'")

    def reply(self, value, status=200, headers=None):
        raw = json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.security_headers()
        self.send_header('Content-Length', str(len(raw)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def body(self):
        raw_length = self.headers.get('Content-Length', '0')
        if not re.fullmatch(r'[0-9]{1,7}', raw_length):
            raise InputError('Invalid request length.')
        length = int(raw_length)
        if not 0 <= length <= 100000:
            raise InputError('Request is too large.')
        if length and self.headers.get_content_type() != 'application/json':
            raise SecurityError('Send a JSON request body.', 415)
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise InputError('Incomplete request body.')
        def unique_pairs(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise InputError('Duplicate JSON fields are not allowed.')
                result[key] = value
            return result

        def reject_constant(value):
            raise InputError('Non-finite JSON numbers are not allowed.')

        try:
            data = json.loads(raw.decode('utf-8') or '{}',
                              object_pairs_hook=unique_pairs, parse_constant=reject_constant)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise InputError('Invalid JSON request body.') from None
        if not isinstance(data, dict):
            raise InputError('Expected a JSON object.')
        return data

    def current_session(self):
        jar = cookies.SimpleCookie()
        try:
            jar.load(self.headers.get('Cookie', ''))
        except cookies.CookieError:
            return None, None
        cookie = jar.get('ah_session')
        if not cookie or not re.fullmatch(r'[A-Za-z0-9_-]{43}', cookie.value):
            return None, None
        key = digest(cookie.value)
        session = SESSIONS.get(key)
        if session and session.expired(time.monotonic()):
            del SESSIONS[key]
            audit('session_expired', 'success', session.user_id)
            return None, None
        return key, session

    def cookie(self, token=None):
        token = token if token is not None else ''
        value = f'ah_session={token}; HttpOnly; SameSite=Lax; Path=/'
        if COOKIE_SECURE:
            value += '; Secure'
        if not token:
            value += '; Max-Age=0'
        return {'Set-Cookie': value}

    def require_csrf(self, session, public=False):
        provided = self.headers.get('X-CSRF-Token', '')
        expected = session.csrf if session else 'anonymous' if public else ''
        if not expected or not csrf_valid(provided, expected):
            audit('csrf', 'denied', session.user_id if session else None)
            raise SecurityError('Your session has changed. Reload the page and try again.', 403)

    def start_session(self, old_key, uid, role, stage):
        SESSIONS.pop(old_key, None)
        token, state = create_session(uid, role, stage)
        return {'csrf': state.csrf, 'stage': stage}, self.cookie(token)

    def signup(self, data):
        # Admit requests under the lock, then release it during the external lookup.
        with LOCK:
            _, session = self.current_session()
            self.require_csrf(session, public=True)
            if session and session.stage != 'full':
                raise PermissionError('Complete administrator MFA to continue.')
            rate_limit('registration', [('address', self.client_address[0], 10)])
        email, password = credentials(data)
        name = data.get('name', '')
        role = data.get('role', 'guest')
        if not isinstance(role, str) or role not in ('guest', 'host') or set(data) - {'email', 'password', 'name', 'role'}:
            raise InputError('Choose a guest or host account.')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            raise InputError('Enter a name of up to 100 characters.')
        if not booking.valid_email(email) or len(password) < 8:
            raise InputError('Enter a valid email and a password of at least 8 characters.')
        check_password(password)
        stored = password_hash(password)
        with LOCK, connect() as c:
            key, current = self.current_session()
            self.require_csrf(current, public=True)
            if current and current.stage != 'full':
                raise PermissionError('Complete administrator MFA to continue.')
            uid = c.execute(
                'INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)',
                (name.strip(), email, stored, role),
            ).lastrowid
            response, headers = self.start_session(key, uid, role, 'full')
            try:
                c.commit()
            except sqlite3.Error:
                invalidate_user(uid)
                raise
            audit('registration', 'success', uid)
        return self.reply(response, 201, headers)

    def admin_mfa(self, c, route, data, key, session):
        uid = session.user_id
        rate_limit('admin_mfa', [('account', uid, 8), ('address', self.client_address[0], 30)], uid)
        record = c.execute('SELECT * FROM admin_mfa WHERE user_id=?', (uid,)).fetchone()
        if route == '/api/mfa/enroll' and session.stage == 'enroll' and not record:
            return self.enroll_mfa(c, uid, key, data)
        # Verification and recovery accept only a code; enrollment additionally
        # requires an operator approval, TOTP secret and recovery-code hashes.
        booking.fields(data, 'code')
        pin = data.get('code', '')
        if route not in ('/api/mfa/verify', '/api/mfa/recover') or session.stage != 'verify' or not record:
            raise PermissionError('This MFA action is unavailable.')
        if route == '/api/mfa/recover':
            used = c.execute('DELETE FROM admin_recovery WHERE user_id=? AND code_hash=?',
                             (uid, digest(pin) if isinstance(pin, str) else '')).rowcount
            if used:
                c.execute('DELETE FROM admin_recovery WHERE user_id=?', (uid,))
                c.execute('DELETE FROM admin_mfa WHERE user_id=?', (uid,))
                c.commit()
                invalidate_user(uid)
                audit('mfa_recovery', 'success', uid)
                return self.reply({'stage': 'recovered'}, headers=self.cookie())
        else:
            try:
                secret = mfa_cipher().decrypt(record['secret']).decode()
            except InvalidToken:
                audit('mfa_decrypt', 'failed', uid)
                raise SecurityError('Administrator MFA is temporarily unavailable.', 503) from None
            step = totp_step(secret, pin)
            if step is not None:
                accepted = c.execute(
                    'UPDATE admin_mfa SET last_step=? WHERE user_id=? AND secret=? AND last_step<?',
                    (step, uid, record['secret'], step),
                ).rowcount
                if accepted:
                    c.commit()
                    response, headers = self.start_session(key, uid, 'admin', 'full')
                    audit('mfa_verify', 'success', uid)
                    return self.reply(response, headers=headers)
        audit('mfa_challenge', 'failed', uid)
        raise SecurityError('The code was rejected.', 403)

    def enroll_mfa(self, c, uid, key, data):
        booking.fields(data, 'approval', 'secret', 'recovery_hashes', 'code')
        approval = data.get('approval')
        secret = data.get('secret')
        hashes = data.get('recovery_hashes')
        c.execute('BEGIN IMMEDIATE')
        record = c.execute('SELECT * FROM admin_enrollment WHERE user_id=?', (uid,)).fetchone()
        if (not record or record['expires'] <= time.time() or not isinstance(approval, str)
                or not hmac.compare_digest(record['code_hash'], digest(approval))):
            audit('mfa_enrollment', 'denied', uid)
            raise SecurityError('The enrollment approval was rejected.', 403)
        if (not isinstance(secret, str) or not re.fullmatch(r'[A-Z2-7]{32}', secret)
                or not isinstance(hashes, list) or len(hashes) != 8
                or any(not isinstance(item, str) or not re.fullmatch(r'[a-f0-9]{64}', item)
                       for item in hashes) or len(set(hashes)) != 8):
            raise InputError('Invalid MFA setup data.')
        step = totp_step(secret, data.get('code'))
        if step is None:
            audit('mfa_enrollment', 'failed', uid)
            raise SecurityError('The code was rejected.', 403)
        c.execute('INSERT INTO admin_mfa VALUES (?, ?, ?)',
                  (uid, mfa_cipher().encrypt(secret.encode()), step))
        c.executemany('INSERT INTO admin_recovery VALUES (?, ?)', [(uid, item) for item in hashes])
        c.execute('DELETE FROM admin_enrollment WHERE user_id=?', (uid,))
        c.commit()
        invalidate_user(uid)
        response, headers = self.start_session(key, uid, 'admin', 'full')
        audit('mfa_enrollment', 'success', uid)
        return self.reply(response, headers=headers)

    def do_GET(self):
        if self.path.startswith('/api/'):
            return self.api('GET')
        p = urlparse(self.path).path
        path = ROOT / 'static' / ('styles.css' if p == '/styles.css' else 'app.js' if p == '/app.js' else 'index.html')
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', 'text/css' if path.suffix == '.css' else 'text/javascript' if path.suffix == '.js' else 'text/html; charset=utf-8')
        self.security_headers()
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        self.api('POST')

    def do_PATCH(self):
        self.api('PATCH')

    def do_DELETE(self):
        self.api('DELETE')

    def api(self, method):
        actor = None
        try:
            p = urlparse(self.path).path
            if method in ('POST', 'PATCH') and self.headers.get('X-CSRF-Token'):
                data = self.body()
            else:
                data = {}
            if p == '/api/signup' and method == 'POST':
                return self.signup(data)
            with LOCK, connect() as c:
                key, session = self.current_session()
                account = c.execute('SELECT id,name,email,role FROM users WHERE id=?',
                                    (session.user_id,)).fetchone() if session else None
                actor = account['id'] if account else None
                user = account if session and session.stage == 'full' else None

                def require(roles=None):
                    require_user(user, roles)

                if method != 'GET':
                    self.require_csrf(session, public=p == '/api/login' and method == 'POST')
                if session and (account is None or account['role'] != session.role):
                    SESSIONS.pop(key, None)
                    audit('session_invalidated', 'account_changed', session.user_id)
                    if method != 'GET':
                        raise SecurityError('Please log in to continue.', 401, self.cookie())
                    session = user = None
                if session and session.stage != 'full':
                    if p == '/api/session' and method == 'GET':
                        return self.reply({'csrf': session.csrf, 'stage': session.stage})
                    if p == '/api/logout' and method == 'POST':
                        SESSIONS.pop(key, None)
                        audit('logout', 'success', actor)
                        return self.reply({'ok': True}, headers=self.cookie())
                    if (account['role'] == 'admin' and method == 'POST'
                            and p in ('/api/mfa/enroll', '/api/mfa/verify', '/api/mfa/recover')):
                        return self.admin_mfa(c, p, data, key, session)
                    if not (method == 'GET' and p in ('/api/me', '/api/events')):
                        raise PermissionError('Complete administrator MFA to continue.')
                elif session:
                    session.last_seen = time.monotonic()
                if p == '/api/session' and method == 'GET':
                    return self.reply({'csrf': session.csrf if session else 'anonymous',
                                       'stage': session.stage if session else None})
                if p == '/api/me' and method == 'GET':
                    return self.reply(dict(user) if user else None)
                if p == '/api/login' and method == 'POST':
                    booking.fields(data, 'email', 'password')
                    email, password = credentials(data)
                    rate_limit('login', [('account', digest(email), 10),
                                         ('address', self.client_address[0], 40)])
                    found = c.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
                    valid = verify(password, found['password'] if found else DUMMY_PASSWORD)
                    disabled_demo = not DEMO_ACCOUNTS and email in DEMO_EMAILS and password == DEMO_PASSWORD
                    if not found or not valid or disabled_demo:
                        audit('login', 'failed', found['id'] if found else None)
                        raise SecurityError('Email or password is incorrect.', 401)
                    stage = 'full'
                    if found['role'] == 'admin':
                        mfa_cipher()
                        enrolled = c.execute('SELECT 1 FROM admin_mfa WHERE user_id=?',
                                             (found['id'],)).fetchone()
                        stage = 'verify' if enrolled else 'enroll'
                    response, headers = self.start_session(key, found['id'], found['role'], stage)
                    audit('login', 'success' if stage == 'full' else 'mfa_pending', found['id'])
                    return self.reply(response, headers=headers)
                if p == '/api/logout' and method == 'POST':
                    require()
                    SESSIONS.pop(key, None)
                    audit('logout', 'success', actor)
                    return self.reply({'ok': True}, headers=self.cookie())
                now = int(time.time())
                if p == '/api/events' and method == 'GET':
                    rows = c.execute("""
                        SELECT e.*, u.name AS host,
                    (SELECT COALESCE(SUM(quantity),0) FROM bookings
                    WHERE event_id=e.id AND status='confirmed')
                    + (SELECT COALESCE(SUM(quantity),0) FROM holds
                    WHERE event_id=e.id AND state='active' AND expires>?)
                    
                        AS booked FROM events e JOIN users u ON e.host_id=u.id
                        WHERE e.status='published' ORDER BY date
                    """, (now,))
                    return self.reply([
                        dict(row, starts_at=booking.event_start(row['date']), available=max(0, row['capacity'] - row['booked'])
                             if now < booking.event_start(row['date']) else 0,
                             sales_closed=now >= booking.event_start(row['date']))
                        for row in rows
                    ])
                if p == '/api/saves' and method in ('GET', 'POST'):
                    require()
                    if method == 'GET':
                        return self.reply([r[0] for r in c.execute('SELECT event_id FROM saves WHERE user_id=?', (actor,))])
                    booking.fields(data, 'event_id')
                    eid = booking.integer(data['event_id'])
                    c.execute('BEGIN IMMEDIATE')
                    if not c.execute("SELECT 1 FROM events WHERE id=? AND status='published'", (eid,)).fetchone():
                        raise InputError('Event not found.')
                    old = c.execute('DELETE FROM saves WHERE user_id=? AND event_id=?', (actor, eid)).rowcount
                    if not old:
                        c.execute('INSERT INTO saves(user_id,event_id) VALUES(?,?)', (actor, eid))
                    c.commit()
                    return self.reply({'ok': True})
                match = re.fullmatch(r'/api/checkout/([0-9]+)', p)
                if match and method == 'GET':
                    require()
                    return self.reply(booking.hold_details(c, actor, booking.identifier(match[1]), now))
                if p == '/api/holds' and method == 'POST':
                    require()
                    rate_limit('hold_create', [('user', actor, 6), ('address', self.client_address[0], 30)], actor)
                    c.execute('BEGIN IMMEDIATE')
                    result = booking.reserve(c, actor, data, int(time.time()))
                    c.commit()
                    audit('hold_create', 'success', actor, data['event_id'])
                    return self.reply(result, 201)
                match = re.fullmatch(r'/api/holds/([A-Za-z0-9_-]{32})/(confirm|cancel)', p)
                if match and method == 'POST':
                    require()
                    if match[2] == 'confirm':
                        booking.fields(data, 'idempotency_key')
                        key = data['idempotency_key']
                    else:
                        booking.fields(data)
                        key = None
                    c.execute('BEGIN IMMEDIATE')
                    result, status = booking.change_hold(c, actor, match[1], match[2], int(time.time()), key)
                    c.commit()
                    audit('hold_' + match[2], 'success', actor, result.get('id'))
                    return self.reply(result, status)
                if p == '/api/transfers' and method == 'GET':
                    require()
                    return self.reply(booking.transfer_list(c, actor, now))
                match = re.fullmatch(r'/api/transfers/([0-9]+)/(accept|cancel)', p)
                if match and method == 'POST':
                    require()
                    transfer_id = booking.identifier(match[1])
                    rate_limit('transfer', [('user', actor, 12), ('address', self.client_address[0], 40)], actor)
                    c.execute('BEGIN IMMEDIATE')
                    try:
                        result = booking.change_transfer(c, actor, transfer_id, match[2], data, int(time.time()))
                    except (InputError, SecurityError):
                        audit('transfer_' + match[2], 'rejected', actor, transfer_id)
                        raise
                    c.commit()
                    audit('transfer_' + match[2], 'success', actor, transfer_id)
                    return self.reply(result)
                if p == '/api/bookings' and method == 'GET':
                    require()
                    return self.reply([dict(row, starts_at=booking.event_start(row['date'])) for row in c.execute("""
                        SELECT b.id,b.event_id,b.quantity,b.status,b.created,b.checked_in,
                               e.title,e.date,e.venue,COALESCE(b.unit_price,e.price) AS price
                        FROM bookings b JOIN events e ON b.event_id=e.id
                        WHERE b.user_id=? ORDER BY b.id DESC
                    """, (actor,))])
                match = re.fullmatch(r'/api/bookings/([0-9]+)(?:/(cancel|transfer))?', p)
                if match:
                    require()
                    booking_id, action = booking.identifier(match[1]), match[2]
                    if action == 'transfer' and method == 'POST':
                        rate_limit('transfer', [('user', actor, 12), ('address', self.client_address[0], 40)], actor)
                        c.execute('BEGIN IMMEDIATE')
                        try:
                            result = booking.start_transfer(c, actor, booking_id, data, int(time.time()))
                        except (InputError, SecurityError):
                            audit('transfer_start', 'rejected', actor, booking_id)
                            raise
                        c.commit()
                        audit('transfer_start', 'success', actor, result['id'])
                        return self.reply(result, 201)
                    if action == 'cancel' and method == 'POST':
                        booking.fields(data)
                        c.execute('BEGIN IMMEDIATE')
                        booking.transition(c, 'bookings', booking_id, 'confirmed', 'cancelled',
                                           extra_where=' AND user_id=? AND checked_in=0',
                                           params=(actor,))
                        c.execute("""
                            UPDATE transfers SET state='cancelled' WHERE booking_id=? AND state='pending' AND expires>?
                        """, (booking_id, int(time.time())))
                        c.commit()
                        audit('booking_cancel', 'success', actor, booking_id)
                        return self.reply({'ok': True})
                    if action is None and method == 'GET':
                        row = c.execute("""
                            SELECT b.id,b.event_id,b.quantity,b.status,b.checked_in,b.token,
                                   e.title,e.date,e.venue,e.status AS event_status,
                                   COALESCE(b.unit_price,e.price) AS price,
                        EXISTS (SELECT 1 FROM transfers t WHERE t.booking_id=b.id
                        AND t.state='pending' AND t.expires>?)
                         AS pending,
                            EXISTS(SELECT 1 FROM transfers t WHERE t.booking_id=b.id AND t.state='accepted') AS transferred
                            FROM bookings b JOIN events e ON e.id=b.event_id
                            WHERE b.id=? AND b.user_id=?
                        """, (now, booking_id, actor)).fetchone()
                        if not row:
                            raise PermissionError('Booking not found.')
                        start = booking.event_start(row['date'])
                        eligible = row['status'] == 'confirmed' and row['event_status'] == 'published' and not row['checked_in']
                        live = eligible and not row['pending'] and now < start + 86400
                        result = dict(row, starts_at=start, token=row['token'] if live else None,
                                      transferable=live and not row['transferred'] and now < start)
                        return self.reply(result)
                if p == '/api/profile' and method == 'PATCH':
                    require()
                    name = data.get('name')
                    if set(data) != {'name'} or not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
                        raise InputError('Provide only a name of up to 100 characters.')
                    name = name.strip()
                    c.execute('UPDATE users SET name=? WHERE id=?', (name, user['id']))
                    c.commit()
                    return self.reply({'ok': True})
                if p == '/api/host/events' and method == 'GET':
                    require(('host', 'admin'))
                    if user['role'] == 'admin':
                        rows = c.execute("""SELECT e.*, (SELECT COALESCE(SUM(quantity),0)
                            FROM bookings WHERE event_id=e.id AND status='confirmed') booked
                            FROM events e ORDER BY e.date""")
                    else:
                        rows = c.execute("""SELECT e.*, (SELECT COALESCE(SUM(quantity),0)
                            FROM bookings WHERE event_id=e.id AND status='confirmed') booked
                            FROM events e WHERE e.host_id=? ORDER BY e.date""", (user['id'],))
                    return self.reply([dict(r) for r in rows])
                m = re.fullmatch('/api/host/events(?:/(\\d+))?(?:/(attendees))?', p)
                if m:
                    require(('host', 'admin'))
                    eid = booking.identifier(m[1]) if m[1] else None
                    if method in ('POST', 'PATCH', 'DELETE'):
                        c.execute('BEGIN IMMEDIATE')
                        now = int(time.time())
                    event = c.execute('SELECT * FROM events WHERE id=?', (eid,)).fetchone() if eid else None
                    if eid and (not event or not manages_event(user, event['host_id'])):
                        raise PermissionError('You cannot manage this event.')
                    if m[2] and event and method == 'GET':
                        return self.reply([dict(r) for r in c.execute("""
                            SELECT b.quantity,b.status,b.checked_in,u.name FROM bookings b
                            JOIN users u ON b.user_id=u.id WHERE event_id=? ORDER BY b.created
                        """, (eid,))])
                    if method == 'DELETE' and eid and not m[2]:
                        if c.execute('SELECT 1 FROM bookings WHERE event_id=?', (eid,)).fetchone():
                            raise InputError('This event has booking history. Cancel it instead to preserve records.')
                        if c.execute("SELECT 1 FROM holds WHERE event_id=? AND state='active' AND expires>?", (eid, now)).fetchone():
                            raise SecurityError('Cancel the event to release active holds before deleting it.', 409)
                        c.execute('DELETE FROM events WHERE id=?', (eid,))
                        c.commit()
                        return self.reply({'ok': True})
                    if not m[2] and ((method == 'POST' and eid is None) or (method == 'PATCH' and eid is not None)):
                        values = booking.event_values(data)
                        date, capacity, status = values[2], values[5], values[8]
                        if eid:
                            taken = c.execute("""SELECT (SELECT COALESCE(SUM(quantity),0) FROM bookings
       WHERE event_id=e.id AND status='confirmed')
    + (SELECT COALESCE(SUM(quantity),0) FROM holds
       WHERE event_id=e.id AND state='active' AND expires>?)  FROM events e WHERE e.id=?""",
                                              (now, eid)).fetchone()[0]
                            if status != 'cancelled' and taken and (
                                capacity < taken or date != event['date'] or status != 'published'
                            ):
                                raise SecurityError('Keep the published date and enough capacity for existing bookings and holds.', 409)
                            if event['status'] == 'cancelled' and status != 'cancelled':
                                raise SecurityError('Cancelled events cannot be reopened.', 409)
                            if status == 'cancelled':
                                admitted = c.execute("""
                                    SELECT COALESCE(SUM(quantity),0) FROM bookings WHERE event_id=? AND checked_in=1
                                """, (eid,)).fetchone()[0]
                                if capacity < admitted:
                                    raise SecurityError('Capacity cannot be lower than the number already admitted.', 409)
                                c.execute("UPDATE holds SET state='cancelled' WHERE event_id=? AND state='active' AND expires>?",
                                          (eid, now))
                                c.execute("""
                                    UPDATE transfers SET state='cancelled' WHERE state='pending' AND expires>?
                                    AND booking_id IN (SELECT id FROM bookings WHERE event_id=?)
                                """, (now, eid))
                                c.execute("UPDATE bookings SET status='cancelled' WHERE event_id=? AND checked_in=0 AND status='confirmed'",
                                          (eid,))
                            c.execute("""
                                UPDATE events SET title=?,category=?,date=?,venue=?,price=?,capacity=?,
                                description=?,image=?,status=? WHERE id=?
                            """, values + (eid,))
                        else:
                            eid = c.execute("""
                                INSERT INTO events(host_id,title,category,date,venue,price,capacity,description,image,status)
                                VALUES(?,?,?,?,?,?,?,?,?,?)
                            """, (actor,) + values).lastrowid
                        c.commit()
                        return self.reply({'id': eid})
                if p == '/api/checkin' and method == 'POST':
                    require(('host', 'admin'))
                    rate_limit('checkin', [('user', actor, 60), ('address', self.client_address[0], 120)], actor)
                    c.execute('BEGIN IMMEDIATE')
                    try:
                        row = booking.checkin(c, user, data, int(time.time()))
                    except (InputError, SecurityError, PermissionError):
                        audit('checkin', 'rejected', actor)
                        raise
                    c.commit()
                    audit('checkin', 'success', actor, row['id'])
                    return self.reply({'message': f"Admitted {row['quantity']} guest(s)."})
                if p == '/api/admin/users' and method == 'GET':
                    require(('admin',))
                    return self.reply([dict(r) for r in c.execute('SELECT id,name,email,role FROM users ORDER BY id')])
                m = re.fullmatch('/api/admin/users/(\\d+)', p)
                if m and method == 'PATCH':
                    require(('admin',))
                    role = data.get('role')
                    if set(data) != {'role'} or role not in ('guest', 'host', 'admin'):
                        raise InputError('Invalid role.')
                    target = booking.identifier(m[1])
                    if target == user['id']:
                        raise InputError('Use another administrator to change your own role.')
                    account = c.execute('SELECT role FROM users WHERE id=?', (target,)).fetchone()
                    if not account:
                        raise SecurityError('Account not found.', 404)
                    if role != account['role']:
                        c.execute('UPDATE users SET role=? WHERE id=?', (role, target))
                        c.execute('DELETE FROM admin_mfa WHERE user_id=?', (target,))
                        c.execute('DELETE FROM admin_recovery WHERE user_id=?', (target,))
                        c.execute('DELETE FROM admin_enrollment WHERE user_id=?', (target,))
                        c.commit()
                        invalidate_user(target)
                        audit('role_change', 'success', actor, target)
                    return self.reply({'ok': True})
                return self.reply({'error': 'Not found.'}, 404)
        except SecurityError as e:
            self.reply({'error': str(e)}, e.status, e.headers)
        except PermissionError as e:
            audit('access', 'denied', actor)
            self.reply({'error': str(e)}, 403)
        except sqlite3.OperationalError as e:
            if getattr(e, 'sqlite_errorcode', 0) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) or 'locked' in str(e):
                self.reply({'error': 'Please retry shortly.'}, 503, {'Retry-After': '1'})
            else:
                audit('database', 'internal_error', actor)
                self.reply({'error': 'The request could not be completed.'}, 500)
        except sqlite3.IntegrityError:
            message = 'That email is already registered.' if p == '/api/signup' else 'The requested change conflicts with an existing record.'
            self.reply({'error': message}, 409)
        except InputError as e:
            self.reply({'error': str(e)}, 400)
        except (ValueError, KeyError, TypeError, OverflowError):
            self.reply({'error': 'Check the submitted values.'}, 400)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except Exception:
            audit('request', 'internal_error', actor)
            self.reply({'error': 'The request could not be completed.'}, 500)


def credentials(data):
    email, password = data.get('email', ''), data.get('password', '')
    if (not isinstance(email, str) or not isinstance(password, str)
            or len(email) > 254 or len(password) > 256
            or any(0xD800 <= ord(ch) <= 0xDFFF for ch in email + password)):
        raise InputError('Check the submitted account details.')
    email = email.strip().lower()
    if not booking.valid_email(email):
        raise InputError('Enter a valid email address.')
    return email, password


def totp_step(secret, code):
    if not isinstance(code, str) or not re.fullmatch(r'[0-9]{6}', code):
        return None
    step = int(time.time()) // 30
    if hmac.compare_digest(pyotp.TOTP(secret).generate_otp(step), code):
        return step
    return None


def authorize_enrollment(email):
    """Local operator command to approve first enrollment or post-recovery setup."""
    code = secrets.token_urlsafe(32)
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        user = c.execute("SELECT id FROM users WHERE email=? AND role='admin'",
                         (email.strip().lower(),)).fetchone()
        if not user or c.execute('SELECT 1 FROM admin_mfa WHERE user_id=?', (user['id'],)).fetchone():
            raise SystemExit('An unenrolled administrator account is required.')
        c.execute('INSERT OR REPLACE INTO admin_enrollment VALUES (?, ?, ?)',
                  (user['id'], digest(code), int(time.time()) + 900))
    # MFA enrollment approvals are credentials; never print them to logs/terminal history.
    # Store the one-time code in a restricted local file outside the repository.
    approval_file = Path(os.environ.get('AH_MFA_APPROVAL_FILE', str(Path.home() / '.afterhours-mfa-approval.txt')))
    approval_file.parent.mkdir(parents=True, exist_ok=True)
    if approval_file.exists():
        raise SystemExit('MFA approval file already exists. Securely remove it after using the previous code.')
    fd = os.open(str(approval_file), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as handle:
        handle.write(code + '\n')
    print(f'MFA approval code saved to restricted local file: {approval_file}')


def create_admin(email):
    """Create an administrator from the local operator console."""
    password = getpass.getpass('Administrator password: ')
    email, password = credentials({'email': email, 'password': password})
    if not re.fullmatch(r'[^\s@]+@[^\s@]+', email) or len(password) < 8:
        raise InputError('Enter a valid email and a password of at least 8 characters.')
    if password != getpass.getpass('Repeat password: '):
        raise InputError('Passwords do not match.')
    check_password(password)
    with connect() as c:
        user_id = c.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'admin')",
                            ('Administrator', email, password_hash(password))).lastrowid
    audit('administrator_created_by_operator', 'success', target=user_id)


class AppServer(ThreadingHTTPServer):
    tls_context = None

    def finish_request(self, request, client_address):
        if self.tls_context is None:
            return super().finish_request(request, client_address)
        request.settimeout(10)
        try:
            with self.tls_context.wrap_socket(request, server_side=True) as connection:
                super().finish_request(connection, client_address)
        except (ssl.SSLError, OSError):
            return


class HTTPSRedirect(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def do_GET(self):
        # The request cannot override the configured host.
        parsed = urlparse(self.path)
        path = quote('/' + parsed.path.lstrip('/'), safe='/%:@-._~')
        if parsed.query:
            path += '?' + parsed.query
        self.send_response(308)
        self.send_header('Location', self.server.https_origin + path)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', '0')
        self.end_headers()

    do_HEAD = do_GET


def configured_port(name, value):
    try:
        return booking.integer(int(value), 1, 65535)
    except ValueError:
        raise SystemExit(f'{name} must be a port between 1 and 65535.') from None


def serve():
    port = configured_port('PORT', os.environ.get('PORT', '8740'))
    cert, key = os.environ.get('AH_TLS_CERT'), os.environ.get('AH_TLS_KEY')
    redirect = os.environ.get('AH_HTTP_REDIRECT_PORT')
    if bool(cert) != bool(key) or COOKIE_SECURE != bool(cert):
        raise SystemExit('Set AH_TLS_CERT and AH_TLS_KEY for HTTPS, or AH_LOCAL_HTTP=1 for local HTTP.')
    if redirect and not cert:
        raise SystemExit('AH_HTTP_REDIRECT_PORT requires HTTPS.')
    redirect_port = configured_port('AH_HTTP_REDIRECT_PORT', redirect) if redirect else None
    if redirect_port == port:
        raise SystemExit('The HTTP redirect port must differ from PORT.')
    if cert or os.environ.get('AH_MFA_KEY'):
        try:
            cipher = mfa_cipher()
            with connect() as c:
                stored = c.execute('SELECT secret FROM admin_mfa LIMIT 1').fetchone()
                if stored:
                    cipher.decrypt(stored['secret'])
        except (SecurityError, InvalidToken):
            raise SystemExit('Set AH_MFA_KEY to the persistent Fernet key for this database.') from None
    protocol = 'https' if cert else 'http'
    origin = f'{protocol}://127.0.0.1:{port}'
    with AppServer(('127.0.0.1', port), App) as server:
        if cert:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            try:
                context.load_cert_chain(cert, key)
            except OSError:
                raise SystemExit('Could not load AH_TLS_CERT and AH_TLS_KEY. Check the PEM files and permissions.') from None
            server.tls_context = context
        print(f'After Hours v2: {origin}', flush=True)
        if redirect_port:
            with ThreadingHTTPServer(('127.0.0.1', redirect_port), HTTPSRedirect) as http:
                http.https_origin = origin
                thread = threading.Thread(target=http.serve_forever, daemon=True)
                thread.start()
                try:
                    server.serve_forever()
                finally:
                    http.shutdown()
                    thread.join()
        else:
            server.serve_forever()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    commands = parser.add_mutually_exclusive_group()
    commands.add_argument('--approve-mfa', metavar='ADMIN_EMAIL')
    commands.add_argument('--create-admin', metavar='ADMIN_EMAIL')
    arguments = parser.parse_args()
    os.umask(0o077)
    try:
        validate_startup()
    except ValueError as exc:
        raise SystemExit(f'Configuration error: {exc}') from None
    init()
    if arguments.approve_mfa:
        authorize_enrollment(arguments.approve_mfa)
        raise SystemExit(0)
    if arguments.create_admin:
        try:
            create_admin(arguments.create_admin)
        except (ValueError, SecurityError) as error:
            raise SystemExit(str(error)) from None
        except sqlite3.IntegrityError:
            raise SystemExit('The administrator account could not be created.') from None
        raise SystemExit(0)
    serve()
