"""Run with: python -m unittest -v test_booking_holds.py
Tests use an isolated temporary SQLite database; no real user data is modified.
"""
import sqlite3
from contextlib import closing, contextmanager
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