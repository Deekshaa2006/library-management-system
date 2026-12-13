import getpass
import sqlite3

from werkzeug.security import generate_password_hash

from database import create_tables, get_db_connection


def main():
    create_tables()

    username = input("Admin username: ").strip()
    if not username:
        raise SystemExit("Username cannot be empty.")

    password = getpass.getpass("Admin password: ")
    confirmation = getpass.getpass("Confirm password: ")
    if not password:
        raise SystemExit("Password cannot be empty.")
    if password != confirmation:
        raise SystemExit("The passwords do not match.")

    connection = get_db_connection()
    try:
        with connection:
            connection.execute(
                "INSERT INTO Admin (username, password_hash) VALUES (?, ?)",
                (username, generate_password_hash(password)),
            )
    except sqlite3.IntegrityError as error:
        if "Admin.username" in str(error):
            raise SystemExit("That admin username already exists.") from error
        raise
    finally:
        connection.close()

    print("Admin account created.")


if __name__ == "__main__":
    main()
