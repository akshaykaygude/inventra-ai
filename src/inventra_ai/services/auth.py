"""Admin identity, credentials, and initial provisioning."""

from functools import lru_cache
from secrets import token_urlsafe
from uuid import UUID

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session, undefer

from inventra_ai.core.config import Settings
from inventra_ai.core.security import (
    MAX_PASSWORD_LENGTH,
    create_access_token,
    hash_password,
    password_needs_rehash,
    require_signing_key,
    verify_password,
)
from inventra_ai.models import Admin


class InvalidCredentials(ValueError):
    """The supplied credentials did not authenticate an active Admin."""


class AdminAlreadyInitialized(RuntimeError):
    """At least one Admin already exists."""


def normalize_email(email: str) -> str:
    """Validate an email and use one case-insensitive, ASCII representation."""
    if len(email) > 254:
        raise ValueError("Invalid email address")
    try:
        result = validate_email(
            email.strip(), check_deliverability=False, allow_smtputf8=False
        )
    except EmailNotValidError:
        raise ValueError("Invalid email address") from None
    return result.ascii_email.lower()


def find_admin_by_email(session: Session, normalized_email: str) -> Admin | None:
    """Load an Admin and its password hash for credential verification."""
    return session.scalar(
        select(Admin)
        .where(Admin.email == normalized_email)
        .options(undefer(Admin.password_hash))
    )


def find_admin_by_id(session: Session, admin_id: UUID) -> Admin | None:
    """Load the current Admin without loading its password hash."""
    return session.get(Admin, admin_id)


@lru_cache(maxsize=1)
def _dummy_password_hash() -> str:
    return hash_password(token_urlsafe(32))


def authenticate_admin(
    session: Session, email: str, password: str, settings: Settings
) -> str:
    """Verify credentials, update an outdated hash, and issue an access token."""
    require_signing_key(settings)
    if len(password) > MAX_PASSWORD_LENGTH:
        raise InvalidCredentials("Invalid credentials")

    dummy_hash = _dummy_password_hash()
    try:
        normalized_email = normalize_email(email)
    except ValueError:
        verify_password(password, dummy_hash)
        raise InvalidCredentials("Invalid credentials") from None

    admin = find_admin_by_email(session, normalized_email)
    password_hash = admin.password_hash if admin is not None else dummy_hash
    verified = verify_password(password, password_hash)
    if admin is None or not verified or not admin.is_active:
        raise InvalidCredentials("Invalid credentials")

    admin_id = admin.id
    if password_needs_rehash(password_hash):
        updated_id = session.scalar(
            update(Admin)
            .where(Admin.id == admin_id, Admin.password_hash == password_hash)
            .where(Admin.is_active.is_(True))
            .values(password_hash=hash_password(password))
            .returning(Admin.id)
        )
        if updated_id is None:
            raise InvalidCredentials("Invalid credentials")
        session.commit()
    return create_access_token(admin_id, settings)


def initialize_admin(
    session: Session, email: str, full_name: str, password: str
) -> None:
    """Provision the first Admin while serializing concurrent attempts."""
    normalized_email = normalize_email(email)
    full_name = full_name.strip()
    if not 1 <= len(full_name) <= 200 or "\x00" in full_name:
        raise ValueError("Full name must contain 1 to 200 valid characters")
    password_hash = hash_password(password)

    with session.begin():
        session.execute(text("LOCK TABLE admins IN SHARE ROW EXCLUSIVE MODE"))
        if session.scalar(select(Admin.id).limit(1)) is not None:
            raise AdminAlreadyInitialized("An Admin already exists")
        session.add(
            Admin(
                email=normalized_email, full_name=full_name, password_hash=password_hash
            )
        )
