# After Hours – separated templates

Copy these files into your existing `AfterHours` project. Back up your current files first.

## Layout
- `app.py` and `test_app.py` in the project root
- `static/index.html`, `static/styles.css`, `static/app.js`
- `templates/header.html`, `templates/footer.html`
- `templates/pages/login.html`, `templates/pages/register.html`
- Keep your existing `data/after-hours.sqlite3` (not included in this archive).

## Run on Windows PowerShell
```powershell
python -m py_compile app.py
python -m unittest -v test_app.py
python app.py
```
Visit http://127.0.0.1:8740 and test `/login` and `/signup`.

The forms still call the existing `/api/login` and `/api/signup` endpoints. The header/footer and auth page HTML are loaded dynamically. Existing event functionality remains in `static/app.js`.

**Coursework note:** Seeded demo credentials are for local development only. Do not expose the demo app or database to the public internet without hardening authentication and session handling.

## Discover page
`templates/pages/discover.html` holds the Discover/Maybe List HTML. The existing JavaScript fetches events, applies filters, and renders event cards. Run `python app.py` and visit `/discover`.
