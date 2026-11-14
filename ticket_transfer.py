"""AfterHours ticket-transfer Blueprint. SQLite example; adapt table names to your app."""
import os
import sqlite3
from datetime import datetime, timezone
from flask import Blueprint, current_app, g, abort, flash, redirect, render_template, request, session, url_for

transfer_bp = Blueprint('ticket_transfer', __name__)

def db():
    if 'ticket_db' not in g:
        path = current_app.config['DATABASE']
        g.ticket_db = sqlite3.connect(path, timeout=10)
        g.ticket_db.row_factory = sqlite3.Row
        g.ticket_db.execute('PRAGMA foreign_keys=ON')
    return g.ticket_db

@transfer_bp.teardown_app_request
def close_db(error=None):
    conn = g.pop('ticket_db', None)
    if conn is not None:
        conn.close()

def current_user_id():
    # IMPORTANT: align with the key set by your existing login route.
    return session.get('user_id')

def require_user():
    uid = current_user_id()
    if uid is None:
        abort(401, description='Please log in first.')
    return uid

def init_transfer_tables():
    conn = db()
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS notifications (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      user_id INTEGER NOT NULL REFERENCES users(id),
      ticket_id INTEGER NOT NULL REFERENCES tickets(id),
      message TEXT NOT NULL,
      is_read INTEGER NOT NULL DEFAULT 0 CHECK(is_read IN (0,1)),
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS ticket_transfer_audit (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      ticket_id INTEGER NOT NULL REFERENCES tickets(id),
      sender_id INTEGER NOT NULL REFERENCES users(id),
      recipient_id INTEGER NOT NULL REFERENCES users(id),
      transferred_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read);
    ''')
    conn.commit()

@transfer_bp.route('/my-tickets')
def my_tickets():
    uid = require_user()
    tickets = db().execute('''SELECT t.id, t.event_name, t.status FROM tickets t
                              WHERE t.owner_id=? ORDER BY t.id DESC''', (uid,)).fetchall()
    return render_template('my_tickets.html', tickets=tickets)

@transfer_bp.route('/tickets/<int:ticket_id>/transfer', methods=['GET', 'POST'])
def transfer_ticket(ticket_id):
    uid = require_user()
    conn = db()
    ticket = conn.execute('SELECT * FROM tickets WHERE id=?', (ticket_id,)).fetchone()
    if ticket is None:
        abort(404)
    if ticket['owner_id'] != uid:
        abort(403)
    if ticket['status'] != 'active':
        abort(400, description='Only active tickets can be transferred.')
    if request.method == 'GET':
        return render_template('transfer_ticket.html', ticket=ticket)

    # Requires Flask-WTF CSRFProtect enabled in app.py (see README).
    email = request.form.get('recipient_email', '').strip().lower()
    if not email or len(email) > 254:
        flash('Enter a valid recipient email.', 'error')
        return redirect(url_for('.transfer_ticket', ticket_id=ticket_id))
    recipient = conn.execute('SELECT id FROM users WHERE lower(email)=?', (email,)).fetchone()
    if recipient is None:
        flash('No registered account was found for that email.', 'error')
        return redirect(url_for('.transfer_ticket', ticket_id=ticket_id))
    recipient_id = recipient['id']
    if recipient_id == uid:
        flash('You cannot transfer a ticket to yourself.', 'error')
        return redirect(url_for('.transfer_ticket', ticket_id=ticket_id))
    now = datetime.now(timezone.utc).isoformat()
    try:
        conn.execute('BEGIN IMMEDIATE')
        result = conn.execute('''UPDATE tickets SET owner_id=?
                                 WHERE id=? AND owner_id=? AND status='active' ''',
                              (recipient_id, ticket_id, uid))
        if result.rowcount != 1:
            conn.rollback()
            abort(409, description='Ticket ownership changed. Please refresh.')
        conn.execute('''INSERT INTO notifications(user_id, ticket_id, message, created_at)
                        VALUES (?, ?, ?, ?)''',
                     (recipient_id, ticket_id, f'You received a ticket for {ticket["event_name"]}.', now))
        conn.execute('''INSERT INTO ticket_transfer_audit(ticket_id, sender_id, recipient_id, transferred_at)
                        VALUES (?, ?, ?, ?)''', (ticket_id, uid, recipient_id, now))
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        current_app.logger.exception('Ticket transfer failed')
        abort(500)
    flash('Ticket transferred successfully.', 'success')
    return redirect(url_for('.my_tickets'))

@transfer_bp.route('/notifications')
def notifications():
    uid = require_user()
    items = db().execute('''SELECT * FROM notifications WHERE user_id=?
                            ORDER BY created_at DESC LIMIT 100''', (uid,)).fetchall()
    return render_template('notifications.html', notifications=items)

@transfer_bp.route('/notifications/<int:notification_id>/read', methods=['POST'])
def read_notification(notification_id):
    uid = require_user()
    conn = db()
    conn.execute('UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?', (notification_id, uid))
    conn.commit()
    return redirect(url_for('.notifications'))

@transfer_bp.app_context_processor
def inject_notification_count():
    uid = current_user_id()
    if uid is None:
        return {'unread_notifications': 0}
    count = db().execute('SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0', (uid,)).fetchone()[0]
    return {'unread_notifications': count}
