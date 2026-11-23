# Section 11 — Secure secrets management

## Approach
The **single configuration interface** is environment variables, optionally loaded from an untracked local `.env` file by `python-dotenv`. Actual environment variables take precedence. `config.py` validates all required settings before database initialization or listener startup. `AH_MFA_KEY` is required even if no administrator has enrolled yet, so an accidental key change cannot go unnoticed.

## Setup on Windows (PowerShell)
1. Back up the application **and its existing database and MFA key** before updating. Do not overwrite your existing `.env` if it already contains the original key.
2. Install dependencies: `python -m pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` (only on your own computer). `.env` is excluded by `.gitignore` and delivery archives.
4. Generate a Fernet key **once** using `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Store the key in your local `.env` as `AH_MFA_KEY=...` (not in Git, messages, screenshots or logs). If your database already has MFA enrollment records, **use the existing original key instead of generating a new one**. Losing the original key makes those MFA records unreadable.
5. Follow `HTTPS_SETUP_README.md` to generate a trusted localhost certificate in `certs/`. Put the certificate paths in `.env`; private keys and certs are excluded from Git and the ZIP.
6. Run `.\start-https.ps1`, or `python app.py`. The app reports which named setting is missing or malformed, without echoing its value.
7. Test with `python -m unittest -v test_secrets_management.py` and then run the complete test suite.

## Working with Person 1
- Person 1 owns MFA enrollment and any password-screening service changes. Share **configuration variable names only**, never the real key. Keep `AH_MFA_KEY` unchanged when updating code or restarting the app.
- Password breach checking currently calls the public Pwned Passwords range API and does not require a password service credential. If that service changes, add a separately named environment variable, and never expose it in frontend code.
- The local demonstration's `AH_DEMO_ACCOUNTS` must remain `0` unless deliberately enabling demo accounts in an isolated environment. The hardcoded demo password is not a production credential.
- One-time MFA approval codes are written to a restricted file outside the repository rather than stdout. Delete the file securely after use. Do not add it to delivery archives.
- Never commit `.env`, TLS private keys, live SQLite databases, screenshots containing secrets, or authentication logs. Git ignore does not remove secrets already committed; if exposed, rotate the affected credential and remove it from history according to your team's procedure.

## Environment variables
| Name | Purpose |
|---|---|
| `AH_MFA_KEY` | **Required** persistent Fernet encryption key for administrator MFA data |
| `AH_TLS_CERT` | HTTPS certificate file path |
| `AH_TLS_KEY` | HTTPS private key file path |
| `AH_LOCAL_HTTP` | `0` for HTTPS, `1` for explicit loopback HTTP testing |
| `AH_HTTP_REDIRECT_PORT` | Optional HTTP-to-HTTPS redirect port |
| `PORT` | HTTPS (or local HTTP) listener port; default 8740 |
| `AH_DEMO_ACCOUNTS` | `0` normally; `1` only for isolated demo data |
| `AH_MFA_APPROVAL_FILE` | Optional secure local path for one-time admin enrollment approval code |

## Verification and limits
Tests verify missing/invalid key errors and the absence of silent key rotation. Startup validates certificate file paths; browser TLS trust and file permissions must also be verified manually. The `.env` file is local plaintext: protect it with Windows file permissions and do not include it in submissions or ZIPs. Never use a new key when an old encrypted MFA record exists.
