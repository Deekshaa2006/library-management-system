import re
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import database
from werkzeug.security import generate_password_hash


class ExistingWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temporary_directory = tempfile.TemporaryDirectory()
        temporary_path = Path(cls._temporary_directory.name)
        cls._database_patcher = patch.multiple(
            database,
            DATABASE_DIR=temporary_path,
            DATABASE_PATH=temporary_path / "test-library.db",
        )
        cls._database_patcher.start()

        import app as app_module

        cls.app = app_module.app
        cls.app.config.update(TESTING=True, SECRET_KEY="test-only-secret")

    @classmethod
    def tearDownClass(cls):
        cls._database_patcher.stop()
        cls._temporary_directory.cleanup()

    def setUp(self):
        connection = database.get_db_connection()
        try:
            with connection:
                connection.execute("DELETE FROM Transactions")
                connection.execute("DELETE FROM Books")
                connection.execute("DELETE FROM Students")
                connection.execute("DELETE FROM Admin")
                connection.execute(
                    """
                    INSERT INTO Admin (username, password_hash)
                    VALUES (?, ?)
                    """,
                    ("test-admin", generate_password_hash("test-password")),
                )
        finally:
            connection.close()

        self.client = self.app.test_client()

    def csrf_token(self):
        with self.client.session_transaction() as session:
            return session.get("_csrf_token")

    def log_in(self):
        response = self.client.get("/")
        match = re.search(
            r'name="_csrf_token"\s+value="([^"]+)"',
            response.get_data(as_text=True),
        )
        self.assertIsNotNone(match)
        return self.client.post(
            "/",
            data={
                "username": "test-admin",
                "password": "test-password",
                "_csrf_token": match.group(1),
            },
            follow_redirects=True,
        )

    def add_book(self, quantity=1):
        connection = database.get_db_connection()
        try:
            cursor = connection.execute(
                """
                INSERT INTO Books
                    (title, author, category, isbn, total_quantity, available_quantity)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("Test Book", "Test Author", "Computing", "9780000000001", quantity, quantity),
            )
            connection.commit()
            return cursor.lastrowid
        finally:
            connection.close()

    def add_student(self):
        connection = database.get_db_connection()
        try:
            cursor = connection.execute(
                """
                INSERT INTO Students (name, email, phone_number, department)
                VALUES (?, ?, ?, ?)
                """,
                ("Test Student", "student@example.edu", "5550100", "Computing"),
            )
            connection.commit()
            return cursor.lastrowid
        finally:
            connection.close()

    def test_login_csrf_and_logout(self):
        response = self.client.get("/")
        token = re.search(
            r'name="_csrf_token"\s+value="([^"]+)"',
            response.get_data(as_text=True),
        ).group(1)

        invalid_csrf = self.client.post(
            "/",
            data={"username": "test-admin", "password": "test-password"},
        )
        self.assertEqual(invalid_csrf.status_code, 400)

        invalid_login = self.client.post(
            "/",
            data={
                "username": "test-admin",
                "password": "wrong-password",
                "_csrf_token": token,
            },
        )
        self.assertIn("Incorrect username or password.", invalid_login.get_data(as_text=True))

        successful_login = self.log_in()
        self.assertEqual(successful_login.status_code, 200)
        self.assertIn("Overview", successful_login.get_data(as_text=True))

        logout = self.client.post(
            "/logout",
            data={"_csrf_token": self.csrf_token()},
            follow_redirects=True,
        )
        self.assertEqual(logout.status_code, 200)
        self.assertIn("Authorized administrators only", logout.get_data(as_text=True))

    def test_book_and_student_management_and_search(self):
        self.log_in()

        response = self.client.post(
            "/books",
            data={
                "title": "Compiler Design",
                "author": "A. Author",
                "category": "Computing",
                "isbn": "9780000000010",
                "total_quantity": "2",
                "_csrf_token": self.csrf_token(),
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Compiler Design", response.get_data(as_text=True))
        book_response = self.client.get("/books", query_string={"q": "A. Author"})
        self.assertIn("Compiler Design", book_response.get_data(as_text=True))

        connection = database.get_db_connection()
        try:
            book_id = connection.execute(
                "SELECT book_id FROM Books WHERE isbn = ?",
                ("9780000000010",),
            ).fetchone()["book_id"]
        finally:
            connection.close()

        self.client.post(
            f"/books/{book_id}/edit",
            data={
                "title": "Compiler Design Revised",
                "author": "A. Author",
                "category": "Computing",
                "isbn": "9780000000010",
                "total_quantity": "3",
                "_csrf_token": self.csrf_token(),
            },
            follow_redirects=True,
        )
        connection = database.get_db_connection()
        try:
            updated_book = connection.execute(
                "SELECT title, available_quantity FROM Books WHERE book_id = ?",
                (book_id,),
            ).fetchone()
            self.assertEqual(updated_book["title"], "Compiler Design Revised")
            self.assertEqual(updated_book["available_quantity"], 3)
        finally:
            connection.close()

        response = self.client.post(
            "/students",
            data={
                "name": "Student One",
                "email": "one@example.edu",
                "phone_number": "5550101",
                "department": "Engineering",
                "_csrf_token": self.csrf_token(),
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Student One", response.get_data(as_text=True))

        connection = database.get_db_connection()
        try:
            student_id = connection.execute(
                "SELECT student_id FROM Students WHERE email = ?",
                ("one@example.edu",),
            ).fetchone()["student_id"]
        finally:
            connection.close()

        search_response = self.client.get(
            "/students",
            query_string={"q": str(student_id)},
        )
        self.assertIn("Student One", search_response.get_data(as_text=True))

        self.client.post(
            f"/students/{student_id}/edit",
            data={
                "name": "Student One Updated",
                "email": "updated@example.edu",
                "phone_number": "5550102",
                "department": "Science",
                "_csrf_token": self.csrf_token(),
            },
            follow_redirects=True,
        )
        connection = database.get_db_connection()
        try:
            updated_student = connection.execute(
                "SELECT name, email FROM Students WHERE student_id = ?",
                (student_id,),
            ).fetchone()
            self.assertEqual(updated_student["name"], "Student One Updated")
            self.assertEqual(updated_student["email"], "updated@example.edu")
        finally:
            connection.close()

        self.client.post(
            f"/students/{student_id}/delete",
            data={"_csrf_token": self.csrf_token()},
            follow_redirects=True,
        )
        self.client.post(
            f"/books/{book_id}/delete",
            data={"_csrf_token": self.csrf_token()},
            follow_redirects=True,
        )
        connection = database.get_db_connection()
        try:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM Students").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM Books").fetchone()[0], 0)
        finally:
            connection.close()

    def test_issue_return_fines_history_dashboard_and_consistency(self):
        book_id = self.add_book()
        student_id = self.add_student()
        self.log_in()

        overdue_issue_date = (date.today() - timedelta(days=20)).isoformat()
        response = self.client.post(
            "/issue-book",
            data={
                "student_id": str(student_id),
                "book_id": str(book_id),
                "issue_date": overdue_issue_date,
                "_csrf_token": self.csrf_token(),
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("issued successfully", response.get_data(as_text=True))

        connection = database.get_db_connection()
        try:
            overdue_transaction = connection.execute(
                "SELECT transaction_id, due_date FROM Transactions"
            ).fetchone()
            self.assertEqual(
                overdue_transaction["due_date"],
                (date.today() - timedelta(days=6)).isoformat(),
            )
            self.assertEqual(
                connection.execute(
                    "SELECT available_quantity FROM Books WHERE book_id = ?",
                    (book_id,),
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

        unavailable = self.client.post(
            "/issue-book",
            data={
                "student_id": str(student_id),
                "book_id": str(book_id),
                "issue_date": date.today().isoformat(),
                "_csrf_token": self.csrf_token(),
            },
        )
        self.assertIn("No copies of the selected book are available.", unavailable.get_data(as_text=True))

        return_url = f"/transactions/{overdue_transaction['transaction_id']}/return"
        self.client.post(
            return_url,
            data={"_csrf_token": self.csrf_token()},
            follow_redirects=True,
        )
        connection = database.get_db_connection()
        try:
            returned = connection.execute(
                "SELECT return_date, fine FROM Transactions WHERE transaction_id = ?",
                (overdue_transaction["transaction_id"],),
            ).fetchone()
            self.assertEqual(returned["return_date"], date.today().isoformat())
            self.assertEqual(returned["fine"], 30)
            self.assertEqual(
                connection.execute(
                    "SELECT available_quantity FROM Books WHERE book_id = ?",
                    (book_id,),
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()

        self.client.post(
            return_url,
            data={"_csrf_token": self.csrf_token()},
            follow_redirects=True,
        )
        connection = database.get_db_connection()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT available_quantity FROM Books WHERE book_id = ?",
                    (book_id,),
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()

        self.client.post(
            "/issue-book",
            data={
                "student_id": str(student_id),
                "book_id": str(book_id),
                "issue_date": date.today().isoformat(),
                "_csrf_token": self.csrf_token(),
            },
            follow_redirects=True,
        )
        connection = database.get_db_connection()
        try:
            on_time_transaction_id = connection.execute(
                """
                SELECT transaction_id FROM Transactions
                WHERE return_date IS NULL
                """
            ).fetchone()["transaction_id"]
        finally:
            connection.close()

        self.client.post(
            f"/transactions/{on_time_transaction_id}/return",
            data={"_csrf_token": self.csrf_token()},
            follow_redirects=True,
        )
        connection = database.get_db_connection()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT fine FROM Transactions WHERE transaction_id = ?",
                    (on_time_transaction_id,),
                ).fetchone()[0],
                0,
            )
        finally:
            connection.close()

        self.client.post(
            "/issue-book",
            data={
                "student_id": str(student_id),
                "book_id": str(book_id),
                "issue_date": date.today().isoformat(),
                "_csrf_token": self.csrf_token(),
            },
            follow_redirects=True,
        )
        history = self.client.get(
            "/transaction-history",
            query_string={"status": "Returned"},
        )
        self.assertIn("Test Book", history.get_data(as_text=True))
        dashboard = self.client.get("/dashboard")
        self.assertIn("Total books", dashboard.get_data(as_text=True))
        self.assertIn("Currently issued", dashboard.get_data(as_text=True))

        connection = database.get_db_connection()
        try:
            self.assertEqual(
                connection.execute(
                    "SELECT available_quantity FROM Books WHERE book_id = ?",
                    (book_id,),
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                connection.execute("PRAGMA foreign_key_check").fetchall(),
                [],
            )
            self.assertEqual(
                connection.execute(
                    """
                    SELECT COUNT(*) FROM Transactions
                    WHERE return_date IS NOT NULL AND fine = 30
                    """
                ).fetchone()[0],
                1,
            )
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
