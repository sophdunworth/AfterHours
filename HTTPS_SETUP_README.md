# Section 10 — HTTPS encryption (local assessment setup)

## Architecture
The existing AfterHours application uses Python `http.server` and a built-in `ssl.SSLContext` (TLS 1.2 minimum). The application listens on loopback `127.0.0.1:8740`; an optional HTTP listener on `127.0.0.1:8741` redirects GET/HEAD requests to HTTPS. The redirect uses the configured HTTPS origin, never the untrusted `Host` header. It preserves query strings. No public deployment or reverse proxy is claimed.

## Certificate on Windows (recommended: mkcert)
1. Install **mkcert** from its official project instructions: https://github.com/FiloSottile/mkcert . It creates a development-only local certificate authority; **never** use this CA for public websites or share its private key.
2. In PowerShell in the AfterHours project folder:
   ```powershell
   mkcert -install
   New-Item -ItemType Directory -Force certs | Out-Null
   mkcert -cert-file certs/localhost.pem -key-file certs/localhost-key.pem localhost 127.0.0.1 ::1
   ```
3. Install Python requirements if necessary: `py -m pip install -r requirements.txt`.
4. Start with `.\start-https.ps1` (if PowerShell blocks local scripts, use `powershell -ExecutionPolicy Bypass -File .\start-https.ps1` for this run only).
5. Visit `https://127.0.0.1:8740` (or `https://localhost:8740`) and check the certificate is trusted. Visit `http://127.0.0.1:8741/discover?test=1` and verify a redirect to `https://127.0.0.1:8740/discover?test=1`.

The certificate/key are stored under `certs/` and ignored by Git. Do not commit certificates, private keys, session secrets, or database files. Back up your database before changing the project. The default port 8740 remains unchanged.

## Cookies and Person 1 coordination
In HTTPS mode `AH_LOCAL_HTTP=0`, the app adds `Secure` to its `ah_session` cookie; it already uses `HttpOnly`, `SameSite=Lax`, and `Path=/`. **Person 1** should confirm that authentication, login/logout, MFA, CSRF, ticket purchase, and transfer flows work with the HTTPS URL. A Secure cookie is not sent over ordinary HTTP. Avoid mixing `localhost` and `127.0.0.1` during one login session because cookies are host-scoped. Local HTTP testing is permitted only when explicitly setting `AH_LOCAL_HTTP=1` and *removing* TLS certificate variables; do not use that mode for assessment of HTTPS.

## Forwarded headers and proxies
There is **no reverse proxy in this assessment setup**. The app does not use `X-Forwarded-For`, `X-Forwarded-Proto`, or `Forwarded` to determine client identity or security state. Do not enable generic proxy-header trust. If later deploying behind a reverse proxy, bind the backend to loopback, configure a specific trusted proxy IP, strip inbound forwarded headers at the proxy, set only approved headers, and document proxy TLS termination separately. Do not expose the built-in development server publicly.

## Browser security
The HTTPS server adds `Strict-Transport-Security: max-age=300` only on TLS responses. The short duration is intentional for a local assessment; do not set `includeSubDomains` or `preload` on localhost. Existing CSP, X-Content-Type-Options, Referrer-Policy and X-Frame-Options remain. Browser TLS warnings indicate certificate installation or hostname issues; do not bypass them for the demonstration.

## Checks
Run: `py -m unittest -v test_booking_holds.py test_input_validation.py test_sql_injection.py test_xss_prevention.py test_https.py`
In browser developer tools confirm `https://` scheme, valid certificate, `Secure; HttpOnly; SameSite=Lax` on `ah_session`, HSTS only on HTTPS, and no mixed content or CSP errors. Verify login, booking, transfers and images/fonts. A loopback HTTPS demonstration is not a public deployment.
