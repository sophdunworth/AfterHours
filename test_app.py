import io, json, tempfile, unittest
from pathlib import Path
import app

class Socket:

    def __init__(self, raw):
        self.raw = io.BytesIO(raw)
        self.output = b''

    def makefile(self, *a, **k):
        return self.raw

    def sendall(self, data):
        self.output += data

class Flows(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app.DB = Path(self.tmp.name) / 'db.sqlite3'
        app.init()

    def tearDown(self):
        self.tmp.cleanup()

    def req(self, path, method='GET', data=None, cookie=''):
        body = json.dumps(data or {}).encode()
        s = Socket(f'{method} {path} HTTP/1.0\r\nHost: localhost\r\nCookie: {cookie}\r\nContent-Length: {len(body)}\r\n\r\n'.encode() + body)
        app.App(s, ('127.0.0.1', 1), None)
        h, b = s.output.split(b'\r\n\r\n', 1)
        headers = {l.split(b': ', 1)[0].decode().lower(): l.split(b': ', 1)[1].decode() for l in h.split(b'\r\n')[1:] if b': ' in l}
        return (int(h.split()[1]), json.loads(b) if headers.get('content-type') == 'application/json' else b, headers)

    def login(self, email):
        code, _, h = self.req('/api/login', 'POST', {'email': email, 'password': 'AfterHours2026!'})
        self.assertEqual(code, 200)
        return h['set-cookie'].split(';')[0]

    def test_admin_page_and_role_access(self):
        code, html, _ = self.req('/templates/pages/admin.html')
        self.assertEqual(code, 200)
        self.assertIn(b'admin-users-body', html)
        self.assertEqual(self.req('/api/admin/users')[0], 403)
        guest = self.login('guest@afterhours.local')
        self.assertEqual(self.req('/api/admin/users', cookie=guest)[0], 403)
        admin = self.login('admin@afterhours.local')
        code, users, _ = self.req('/api/admin/users', cookie=admin)
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(users), 3)
        self.assertEqual(self.req('/api/admin/users/1', 'PATCH', {'role': 'host'}, admin)[0], 200)

    def test_guest_booking_and_host_checkin(self):
        g = self.login('guest@afterhours.local')
        h = self.login('host@afterhours.local')
        eid = self.req('/api/events')[1][0]['id']
        self.assertEqual(self.req('/api/saves', 'POST', {'event_id': eid}, g)[0], 200)
        self.assertIn(eid, self.req('/api/saves', cookie=g)[1])
        self.assertEqual(self.req('/api/bookings', 'POST', {'event_id': eid, 'quantity': 2}, g)[0], 201)
        b = self.req('/api/bookings', cookie=g)[1][0]
        self.assertEqual(b['quantity'], 2)
        self.assertEqual(len(self.req(f'/api/host/events/{eid}/attendees', cookie=h)[1]), 1)
        self.assertEqual(self.req('/api/checkin', 'POST', {'token': b['token']}, h)[0], 200)
        self.assertEqual(self.req('/api/checkin', 'POST', {'token': b['token']}, h)[0], 400)
        self.assertEqual(self.req(f"/api/bookings/{b['id']}/cancel", 'POST', {}, g)[0], 400)

    def test_event_lifecycle_and_capacity(self):
        h = self.login('host@afterhours.local')
        g = self.login('guest@afterhours.local')
        event = {'title': 'Test Night', 'category': 'arts', 'date': '2026-12-01T20:00', 'venue': 'Demo Room', 'price': 12, 'capacity': 5, 'description': 'A fictional evening', 'image': 'photo-1514525253161-7a46d19cd819', 'status': 'draft'}
        code, new, _ = self.req('/api/host/events', 'POST', event, h)
        self.assertEqual(code, 200)
        eid = new['id']
        path = f'/api/host/events/{eid}'
        self.assertNotIn(eid, [e['id'] for e in self.req('/api/events')[1]])
        event['status'] = 'published'
        self.assertEqual(self.req(path, 'PATCH', event, h)[0], 200)
        a = self.login('admin@afterhours.local')
        self.assertEqual(self.req(f'/api/admin/events/{eid}/moderate', 'PATCH', {'status': 'published'}, a)[0], 200)
        code, b, _ = self.req('/api/bookings', 'POST', {'event_id': eid, 'quantity': 3}, g)
        self.assertEqual(code, 201)
        self.assertEqual(self.req('/api/bookings', 'POST', {'event_id': eid, 'quantity': 3}, g)[0], 400)
        self.assertEqual(self.req(f"/api/bookings/{b['id']}/cancel", 'POST', {}, g)[0], 200)
        self.assertEqual(self.req(path, 'DELETE', cookie=h)[0], 400)
        event['status'] = 'cancelled'
        self.assertEqual(self.req(path, 'PATCH', event, h)[0], 200)
        code, new, _ = self.req('/api/host/events', 'POST', event, h)
        self.assertEqual(self.req('/api/host/events/' + str(new['id']), 'DELETE', cookie=h)[0], 200)

    def test_admin_expansions_and_moderation(self):
        guest = self.login('guest@afterhours.local')
        host = self.login('host@afterhours.local')
        admin = self.login('admin@afterhours.local')
        for endpoint in ['/api/admin/overview', '/api/admin/events', '/api/admin/bookings', '/api/admin/audit']:
            self.assertEqual(self.req(endpoint, cookie=guest)[0], 403, endpoint)
            self.assertEqual(self.req(endpoint, cookie=admin)[0], 200, endpoint)
        event = {'title': 'Review Me', 'category': 'arts', 'date': '2026-12-02T20:00', 'venue': 'Test Venue', 'price': 10, 'capacity': 10, 'description': 'Review required', 'image': 'photo-1514525253161-7a46d19cd819', 'status': 'published'}
        code, result, _ = self.req('/api/host/events', 'POST', event, host)
        self.assertEqual(code, 200)
        self.assertEqual(result['status'], 'pending')
        eid = result['id']
        self.assertNotIn(eid, [e['id'] for e in self.req('/api/events')[1]])
        self.assertEqual(self.req(f'/api/admin/events/{eid}/moderate', 'PATCH', {'status': 'published'}, guest)[0], 403)
        self.assertEqual(self.req(f'/api/admin/events/{eid}/moderate', 'PATCH', {'status': 'published'}, admin)[0], 200)
        self.assertIn(eid, [e['id'] for e in self.req('/api/events')[1]])
        self.assertEqual(self.req(f'/api/admin/events/{eid}/moderate', 'PATCH', {'status': 'rejected'}, admin)[0], 400)
        self.assertEqual(self.req('/api/admin/users/1', 'PATCH', {'role': 'host'}, admin)[0], 200)
        logs = self.req('/api/admin/audit', cookie=admin)[1]
        self.assertTrue(any(log['action'] == 'role_changed' for log in logs))
        self.assertTrue(any(log['action'] == 'event_approved' for log in logs))
        self.assertEqual(self.req('/api/admin/overview', cookie=admin)[1]['pending'], 0)

    def test_accounts_admin_and_pages(self):
        a = self.login('admin@afterhours.local')
        g = self.login('guest@afterhours.local')
        self.assertEqual(self.req('/api/admin/users', cookie=a)[0], 200)
        self.assertEqual(self.req('/api/admin/users', cookie=g)[0], 403)
        self.assertEqual(self.req('/api/admin/users/1', 'PATCH', {'role': 'host'}, a)[0], 200)
        self.assertEqual(self.req('/api/profile', 'PATCH', {'name': 'New Name'}, g)[0], 200)
        self.assertEqual(self.req('/api/me', cookie=g)[1]['name'], 'New Name')
        self.assertEqual(self.req('/api/signup', 'POST', {'name': 'New', 'email': 'new@example.test', 'password': 'Password2026!'})[0], 200)
        self.assertEqual(self.req('/api/signup', 'POST', {'name': 'New', 'email': 'bad', 'password': 'x'})[0], 400)
        self.assertEqual(self.req('/api/login', 'POST', {'email': 'guest@afterhours.local', 'password': 'wrongpass'})[0], 400)
        self.req('/api/logout', 'POST', {}, g)
        self.assertIsNone(self.req('/api/me', cookie=g)[1])
        for path in ['/', '/discover', '/saved', '/login', '/signup', '/events/1', '/book/1', '/tickets', '/host', '/host/new', '/admin', '/profile', '/help', '/privacy', '/terms', '/styles.css', '/app.js', '/templates/pages/discover.html', '/templates/pages/event-details.html', '/templates/pages/booking.html', '/templates/pages/confirmation.html', '/templates/pages/ticket.html', '/templates/pages/my-tickets.html']:
            self.assertEqual(self.req(path)[0], 200, path)
if __name__ == '__main__':
    unittest.main()
