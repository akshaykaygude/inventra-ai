"""Password policy, JWT verification, and authentication failure tests."""

from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import jwt
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from pydantic import ValidationError

from inventra_ai.core.config import Settings
from inventra_ai.core.security import (
    InvalidAccessToken,
    create_access_token,
    decode_access_token,
    hash_password,
    password_needs_rehash,
    require_signing_key,
    verify_password,
)


def test_argon2id_password_hashing() -> None:
    password = token_urlsafe(18)
    hashed = hash_password(password)
    assert hashed.startswith("$argon2id$")
    assert verify_password(password, hashed)
    assert not verify_password(token_urlsafe(18), hashed)
    assert not verify_password(password, "$argon2id$invalid")
    assert not verify_password("x" * 257, hashed)
    assert not password_needs_rehash(hashed)
    older_hash = PasswordHasher(time_cost=2).hash(password)
    assert verify_password(password, older_hash)
    assert password_needs_rehash(older_hash)


@pytest.mark.parametrize("length", [11, 257])
def test_password_length_limits(length: int) -> None:
    with pytest.raises(ValueError, match="12 to 256"):
        hash_password("x" * length)


@pytest.mark.parametrize("key", ["!", "x" * 32, "A" * 43])
def test_invalid_signing_key(isolated_settings: Path, key: str) -> None:
    with pytest.raises(ValidationError, match="JWT signing key"):
        Settings(jwt_secret_key=key)


@pytest.mark.parametrize("minutes", [0, 1441])
def test_invalid_token_lifetime(isolated_settings: Path, minutes: int) -> None:
    with pytest.raises(ValidationError, match="jwt_access_token_expire_minutes"):
        Settings(jwt_access_token_expire_minutes=minutes)


def test_token_round_trip(jwt_settings: Settings) -> None:
    admin_id = uuid4()
    token = create_access_token(admin_id, jwt_settings)
    assert decode_access_token(token, jwt_settings) == admin_id
    key = require_signing_key(jwt_settings)
    claims = jwt.decode(token, key, algorithms=["HS256"], audience="inventra-ai-admin")
    assert set(claims) == {"sub", "iat", "exp", "iss", "aud", "jti"}
    assert claims["exp"] - claims["iat"] == 30 * 60
    next_token = create_access_token(admin_id, jwt_settings)
    next_claims = jwt.decode(
        next_token, key, algorithms=["HS256"], audience="inventra-ai-admin"
    )
    assert claims["jti"] != next_claims["jti"]


@pytest.mark.parametrize(
    "failure",
    [
        "expired",
        "tampered",
        "issuer",
        "audience",
        "missing",
        "unsigned",
        "algorithm",
        "signature",
        "malformed",
        "subject",
        "future",
    ],
)
def test_rejects_invalid_tokens(jwt_settings: Settings, failure: str) -> None:
    now = int(datetime.now(UTC).timestamp())
    claims = {
        "sub": str(uuid4()),
        "iat": now - 60,
        "exp": now + 60,
        "iss": jwt_settings.jwt_issuer,
        "aud": jwt_settings.jwt_audience,
        "jti": str(uuid4()),
    }
    key = require_signing_key(jwt_settings)
    algorithm = "HS256"
    match failure:
        case "expired":
            claims["exp"] = now - 1
        case "issuer":
            claims["iss"] = "other-issuer"
        case "audience":
            claims["aud"] = "other-audience"
        case "missing":
            del claims["jti"]
        case "unsigned":
            algorithm, key = "none", None
        case "algorithm":
            algorithm, key = "HS384", key * 2
        case "signature":
            key = require_signing_key(Settings(jwt_secret_key=token_urlsafe(32)))
        case "subject":
            claims["sub"] = "not-a-uuid"
        case "future":
            claims["iat"] = now + 30
    token = jwt.encode(claims, key, algorithm=algorithm)
    if failure == "tampered":
        header, payload, signature = token.split(".")
        payload = ("B" if payload[0] == "A" else "A") + payload[1:]
        token = ".".join((header, payload, signature))
    if failure == "malformed":
        token = "not-a-token"
    with pytest.raises(InvalidAccessToken, match="Invalid access token"):
        decode_access_token(token, jwt_settings)


def test_authentication_unavailable(isolated_settings: Path) -> None:
    from inventra_ai.main import create_app

    for settings in (Settings(), Settings(jwt_secret_key=token_urlsafe(32))):
        with TestClient(create_app(settings)) as client:
            login = client.post(
                "/api/v1/auth/login",
                data={"username": "admin@example.com", "password": token_urlsafe(18)},
            )
            assert login.status_code == HTTPStatus.SERVICE_UNAVAILABLE
            assert login.json() == {"detail": "Authentication unavailable"}
            assert client.get("/api/v1/health").status_code == HTTPStatus.OK
            assert (
                client.get("/api/v1/health/ready").status_code
                == HTTPStatus.SERVICE_UNAVAILABLE
            )


def test_authentication_request_validation_and_openapi(jwt_settings: Settings) -> None:
    from inventra_ai.main import create_app

    password = token_urlsafe(18)
    custom = jwt_settings.model_copy(update={"api_v1_prefix": "/custom/v1"})
    for settings in (custom, jwt_settings):
        prefix = settings.api_v1_prefix
        with TestClient(create_app(settings)) as client:
            invalid = client.post(
                prefix + "/auth/login",
                data={"grant_type": "other", "password": password},
            )
            assert invalid.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
            assert invalid.json() == {"detail": "Invalid authentication request"}
            assert password not in invalid.text
            missing = client.get(prefix + "/auth/me")
            assert missing.status_code == HTTPStatus.UNAUTHORIZED
            assert missing.headers["WWW-Authenticate"] == "Bearer"
            schema = client.get("/openapi.json").json()
            scheme = schema["components"]["securitySchemes"]["AdminBearer"]
            assert scheme["flows"]["password"]["tokenUrl"] == (
                f"{prefix.lstrip('/')}/auth/login"
            )
