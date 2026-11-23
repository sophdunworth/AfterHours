"""Section 9: regression checks for XSS-safe rendering and browser policy."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent

class XSSPreventionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = (ROOT / "app.js").read_text(encoding="utf-8")
        cls.server = (ROOT / "app.py").read_text(encoding="utf-8")
        cls.html = (ROOT / "index.html").read_text(encoding="utf-8")

    def test_html_escapes_all_five_special_characters(self):
        for entity in ("&amp;", "&lt;", "&gt;", "&quot;", "&#39;"):
            self.assertIn(entity, self.js)

    def test_image_sources_are_restricted_to_photo_identifiers(self):
        self.assertIn("SAFE_IMAGE_ID.test(e.image)", self.js)
        self.assertIn("FALLBACK_IMAGE_ID", self.js)
        self.assertIn("https://images.unsplash.com/${id}", self.js)

    def test_checkin_message_uses_text_content(self):
        self.assertIn("resultMessage.textContent", self.js)
        self.assertNotIn('querySelector("#checkResult").innerHTML', self.js)

    def test_form_errors_use_text_content(self):
        self.assertIn("p.textContent = err.message", self.js)

    def test_navigation_rejects_external_destinations(self):
        self.assertIn('path.startsWith("//")', self.js)
        self.assertIn('path.includes("\\\\")', self.js)

    def test_browser_policy_restricts_script_and_object_sources(self):
        for directive in ("script-src 'self'", "object-src 'none'",
                          "base-uri 'none'", "frame-ancestors 'none'",
                          "form-action 'self'"):
            self.assertIn(directive, self.server)

    def test_csp_allows_existing_fonts_and_images(self):
        self.assertIn("https://fonts.googleapis.com", self.server)
        self.assertIn("https://fonts.gstatic.com", self.server)
        self.assertIn("https://images.unsplash.com", self.server)

    def test_scripts_are_external_not_inline(self):
        self.assertIn('<script src="/app.js"></script>', self.html)
        self.assertNotIn("onerror=", self.html.lower())

if __name__ == "__main__":
    unittest.main()
