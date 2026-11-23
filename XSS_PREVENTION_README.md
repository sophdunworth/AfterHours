# Section 9 — Cross-Site Scripting (XSS) Prevention

## Implementation
- Kept the existing `esc()` HTML encoding for event titles, descriptions, venue names, user/profile names, host/attendee names, search results and transfer information. These fields are plain text, not formatted HTML.
- Existing error and toast messages use `textContent`; check-in success messages now also use `textContent` and DOM element creation instead of interpolating a response into `innerHTML`.
- Restricted dynamic image URLs to server-validated Unsplash photo IDs, with a fixed fallback image. The server already validates photo IDs in `booking.py`.
- Restricted client-side route navigation to local paths and rejected scheme-relative URLs, backslashes and control characters.
- Extended existing CSP with `object-src 'none'`; HTTPS mode also enables `upgrade-insecure-requests`. The policy retains local scripts, the existing inline styles, Google Fonts and Unsplash images. Existing `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Permissions-Policy` remain.
- No rich-text HTML support was added: event descriptions are plain text and **must not** be passed to a sanitiser or rendered as HTML.

## Important limits
- Existing `innerHTML` usage remains for application-owned page templates. User-controlled plain-text values must always be escaped with `esc()` before interpolation; do not insert raw user content.
- `style-src 'unsafe-inline'` remains for compatibility with existing inline styling. Remove it only after migrating inline styles to CSS classes and testing the interface.
- This is not a browser penetration test. Manually verify event, profile, transfer, admin, search and error pages using text such as `<img src=x onerror=alert(1)>`; it must display as text, not execute.
- Test both HTTP local mode and HTTPS deployment, especially CSP violations in browser developer tools.

## Install
1. Back up the project and database.
2. Copy `app.py`, `app.js`, and `test_xss_prevention.py` into your current AfterHours folder. Keep your existing SQLite database.
3. Run `python -m unittest -v test_booking_holds.py test_input_validation.py test_sql_injection.py test_xss_prevention.py`.
4. Check the website appearance and functionality in a browser. Do not overwrite the existing database.
