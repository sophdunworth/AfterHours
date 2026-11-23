# After Hours

A local v2 coursework implementation for the Cherry After Dark event platform. Includes a browser interface, a Python server and a persistent SQLite database. All demo events, venues and people are fictional. Payments and email are simulated or absent as described below.

## Folder layout

```text
after-hours-app/
├── app.py              Server and database
├── booking.py          Checkout, transfers and ticket admission
├── .env.example       Environment variable template
├── security.py         Session, permission, throttling and audit helpers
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

Use Python 3.10–3.14. Create and activate a virtual environment, then install the pinned Python dependencies with `python3 -m pip install -r requirements.txt` in your virtual environment.

### HTTPS assessment setup

1. Set `AH_TLS_CERT` and `AH_TLS_KEY` to PEM files for a certificate and private key outside the repository. Use a certificate trusted by your browser and valid for `127.0.0.1`. Set `AH_MFA_KEY` to a Fernet key generated in a private terminal with `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Keep the same MFA key across restarts and store it separately from the database and source.
2. For a fresh administrator, run `python3 app.py --create-admin admin@example.test` and enter a unique password at the private prompt.
3. Run `python3 app.py --approve-mfa admin@example.test` in a private terminal. Give its one-time approval code to the administrator privately. It expires after 15 minutes. Run it again if it expires.
4. Run `python3 app.py` and open [https://127.0.0.1:8740](https://127.0.0.1:8740). Log in, add the displayed manual key to a time-based authenticator, save the recovery codes, then enter the approval code and current authenticator code.

Use `.env.example` as a reference and export the actual values in your shell or service environment. Keep the private key, MFA key and any populated configuration file outside the repository. The server binds to loopback. Set `PORT` to use a different port. Existing v0 databases gain MFA tables on startup. Startup also migrates the booking price field and adds hold and transfer tables. The existing users, events, bookings, references and saves stay in SQLite. Legacy bookings receive the event price stored at migration because the old schema had no booking price snapshot. Serve one app process per database so session invalidation and rate limiting remain consistent. The app terminates TLS directly. It ignores forwarded headers and uses the socket address. For an optional loopback redirect, set `AH_HTTP_REDIRECT_PORT=8741`. That listener redirects GET and HEAD to the fixed HTTPS loopback address and drops query strings. Open the HTTPS URL directly when signing in or sending credentials.

### Local development

Set `AH_LOCAL_HTTP=1` and leave the TLS variables unset to start explicitly on [http://127.0.0.1:8740](http://127.0.0.1:8740). The cookie omits `Secure` in this mode. The browser's loopback secure context provides Web Crypto for enrollment. On macOS/Linux use `sh start.sh` or on Windows use `start.bat` after configuring the environment.

For an isolated fictional demo, set `AH_DEMO_ACCOUNTS=1` before starting or running an enrollment command. It seeds the three accounts and sample events on an empty database. The published password is `AfterHours2026!` for the `guest@afterhours.local`, `host@afterhours.local` and `admin@afterhours.local` demo accounts. The demo administrator still requires individual enrollment approval and MFA. Outside demo mode the baseline shared password cannot sign in to those accounts, including on upgraded databases.

## Pages and working flows

- Home `/`: branded hero, featured events, editorial section and complete footer.
- Discover `/discover`: live search plus category and date filters.
- Event `/events/{id}`: description, host, venue, date, price and remaining capacity.
- Maybe List `/saved`: database-backed favourites.
- Register `/signup`, log in `/login`, log out through `/profile`.
- Booking `/book/{id}`: reserve places, resume an active checkout, see the countdown, confirm or release a hold.
- Confirmation `/confirmation/{id}` and printable ticket `/ticket/{id}`.
- My Tickets `/tickets`: booking history and cancellation before check-in. View a current ticket to create a transfer. Sent and received offers appear under `/transfers`.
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

Core database tables: users, events, saves and bookings. Event prices are stored as integer cents. A booking has one reference for its entire quantity. Cancelling an event cancels unused bookings and preserves completed admission. Cancelling a booking releases its capacity. An event with booking history is retained rather than deleted.

## v2 permissions

| Action | Guest | Host | Administrator after MFA |
| --- | --- | --- | --- |
| Browse published events | Yes, including signed-out visitors | Yes | Yes |
| Edit profile, save events, book, view or cancel tickets | Own records | Own records | Own records |
| Create and manage events | No | Own events | All events |
| View attendee names and arrival status, or check in tickets | No | Own events | All events |
| List accounts | No | No | All accounts |
| Change roles | No | No | Other accounts only |

Public registration offers guest and host, consistent with v0. Account identity comes from the server session and the current database role. Host assignment comes from the event record. Profile edits accept only a display name. The baseline has no password change or reset flow. Files documenting the individual assigned stories were unavailable in this checkout, so the permission matrix follows the supplied requirements and the baseline.

## Account controls

- Password storage uses scrypt with a fresh salt per password. Registration and initial administrator creation reject an included common-password list and call the Have I Been Pwned range API with a padded, five-character SHA-1 prefix lookup. The remaining hash is checked locally. A three-second network timeout is configured. Outages and invalid responses return a temporary error and block account creation until screening succeeds. Existing logins are independent of the service.
- MFA uses six-digit TOTP in 30-second steps with the current step only. Accepted steps are stored in SQLite and rejected on replay. The browser generates the enrollment seed and eight random recovery codes. SQLite stores the seed encrypted with Fernet, and the recovery and enrollment approval codes as SHA-256 hashes. The seed and recovery codes are shown locally in the setup page and excluded from API responses.
- To recover, sign in with the account password, then submit one unused recovery code. Successful recovery removes the authenticator and unused codes, revokes every session for the account, and requires a fresh sign-in and operator-approved enrollment. There is no recovery route if both the authenticator and all recovery codes are lost. Changing an administrator's role revokes their sessions and removes old MFA material.
- Session tokens are random, stored only as digests in server memory and carried in an HttpOnly, SameSite=Lax cookie with path `/` and no Domain attribute. HTTPS adds `Secure`. Login and MFA completion rotate the token. Each request compares the role at sign-in with the current database role and ends the session if they differ. Sessions expire after 30 minutes idle or eight hours total. MFA challenges expire after five minutes. Logout and process restart invalidate sessions.
- The browser sends a server-generated CSRF token in `X-CSRF-Token` on every cookie-authenticated write. Signed-out login and signup require the same custom header with the anonymous marker. The API does not enable cross-origin access. API responses use `Cache-Control: no-store`.

## Rate limits

The app uses fixed five-minute windows. It counts requests against each listed limit and responds with `429` and `Retry-After` when a limit is reached.

| Action | Per account or user | Per socket address |
| --- | --- | --- |
| Login | 10 per normalised account identifier, including unknown accounts | 40 |
| Registration | — | 10 |
| MFA enrollment, verification and recovery combined | 8 | 30 |
| Ticket lookup and check-in | 60 | 120 |
| Hold creation | 6 | 30 |
| Transfer creation, acceptance and cancellation combined | 12 | 40 |

Rate-limit state is in memory, capped at 8,192 buckets. Counters expire and reset on restart. Socket addresses come from the accepted connection. Forwarded client address headers are ignored.

## Personal data and audit

SQLite keeps the account name, email, role and password hash, saved events, bookings and event ownership, along with administrator MFA records. Attendee lists return names, quantities, booking status and arrival state. Booking history omits ticket references. The owner retrieves the reference for a confirmed, unused ticket through `GET /api/bookings/{id}`. Booking history stays in the existing database for the coursework lifecycle. The app adds no automatic deletion schedule for account or booking history.

Security events are newline-delimited JSON on standard error. Records include UTC time, action, outcome and internal IDs where available. They cover login and MFA activity, denied access, role changes, throttling, session invalidation and check-in. Keep terminal or service log access restricted to the operator. For a local assessment, capture stderr to an operator-only file outside the repository, review it after assessment sessions and remove that capture when assessment evidence is no longer needed. The application does not archive logs itself.

## Booking and ticket lifecycle

- **Holds.** Each account can have one active hold at a time, for one to six places. A hold expires at the earlier of five minutes or event start. A repeat reservation for the same event and quantity keeps the original expiry. Changing quantities requires a release and new reservation. Closing or refreshing the browser leaves the hold active until it expires. On signing in after a restart, the user can resume it in the event checkout. Expired holds are excluded from availability immediately. Successful new reservations mark expired rows and remove expired or cancelled rows more than one day past their deadline.
- **Confirmation.** A hold's owner can confirm it once while active. Confirmation creates a booking and consumes the hold in the same SQLite transaction. The hold ID identifies that exact checkout. Retrying confirmation returns the original booking ID, and extra details in the request are rejected. Checkout links to the latest booking still owned by the account for that event. Intentional extra purchases use a new hold. Booking prices are fixed when the hold is created.
- **Transfers.** A confirmed, unchecked booking for a published event can be transferred once, in full. The sender enters the intended existing account's email and shares the displayed code privately. The recipient signs in and finds the offer under **My Tickets → Transfers**. A pending offer suspends the original reference until the sender cancels it or it expires. Offers expire after 24 hours or at event start, whichever comes first. Acceptance consumes the code, changes the owner and rotates the reference in one transaction. Capacity and quantity stay with the booking. The sender can cancel a pending offer and create a replacement if the code is lost. No mail service is used. The database stores only a hash of the transfer code. Status history stays visible to the two participants.
- **Admission and cancellation.** Event times are interpreted in Europe/Dublin. Checkout and transfer close at event start. A host or administrator can admit the whole party with the current reference for a published event until 24 hours after the scheduled start. Cancelled, suspended, replaced, expired and used references cannot admit anyone. Cancellation by the owner releases unused capacity and closes any active transfer. Event cancellation releases holds, cancels unused bookings and closes active transfers. Events with booking history stay in the database.
- **Capacity and consistency.** Published availability includes confirmed bookings and active holds. Edits cannot reduce capacity below those commitments or change the date while places are reserved. Capacity and ticket mutations acquire a SQLite write transaction before reading eligibility. A partial unique index limits active holds per account and pending or completed transfers per booking. Confirmed hold links are retained to support retries.
- **Input and browser controls.** Checkout, transfers, event editing and check-in validate field names, types, ranges and formats on the server. Event prices are decimal euro amounts converted to integer cents. SQL values are bound as parameters. Browser output escapes plain text and constrains image URLs to validated Unsplash photo identifiers. CSP restricts scripts and requests to this origin, with allowances for existing inline styles, Google Fonts and Unsplash images. Personalised API responses remain non-cacheable.
- **Shared controls.** Both roles' implementation uses the same CSRF gate, session identity, rate limiting and structured audit stream. Events involving holds, transfers and check-in include internal identifiers where available. Neither ticket nor transfer credentials enter the logs.

The assigned stories were unavailable in this checkout. The lifecycle choices above follow the brief and the existing one-reference-per-booking design. Legacy event dates are preserved, so older demo events may already be closed. Freshly seeded demo events are scheduled relative to startup.

## Verification status

The v0 functional suite is a historical baseline. The v2 implementation phase does not include running or updating that suite or conducting a security assessment.

## Version history

The delivered local Git repository includes a baseline commit and `v0` tag on the `v0` branch. The Person 1 implementation uses the separate `v2/person-1` branch. There is no GitHub remote configured. Git history and the original tag remain in the local repository.

## Resetting demo data

Stop the application first. Move `data/after-hours.sqlite3` to a backup location, then restart. With demo mode enabled, a fresh database with the three demo accounts and six sample events is created. Moving it back restores the old data. Keep personal details out of the demo database.

## Booking countdown holds (updated)

Checkout creates a server-side hold for **300 seconds (five minutes)**, or until event start if sooner. No hold extensions are permitted. The browser displays the server-returned expiry, disables confirmation when the displayed countdown reaches zero, and offers a **Check availability again** action. The server remains authoritative: it validates hold owner, state, expiry, event status and event start at confirmation. Confirmed bookings and unexpired holds are counted in availability; expired holds stop consuming capacity immediately even before housekeeping runs. Hold confirmation and creation of a booking are one SQLite transaction; repeated confirmations return the same booking. One active hold per account, 1–6 tickets per hold, and API rate limits reduce hoarding. The hold is stored in SQLite across page refresh and server restart (session authentication may require logging in again). An abandoned hold expires without requiring a cleanup worker.

Run isolated booking-hold tests with `python -m unittest -v test_booking_holds.py` after installing `requirements.txt`. The tests create temporary databases and do not change your project database.

## Concurrent booking and capacity protection (Section 3)

SQLite uses `BEGIN IMMEDIATE` for all capacity and ticket-state write operations: hold reservation, hold confirmation/cancellation, booking cancellation, transfer creation/acceptance/cancellation, check-in, and event updates. A five-second SQLite busy timeout allows short competing writes to complete. Database-lock failures return HTTP 503 with `Retry-After: 1`; integrity failures return HTTP 409. Transactions are committed only after all state changes succeed and rolled back on exceptions by the connection context manager.

Active, unexpired holds and confirmed bookings both count toward capacity. Event capacity changes are rejected if they would go below occupancy; cancelling an event releases outstanding holds and unadmitted bookings, but cannot reduce capacity below already admitted guests. Conditional `UPDATE` statements prevent duplicate confirmations, transfers, and check-ins. Partial unique indexes enforce one active hold per user and one pending or accepted transfer per booking. Tests in `test_booking_holds.py` include concurrent operations.

Run `python -m unittest -v test_booking_holds.py` from the project folder. Tests use isolated temporary databases and do not change the application database.
