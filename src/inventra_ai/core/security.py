"""Argon2id password hashing and signed Admin access tokens."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import HashingError, InvalidHashError, VerificationError

from inventra_ai.core.config import Settings, decode_signing_key

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 256
MAX_TOKEN_LENGTH = 4096
JWT_ALGORITHM = "HS256"
_password_hasher = PasswordHasher()


class AuthenticationUnavailable(RuntimeError):
    """An authentication prerequisite is unavailable."""


class InvalidAccessToken(ValueError):
    """An access token could not authenticate an Admin."""


def hash_password(password: str) -> str:
    """Validate a new password and hash it with Argon2id."""
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError("Password must contain 12 to 256 characters")
    try:
        return _password_hasher.hash(password)
    except UnicodeError:
        raise ValueError("Password must be valid Unicode") from None
    except HashingError:
        raise AuthenticationUnavailable("Password hashing unavailable") from None


def verify_password(password: str, password_hash: str) -> bool:
    """Check a password without exposing invalid hashes or mismatches."""
    if len(password) > MAX_PASSWORD_LENGTH or not password_hash.startswith(
        "$argon2id$"
    ):
        return False
    try:
        return _password_hasher.verify(password_hash, password)
    except (InvalidHashError, VerificationError, UnicodeError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Check hashing parameters after a successful verification."""
    return _password_hasher.check_needs_rehash(password_hash)


def require_signing_key(settings: Settings) -> bytes:
    """Return the signing key or fail safely if JWT is not configured."""
    if settings.jwt_secret_key is None:
        raise AuthenticationUnavailable("Authentication unavailable")
    return decode_signing_key(settings.jwt_secret_key)


def create_access_token(admin_id: UUID, settings: Settings) -> str:
    """Issue an expiring token containing only Admin identity and JWT claims."""
    key = require_signing_key(settings)
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(admin_id),
            "iat": now,
            "exp": now + timedelta(minutes=settings.jwt_access_token_expire_minutes),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "jti": str(uuid4()),
        },
        key,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str, settings: Settings) -> UUID:
    """Verify the token and return the authenticated Admin identifier."""
    key = require_signing_key(settings)
    if not token or len(token) > MAX_TOKEN_LENGTH:
        raise InvalidAccessToken("Invalid access token")
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[JWT_ALGORITHM],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={
                "require": ["sub", "iat", "exp", "iss", "aud", "jti"],
                "strict_aud": True,
            },
        )
        issued, expires = claims["iat"], claims["exp"]
        if type(issued) is not int or type(expires) is not int or expires <= issued:
            raise ValueError("Invalid token timestamps")
        UUID(claims["jti"])
        return UUID(claims["sub"])
    except (
        jwt.InvalidTokenError,
        ValueError,
        TypeError,
        OverflowError,
        AttributeError,
    ):
        raise InvalidAccessToken("Invalid access token") from None
