import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from cryptography.fernet import Fernet
from config import required_mfa_key, validate_startup

class SecretsManagementTests(unittest.TestCase):
    def test_missing_key_fails(self):
        with patch.dict(os.environ, {'AH_MFA_KEY': ''}):
            with self.assertRaisesRegex(ValueError, 'AH_MFA_KEY'):
                required_mfa_key()

    def test_placeholder_key_fails(self):
        with patch.dict(os.environ, {'AH_MFA_KEY': 'REPLACE_WITH_PERSISTENT_FERNET_KEY'}):
            with self.assertRaises(ValueError):
                required_mfa_key()

    def test_malformed_key_fails(self):
        with patch.dict(os.environ, {'AH_MFA_KEY': 'not-a-fernet-key'}):
            with self.assertRaisesRegex(ValueError, 'valid Fernet key'):
                required_mfa_key()

    def test_valid_key_remains_unchanged(self):
        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {'AH_MFA_KEY': key}):
            self.assertEqual(required_mfa_key(), key)
            self.assertEqual(required_mfa_key(), key)

    def test_missing_tls_fails_closed(self):
        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {'AH_MFA_KEY': key, 'AH_LOCAL_HTTP': '0', 'AH_TLS_CERT': '', 'AH_TLS_KEY': '', 'AH_HTTP_REDIRECT_PORT': ''}):
            with self.assertRaisesRegex(ValueError, 'HTTPS requires'):
                validate_startup()

    def test_local_http_requires_explicit_opt_in(self):
        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {'AH_MFA_KEY': key, 'AH_LOCAL_HTTP': '1', 'AH_TLS_CERT': '', 'AH_TLS_KEY': '', 'AH_HTTP_REDIRECT_PORT': '', 'AH_DEMO_ACCOUNTS': '0'}):
            validate_startup()

    def test_missing_cert_path_fails(self):
        key = Fernet.generate_key().decode()
        with patch.dict(os.environ, {'AH_MFA_KEY': key, 'AH_LOCAL_HTTP': '0', 'AH_TLS_CERT': '/nonexistent/cert.pem', 'AH_TLS_KEY': '/nonexistent/key.pem', 'AH_HTTP_REDIRECT_PORT': ''}):
            with self.assertRaisesRegex(ValueError, 'missing file'):
                validate_startup()

    def test_gitignore_covers_secrets(self):
        content = (Path(__file__).parent / '.gitignore').read_text()
        for pattern in ('.env', '*.pem', '*.key', 'certs/'):
            self.assertIn(pattern, content)

if __name__ == '__main__':
    unittest.main()
