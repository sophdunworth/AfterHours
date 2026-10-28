# Event pages update

The existing `/events/<id>`, `/book/<id>`, `/confirmation/<id>`, `/ticket/<id>`, and `/tickets` URLs now use separate HTML templates in `templates/pages/`.

## Install
1. Back up your existing project.
2. Copy `app.py`, `static/app.js`, `test_app.py`, and the five new HTML files into the matching paths. Keep your existing `data/` folder and SQLite database.
3. If you changed files since the previous Discover ZIP, compare changes before overwriting.
4. Run `python -m unittest -v test_app.py` then `python app.py`.
5. Browse `/discover`, click an event, sign in, book, view confirmation, view ticket, and cancel from My Tickets.

No real payment processing is included. The templates contain structure; JavaScript populates event and booking data from the existing backend.
