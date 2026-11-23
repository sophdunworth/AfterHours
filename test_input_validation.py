"""Run: python -m unittest -v test_input_validation.py"""
import unittest
import booking
from security import InputError


class InputValidationTests(unittest.TestCase):
    def rejects(self, fn, *args):
        with self.assertRaises(InputError):
            fn(*args)

    def event(self, **changes):
        data = dict(title='Concert', category='music', date='2027-01-20T19:30',
                    venue='Hall', price='12.50', capacity=30,
                    description='Live show', image='photo-example', status='published')
        data.update(changes)
        return data

    def test_identifiers_reject_non_strings_and_invalid_numbers(self):
        for value in (None, 3, True, '', '0', '-1', '1.2', '1 OR 1=1'):
            self.rejects(booking.identifier, value)
        self.assertEqual(booking.identifier('123'), 123)

    def test_quantities_reject_boolean_float_and_out_of_range(self):
        for value in (True, False, 1.0, '1', 0, 7, -1):
            self.rejects(booking.integer, value, 1, 6)
        self.assertEqual(booking.integer(6, 1, 6), 6)

    def test_unknown_or_missing_fields_rejected(self):
        self.rejects(booking.fields, {'event_id': 1, 'quantity': 1, 'price': 0}, 'event_id', 'quantity')
        self.rejects(booking.fields, {'event_id': 1}, 'event_id', 'quantity')
        self.rejects(booking.fields, None, 'event_id')

    def test_event_capacity_and_price_rejected(self):
        for value in (True, 0, 100001, '30', 1.2):
            self.rejects(booking.event_values, self.event(capacity=value))
        for value in (0, 12, -1, '1.234', '100000', 'NaN', '1e3'):
            self.rejects(booking.event_values, self.event(price=value))
        self.assertEqual(booking.event_values(self.event())[4], 1250)

    def test_event_date_rejected(self):
        for value in ('2027-02-30T12:00', '2027-01-20', '2027-01-20T25:00',
                      '2027-01-20T12:00Z', 123):
            self.rejects(booking.event_values, self.event(date=value))

    def test_event_status_category_and_extra_fields(self):
        for changes in ({'status': 'admin'}, {'status': 123}, {'category': []},
                        {'category': 'unknown'}, {'host_id': 1}):
            self.rejects(booking.event_values, self.event(**changes))

    def test_text_length_and_control_characters(self):
        for value in ('', ' ', 'x' * 121, 'bad\x00title', 12):
            self.rejects(booking.event_values, self.event(title=value))

    def test_recipient_email_format(self):
        for value in ('', 'bad', 'a@b@c', 'a\nb@c.com', 'a@b.com\x00', None):
            self.assertFalse(booking.valid_email(value))
        self.assertTrue(booking.valid_email('recipient@example.com'))


if __name__ == '__main__':
    unittest.main()
