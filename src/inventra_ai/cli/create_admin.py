"""Securely provision Inventra AI's first administrator."""

import sys
import warnings
from getpass import GetPassWarning, getpass
from hmac import compare_digest

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from inventra_ai.core.config import Settings
from inventra_ai.core.security import MAX_PASSWORD_LENGTH, AuthenticationUnavailable
from inventra_ai.db.session import (
    DatabaseUnavailable,
    create_db_engine,
    create_session_factory,
)
from inventra_ai.services.auth import AdminAlreadyInitialized, initialize_admin


def main() -> int:
    """Prompt for the first Admin and commit the account on success."""
    try:
        engine = create_db_engine(Settings())
    except (ValidationError, DatabaseUnavailable, SQLAlchemyError):
        print("Admin initialization requires valid database settings.", file=sys.stderr)
        return 1

    try:
        email = input("Admin email: ")
        full_name = input("Full name: ")
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Password: ")
            confirmation = getpass("Confirm password: ")
        if max(len(password), len(confirmation)) > MAX_PASSWORD_LENGTH:
            raise ValueError("Password must contain 12 to 256 characters")
        if not compare_digest(password.encode(), confirmation.encode()):
            raise ValueError("Passwords do not match")
        with create_session_factory(engine)() as session:
            initialize_admin(session, email, full_name, password)
    except (EOFError, KeyboardInterrupt, GetPassWarning):
        print(
            "Admin initialization cancelled. A private prompt is required.",
            file=sys.stderr,
        )
        return 1
    except AdminAlreadyInitialized:
        print("An Admin already exists.", file=sys.stderr)
        return 1
    except UnicodeError:
        print("Password must be valid Unicode.", file=sys.stderr)
        return 1
    except ValueError:
        print(
            "Enter a valid email, full name, and matching 12–256 character passwords.",
            file=sys.stderr,
        )
        return 1
    except (SQLAlchemyError, AuthenticationUnavailable):
        print("Admin initialization failed.", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    print("Initial Admin created.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 1:
        print(
            "Run without arguments to initialize an Admin interactively.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    raise SystemExit(main())
