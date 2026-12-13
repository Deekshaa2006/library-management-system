# Library Management System

Flask application with a SQLite-backed administrator login, dashboard, book
catalogue management, student records, book issuing, book returns, and
transaction history.

## Set up

From this project folder, create and activate a virtual environment, then install
the dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create an administrator account. The password is entered privately and stored as
a hash:

```powershell
python create_admin.py
```

## Run

Start the Flask development server:

```powershell
python app.py
```

Open http://127.0.0.1:5000 in a browser and sign in with the admin account.
Invalid credentials show an error on the login page. Successful sign-in opens a
protected dashboard; use **Log out** to end the session.

## Dashboard figures

The dashboard reads its figures from SQLite each time it loads. Total books is
the sum of the copies recorded in the Books table. Student totals count
registered students. Issued, returned, and overdue totals count transaction
records; overdue means a book has not been returned and its ISO-format due date
is before today's date. The recent activity table shows up to eight latest
transactions.

## Book management

After signing in, use **Books** in the sidebar to add, search, edit, and delete
catalogue entries. ISBNs are checked for duplicates without regard to letter
case. Available copies start at the total quantity; when editing total quantity,
the app keeps copies in open transactions counted as issued. A book with
transaction history cannot be deleted, preserving the library's records.

The dashboard recalculates its book totals from SQLite each time it is opened,
so successful additions and deletions appear in the next dashboard view.

## Student management

Use **Students** in the sidebar to register, search, edit, or delete student
records. SQLite assigns each student a unique ID automatically; you can search
by that ID or by name. Email addresses must be valid and unique. A student with
transaction history cannot be deleted, which preserves the linked records.

The dashboard's registered-student total is read from SQLite each time the
dashboard loads.

## Issue books

Use **Issue books** in the sidebar to select a registered student, an available
book, and an issue date. The due date is calculated as 14 days after the issue
date. The transaction is saved and the available-copy count is reduced in one
SQLite transaction, so an unavailable copy cannot be issued concurrently.

## Return books

Use **Return books** in the sidebar to see open loans or search by student ID
or book ID. Returning a loan records today's date and increases the available
copy count in the same SQLite transaction. Late returns are charged Rs. 5 per
day after the due date; returns on or before the due date have no fine. A loan
can only be returned once.

## Transaction history

Use **Transaction history** in the sidebar to review loan and return records,
including student, book, dates, fine, and status. Search by student name or ID,
or book title or ID. The issue-date range and status filters can be combined;
all matching records are read directly from SQLite.

For local development, Flask generates a temporary session secret when
`FLASK_SECRET_KEY` is not set. Set that environment variable to a long random
value when you need sessions to remain valid across server restarts. Do not use
the development server or debug mode in production.

## Deploy to Render

The repository includes a Render Blueprint in `render.yaml`. It runs the app
with Gunicorn and mounts a persistent disk at the SQLite database directory.
Render requires a paid web-service plan for persistent disks; the Blueprint
uses the Starter plan.

1. Push the project to GitHub and sign in to [Render](https://dashboard.render.com).
2. Select **New > Blueprint**, connect this repository, and apply the Blueprint.
   Render generates `FLASK_SECRET_KEY` for the service.
3. After the first deploy is live, open the service's **Shell** and run
   `python create_admin.py`. Enter an administrator username and password when
   prompted; do not put credentials in the repository.
4. Open the service URL shown in Render and sign in with that administrator
   account.

The SQLite database persists across deploys on the attached disk. The app uses
a single service instance because SQLite data on a Render disk cannot be shared
between instances. Back up important library data regularly.

## Run regression tests

From the project folder with the virtual environment activated, run:

```powershell
python -m unittest discover -s tests -v
```

The tests use a temporary SQLite database and do not change the library data in
`instance\library.db`.
