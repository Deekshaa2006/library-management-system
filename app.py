import os
import re
import secrets
import sqlite3
from datetime import date, timedelta
from functools import wraps

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database import create_tables, get_db_connection


app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

create_tables()


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if "admin_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


def validate_csrf_token():
    expected_token = session.get("_csrf_token", "")
    submitted_token = request.form.get("_csrf_token", "")
    if not expected_token or not secrets.compare_digest(expected_token, submitted_token):
        abort(400)


def get_book_form_values(form):
    values = {
        "title": form.get("title", "").strip(),
        "author": form.get("author", "").strip(),
        "category": form.get("category", "").strip(),
        "isbn": form.get("isbn", "").strip().upper(),
        "total_quantity": form.get("total_quantity", "").strip(),
    }
    errors = []

    if not values["title"]:
        errors.append("Book title cannot be empty.")
    if not values["author"]:
        errors.append("Author cannot be empty.")
    if not values["category"]:
        errors.append("Category cannot be empty.")
    if not values["isbn"]:
        errors.append("ISBN cannot be empty.")

    try:
        values["total_quantity"] = int(values["total_quantity"])
    except ValueError:
        errors.append("Quantity must be a whole number.")
    else:
        if values["total_quantity"] < 0:
            errors.append("Quantity cannot be negative.")

    return values, errors


def isbn_already_exists(connection, isbn, exclude_book_id=None):
    if exclude_book_id is None:
        row = connection.execute(
            "SELECT 1 FROM Books WHERE UPPER(isbn) = ? LIMIT 1",
            (isbn,),
        ).fetchone()
    else:
        row = connection.execute(
            "SELECT 1 FROM Books WHERE UPPER(isbn) = ? AND book_id != ? LIMIT 1",
            (isbn, exclude_book_id),
        ).fetchone()
    return row is not None


def get_student_form_values(form):
    values = {
        "name": form.get("name", "").strip(),
        "email": form.get("email", "").strip().lower(),
        "phone_number": form.get("phone_number", "").strip(),
        "department": form.get("department", "").strip(),
    }
    errors = []

    if not values["name"]:
        errors.append("Student name cannot be empty.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", values["email"]):
        errors.append("Enter a valid email address.")
    if not values["phone_number"]:
        errors.append("Phone number cannot be empty.")
    if not values["department"]:
        errors.append("Department cannot be empty.")

    return values, errors


def student_email_already_exists(connection, email, exclude_student_id=None):
    if exclude_student_id is None:
        row = connection.execute(
            "SELECT 1 FROM Students WHERE LOWER(email) = ? LIMIT 1",
            (email,),
        ).fetchone()
    else:
        row = connection.execute(
            "SELECT 1 FROM Students WHERE LOWER(email) = ? AND student_id != ? LIMIT 1",
            (email, exclude_student_id),
        ).fetchone()
    return row is not None


def get_issue_form_values(form):
    values = {
        "student_id": form.get("student_id", "").strip(),
        "book_id": form.get("book_id", "").strip(),
        "issue_date": form.get("issue_date", "").strip(),
    }
    errors = []

    try:
        student_id = int(values["student_id"])
        if student_id < 1:
            raise ValueError
    except ValueError:
        student_id = None
        errors.append("Select a registered student.")

    try:
        book_id = int(values["book_id"])
        if book_id < 1:
            raise ValueError
    except ValueError:
        book_id = None
        errors.append("Select an available book.")

    try:
        issue_date = date.fromisoformat(values["issue_date"])
        if issue_date.isoformat() != values["issue_date"]:
            raise ValueError
    except ValueError:
        issue_date = None
        errors.append("Enter a valid issue date.")
    else:
        if issue_date > date.today():
            errors.append("Issue date cannot be in the future.")

    return values, errors, student_id, book_id, issue_date


@app.route("/", methods=["GET", "POST"])
def login():
    session.setdefault("_csrf_token", secrets.token_urlsafe(32))

    if request.method == "POST":
        validate_csrf_token()

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Enter both your username and password.", "error")
        else:
            connection = get_db_connection()
            try:
                admin = connection.execute(
                    "SELECT admin_id, username, password_hash FROM Admin WHERE username = ?",
                    (username,),
                ).fetchone()
            finally:
                connection.close()

            if admin and check_password_hash(admin["password_hash"], password):
                session.clear()
                session["admin_id"] = admin["admin_id"]
                session["admin_username"] = admin["username"]
                return redirect(url_for("dashboard"))

            flash("Incorrect username or password.", "error")

    csrf_token = session["_csrf_token"]
    return render_template("login.html", csrf_token=csrf_token)


@app.route("/books", methods=["GET", "POST"])
@login_required
def books():
    search_query = request.args.get("q", "").strip()
    form_values = {
        "title": "",
        "author": "",
        "category": "",
        "isbn": "",
        "total_quantity": "",
    }
    errors = []

    if request.method == "POST":
        validate_csrf_token()
        form_values, errors = get_book_form_values(request.form)
        if not errors:
            connection = get_db_connection()
            try:
                if isbn_already_exists(connection, form_values["isbn"]):
                    errors.append("A book with this ISBN already exists.")
                else:
                    connection.execute(
                        """
                        INSERT INTO Books
                            (title, author, category, isbn, total_quantity, available_quantity)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            form_values["title"],
                            form_values["author"],
                            form_values["category"],
                            form_values["isbn"],
                            form_values["total_quantity"],
                            form_values["total_quantity"],
                        ),
                    )
                    connection.commit()
            except sqlite3.IntegrityError:
                connection.rollback()
                errors.append("A book with this ISBN already exists.")
            finally:
                connection.close()

            if not errors:
                flash("Book added successfully.", "success")
                return redirect(url_for("books"))

    connection = get_db_connection()
    try:
        if search_query:
            search_pattern = f"%{search_query}%"
            book_rows = connection.execute(
                """
                SELECT book_id, title, author, category, isbn, total_quantity, available_quantity
                FROM Books
                WHERE title LIKE ? COLLATE NOCASE
                   OR author LIKE ? COLLATE NOCASE
                   OR isbn LIKE ? COLLATE NOCASE
                ORDER BY title COLLATE NOCASE, book_id
                """,
                (search_pattern, search_pattern, search_pattern),
            ).fetchall()
        else:
            book_rows = connection.execute(
                """
                SELECT book_id, title, author, category, isbn, total_quantity, available_quantity
                FROM Books
                ORDER BY title COLLATE NOCASE, book_id
                """
            ).fetchall()
    finally:
        connection.close()

    csrf_token = session.setdefault("_csrf_token", secrets.token_urlsafe(32))
    return render_template(
        "books.html",
        books=book_rows,
        search_query=search_query,
        form_values=form_values,
        errors=errors,
        csrf_token=csrf_token,
    )


@app.route("/books/<int:book_id>/edit", methods=["GET", "POST"])
@login_required
def edit_book(book_id):
    connection = get_db_connection()
    try:
        book = connection.execute(
            """
            SELECT book_id, title, author, category, isbn, total_quantity, available_quantity
            FROM Books
            WHERE book_id = ?
            """,
            (book_id,),
        ).fetchone()
        if book is None:
            abort(404)

        errors = []
        form_values = {
            "title": book["title"],
            "author": book["author"],
            "category": book["category"],
            "isbn": book["isbn"],
            "total_quantity": book["total_quantity"],
        }

        if request.method == "POST":
            validate_csrf_token()
            form_values, errors = get_book_form_values(request.form)
            if not errors and isbn_already_exists(
                connection,
                form_values["isbn"],
                exclude_book_id=book_id,
            ):
                errors.append("A book with this ISBN already exists.")

            issued_count = connection.execute(
                """
                SELECT COUNT(*) FROM Transactions
                WHERE book_id = ? AND return_date IS NULL
                """,
                (book_id,),
            ).fetchone()[0]
            if (
                not errors
                and form_values["total_quantity"] < issued_count
            ):
                errors.append(
                    f"Total quantity cannot be less than the {issued_count} currently issued copies."
                )

            if not errors:
                available_quantity = form_values["total_quantity"] - issued_count
                try:
                    connection.execute(
                        """
                        UPDATE Books
                        SET title = ?, author = ?, category = ?, isbn = ?,
                            total_quantity = ?, available_quantity = ?
                        WHERE book_id = ?
                        """,
                        (
                            form_values["title"],
                            form_values["author"],
                            form_values["category"],
                            form_values["isbn"],
                            form_values["total_quantity"],
                            available_quantity,
                            book_id,
                        ),
                    )
                    connection.commit()
                except sqlite3.IntegrityError:
                    connection.rollback()
                    errors.append("A book with this ISBN already exists.")

                if not errors:
                    flash("Book updated successfully.", "success")
                    return redirect(url_for("books"))
    finally:
        connection.close()

    csrf_token = session.setdefault("_csrf_token", secrets.token_urlsafe(32))
    return render_template(
        "edit_book.html",
        book=book,
        form_values=form_values,
        errors=errors,
        csrf_token=csrf_token,
    )


@app.route("/books/<int:book_id>/delete", methods=["POST"])
@login_required
def delete_book(book_id):
    validate_csrf_token()
    connection = get_db_connection()
    try:
        try:
            with connection:
                cursor = connection.execute(
                    "DELETE FROM Books WHERE book_id = ?",
                    (book_id,),
                )
                if cursor.rowcount == 0:
                    abort(404)
        except sqlite3.IntegrityError:
            flash(
                "This book has transaction history and cannot be deleted.",
                "error",
            )
        else:
            flash("Book deleted successfully.", "success")
    finally:
        connection.close()

    return redirect(url_for("books"))


@app.route("/students", methods=["GET", "POST"])
@login_required
def students():
    search_query = request.args.get("q", "").strip()
    form_values = {
        "name": "",
        "email": "",
        "phone_number": "",
        "department": "",
    }
    errors = []

    if request.method == "POST":
        validate_csrf_token()
        form_values, errors = get_student_form_values(request.form)
        if not errors:
            connection = get_db_connection()
            try:
                if student_email_already_exists(connection, form_values["email"]):
                    errors.append("A student with this email address already exists.")
                else:
                    connection.execute(
                        """
                        INSERT INTO Students (name, email, phone_number, department)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            form_values["name"],
                            form_values["email"],
                            form_values["phone_number"],
                            form_values["department"],
                        ),
                    )
                    connection.commit()
            except sqlite3.IntegrityError:
                connection.rollback()
                errors.append("A student with this email address already exists.")
            finally:
                connection.close()

            if not errors:
                flash("Student registered successfully.", "success")
                return redirect(url_for("students"))

    connection = get_db_connection()
    try:
        if search_query:
            search_pattern = f"%{search_query}%"
            student_rows = connection.execute(
                """
                SELECT student_id, name, email, phone_number, department
                FROM Students
                WHERE name LIKE ? COLLATE NOCASE
                   OR CAST(student_id AS TEXT) LIKE ?
                ORDER BY name COLLATE NOCASE, student_id
                """,
                (search_pattern, search_pattern),
            ).fetchall()
        else:
            student_rows = connection.execute(
                """
                SELECT student_id, name, email, phone_number, department
                FROM Students
                ORDER BY name COLLATE NOCASE, student_id
                """
            ).fetchall()
    finally:
        connection.close()

    csrf_token = session.setdefault("_csrf_token", secrets.token_urlsafe(32))
    return render_template(
        "members.html",
        students=student_rows,
        search_query=search_query,
        form_values=form_values,
        errors=errors,
        csrf_token=csrf_token,
    )


@app.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
@login_required
def edit_student(student_id):
    connection = get_db_connection()
    try:
        student = connection.execute(
            """
            SELECT student_id, name, email, phone_number, department
            FROM Students
            WHERE student_id = ?
            """,
            (student_id,),
        ).fetchone()
        if student is None:
            abort(404)

        errors = []
        form_values = {
            "name": student["name"],
            "email": student["email"],
            "phone_number": student["phone_number"],
            "department": student["department"],
        }

        if request.method == "POST":
            validate_csrf_token()
            form_values, errors = get_student_form_values(request.form)
            if not errors and student_email_already_exists(
                connection,
                form_values["email"],
                exclude_student_id=student_id,
            ):
                errors.append("A student with this email address already exists.")

            if not errors:
                try:
                    connection.execute(
                        """
                        UPDATE Students
                        SET name = ?, email = ?, phone_number = ?, department = ?
                        WHERE student_id = ?
                        """,
                        (
                            form_values["name"],
                            form_values["email"],
                            form_values["phone_number"],
                            form_values["department"],
                            student_id,
                        ),
                    )
                    connection.commit()
                except sqlite3.IntegrityError:
                    connection.rollback()
                    errors.append("A student with this email address already exists.")

                if not errors:
                    flash("Student details updated successfully.", "success")
                    return redirect(url_for("students"))
    finally:
        connection.close()

    csrf_token = session.setdefault("_csrf_token", secrets.token_urlsafe(32))
    return render_template(
        "edit_student.html",
        student=student,
        form_values=form_values,
        errors=errors,
        csrf_token=csrf_token,
    )


@app.route("/students/<int:student_id>/delete", methods=["POST"])
@login_required
def delete_student(student_id):
    validate_csrf_token()
    connection = get_db_connection()
    try:
        try:
            with connection:
                cursor = connection.execute(
                    "DELETE FROM Students WHERE student_id = ?",
                    (student_id,),
                )
                if cursor.rowcount == 0:
                    abort(404)
        except sqlite3.IntegrityError:
            flash(
                "This student has transaction history and cannot be deleted.",
                "error",
            )
        else:
            flash("Student record deleted successfully.", "success")
    finally:
        connection.close()

    return redirect(url_for("students"))


@app.route("/issue-book", methods=["GET", "POST"])
@login_required
def issue_book():
    today_date = date.today().isoformat()
    form_values = {
        "student_id": "",
        "book_id": "",
        "issue_date": today_date,
    }
    due_date_preview = (date.today() + timedelta(days=14)).isoformat()
    errors = []

    if request.method == "POST":
        validate_csrf_token()
        form_values, errors, student_id, book_id, issue_date = get_issue_form_values(request.form)
        due_date_preview = ""
        if issue_date is not None:
            due_date_preview = (issue_date + timedelta(days=14)).isoformat()

        if not errors:
            connection = get_db_connection()
            try:
                connection.execute("BEGIN IMMEDIATE")
                student = connection.execute(
                    "SELECT student_id FROM Students WHERE student_id = ?",
                    (student_id,),
                ).fetchone()
                book = connection.execute(
                    """
                    SELECT book_id, title, available_quantity
                    FROM Books
                    WHERE book_id = ?
                    """,
                    (book_id,),
                ).fetchone()

                if student is None:
                    errors.append("The selected student is not registered.")
                if book is None:
                    errors.append("The selected book does not exist.")
                elif book["available_quantity"] < 1:
                    errors.append("No copies of the selected book are available.")

                if errors:
                    connection.rollback()
                else:
                    updated = connection.execute(
                        """
                        UPDATE Books
                        SET available_quantity = available_quantity - 1
                        WHERE book_id = ? AND available_quantity > 0
                        """,
                        (book_id,),
                    )
                    if updated.rowcount != 1:
                        connection.rollback()
                        errors.append("No copies of the selected book are available.")
                    else:
                        connection.execute(
                            """
                            INSERT INTO Transactions
                                (book_id, student_id, issue_date, due_date)
                            VALUES (?, ?, ?, ?)
                            """,
                            (
                                book_id,
                                student_id,
                                issue_date.isoformat(),
                                due_date_preview,
                            ),
                        )
                        connection.commit()
                        flash(
                            f"'{book['title']}' issued successfully. Due date: {due_date_preview}.",
                            "success",
                        )
                        return redirect(url_for("issue_book"))
            finally:
                if connection.in_transaction:
                    connection.rollback()
                connection.close()

    connection = get_db_connection()
    try:
        registered_students = connection.execute(
            """
            SELECT student_id, name
            FROM Students
            ORDER BY name COLLATE NOCASE, student_id
            """
        ).fetchall()
        available_books = connection.execute(
            """
            SELECT book_id, title, author, available_quantity
            FROM Books
            WHERE available_quantity > 0
            ORDER BY title COLLATE NOCASE, book_id
            """
        ).fetchall()
        recent_transactions = connection.execute(
            """
            SELECT
                Transactions.transaction_id,
                Books.title AS book_title,
                Students.name AS student_name,
                Transactions.issue_date,
                Transactions.due_date,
                CASE
                    WHEN Transactions.return_date IS NOT NULL THEN 'Returned'
                    WHEN date(Transactions.due_date) < date('now') THEN 'Overdue'
                    ELSE 'Issued'
                END AS status
            FROM Transactions
            JOIN Books ON Books.book_id = Transactions.book_id
            JOIN Students ON Students.student_id = Transactions.student_id
            ORDER BY Transactions.transaction_id DESC
            LIMIT 8
            """
        ).fetchall()
    finally:
        connection.close()

    csrf_token = session.setdefault("_csrf_token", secrets.token_urlsafe(32))
    return render_template(
        "loans.html",
        registered_students=registered_students,
        available_books=available_books,
        recent_transactions=recent_transactions,
        form_values=form_values,
        due_date_preview=due_date_preview,
        today_date=today_date,
        errors=errors,
        csrf_token=csrf_token,
    )


@app.route("/return-book")
@login_required
def return_books():
    search_query = request.args.get("q", "").strip()
    connection = get_db_connection()
    try:
        if search_query:
            search_pattern = f"%{search_query}%"
            issued_transactions = connection.execute(
                """
                SELECT
                    Transactions.transaction_id,
                    Transactions.student_id,
                    Students.name AS student_name,
                    Transactions.book_id,
                    Books.title AS book_title,
                    Transactions.issue_date,
                    Transactions.due_date,
                    CASE
                        WHEN date(Transactions.due_date) < date('now') THEN 'Overdue'
                        ELSE 'Issued'
                    END AS status
                FROM Transactions
                JOIN Students ON Students.student_id = Transactions.student_id
                JOIN Books ON Books.book_id = Transactions.book_id
                WHERE Transactions.return_date IS NULL
                  AND (
                    CAST(Transactions.student_id AS TEXT) LIKE ?
                    OR CAST(Transactions.book_id AS TEXT) LIKE ?
                  )
                ORDER BY Transactions.due_date, Transactions.transaction_id
                """,
                (search_pattern, search_pattern),
            ).fetchall()
        else:
            issued_transactions = connection.execute(
                """
                SELECT
                    Transactions.transaction_id,
                    Transactions.student_id,
                    Students.name AS student_name,
                    Transactions.book_id,
                    Books.title AS book_title,
                    Transactions.issue_date,
                    Transactions.due_date,
                    CASE
                        WHEN date(Transactions.due_date) < date('now') THEN 'Overdue'
                        ELSE 'Issued'
                    END AS status
                FROM Transactions
                JOIN Students ON Students.student_id = Transactions.student_id
                JOIN Books ON Books.book_id = Transactions.book_id
                WHERE Transactions.return_date IS NULL
                ORDER BY Transactions.due_date, Transactions.transaction_id
                """
            ).fetchall()
    finally:
        connection.close()

    csrf_token = session.setdefault("_csrf_token", secrets.token_urlsafe(32))
    return render_template(
        "returns.html",
        issued_transactions=issued_transactions,
        search_query=search_query,
        csrf_token=csrf_token,
    )


@app.route("/transactions/<int:transaction_id>/return", methods=["POST"])
@login_required
def process_return(transaction_id):
    validate_csrf_token()
    search_query = request.form.get("q", "").strip()
    connection = get_db_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        transaction = connection.execute(
            """
            SELECT Transactions.book_id, Transactions.due_date, Books.title AS book_title
            FROM Transactions
            JOIN Books ON Books.book_id = Transactions.book_id
            WHERE Transactions.transaction_id = ?
              AND Transactions.return_date IS NULL
            """,
            (transaction_id,),
        ).fetchone()

        if transaction is None:
            connection.rollback()
            flash("This transaction was already returned or does not exist.", "error")
        else:
            try:
                due_date = date.fromisoformat(transaction["due_date"])
            except ValueError:
                connection.rollback()
                flash("The transaction has an invalid due date and was not changed.", "error")
            else:
                return_date = date.today()
                late_days = max((return_date - due_date).days, 0)
                fine_amount = late_days * 5

                book_update = connection.execute(
                    """
                    UPDATE Books
                    SET available_quantity = available_quantity + 1
                    WHERE book_id = ? AND available_quantity < total_quantity
                    """,
                    (transaction["book_id"],),
                )
                if book_update.rowcount != 1:
                    connection.rollback()
                    flash(
                        "Book availability could not be updated; no return was recorded.",
                        "error",
                    )
                else:
                    transaction_update = connection.execute(
                        """
                        UPDATE Transactions
                        SET return_date = ?, fine = ?
                        WHERE transaction_id = ? AND return_date IS NULL
                        """,
                        (return_date.isoformat(), fine_amount, transaction_id),
                    )
                    if transaction_update.rowcount != 1:
                        connection.rollback()
                        flash(
                            "This transaction was already returned; no stock change was saved.",
                            "error",
                        )
                    else:
                        connection.commit()
                        flash(
                            (
                                f"'{transaction['book_title']}' returned on "
                                f"{return_date.isoformat()}. Fine: Rs. {fine_amount:.2f}."
                            ),
                            "success",
                        )
    finally:
        if connection.in_transaction:
            connection.rollback()
        connection.close()

    if search_query:
        return redirect(url_for("return_books", q=search_query))
    return redirect(url_for("return_books"))


@app.route("/transaction-history")
@login_required
def transaction_history():
    search_query = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    date_from_value = request.args.get("date_from", "").strip()
    date_to_value = request.args.get("date_to", "").strip()
    errors = []
    date_from = None
    date_to = None

    if status_filter not in ("", "Issued", "Returned", "Overdue"):
        errors.append("Choose a valid transaction status.")

    for field_name, field_value in (
        ("start", date_from_value),
        ("end", date_to_value),
    ):
        if not field_value:
            continue
        try:
            parsed_date = date.fromisoformat(field_value)
        except ValueError:
            errors.append(f"Enter a valid {field_name} date.")
            continue
        if parsed_date.isoformat() != field_value:
            errors.append(f"Enter a valid {field_name} date.")
            continue
        if field_name == "start":
            date_from = parsed_date.isoformat()
        else:
            date_to = parsed_date.isoformat()

    if date_from and date_to and date_from > date_to:
        errors.append("The start date must be on or before the end date.")

    transactions = []
    if not errors:
        conditions = []
        parameters = []
        if search_query:
            search_pattern = f"%{search_query}%"
            conditions.append(
                """
                (
                    student_name LIKE ? COLLATE NOCASE
                    OR CAST(student_id AS TEXT) LIKE ?
                    OR book_title LIKE ? COLLATE NOCASE
                    OR CAST(book_id AS TEXT) LIKE ?
                )
                """
            )
            parameters.extend([search_pattern] * 4)
        if date_from:
            conditions.append("date(issue_date) >= date(?)")
            parameters.append(date_from)
        if date_to:
            conditions.append("date(issue_date) <= date(?)")
            parameters.append(date_to)
        if status_filter:
            conditions.append("status = ?")
            parameters.append(status_filter)

        where_clause = ""
        if conditions:
            where_clause = "WHERE " + " AND ".join(conditions)

        connection = get_db_connection()
        try:
            transactions = connection.execute(
                f"""
                WITH transaction_history AS (
                    SELECT
                        Transactions.transaction_id,
                        Transactions.student_id,
                        Students.name AS student_name,
                        Transactions.book_id,
                        Books.title AS book_title,
                        Transactions.issue_date,
                        Transactions.due_date,
                        Transactions.return_date,
                        Transactions.fine,
                        CASE
                            WHEN Transactions.return_date IS NOT NULL THEN 'Returned'
                            WHEN date(Transactions.due_date) < date('now') THEN 'Overdue'
                            ELSE 'Issued'
                        END AS status
                    FROM Transactions
                    JOIN Students ON Students.student_id = Transactions.student_id
                    JOIN Books ON Books.book_id = Transactions.book_id
                )
                SELECT *
                FROM transaction_history
                {where_clause}
                ORDER BY issue_date DESC, transaction_id DESC
                """,
                parameters,
            ).fetchall()
        finally:
            connection.close()

    return render_template(
        "transaction_history.html",
        transactions=transactions,
        search_query=search_query,
        status_filter=status_filter,
        date_from=date_from_value,
        date_to=date_to_value,
        errors=errors,
    )


@app.route("/dashboard")
@login_required
def dashboard():
    connection = get_db_connection()
    try:
        stats = connection.execute(
            """
            SELECT
                COALESCE((SELECT SUM(total_quantity) FROM Books), 0) AS total_books,
                (SELECT COUNT(*) FROM Students) AS total_students,
                (
                    SELECT COUNT(*) FROM Transactions
                    WHERE return_date IS NULL
                ) AS issued_books,
                (
                    SELECT COUNT(*) FROM Transactions
                    WHERE return_date IS NOT NULL
                ) AS returned_books,
                (
                    SELECT COUNT(*) FROM Transactions
                    WHERE return_date IS NULL AND date(due_date) < date('now')
                ) AS overdue_books
            """
        ).fetchone()
        recent_transactions = connection.execute(
            """
            SELECT
                Transactions.transaction_id,
                Books.title AS book_title,
                Students.name AS student_name,
                Transactions.issue_date,
                Transactions.due_date,
                Transactions.return_date,
                Transactions.fine,
                CASE
                    WHEN Transactions.return_date IS NOT NULL THEN 'Returned'
                    WHEN date(Transactions.due_date) < date('now') THEN 'Overdue'
                    ELSE 'Issued'
                END AS status
            FROM Transactions
            JOIN Books ON Books.book_id = Transactions.book_id
            JOIN Students ON Students.student_id = Transactions.student_id
            ORDER BY Transactions.issue_date DESC, Transactions.transaction_id DESC
            LIMIT 8
            """
        ).fetchall()
    finally:
        connection.close()

    csrf_token = session.setdefault("_csrf_token", secrets.token_urlsafe(32))
    return render_template(
        "dashboard.html",
        username=session["admin_username"],
        csrf_token=csrf_token,
        stats=stats,
        recent_transactions=recent_transactions,
    )


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    validate_csrf_token()

    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
