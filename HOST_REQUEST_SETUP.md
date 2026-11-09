# Host access requests

1. Back up your project and SQLite database.
2. Copy the updated app.py, static/app.js, templates/pages/admin.html and templates/pages/register.html into your project.
3. Start with `python app.py`. Existing database tables are preserved; `host_requests` is created automatically.
4. Register as a guest, log in, and open `/profile`. Submit a request.
5. Log in as the demo admin and open `/admin`. Review the application.
6. Log back in as the guest to see Host access after approval.

**Security:** Public signup always creates guest accounts, regardless of any submitted `role` field. The administrator must approve requests. Approval/rejection creates an audit record. This local demo still needs CSRF protection, session expiration and login rate limiting before production deployment.
