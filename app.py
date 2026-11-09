#!/usr/bin/env python3
"""After Hours v0: a dependency-free local coursework application."""
import base64, hashlib, hmac, json, os, re, secrets, sqlite3, threading
from datetime import datetime, timedelta, timezone
from http import cookies
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
ROOT = Path(__file__).parent
DB = ROOT / 'data' / 'after-hours.sqlite3'
SESSIONS = {}
LOCK = threading.RLock()

def connect():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    return c

def password_hash(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.scrypt(p.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()

def verify(p, stored):
    return hmac.compare_digest(password_hash(p, stored.split(':')[0]), stored)

def init():
    DB.parent.mkdir(exist_ok=True)
    with connect() as c:
        c.executescript("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'guest');\nCREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,host_id INTEGER REFERENCES users(id),title TEXT NOT NULL,category TEXT NOT NULL,date TEXT NOT NULL,venue TEXT NOT NULL,price INTEGER NOT NULL,capacity INTEGER NOT NULL,description TEXT NOT NULL,image TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'published');\nCREATE TABLE IF NOT EXISTS saves(user_id INTEGER REFERENCES users(id),event_id INTEGER REFERENCES events(id) ON DELETE CASCADE,PRIMARY KEY(user_id,event_id));\nCREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),event_id INTEGER REFERENCES events(id),quantity INTEGER NOT NULL,token TEXT UNIQUE NOT NULL,status TEXT NOT NULL DEFAULT 'confirmed',created TEXT NOT NULL,checked_in INTEGER NOT NULL DEFAULT 0);\nCREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY,actor_id INTEGER,action TEXT NOT NULL,target_type TEXT NOT NULL,target_id INTEGER,details TEXT NOT NULL DEFAULT '',created TEXT NOT NULL);")
        c.execute("""CREATE TABLE IF NOT EXISTS host_requests (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            reason TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),
            created TEXT NOT NULL,
            reviewed_by INTEGER REFERENCES users(id),
            reviewed_at TEXT,
            UNIQUE(user_id, status)
        )""")
        if not c.execute('SELECT id FROM users LIMIT 1').fetchone():
            for name, email, role in [('Alex Reader', 'guest@afterhours.local', 'guest'), ('Jamie Host', 'host@afterhours.local', 'host'), ('Morgan Admin', 'admin@afterhours.local', 'admin')]:
                c.execute('INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)', (name, email, password_hash('AfterHours2026!'), role))
            rows = [('Velvet Sessions', 'music', '2026-11-06T20:00', 'The Red Room, Dublin', 1800, 60, 'Low lights, soulful voices and a room small enough to feel every note. Join our fictional house band for an intimate evening of neo-soul.', 'photo-1516280440614-37939bbacd81'), ('Cinema After Sundown', 'cinema', '2026-11-07T19:30', 'The Winter Garden, Dublin', 1400, 45, 'A little movie magic after dark. Settle in for a cosy independent film screening with blankets and something warm to sip.', 'photo-1478720568477-152d9b164e26'), ('Bad Decisions, Good Comedy', 'comedy', '2026-11-07T21:00', 'The Cherry Lounge, Dublin', 1200, 80, 'A small stage, big laughs and absolutely no promise of an early night. Meet a fictional line-up of new comedy voices.', 'photo-1516450360452-9312f5e86fc7'), ('One More Song', 'music', '2026-11-13T22:00', 'Studio Nine, Dublin', 2200, 120, 'An all-vinyl evening of disco, soul and dance-floor favourites. Bring your friends and your most questionable dance moves.', 'photo-1514525253161-7a46d19cd819'), ('Sunday Slowdown', 'social', '2026-11-15T17:00', 'The Listening Room, Dublin', 800, 30, 'Board games, good conversation and a gently spinning record. A relaxed evening for making plans and meeting new people.', 'photo-1511795409834-ef04bbd61622'), ('Poetry & Pinot', 'arts', '2026-11-20T19:00', 'The Little Parlour, Dublin', 1000, 35, 'An open-mic celebration of stories, spoken word and small brave performances. Listening is just as welcome as taking the mic.', 'photo-1516280440614-37939bbacd81')]
            c.executemany('INSERT INTO events(host_id,title,category,date,venue,price,capacity,description,image) VALUES(2,?,?,?,?,?,?,?,?)', rows)

def audit(c, actor_id, action, target_type, target_id, details=''):
    c.execute('INSERT INTO audit_logs(actor_id,action,target_type,target_id,details,created) VALUES(?,?,?,?,?,?)',
              (actor_id, action, target_type, target_id, details, datetime.now(timezone.utc).isoformat(timespec='seconds')))

class App(BaseHTTPRequestHandler):

    def log_message(self, *args):
        pass

    def reply(self, value, status=200, headers=None):
        raw = json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def body(self):
        length = int(self.headers.get('Content-Length', '0'))
        if length > 100000:
            raise ValueError('Request is too large.')
        return json.loads(self.rfile.read(length) or b'{}')

    def current(self, c):
        jar = cookies.SimpleCookie()
        jar.load(self.headers.get('Cookie', ''))
        token = jar.get('ah_session')
        uid = SESSIONS.get(token.value) if token else None
        return c.execute('SELECT id,name,email,role FROM users WHERE id=?', (uid,)).fetchone() if uid else None

    def do_GET(self):
        p = urlparse(self.path).path
        if p.startswith('/api/'):
            return self.api('GET')

        templates = {
            '/templates/header.html': ROOT / 'templates' / 'header.html',
            '/templates/footer.html': ROOT / 'templates' / 'footer.html',
            '/templates/pages/login.html': ROOT / 'templates' / 'pages' / 'login.html',
            '/templates/pages/register.html': ROOT / 'templates' / 'pages' / 'register.html',
            '/templates/pages/discover.html': ROOT / 'templates' / 'pages' / 'discover.html',
            '/templates/pages/event-details.html': ROOT / 'templates' / 'pages' / 'event-details.html',
            '/templates/pages/booking.html': ROOT / 'templates' / 'pages' / 'booking.html',
            '/templates/pages/confirmation.html': ROOT / 'templates' / 'pages' / 'confirmation.html',
            '/templates/pages/ticket.html': ROOT / 'templates' / 'pages' / 'ticket.html',
            '/templates/pages/my-tickets.html': ROOT / 'templates' / 'pages' / 'my-tickets.html',
            '/templates/pages/admin.html': ROOT / 'templates' / 'pages' / 'admin.html',
        }
        if p.startswith('/templates/') and p not in templates:
            self.send_error(404, 'Template not found')
            return
        path = templates.get(p)
        if path is None:
            path = ROOT / 'static' / ('styles.css' if p == '/styles.css' else 'app.js' if p == '/app.js' else 'index.html')
        if not path.is_file():
            self.send_error(404, 'File not found')
            return
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', 'text/css' if path.suffix == '.css' else 'text/javascript' if path.suffix == '.js' else 'text/html; charset=utf-8')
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
        try:
            with LOCK, connect() as c:
                p = urlparse(self.path).path
                q = parse_qs(urlparse(self.path).query)
                user = self.current(c)
                data = self.body() if method in ('POST', 'PATCH') else {}

                def require(roles=None):
                    if not user:
                        raise PermissionError('Please log in to continue.')
                    if roles and user['role'] not in roles:
                        raise PermissionError('This page is for hosts or administrators.')
                if p == '/api/host-request' and method == 'GET':
                    require()
                    row = c.execute('SELECT id,reason,status,created,reviewed_at FROM host_requests WHERE user_id=? ORDER BY id DESC LIMIT 1', (user['id'],)).fetchone()
                    return self.reply(dict(row) if row else None)
                if p == '/api/host-request' and method == 'POST':
                    require(('guest',))
                    reason = str(data.get('reason', '')).strip()
                    if not 20 <= len(reason) <= 1000:
                        raise ValueError('Please enter a reason between 20 and 1000 characters.')
                    pending = c.execute("SELECT id FROM host_requests WHERE user_id=? AND status='pending'", (user['id'],)).fetchone()
                    if pending:
                        raise ValueError('You already have a pending request.')
                    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
                    # Replace a previous rejected request rather than violating UNIQUE(user_id,status).
                    c.execute("DELETE FROM host_requests WHERE user_id=? AND status='rejected'", (user['id'],))
                    c.execute('INSERT INTO host_requests(user_id,reason,status,created) VALUES(?,?,?,?)', (user['id'],reason,'pending',now))
                    return self.reply({'ok': True, 'status': 'pending'}, 201)
                if p == '/api/admin/host-requests' and method == 'GET':
                    require(('admin',))
                    rows = c.execute("""SELECT r.id,r.user_id,r.reason,r.status,r.created,
                        u.name,u.email,u.role FROM host_requests r JOIN users u ON u.id=r.user_id
                        ORDER BY CASE WHEN r.status='pending' THEN 0 ELSE 1 END,r.id DESC LIMIT 200""").fetchall()
                    return self.reply([dict(row) for row in rows])
                m = re.fullmatch(r'/api/admin/host-requests/(\d+)/review', p)
                if m and method == 'PATCH':
                    require(('admin',))
                    decision = data.get('decision')
                    if decision not in ('approved','rejected'):
                        raise ValueError('Choose approved or rejected.')
                    request = c.execute('SELECT * FROM host_requests WHERE id=?', (int(m[1]),)).fetchone()
                    if not request:
                        return self.reply({'error':'Request not found.'},404)
                    if request['status'] != 'pending':
                        raise ValueError('This request has already been reviewed.')
                    target = c.execute('SELECT role FROM users WHERE id=?', (request['user_id'],)).fetchone()
                    if not target or target['role'] != 'guest':
                        raise ValueError('Only guest accounts can be approved as hosts.')
                    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
                    c.execute('UPDATE host_requests SET status=?,reviewed_by=?,reviewed_at=? WHERE id=?',
                              (decision,user['id'],now,request['id']))
                    if decision == 'approved':
                        c.execute("UPDATE users SET role='host' WHERE id=? AND role='guest'", (request['user_id'],))
                    audit(c,user['id'],'host_request_'+decision,'user',request['user_id'],f'request #{request["id"]}')
                    return self.reply({'ok':True,'status':decision})
                if p == '/api/me' and method == 'GET':
                    return self.reply(dict(user) if user else None)
                if p in ('/api/login', '/api/signup') and method == 'POST':
                    email = str(data.get('email', '')).strip().lower()
                    pw = str(data.get('password', ''))
                    if p.endswith('signup'):
                        name = str(data.get('name', '')).strip()
                        if not name or '@' not in email or len(pw) < 8:
                            raise ValueError('Enter your name, a valid email and a password of at least 8 characters.')
                        role = 'guest'  # Host access is granted only after admin approval
                        c.execute('INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)', (name, email, password_hash(pw), role))
                    found = c.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
                    if not found or not verify(pw, found['password']):
                        raise ValueError('Email or password is incorrect.')
                    token = secrets.token_urlsafe(32)
                    SESSIONS[token] = found['id']
                    return self.reply({'ok': True}, headers={'Set-Cookie': f'ah_session={token}; HttpOnly; SameSite=Lax; Path=/'})
                if p == '/api/logout':
                    jar = cookies.SimpleCookie()
                    jar.load(self.headers.get('Cookie', ''))
                    if jar.get('ah_session'):
                        SESSIONS.pop(jar['ah_session'].value, None)
                    return self.reply({'ok': True}, headers={'Set-Cookie': 'ah_session=; Max-Age=0; Path=/'})
                if p == '/api/events' and method == 'GET':
                    rows = c.execute("SELECT e.*,u.name host,(SELECT COALESCE(SUM(quantity),0) FROM bookings WHERE event_id=e.id AND status='confirmed') booked FROM events e JOIN users u ON e.host_id=u.id WHERE e.status='published' ORDER BY date").fetchall()
                    return self.reply([dict(r) for r in rows])
                if p == '/api/saves':
                    require()
                    if method == 'GET':
                        return self.reply([r[0] for r in c.execute('SELECT event_id FROM saves WHERE user_id=?', (user['id'],))])
                    eid = int(data['event_id'])
                    exists = c.execute('SELECT 1 FROM events WHERE id=?', (eid,)).fetchone()
                    if not exists:
                        raise ValueError('Event not found.')
                    old = c.execute('SELECT 1 FROM saves WHERE user_id=? AND event_id=?', (user['id'], eid)).fetchone()
                    c.execute('DELETE FROM saves WHERE user_id=? AND event_id=?' if old else 'INSERT INTO saves(user_id,event_id) VALUES(?,?)', (user['id'], eid))
                    return self.reply({'ok': True})
                if p == '/api/bookings':
                    require()
                    if method == 'GET':
                        return self.reply([dict(r) for r in c.execute('SELECT b.*,e.title,e.date,e.venue,e.price,e.image FROM bookings b JOIN events e ON b.event_id=e.id WHERE b.user_id=? ORDER BY b.created DESC', (user['id'],))])
                    if method == 'POST':
                        eid = int(data['event_id'])
                        qty = int(data.get('quantity', 1))
                        e = c.execute("SELECT * FROM events WHERE id=? AND status='published'", (eid,)).fetchone()
                        if not e or not 1 <= qty <= 6:
                            raise ValueError('Choose a published event and between 1 and 6 tickets.')
                        booked = c.execute("SELECT COALESCE(SUM(quantity),0) FROM bookings WHERE event_id=? AND status='confirmed'", (eid,)).fetchone()[0]
                        if booked + qty > e['capacity']:
                            raise ValueError('There are not enough tickets left.')
                        cur = c.execute('INSERT INTO bookings(user_id,event_id,quantity,token,created) VALUES(?,?,?,?,?)', (user['id'], eid, qty, secrets.token_urlsafe(18), datetime.now().isoformat()))
                        return self.reply({'id': cur.lastrowid}, 201)
                m = re.fullmatch('/api/bookings/(\\d+)(/cancel)?', p)
                if m:
                    require()
                    b = c.execute('SELECT * FROM bookings WHERE id=? AND user_id=?', (m[1], user['id'])).fetchone()
                    if not b:
                        raise ValueError('Booking not found.')
                    if method == 'POST' and m[2]:
                        if b['checked_in']:
                            raise ValueError('A checked-in booking cannot be cancelled.')
                        c.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (b['id'],))
                        return self.reply({'ok': True})
                if p == '/api/profile' and method == 'PATCH':
                    require()
                    name = str(data.get('name', '')).strip()
                    if not name:
                        raise ValueError('Name is required.')
                    c.execute('UPDATE users SET name=? WHERE id=?', (name, user['id']))
                    return self.reply({'ok': True})
                if p == '/api/host/events' and method == 'GET':
                    require(('host', 'admin'))
                    query = "SELECT e.*, (SELECT COALESCE(SUM(quantity),0) FROM bookings WHERE event_id=e.id AND status='confirmed') booked FROM events e"
                    return self.reply([dict(r) for r in c.execute(query + (' ORDER BY date' if user['role'] == 'admin' else ' WHERE host_id=? ORDER BY date'), () if user['role'] == 'admin' else (user['id'],))])
                m = re.fullmatch('/api/host/events(?:/(\\d+))?(?:/(attendees))?', p)
                if m:
                    require(('host', 'admin'))
                    eid = int(m[1]) if m[1] else None
                    event = c.execute('SELECT * FROM events WHERE id=?', (eid,)).fetchone() if eid else None
                    if eid and (not event or (event['host_id'] != user['id'] and user['role'] != 'admin')):
                        raise PermissionError('You cannot manage this event.')
                    if m[2] and method == 'GET':
                        return self.reply([dict(r) for r in c.execute('SELECT b.id,b.quantity,b.token,b.status,b.checked_in,u.name,u.email FROM bookings b JOIN users u ON b.user_id=u.id WHERE event_id=? ORDER BY b.created', (eid,))])
                    if method == 'DELETE' and eid:
                        if c.execute('SELECT 1 FROM bookings WHERE event_id=?', (eid,)).fetchone():
                            raise ValueError('This event has booking history. Cancel it instead to preserve records.')
                        c.execute('DELETE FROM events WHERE id=?', (eid,))
                        return self.reply({'ok': True})
                    if method in ('POST', 'PATCH'):
                        title = str(data.get('title', '')).strip()
                        category = data.get('category', 'music')
                        date = data.get('date', '')
                        venue = str(data.get('venue', '')).strip()
                        price = round(float(data.get('price', 0)) * 100)
                        cap = int(data.get('capacity', 0))
                        desc = str(data.get('description', '')).strip()
                        status = data.get('status', 'published')
                        image = data.get('image', 'photo-1514525253161-7a46d19cd819')
                        datetime.fromisoformat(date)
                        if not title or not venue or (not desc) or (cap < 1) or (price < 0) or (category not in ('music', 'cinema', 'comedy', 'social', 'arts')) or (status not in ('draft', 'pending', 'published', 'rejected', 'cancelled')):
                            raise ValueError('Complete all event fields with valid values.')
                        if not re.fullmatch('photo-[a-zA-Z0-9-]+', image):
                            raise ValueError('Choose a valid photo reference.')
                        # Hosts submit for review; only administrators may publish.
                        if user['role'] != 'admin' and status == 'published':
                            status = 'pending'
                        if user['role'] != 'admin' and status == 'rejected':
                            raise PermissionError('Only administrators can reject events.')
                        if eid and user['role'] != 'admin' and event['status'] == 'published' and status != 'cancelled':
                            status = 'pending'  # edits to a published event require renewed approval
                        values = (title, category, date, venue, price, cap, desc, image, status)
                        if eid:
                            taken = c.execute("SELECT COALESCE(SUM(quantity),0) FROM bookings WHERE event_id=? AND status='confirmed'", (eid,)).fetchone()[0]
                            if cap < taken:
                                raise ValueError('Capacity cannot be below existing bookings.')
                            c.execute('UPDATE events SET title=?,category=?,date=?,venue=?,price=?,capacity=?,description=?,image=?,status=? WHERE id=?', values + (eid,))
                            if status == 'cancelled':
                                c.execute("UPDATE bookings SET status='cancelled' WHERE event_id=?", (eid,))
                        else:
                            eid = c.execute('INSERT INTO events(host_id,title,category,date,venue,price,capacity,description,image,status) VALUES(?,?,?,?,?,?,?,?,?,?)', (user['id'],) + values).lastrowid
                        audit(c, user['id'], 'event_updated' if event else 'event_created', 'event', eid, 'status=' + status)
                        return self.reply({'id': eid, 'status': status})
                if p == '/api/checkin' and method == 'POST':
                    require(('host', 'admin'))
                    b = c.execute('SELECT b.*,e.host_id FROM bookings b JOIN events e ON e.id=b.event_id WHERE b.token=?', (str(data.get('token', '')).strip(),)).fetchone()
                    if not b or (b['host_id'] != user['id'] and user['role'] != 'admin'):
                        raise ValueError('Ticket was not found for your events.')
                    if b['status'] != 'confirmed':
                        raise ValueError('This booking is cancelled.')
                    if b['checked_in']:
                        raise ValueError('This booking has already checked in.')
                    c.execute('UPDATE bookings SET checked_in=1 WHERE id=?', (b['id'],))
                    return self.reply({'message': f"Admitted {b['quantity']} guest(s)."})
                # Admin endpoints: every operation checks the role server-side.
                if p == '/api/admin/overview' and method == 'GET':
                    require(('admin',))
                    counts = {}
                    for key, sql in {
                        'users': 'SELECT COUNT(*) FROM users',
                        'hosts': "SELECT COUNT(*) FROM users WHERE role='host'",
                        'published': "SELECT COUNT(*) FROM events WHERE status='published'",
                        'pending': "SELECT COUNT(*) FROM events WHERE status='pending'",
                        'bookings': 'SELECT COUNT(*) FROM bookings',
                        'confirmed': "SELECT COUNT(*) FROM bookings WHERE status='confirmed'",
                    }.items():
                        counts[key] = c.execute(sql).fetchone()[0]
                    return self.reply(counts)
                if p == '/api/admin/events' and method == 'GET':
                    require(('admin',))
                    return self.reply([dict(r) for r in c.execute('''SELECT e.id,e.title,e.date,e.venue,e.status,e.category,u.name host_name,u.email host_email,
                        (SELECT COUNT(*) FROM bookings b WHERE b.event_id=e.id) booking_count
                        FROM events e JOIN users u ON e.host_id=u.id ORDER BY e.id DESC''')])
                m = re.fullmatch(r'/api/admin/events/(\d+)/moderate', p)
                if m and method == 'PATCH':
                    require(('admin',))
                    status = data.get('status')
                    if status not in ('published', 'rejected'):
                        raise ValueError('Choose approve or reject.')
                    event = c.execute('SELECT id,status FROM events WHERE id=?', (m[1],)).fetchone()
                    if not event:
                        return self.reply({'error': 'Event not found.'}, 404)
                    if event['status'] != 'pending':
                        raise ValueError('Only pending events can be moderated.')
                    c.execute('UPDATE events SET status=? WHERE id=?', (status, m[1]))
                    audit(c, user['id'], 'event_approved' if status == 'published' else 'event_rejected', 'event', int(m[1]))
                    return self.reply({'ok': True, 'status': status})
                if p == '/api/admin/bookings' and method == 'GET':
                    require(('admin',))
                    return self.reply([dict(r) for r in c.execute('''SELECT b.id,b.quantity,b.status,b.checked_in,b.created,
                        u.name user_name,u.email user_email,e.title event_title,e.id event_id
                        FROM bookings b JOIN users u ON u.id=b.user_id JOIN events e ON e.id=b.event_id
                        ORDER BY b.id DESC LIMIT 500''')])
                if p == '/api/admin/audit' and method == 'GET':
                    require(('admin',))
                    return self.reply([dict(r) for r in c.execute('''SELECT a.id,a.action,a.target_type,a.target_id,a.details,a.created,
                        COALESCE(u.email,'[deleted account]') actor_email
                        FROM audit_logs a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 200''')])
                if p == '/api/admin/users' and method == 'GET':
                    require(('admin',))
                    return self.reply([dict(r) for r in c.execute('SELECT id,name,email,role FROM users ORDER BY id')])
                m = re.fullmatch('/api/admin/users/(\\d+)', p)
                if m and method == 'PATCH':
                    require(('admin',))
                    role = data.get('role')
                    if role not in ('guest', 'host', 'admin'):
                        raise ValueError('Invalid role.')
                    if int(m[1]) == user['id']:
                        raise ValueError('Use another administrator to change your own role.')
                    target = c.execute('SELECT role FROM users WHERE id=?', (m[1],)).fetchone()
                    if not target:
                        return self.reply({'error': 'User not found.'}, 404)
                    c.execute('UPDATE users SET role=? WHERE id=?', (role, m[1]))
                    if target['role'] != role:
                        audit(c, user['id'], 'role_changed', 'user', int(m[1]), target['role'] + ' -> ' + role)
                    return self.reply({'ok': True})
                return self.reply({'error': 'Not found.'}, 404)
        except PermissionError as e:
            self.reply({'error': str(e)}, 403)
        except sqlite3.IntegrityError:
            self.reply({'error': 'That email is already registered, or the record is still in use.'}, 400)
        except (ValueError, KeyError, TypeError) as e:
            self.reply({'error': str(e) or 'Check the submitted values.'}, 400)
        except Exception:
            self.reply({'error': 'The request could not be completed.'}, 500)
if __name__ == '__main__':
    init()
    port = int(os.environ.get('PORT', '8740'))
    print(f'After Hours v0: http://127.0.0.1:{port}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', port), App).serve_forever()
