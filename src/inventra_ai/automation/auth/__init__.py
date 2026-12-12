"""Scoped service credentials, independent of human JWT authentication."""

import hashlib
import hmac
from datetime import UTC, datetime

from inventra_ai.automation.config import AutomationSettings
from inventra_ai.automation.workflows import Workflow


def authenticate(
    authorization: str, settings: AutomationSettings, workflow: Workflow, source: str
) -> str | None:
    scheme, _, value = authorization.partition(" ")
    key, separator, secret = value.partition(".")
    if scheme.lower() != "bearer" or not separator or len(secret) < 32:
        return None
    credential = settings.credentials.get(key)
    digest = hashlib.sha256(secret.encode()).hexdigest()
    expected = credential.secret_digest.get_secret_value() if credential else "0" * 64
    valid = hmac.compare_digest(digest.encode(), expected.encode())
    if (
        valid
        and credential
        and credential.active(datetime.now(UTC))
        and source in credential.scopes
        and workflow.permission in credential.permissions
    ):
        return credential.identity
    return None
