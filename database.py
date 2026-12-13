from pathlib import Path
import sqlite3


PROJECT_DIR = Path(__file__).resolve().parent
DATABASE_DIR = PROJECT_DIR / "instance"
DATABASE_PATH = DATABASE_DIR / "library.db"


def get_db_connection():
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_tables():
    connection = get_db_connection()
    try:
        with connection:
            connection.executescript(
                """
                BEGIN;

                CREATE TABLE IF NOT EXISTS Admin (
                    admin_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS Books (
                    book_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    author TEXT NOT NULL,
                    category TEXT NOT NULL,
                    isbn TEXT NOT NULL UNIQUE,
                    total_quantity INTEGER NOT NULL CHECK (total_quantity >= 0),
                    available_quantity INTEGER NOT NULL
                        CHECK (available_quantity >= 0 AND available_quantity <= total_quantity)
                );

                CREATE TABLE IF NOT EXISTS Students (
                    student_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    phone_number TEXT NOT NULL,
                    department TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS Transactions (
                    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    book_id INTEGER NOT NULL,
                    student_id INTEGER NOT NULL,
                    issue_date TEXT NOT NULL,
                    due_date TEXT NOT NULL,
                    return_date TEXT,
                    fine REAL NOT NULL DEFAULT 0 CHECK (fine >= 0),
                    FOREIGN KEY (book_id) REFERENCES Books (book_id) ON DELETE RESTRICT,
                    FOREIGN KEY (student_id) REFERENCES Students (student_id) ON DELETE RESTRICT
                );

                COMMIT;
                """
            )
    finally:
        connection.close()


if __name__ == "__main__":
    create_tables()
    print("Library database and tables are ready.")
