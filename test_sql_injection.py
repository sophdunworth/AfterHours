"""SQL injection regression tests. Run with python -m unittest -v test_sql_injection.py"""
import sqlite3
import unittest
import booking


class SQLInjectionTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(':memory:')
        self.c.execute('CREATE TABLE bookings(id INTEGER PRIMARY KEY, user_id INTEGER, status TEXT, checked_in INTEGER)')
        self.c.executemany('INSERT INTO bookings VALUES(?,?,?,?)', [(1, 7, 'confirmed', 0), (2, 8, 'confirmed', 0)])

    def tearDown(self):
        self.c.close()

    def test_user_supplied_sql_cannot_be_a_table_name(self):
        with self.assertRaises(ValueError):
            booking.transition(self.c, 'bookings; DROP TABLE bookings;--', 1, 'confirmed', 'cancelled')
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0], 2)

    def test_unapproved_where_sql_is_rejected(self):
        with self.assertRaises(ValueError):
            booking.transition(self.c, 'bookings', 1, 'confirmed', 'cancelled', extra_where=' OR 1=1 --')
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM bookings').fetchone()[0], 2)

    def test_ownership_condition_is_parameterised(self):
        booking.transition(self.c, 'bookings', 1, 'confirmed', 'cancelled',
                           extra_where=' AND user_id=? AND checked_in=0', params=(7,))
        self.assertEqual(self.c.execute('SELECT status FROM bookings WHERE id=1').fetchone()[0], 'cancelled')
        self.assertEqual(self.c.execute('SELECT status FROM bookings WHERE id=2').fetchone()[0], 'confirmed')

    def test_wrong_owner_cannot_update_booking(self):
        from security import SecurityError
        with self.assertRaises(SecurityError):
            booking.transition(self.c, 'bookings', 1, 'confirmed', 'cancelled',
                               extra_where=' AND user_id=? AND checked_in=0', params=(8,))
        self.assertEqual(self.c.execute('SELECT status FROM bookings WHERE id=1').fetchone()[0], 'confirmed')

    def test_sql_payload_as_value_cannot_change_other_rows(self):
        with self.assertRaises(Exception):
            booking.transition(self.c, 'bookings', '1 OR 1=1', 'confirmed', 'cancelled')
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM bookings WHERE status=?', ('confirmed',)).fetchone()[0], 2)


if __name__ == '__main__':
    unittest.main()
