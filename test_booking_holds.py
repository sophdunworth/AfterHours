"""Run with: python -m unittest -v test_booking_holds.py
Tests use an isolated temporary SQLite database; no real user data is modified.
"""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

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
        app.init()
        self.now = 1800000000
        future = datetime.fromtimestamp(self.now + 86400, booking.DUBLIN).strftime('%Y-%m-%dT%H:%M')
        with app.connect() as c:
            c.execute("INSERT INTO users(id,name,email,password,role) VALUES(1,'A','a@test.invalid','x','guest')")
            c.execute("INSERT INTO users(id,name,email,password,role) VALUES(2,'B','b@test.invalid','x','guest')")
            c.execute("INSERT INTO events(id,title,category,date,venue,price,capacity,description,image,status) VALUES(1,'Test','music',?,'Room',1200,6,'Test','photo-test','published')", (future,))

    def tearDown(self):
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
        with self.assertRaises(SecurityError):
            self.change(1, hold['id'], 'confirm')

    def test_cancelled_event_cannot_be_confirmed(self):
        hold = self.reserve(1, 1)['hold']
        with app.connect() as c:
            c.execute("UPDATE events SET status='cancelled' WHERE id=1")
        with self.assertRaises(SecurityError):
            self.change(1, hold['id'], 'confirm')


if __name__ == '__main__':
    unittest.main()
