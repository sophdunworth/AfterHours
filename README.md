# After Hours

A complete local v0 coursework baseline for the Cherry After Dark event platform. Includes a browser interface, a Python server and a persistent SQLite database. All demo events, venues and people are fictional. Payments and email are simulated or absent as described below.

## Folder layout

```text
after-hours-app/
├── app.py              Server and database
├── test_app.py         Functional tests
├── requirements.txt    Python requirements
├── start.sh            Start on Mac or Linux
├── start.bat           Start on Windows
├── README.md           Setup and project guide
├── AI_USAGE.md         AI provenance and checks
├── .gitignore          Files excluded from Git
├── static/
│   ├── index.html      Page shell
│   ├── styles.css      Colours and page styling
│   └── app.js          All pages and interactions
└── data/               Database created on first run
```

## Start

Requires Python 3.10 or newer with SQLite and `hashlib.scrypt` support. No third-party Python packages, Node installation or build step are needed.

1. Extract the whole project folder.
2. Open a terminal in that folder.
3. Run `python3 app.py` (Windows: `py app.py`).
4. Open http://127.0.0.1:8740 in your browser.
5. Stop with Ctrl+C. The database stays on disk; login sessions end on restart.

On macOS/Linux you can also run `sh start.sh`. On Windows, run `start.bat`.
If port 8740 is occupied, set `PORT` to a different port before starting.
Opening `static/index.html` directly will not work: the server supplies the database and account APIs.

## Demo accounts

| Account | Email | Password |
| --- | --- | --- |
| Guest | guest@afterhours.local | AfterHours2026! |
| Host | host@afterhours.local | AfterHours2026! |
| Administrator | admin@afterhours.local | AfterHours2026! |

New users can register as guests or hosts. Administrator roles are assigned through the administrator page. These credentials are seeded for isolated local demonstrations.

## Pages and working flows

- Home `/`: branded hero, featured events, editorial section and complete footer.
- Discover `/discover`: live search plus category and date filters.
- Event `/events/{id}`: description, host, venue, date, price and remaining capacity.
- Maybe List `/saved`: database-backed favourites.
- Register `/signup`, log in `/login`, log out through `/profile`.
- Booking `/book/{id}`: quantity selection, calculated total and confirmation.
- Confirmation `/confirmation/{id}` and printable ticket `/ticket/{id}`.
- My Tickets `/tickets`: booking history and cancellation before check-in.
- Profile `/profile`: change display name and navigate to account tools.
- Host studio `/host`: event list and booking counts.
- Create `/host/new`, edit `/host/edit/{id}`: draft, publish, update or cancel events.
- Delete events without booking history; cancel events that have booking history.
- Attendees `/host/attendees/{id}`: guest names, quantities, status and arrival state.
- Door check-in `/checkin`: validate a booking reference and mark the whole party admitted.
- Administration `/admin`: list accounts and change roles; administrators also manage all events.
- About `/about`, help `/help`, privacy information `/privacy`, demonstration terms `/terms`, and a not-found view.

## Project files

- `app.py`: HTTP server, API routes, database schema, synthetic data seed and account handling.
- `static/index.html`: browser application shell.
- `static/styles.css`: Cherry After Dark theme and responsive layouts.
- `static/app.js`: page routing and interactions; navigation uses browser history.
- `test_app.py`: functional route and lifecycle tests using isolated temporary databases.
- `AI_USAGE.md`: record of generation and assistant-run checks, with student verification still pending.
- `data/after-hours.sqlite3`: created automatically on first start, excluded from version control and the delivery archive.

Core database tables: users, events, saves and bookings. Event prices are stored as integer cents. A booking has one reference for its entire quantity. Cancelling an event cancels its bookings. Cancelling a booking releases its capacity. An event with booking history is retained rather than deleted.

## v0 scope and later work

This is the functional baseline before dedicated security hardening. It does retain ordinary implementation hygiene: password hashing, parameterised queries, server-side ownership/role checks, escaped text and opaque session identifiers. No deliberately vulnerable code was requested or introduced.

Not included: production deployment, real payments/refunds, email delivery, password reset, email verification, QR generation/camera scanning, ticket transfers, separate door-staff accounts, uploads, account deletion or account export. Tickets use a printable text reference for check-in. Cover photos are chosen from a curated list.

Dedicated v1 work may cover CSRF protection, throttling, persistent and expiring sessions, account recovery, security headers, stronger invitation/staff policies, logging/audit controls and concurrency assurance. Do not treat their absence as a verified vulnerability finding: inspect, test and document evidence independently.

The server binds only to 127.0.0.1. Its standard-library development HTTP server and demo accounts are for the local coursework environment. No public deployment has been made.

Google Fonts and Unsplash images need an internet connection; system fonts still work offline. Images are illustrative atmosphere and are not evidence of actual venues. No image uploads or external event integrations are present.

## Verification

Run `python3 -m unittest -v test_app.py` (Windows: `py -m unittest -v test_app.py`). Tests use temporary databases, not your live demo data.

The included suite covers guest booking, favourites, host check-in, repeat check-in handling, event creation/draft/publication/cancellation/deletion, capacity rejection, account registration, profile updates, administrator roles, logout and page serving. These functional tests do not constitute SAST, DAST or a complete security assessment.

## Version history

The delivered local Git repository includes a baseline commit and `v0` tag on the `v0` branch. Preserve it before adding v1 and v2. There is no GitHub remote configured. The ZIP includes the local Git metadata so the baseline history travels with the source.

## Resetting demo data

Stop the application first. Move `data/after-hours.sqlite3` to a backup location, then restart. A fresh database with the three demo accounts and six sample events is created. Moving it back restores the old data. Keep personal details out of the demo database.
