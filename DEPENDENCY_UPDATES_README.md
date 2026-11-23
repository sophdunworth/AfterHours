# Section 12 — Dependency updates

## Review
Reviewed `app.py`, `booking.py`, `security.py`, `config.py`, the PowerShell startup script and the existing requirements.

Direct external imports:
- `cryptography`: Fernet encryption for administrator MFA and related operations
- `pyotp`: time-based one-time password (TOTP) verification
- `python-dotenv`: loads private `.env` configuration
- `tzdata`: supplies IANA time-zone data when system time-zone data is absent (especially Windows), used by `zoneinfo`

`cffi` and `pycparser` are dependencies of `cryptography` in CPython environments. They are retained and pinned for reproducibility, not removed merely because app modules do not import them.

All other Python imports reviewed are from the standard library or local project modules. No application dependency has been removed.

The existing exact version pins are retained. This is a declaration/installation review, **not** a claim that these are the newest releases, vulnerability-free, or audited. Security scanning and dependency security testing remain deferred.

## Setup — Windows PowerShell
From the AfterHours folder:

1. Install a supported 64-bit Python interpreter (recommend Python 3.12 or 3.13) and confirm:
   `py -3 --version`
2. Create a virtual environment:
   `py -3 -m venv .venv`
3. Activate:
   `.\.venv\Scripts\Activate.ps1`
   If execution policy prevents activation, use `.\.venv\Scripts\python.exe` directly instead.
4. Install exact pinned dependencies:
   `python -m pip install --requirement requirements.txt`
5. Confirm installed dependency versions:
   `python -m pip freeze`
   Optionally: `python -m pip check`
6. Copy `.env.example` to `.env` if needed, set a **persistent** `AH_MFA_KEY`, and configure HTTPS certificate/key paths as explained in `SECRETS_MANAGEMENT_README.md` and `HTTPS_SETUP_README.md`. Never commit `.env` or private keys.
7. Run:
   `.\start-https.ps1`
   Or, after configuring the environment, `python app.py`.
8. Run automated tests:
   `python -m unittest discover -v -p "test_*.py"`

On Linux/macOS replace activation with `source .venv/bin/activate`.

## Reproducibility and future maintenance
- Commit `requirements.txt`, this guide, and `.env.example`, **not** `.env` or `.venv`.
- Use the same supported Python version and platform when comparing installs. Python itself is not pinned by `requirements.txt`.
- If dependencies are intentionally updated later, test the entire app and record the new exact versions in `requirements.txt`. Do not remove a package until imports and runtime functionality are verified.
- Exact version pins are reproducible declarations, but not a cryptographic lockfile with hashes. Package artifact hashes and vulnerability scanning are outside this section.

## Suggested report wording
The application dependencies and runtime configuration were reviewed against the implementation. The external Python packages required for MFA encryption, TOTP verification, environment configuration, and Windows time-zone support were retained. Exact package versions were recorded in `requirements.txt`, including the CPython transitive packages used by the cryptography library. Setup instructions were updated to use an isolated virtual environment, install the declared versions, configure private environment variables and execute the automated tests. No dependencies were removed without confirming they were unused. Dependency vulnerability scanning and security testing will be completed during the later testing stage; this review does not establish that the selected versions are free from vulnerabilities.
