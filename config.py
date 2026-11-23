"""Single source for local configuration: environment variables, optionally .env.
Never generates or rotates persistent encryption keys.
"""
import os
from pathlib import Path
from cryptography.fernet import Fernet
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / '.env', override=False)


def required_mfa_key():
    value = os.environ.get('AH_MFA_KEY', '').strip()
    if not value or value.startswith('REPLACE_') or value.startswith('replace_'):
        raise ValueError('AH_MFA_KEY is required: configure a persistent Fernet key in your private .env file or environment.')
    try:
        Fernet(value.encode('ascii'))
    except (ValueError, TypeError, UnicodeError):
        raise ValueError('AH_MFA_KEY must be a valid Fernet key. Restore the ORIGINAL key if MFA data already exists.') from None
    return value


def validate_startup():
    """Fail before starting listeners or changing the database."""
    required_mfa_key()
    http = os.environ.get('AH_LOCAL_HTTP', '0')
    demo = os.environ.get('AH_DEMO_ACCOUNTS', '0')
    if http not in ('0', '1'):
        raise ValueError('AH_LOCAL_HTTP must be 0 or 1.')
    if demo not in ('0', '1'):
        raise ValueError('AH_DEMO_ACCOUNTS must be 0 or 1.')
    cert, key = os.environ.get('AH_TLS_CERT', '').strip(), os.environ.get('AH_TLS_KEY', '').strip()
    if bool(cert) != bool(key):
        raise ValueError('Set both AH_TLS_CERT and AH_TLS_KEY, or neither.')
    if http == '0' and not (cert and key):
        raise ValueError('HTTPS requires AH_TLS_CERT and AH_TLS_KEY. Set AH_LOCAL_HTTP=1 only for intentional loopback HTTP testing.')
    if http == '1' and (cert or key):
        raise ValueError('AH_LOCAL_HTTP=1 cannot be combined with HTTPS certificate settings.')
    if os.environ.get('AH_HTTP_REDIRECT_PORT') and not cert:
        raise ValueError('AH_HTTP_REDIRECT_PORT requires HTTPS.')
    for name, path in (('AH_TLS_CERT', cert), ('AH_TLS_KEY', key)):
        if path and not Path(path).is_file():
            raise ValueError(f'{name} points to a missing file: {path}')
