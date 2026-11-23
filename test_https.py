"""Section 10: static configuration and TLS safety regression checks."""
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent
class HTTPSConfigurationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (ROOT/'app.py').read_text(encoding='utf-8')
        cls.script = (ROOT/'start-https.ps1').read_text(encoding='utf-8')
    def test_tls_minimum_version(self):
        self.assertIn('ssl.TLSVersion.TLSv1_2', self.app)
    def test_secure_cookie_setting(self):
        self.assertIn("value += '; Secure'", self.app)
        self.assertIn('HttpOnly; SameSite=Lax; Path=/', self.app)
    def test_tls_cert_and_key_required(self):
        self.assertIn('AH_TLS_CERT', self.app)
        self.assertIn('AH_TLS_KEY', self.app)
        self.assertIn('COOKIE_SECURE != bool(cert)', self.app)
    def test_redirect_is_configured_not_host_header(self):
        self.assertIn('self.server.https_origin + path', self.app)
        self.assertIn('parsed.query', self.app)
    def test_hsts_only_for_tls(self):
        self.assertIn("if getattr(self.server, 'tls_context', None) is not None:", self.app)
        self.assertIn('Strict-Transport-Security', self.app)
    def test_loopback_binding(self):
        self.assertIn("AppServer(('127.0.0.1', port), App)", self.app)
    def test_script_uses_tls_and_redirect(self):
        self.assertIn('python app.py', self.script)
        config = (ROOT / 'config.py').read_text(encoding='utf-8')
        self.assertIn("AH_LOCAL_HTTP", config)
        self.assertIn("AH_HTTP_REDIRECT_PORT", config)
        self.assertIn("AH_TLS_CERT", config)
        self.assertIn("AH_TLS_KEY", config)
if __name__ == '__main__': unittest.main()
