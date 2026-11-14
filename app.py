"""AfterHours ticket-transfer starter, launched with python app.py.
Separate from the user's original AfterHours application until its schema is available.
"""
import os
import sqlite3
from pathlib import Path
from flask import Flask, flash, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash
from ticket_transfer import transfer_bp, init_transfer_tables

ROOT = Path(__file__).resolve().parent
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'local-development-only-change-this-secret')
app.config['DATABASE'] = str(ROOT / 'afterhours.db')
CSRFProtect(app)
app.register_blueprint(transfer_bp)

with app.app_context():
    conn = sqlite3.connect(app.config['DATABASE'])
    conn.execute('PRAGMA foreign_keys=ON')
    conn.executescript('''
      CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL
      );
      CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_id INTEGER NOT NULL REFERENCES users(id),
        event_name TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active'
          CHECK(status IN ('active','cancelled','used'))
      );
    ''')
    conn.commit()
    conn.close()
    init_transfer_tables()

@app.route('/')
def index():
    if session.get('user_id'):
        return redirect(url_for('ticket_transfer.my_tickets'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        password = request.form.get('password','')
        if '@' not in email or len(email)>254 or len(password)<8:
            flash('Use a valid email and a password of at least 8 characters.', 'error')
        else:
            try:
                with sqlite3.connect(app.config['DATABASE']) as conn:
                    conn.execute('INSERT INTO users(email,password_hash) VALUES (?,?)', (email,generate_password_hash(password)))
                flash('Account created. Please log in.', 'success')
                return redirect(url_for('login'))
            except sqlite3.IntegrityError:
                flash('Email already registered.', 'error')
    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        password = request.form.get('password','')
        conn = sqlite3.connect(app.config['DATABASE'])
        conn.row_factory = sqlite3.Row
        user = conn.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
        conn.close()
        if user and check_password_hash(user['password_hash'],password):
            session.clear()
            session['user_id'] = user['id']
            return redirect(url_for('ticket_transfer.my_tickets'))
        flash('Invalid email or password.', 'error')
    return render_template('login.html')

@app.post('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.post('/sample-ticket')
def sample_ticket():
    uid = session.get('user_id')
    if uid is None:
        return redirect(url_for('login'))
    # Local starter only; replace with your actual paid booking route.
    with sqlite3.connect(app.config['DATABASE']) as conn:
        conn.execute('INSERT INTO tickets(owner_id,event_name,status) VALUES (?,?,?)', (uid,'Velvet Sessions','active'))
    flash('Sample ticket added for local testing.', 'success')
    return redirect(url_for('ticket_transfer.my_tickets'))

if __name__ == '__main__':
    app.run(debug=os.environ.get('FLASK_DEBUG') == '1')
