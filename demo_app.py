"""Standalone demo ONLY. Do not replace your existing app.py with this file."""
import os
import sqlite3
from flask import Flask, redirect, session, url_for, request
from flask_wtf.csrf import CSRFProtect
from ticket_transfer import transfer_bp, init_transfer_tables

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'demo-only-change-me')
app.config['DATABASE'] = os.path.join(os.path.dirname(__file__), 'afterhours_demo.db')
CSRFProtect(app)
app.register_blueprint(transfer_bp)

with app.app_context():
    conn = sqlite3.connect(app.config['DATABASE'])
    conn.executescript('''
      CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE);
      CREATE TABLE IF NOT EXISTS tickets (id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL REFERENCES users(id), event_name TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active');
      INSERT OR IGNORE INTO users(id,email) VALUES (1,'alice@example.com'),(2,'bob@example.com');
      INSERT OR IGNORE INTO tickets(id,owner_id,event_name,status) VALUES (1,1,'AfterHours Live','active');
    ''')
    conn.commit()
    conn.close()
    init_transfer_tables()

@app.route('/')
def index():
    return '<h1>AfterHours transfer demo</h1><p>Choose demo account: <a href="/demo-login/1">Alice</a> or <a href="/demo-login/2">Bob</a></p><p>Demo logins must never be used in production.</p>'

@app.route('/demo-login/<int:uid>')
def demo_login(uid):
    if uid not in (1,2):
        return 'Not found',404
    session.clear()
    session['user_id']=uid
    return redirect(url_for('ticket_transfer.my_tickets'))

if __name__ == '__main__':
    app.run(debug=False)
