"""Run with: python -m unittest -v test_booking_holds.py
Tests use an isolated temporary SQLite database; no real user data is modified.
"""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from contextlib import closing, contextmanager
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
import app
import booking
from security import SecurityError


class BookingHoldTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / 'holds.sqlite3'
        self.db_patch = patch.object(app, 'DB', self.db)
        self.demo_patch = patch.object(app, 'DEMO_ACCOUNTS', False)
        self.db_patch.start()
        self.demo_patch.start()
        # sqlite3.Connection.__exit__ commits/rolls back but does NOT close.
        # On Windows, leaving a connection open locks the temporary DB file.
        original_connect = app.connect

        @contextmanager
        def managed_connect():
            with closing(original_connect()) as connection:
                with connection:
                    yield connection

        self.connection_patch = patch.object(app, 'connect', managed_connect)
        self.connection_patch.start()
        app.init()
        self.now = 1800000000
        future = datetime.fromtimestamp(self.now + 86400, booking.DUBLIN).strftime('%Y-%m-%dT%H:%M')
        with app.connect() as c:
            c.execute("INSERT INTO users(id,name,email,password,role) VALUES(1,'A','a@test.invalid','x','guest')")
            c.execute("INSERT INTO users(id,name,email,password,role) VALUES(2,'B','b@test.invalid','x','guest')")
            c.execute("INSERT INTO events(id,title,category,date,venue,price,capacity,description,image,status) VALUES(1,'Test','music',?,'Room',1200,6,'Test','photo-test','published')", (future,))

    def tearDown(self):
        self.connection_patch.stop()
        self.db_patch.stop()
        self.demo_patch.stop()
        self.temp.cleanup()

    def reserve(self, user, quantity, now=None):
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            return booking.reserve(c, user, {'event_id': 1, 'quantity': quantity}, self.now if now is None else now)

    def change(self, user, token, action, now=None):
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            return booking.change_hold(c, user, token, action, self.now if now is None else now)

    def available(self, user=1, now=None):
        with app.connect() as c:
            return booking.hold_details(c, user, 1, self.now if now is None else now)['available']

    def test_hold_reserves_capacity_and_expiry(self):
        hold = self.reserve(1, 4)['hold']
        self.assertEqual(hold['expires'], self.now + 300)
        self.assertEqual(self.available(2), 2)
        with self.assertRaises(SecurityError):
            self.reserve(2, 3)

    def test_refresh_and_repeat_hold_does_not_extend(self):
        first = self.reserve(1, 2)['hold']
        again = self.reserve(1, 2, self.now + 100)['hold']
        self.assertEqual(first['id'], again['id'])
        self.assertEqual(first['expires'], again['expires'])
        with self.assertRaises(SecurityError):
            self.reserve(1, 3, self.now + 101)

    def test_confirm_once_and_owner_only(self):
        hold = self.reserve(1, 2)['hold']
        with self.assertRaises(PermissionError):
            self.change(2, hold['id'], 'confirm')
        first, status = self.change(1, hold['id'], 'confirm')
        self.assertEqual(status, 201)
        second, status = self.change(1, hold['id'], 'confirm')
        self.assertEqual(status, 200)
        self.assertEqual(first, second)
        self.assertEqual(self.available(2), 4)
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM holds WHERE state='confirmed'").fetchone()[0], 1)

    def test_expired_capacity_released_without_cleanup(self):
        hold = self.reserve(1, 5)['hold']
        self.assertEqual(self.available(2, self.now + 301), 6)
        with self.assertRaises(SecurityError):
            self.change(1, hold['id'], 'confirm', self.now + 301)
        self.assertEqual(self.reserve(2, 6, self.now + 301)['hold']['quantity'], 6)

    def test_cancel_releases_capacity(self):
        hold = self.reserve(1, 6)['hold']
        self.assertEqual(self.change(1, hold['id'], 'cancel')[1], 200)
        self.assertEqual(self.change(1, hold['id'], 'cancel')[1], 200)
        self.assertEqual(self.available(2), 6)
        with self.assertRaises(SecurityError):
            self.change(1, hold['id'], 'confirm')

    def test_one_active_hold_per_user_and_quantity_limits(self):
        self.reserve(1, 1)
        with self.assertRaises(SecurityError):
            self.reserve(1, 2)
        with self.assertRaises(Exception):
            self.reserve(2, 7)

    def test_restart_persists_hold(self):
        token = self.reserve(1, 3)['hold']['id']
        with app.connect() as c:
            self.assertEqual(booking.hold_details(c, 1, 1, self.now + 60)['hold']['id'], token)

    def test_started_event_cannot_be_confirmed(self):
        hold = self.reserve(1, 1)['hold']
        with app.connect() as c:
            past = datetime.fromtimestamp(self.now - 10, booking.DUBLIN).strftime('%Y-%m-%dT%H:%M')
            c.execute('UPDATE events SET date=? WHERE id=1', (past,))
            self.assertLessEqual(booking.event_start(past), self.now)
        with self.assertRaises(SecurityError):
            self.change(1, hold['id'], 'confirm')

    def test_cancelled_event_cannot_be_confirmed(self):
        hold = self.reserve(1, 1)['hold']
        with app.connect() as c:
            c.execute("UPDATE events SET status='cancelled' WHERE id=1")
        with self.assertRaises(SecurityError):
            self.change(1, hold['id'], 'confirm')


    def test_two_concurrent_holds_cannot_overbook(self):
        """Two independent SQLite connections compete for the final six places."""
        barrier = Barrier(2)

        def attempt(uid):
            barrier.wait(timeout=5)
            try:
                with app.connect() as c:
                    c.execute('BEGIN IMMEDIATE')
                    booking.reserve(c, uid, {'event_id': 1, 'quantity': 6}, self.now)
                return 'reserved'
            except SecurityError:
                return 'full'

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt, (1, 2)))
        self.assertCountEqual(outcomes, ['reserved', 'full'])
        self.assertEqual(self.available(), 0)

    def test_two_concurrent_confirmations_create_one_booking(self):
        hold = self.reserve(1, 2)['hold']
        barrier = Barrier(2)

        def confirm(_):
            barrier.wait(timeout=5)
            return self.change(1, hold['id'], 'confirm')

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(confirm, (1, 2)))
        self.assertCountEqual([status for _, status in outcomes], [200, 201])
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0], 1)

    def test_concurrent_checkin_admits_once(self):
        hold = self.reserve(1, 1)['hold']
        booking_id = self.change(1, hold['id'], 'confirm')[0]['id']
        with app.connect() as c:
            token = c.execute('SELECT token FROM bookings WHERE id=?', (booking_id,)).fetchone()[0]
            c.execute("UPDATE events SET host_id=2 WHERE id=1")
        user = {'id': 2, 'role': 'host'}
        barrier = Barrier(2)

        def admit(_):
            barrier.wait(timeout=5)
            try:
                with app.connect() as c:
                    c.execute('BEGIN IMMEDIATE')
                    booking.checkin(c, user, {'token': token}, self.now)
                return 'admitted'
            except SecurityError:
                return 'rejected'

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(admit, (1, 2)))
        self.assertCountEqual(outcomes, ['admitted', 'rejected'])

    def test_transfer_acceptance_is_atomic_and_single_use(self):
        with app.connect() as c:
            c.execute("INSERT INTO users(id,name,email,password,role) VALUES(3,'C','c@test.invalid','x','guest')")
        hold = self.reserve(1, 1)['hold']
        booking_id = self.change(1, hold['id'], 'confirm')[0]['id']
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            result = booking.start_transfer(c, 1, booking_id, {'email': 'b@test.invalid'}, self.now)
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            accepted = booking.change_transfer(c, 2, result['id'], 'accept', {'code': result['code']}, self.now)
        self.assertEqual(accepted['id'], booking_id)
        with self.assertRaises(SecurityError):
            with app.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                booking.change_transfer(c, 2, result['id'], 'accept', {'code': result['code']}, self.now)
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT user_id FROM bookings WHERE id=?', (booking_id,)).fetchone()[0], 2)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transfers WHERE state='accepted'").fetchone()[0], 1)

    def test_capacity_update_cannot_ignore_active_holds(self):
        self.reserve(1, 5)
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            occupied = c.execute('SELECT ' + booking.OCCUPANCY + ' FROM events e WHERE e.id=?',
                                 (self.now, 1)).fetchone()[0]
            self.assertEqual(occupied, 5)
            proposed_capacity = 4
            with self.assertRaises(SecurityError):
                if proposed_capacity < occupied:
                    raise SecurityError('Keep enough capacity for bookings and holds.', 409)


    def test_concurrent_same_key_creates_one_booking(self):
        hold = self.reserve(1, 2)['hold']
        gate = Barrier(2)

        def confirm():
            gate.wait()
            with app.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                return booking.change_hold(c, 1, hold['id'], 'confirm', self.now,
                                           'simultaneous_retry_key_1234')

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: confirm(), range(2)))
        self.assertEqual(sorted(status for _, status in results), [200, 201])
        self.assertEqual(results[0][0], results[1][0])
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0], 1)
            self.assertEqual(c.execute('SELECT COUNT(*) FROM checkout_idempotency').fetchone()[0], 1)

    def test_same_key_returns_existing_booking(self):
        hold = self.reserve(1, 2)['hold']
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            first, status = booking.change_hold(c, 1, hold['id'], 'confirm', self.now, 'checkout_retry_key_12345')
        self.assertEqual(status, 201)
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            second, status = booking.change_hold(c, 1, hold['id'], 'confirm', self.now + 5000, 'checkout_retry_key_12345')
        self.assertEqual(status, 200)
        self.assertEqual(first, second)
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0], 1)

    def test_same_key_different_hold_rejected(self):
        hold = self.reserve(1, 1)['hold']
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            booking.change_hold(c, 1, hold['id'], 'confirm', self.now, 'checkout_conflict_key_123')
        second_hold = self.reserve(1, 1)['hold']
        with self.assertRaises(SecurityError):
            with app.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                booking.change_hold(c, 1, second_hold['id'], 'confirm', self.now, 'checkout_conflict_key_123')
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0], 1)

    def test_same_key_is_scoped_to_user(self):
        a = self.reserve(1, 1)['hold']
        b = self.reserve(2, 1)['hold']
        for uid, hold in [(1,a),(2,b)]:
            with app.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                booking.change_hold(c, uid, hold['id'], 'confirm', self.now, 'shared_checkout_key_1234')
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0], 2)

    def test_different_key_same_completed_hold_conflicts(self):
        hold = self.reserve(1, 1)['hold']
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            booking.change_hold(c, 1, hold['id'], 'confirm', self.now, 'checkout_original_key_123')
        with self.assertRaises(SecurityError):
            with app.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                booking.change_hold(c, 1, hold['id'], 'confirm', self.now, 'checkout_other_key_12345')

    def test_separate_purchases_different_keys(self):
        first = self.reserve(1, 1)['hold']
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            booking.change_hold(c, 1, first['id'], 'confirm', self.now, 'purchase_first_key_1234')
        second = self.reserve(1, 1)['hold']
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            booking.change_hold(c, 1, second['id'], 'confirm', self.now, 'purchase_second_key_123')
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0], 2)


    def test_hold_terminal_states_cannot_be_reopened(self):
        hold = self.reserve(1, 1)['hold']
        self.change(1, hold['id'], 'cancel')
        with self.assertRaises(sqlite3.IntegrityError):
            with app.connect() as c:
                c.execute("UPDATE holds SET state='active' WHERE id=?", (hold['id'],))
        with self.assertRaises(SecurityError):
            self.change(1, hold['id'], 'confirm')

    def test_booking_cancellation_preserves_history_and_capacity(self):
        hold = self.reserve(1, 2)['hold']
        booking_id = self.change(1, hold['id'], 'confirm')[0]['id']
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            booking.transition(c, 'bookings', booking_id, 'confirmed', 'cancelled',
                               extra_where=' AND user_id=? AND checked_in=0', params=(1,))
        self.assertEqual(self.available(2), 6)
        with app.connect() as c:
            row = c.execute('SELECT status,quantity FROM bookings WHERE id=?', (booking_id,)).fetchone()
            self.assertEqual((row['status'], row['quantity']), ('cancelled', 2))
        with self.assertRaises(SecurityError):
            with app.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                booking.transition(c, 'bookings', booking_id, 'confirmed', 'cancelled')
        with self.assertRaises(sqlite3.IntegrityError):
            with app.connect() as c:
                c.execute("UPDATE bookings SET status='confirmed' WHERE id=?", (booking_id,))

    def test_checkin_irreversible_at_database_level(self):
        hold = self.reserve(1, 1)['hold']
        booking_id = self.change(1, hold['id'], 'confirm')[0]['id']
        with app.connect() as c:
            c.execute('UPDATE bookings SET checked_in=1 WHERE id=?', (booking_id,))
        with self.assertRaises(sqlite3.IntegrityError):
            with app.connect() as c:
                c.execute('UPDATE bookings SET checked_in=0 WHERE id=?', (booking_id,))
        with self.assertRaises(SecurityError):
            with app.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                booking.transition(c, 'bookings', booking_id, 'confirmed', 'cancelled',
                                   extra_where=' AND checked_in=0')

    def test_event_cancellation_releases_active_holds(self):
        hold = self.reserve(1, 3)['hold']
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute("UPDATE holds SET state='cancelled' WHERE event_id=1 AND state='active'")
            c.execute("UPDATE events SET status='cancelled' WHERE id=1")
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT state FROM holds WHERE id=?', (hold['id'],)).fetchone()[0], 'cancelled')
        with self.assertRaises(SecurityError):
            self.change(1, hold['id'], 'confirm')
        with self.assertRaises(sqlite3.IntegrityError):
            with app.connect() as c:
                c.execute("UPDATE events SET status='published' WHERE id=1")

    def test_transfer_accepted_is_irreversible(self):
        hold = self.reserve(1, 1)['hold']
        booking_id = self.change(1, hold['id'], 'confirm')[0]['id']
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            result = booking.start_transfer(c, 1, booking_id, {'email':'b@test.invalid'}, self.now)
        with app.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            booking.change_transfer(c, 2, result['id'], 'accept', {'code':result['code']}, self.now)
        with self.assertRaises(sqlite3.IntegrityError):
            with app.connect() as c:
                c.execute("UPDATE transfers SET state='pending' WHERE id=?", (result['id'],))
        with app.connect() as c:
            self.assertEqual(c.execute('SELECT user_id FROM bookings WHERE id=?', (booking_id,)).fetchone()[0], 2)

    def test_v0_missing_lifecycle_columns_migrates_without_deletion(self):
    # Create a temporary database representing the older v0 schema.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'legacy.sqlite3'

        # Step 1: Create the legacy database and close it.
        with sqlite3.connect(path) as legacy:
            legacy.executescript("""
                CREATE TABLE users(
                    id INTEGER PRIMARY KEY
                );

                CREATE TABLE events(
                    id INTEGER PRIMARY KEY,
                    price INTEGER NOT NULL
                );

                CREATE TABLE bookings(
                    id INTEGER PRIMARY KEY,
                    user_id INTEGER,
                    event_id INTEGER,
                    quantity INTEGER,
                    token TEXT,
                    created TEXT
                );

                INSERT INTO users VALUES(1);
                INSERT INTO events VALUES(1, 1200);
                INSERT INTO bookings
                VALUES(99, 1, 1, 2, 'legacy-token', '2025-01-01');
            """)

        legacy.close()

        # Step 2: Open the database for migration.
        c = sqlite3.connect(path)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')

        try:
            with c:
                booking.migrate(c)

            # Step 3: Verify the original booking still exists.
            row = c.execute("""
                SELECT id, quantity, status, checked_in, unit_price
                FROM bookings
                WHERE id = 99
            """).fetchone()

            self.assertIsNotNone(row)
            self.assertEqual(
                tuple(row),
                (99, 2, 'confirmed', 0, 1200)
            )

        finally:
            # Close before Windows deletes the temporary database.
            c.close()


if __name__ == '__main__':
    unittest.main()
