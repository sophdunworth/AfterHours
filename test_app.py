import io, json, tempfile, unittest, secrets, time
from datetime import datetime, timedelta
from cryptography.fernet import Fernet
import pyotp
import booking
from security import SESSIONS, digest
from contextlib import closing, contextmanager
from unittest.mock import patch
from pathlib import Path
import app

class Socket:
    """Minimal in-memory socket compatible with BaseHTTPRequestHandler."""
    def __init__(self, raw):
        self.raw = io.BytesIO(raw)
        self.output = b''
        self.timeout = None

    def settimeout(self, timeout):
        self.timeout = timeout

    def makefile(self, mode='rb', buffering=None):
        if 'w' in mode:
            return self
        return self.raw

    def sendall(self, data):
        self.output += bytes(data)

    def write(self, data):
        self.sendall(data)
        return len(data)

    def flush(self):
        pass

    def close(self):
        pass


class Flows(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        SESSIONS.clear()
        self.test_credential = secrets.token_urlsafe(32)
        credential_patch = patch.object(app, 'DEMO_PASSWORD', self.test_credential)
        credential_patch.start()
        self.addCleanup(credential_patch.stop)
        self.key_patch = patch.dict('os.environ', {'AH_MFA_KEY': Fernet.generate_key().decode()})
        self.key_patch.start()
        self.db_patch = patch.object(app, 'DB', Path(self.tmp.name) / 'db.sqlite3')
        self.demo_patch = patch.object(app, 'DEMO_ACCOUNTS', True)
        self.db_patch.start()
        self.demo_patch.start()

        original_connect = app.connect

        @contextmanager
        def managed_connect():
            with closing(original_connect()) as connection:
                with connection:
                    yield connection

        self.connection_patch = patch.object(app, 'connect', managed_connect)
        self.connection_patch.start()
        try:
            app.init()
        except Exception:
            self.connection_patch.stop()
            self.key_patch.stop()
            self.demo_patch.stop()
            self.db_patch.stop()
            self.tmp.cleanup()
            raise

    def tearDown(self):
        self.connection_patch.stop()
        self.key_patch.stop()
        SESSIONS.clear()
        self.demo_patch.stop()
        self.db_patch.stop()
        self.tmp.cleanup()

    def req(self, path, method='GET', data=None, cookie=''):
        body = json.dumps(data or {}).encode()
        csrf_header = ''
        if method in ('POST', 'PATCH', 'DELETE'):
            if cookie:
                status, session_info, _ = self.req('/api/session', cookie=cookie)
                csrf = session_info.get('csrf', '') if status == 200 and isinstance(session_info, dict) else ''
            else:
                csrf = 'anonymous'
            csrf_header = f'X-CSRF-Token: {csrf}\r\n'
        s = Socket(f'{method} {path} HTTP/1.0\r\nHost: localhost\r\nCookie: {cookie}\r\n{csrf_header}Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n'.encode() + body)
        app.App(s, ('127.0.0.1', 1), None)
        h, b = s.output.split(b'\r\n\r\n', 1)
        headers = {l.split(b': ', 1)[0].decode().lower(): l.split(b': ', 1)[1].decode() for l in h.split(b'\r\n')[1:] if b': ' in l}
        return (int(h.split()[1]), json.loads(b) if headers.get('content-type') == 'application/json' else b, headers)

    def login(self, email):
        code, response, h = self.req('/api/login', 'POST',
                                     {'email': email, 'password': self.test_credential})
        self.assertEqual(code, 200, response)
        cookie = h['set-cookie'].split(';')[0]
        if email == 'admin@afterhours.local':
            self.assertEqual(response['stage'], 'enroll')
            # Exercise the real MFA enrollment endpoint, with a test-only
            # operator approval inserted into this temporary database.
            secret = pyotp.random_base32()
            approval = secrets.token_urlsafe(32)
            with app.connect() as c:
                uid = c.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()['id']
                c.execute('INSERT INTO admin_enrollment VALUES (?,?,?)',
                          (uid, digest(approval), int(time.time()) + 900))
            recovery_hashes = [digest(secrets.token_urlsafe(24)) for _ in range(8)]
            status, response, headers = self.req('/api/mfa/enroll', 'POST', {
                'approval': approval, 'secret': secret,
                'recovery_hashes': recovery_hashes,
                'code': pyotp.TOTP(secret).now(),
            }, cookie)
            self.assertEqual(status, 200, response)
            self.assertEqual(response['stage'], 'full')
            cookie = headers['set-cookie'].split(';')[0]
        return cookie

    def purchase(self, event_id, quantity, cookie):
        status, hold, _ = self.req('/api/holds', 'POST',
                                   {'event_id': event_id, 'quantity': quantity}, cookie)
        self.assertEqual(status, 201, hold)
        self.assertIsNotNone(hold['hold'])
        hold_id = hold['hold']['id']
        key = secrets.token_urlsafe(24)
        status, result, _ = self.req(f'/api/holds/{hold_id}/confirm', 'POST',
                                      {'idempotency_key': key}, cookie)
        self.assertEqual(status, 201, result)
        # Retrying with the same key must not create a second booking.
        status, retry, _ = self.req(f'/api/holds/{hold_id}/confirm', 'POST',
                                     {'idempotency_key': key}, cookie)
        self.assertEqual(status, 200, retry)
        self.assertEqual(result['id'], retry['id'])
        return result['id']

    def test_guest_booking_and_host_checkin(self):
        g = self.login('guest@afterhours.local')
        h = self.login('host@afterhours.local')
        eid = self.req('/api/events')[1][0]['id']
        self.assertEqual(self.req('/api/saves', 'POST', {'event_id': eid}, g)[0], 200)
        self.assertIn(eid, self.req('/api/saves', cookie=g)[1])
        booking_id = self.purchase(eid, 2, g)
        bookings = self.req('/api/bookings', cookie=g)[1]
        self.assertEqual(len(bookings), 1)
        self.assertEqual(bookings[0]['quantity'], 2)
        self.assertEqual(len(self.req(f'/api/host/events/{eid}/attendees', cookie=h)[1]), 1)
        code, ticket, _ = self.req(f'/api/bookings/{booking_id}', cookie=g)
        self.assertEqual(code, 200, ticket)
        self.assertTrue(ticket['token'])
        self.assertEqual(self.req('/api/checkin', 'POST', {'token': ticket['token']}, h)[0], 200)
        self.assertEqual(self.req('/api/checkin', 'POST', {'token': ticket['token']}, h)[0], 409)
        self.assertEqual(self.req(f'/api/bookings/{booking_id}/cancel', 'POST', {}, g)[0], 409)

    def test_event_lifecycle_and_capacity(self):
        h = self.login('host@afterhours.local')
        g = self.login('guest@afterhours.local')
        event_date = (datetime.now(booking.DUBLIN) + timedelta(days=14)).replace(
            hour=20, minute=0, second=0, microsecond=0).strftime('%Y-%m-%dT%H:%M')
        event = {'title': 'Test Night', 'category': 'arts', 'date': event_date,
                 'venue': 'Demo Room', 'price': '12.00', 'capacity': 5,
                 'description': 'A fictional evening',
                 'image': 'photo-1514525253161-7a46d19cd819', 'status': 'draft'}
        code, new, _ = self.req('/api/host/events', 'POST', event, h)
        self.assertEqual(code, 200, new)
        eid = new['id']
        path = f'/api/host/events/{eid}'
        self.assertNotIn(eid, [e['id'] for e in self.req('/api/events')[1]])
        event['status'] = 'published'
        self.assertEqual(self.req(path, 'PATCH', event, h)[0], 200)
        booking_id = self.purchase(eid, 3, g)
        self.assertEqual(self.req(f'/api/bookings/{booking_id}/cancel', 'POST', {}, g)[0], 200)
        self.assertEqual(self.req(path, 'DELETE', cookie=h)[0], 400)
        event['status'] = 'cancelled'
        self.assertEqual(self.req(path, 'PATCH', event, h)[0], 200)
        # A new, unbooked draft can still be deleted.
        event['status'] = 'draft'
        code, new, _ = self.req('/api/host/events', 'POST', event, h)
        self.assertEqual(code, 200, new)
        self.assertEqual(self.req('/api/host/events/' + str(new['id']), 'DELETE', cookie=h)[0], 200)

    def test_accounts_admin_and_pages(self):
        a = self.login('admin@afterhours.local')
        g = self.login('guest@afterhours.local')
        self.assertEqual(self.req('/api/admin/users', cookie=a)[0], 200)
        self.assertEqual(self.req('/api/admin/users', cookie=g)[0], 403)
        self.assertEqual(self.req('/api/admin/users/1', 'PATCH', {'role': 'host'}, a)[0], 200)
        # Changing a user's role invalidates all their existing sessions.
        self.assertEqual(self.req('/api/profile', 'PATCH', {'name': 'New Name'}, g)[0], 403)
        g = self.login('guest@afterhours.local')  # Email unchanged; role is now host.
        self.assertEqual(self.req('/api/me', cookie=g)[1]['role'], 'host')
        self.assertEqual(self.req('/api/profile', 'PATCH', {'name': 'New Name'}, g)[0], 200)
        self.assertEqual(self.req('/api/me', cookie=g)[1]['name'], 'New Name')
        self.assertEqual(self.req('/api/signup', 'POST', {'name': 'New', 'email': 'bad', 'password': self.test_credential[:1]})[0], 400)
        self.assertEqual(self.req('/api/login', 'POST', {'email': 'guest@afterhours.local', 'password': self.test_credential + '-incorrect'})[0], 401)
        self.req('/api/logout', 'POST', {}, g)
        self.assertIsNone(self.req('/api/me', cookie=g)[1])
        for path in ['/', '/discover', '/saved', '/login', '/signup', '/events/1', '/book/1', '/tickets', '/host', '/host/new', '/admin', '/profile', '/help', '/privacy', '/terms', '/styles.css', '/app.js']:
            self.assertEqual(self.req(path)[0], 200, path)
if __name__ == '__main__':
    unittest.main()
