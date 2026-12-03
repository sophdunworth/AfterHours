"""Shared session, authorization, throttling and audit controls."""
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import HTTPSConnection, HTTPException

from cryptography.fernet import Fernet
from config import required_mfa_key

# Both mappings are process-local and used under app.LOCK.
SESSIONS = {}
LIMITS = {}
MAX_SESSIONS = 4096
MAX_LIMITS = 8192
COMMON_PASSWORDS = frozenset({
    'password', 'password1', 'password123', '12345678', '123456789',
    'qwerty123', 'letmein123', 'iloveyou', 'admin123', 'afterhours2026!',
})


class InputError(ValueError):
    pass


class SecurityError(Exception):
    def __init__(self, message, status, headers=None):
        super().__init__(message)
        self.status = status
        self.headers = headers


@dataclass
class Session:
    user_id: int
    role: str
    stage: str
    csrf: str
    created: float
    last_seen: float

    def expired(self, now):
        if self.stage != 'full':
            return now - self.created >= 300
        return now - self.created >= 8 * 3600 or now - self.last_seen >= 1800


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def audit(action, outcome, actor=None, target=None):
    print(json.dumps({
        'time': datetime.now(timezone.utc).isoformat(),
        'action': action, 'outcome': outcome, 'actor': actor, 'target': target,
    }), file=sys.stderr, flush=True)


def create_session(user_id, role, stage):
    now = time.monotonic()
    for key, session in list(SESSIONS.items()):
        if session.expired(now):
            del SESSIONS[key]
            audit('session_expired', 'success', session.user_id)
    if len(SESSIONS) >= MAX_SESSIONS:
        raise SecurityError('Session capacity reached. Try again shortly.', 503)
    token = secrets.token_urlsafe(32)
    session = Session(user_id, role, stage, secrets.token_urlsafe(32), now, now)
    SESSIONS[digest(token)] = session
    return token, session


def invalidate_user(user_id):
    for key, session in list(SESSIONS.items()):
        if session.user_id == user_id:
            del SESSIONS[key]
    audit('sessions_invalidated', 'success', user_id)


def require_user(user, roles=None):
    if user is None:
        raise PermissionError('Please log in to continue.')
    if roles and user['role'] not in roles:
        raise PermissionError('You do not have permission to perform this action.')


def manages_event(user, host_id):
    return user is not None and (
        user['role'] == 'admin' or (user['role'] == 'host' and user['id'] == host_id)
    )


def rate_limit(action, keys, actor=None, window=300):
    """Check all (scope, identifier, limit) buckets before counting an attempt."""
    now = time.monotonic()
    for key, (_, expiry) in list(LIMITS.items()):
        if expiry <= now:
            del LIMITS[key]
    buckets = [(action, scope, identifier) for scope, identifier, _ in keys]
    if len(LIMITS) + sum(bucket not in LIMITS for bucket in buckets) > MAX_LIMITS:
        audit(action, 'limiter_capacity', actor)
        raise SecurityError('Try again shortly.', 429, {'Retry-After': '60'})
    for bucket, (_, _, limit) in zip(buckets, keys):
        count, expiry = LIMITS.get(bucket, (0, now + window))
        if count >= limit:
            audit(action, 'rate_limited', actor)
            raise SecurityError('Too many attempts. Try again later.', 429,
                                {'Retry-After': str(max(1, int(expiry - now) + 1))})
    for bucket in buckets:
        count, expiry = LIMITS.get(bucket, (0, now + window))
        LIMITS[bucket] = count + 1, expiry


def check_password(password):
    if password.strip().casefold() in COMMON_PASSWORDS:
        raise InputError('Choose a less common password.')
    # SHA-1 is required by the Pwned Passwords range API.
    # It is not used for storing account passwords.
    full_hash = hashlib.sha1(
        password.encode(),
        usedforsecurity=False
    ).hexdigest().upper()
    connection = HTTPSConnection('api.pwnedpasswords.com', port=443, timeout=3)
    try:
        connection.request('GET', '/range/' + full_hash[:5],
                           headers={'Add-Padding': 'true', 'User-Agent': 'AfterHours/2'})
        with connection.getresponse() as response:
            if response.status != 200:
                raise ValueError('Unexpected password check HTTP status.')
            result = response.read(100_001).decode('ascii')
        lines = result.splitlines()
        if len(result) > 100_000 or not lines or any(
            not re.fullmatch(r'[0-9A-F]{35}:[0-9]{1,12}', line) for line in lines
        ):
            raise ValueError('Invalid password check response.')
    except (OSError, ValueError, HTTPException):
        audit('password_screening', 'unavailable')
        raise SecurityError('Password screening is temporarily unavailable. Try again later.', 503) from None
    finally:
        connection.close()
    if any(line[:35] == full_hash[5:] and int(line[36:]) for line in lines):
        raise InputError('Choose a password that has not appeared in a data breach.')


def mfa_cipher():
    try:
        return Fernet(required_mfa_key().encode())
    except (ValueError, TypeError):
        raise SecurityError('Administrator MFA is temporarily unavailable.', 503) from None


def csrf_valid(provided, expected):
    return provided.isascii() and hmac.compare_digest(provided, expected)
