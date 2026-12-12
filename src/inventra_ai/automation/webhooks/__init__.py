"""Verification for timestamped, event-bound request signatures."""

import hmac
import re
from datetime import UTC, datetime
from hashlib import sha256

from inventra_ai.automation.config import AutomationSettings

EVENT_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
TIMESTAMP = re.compile(r"[0-9]{1,12}")


def verify(
    settings: AutomationSettings,
    workflow: str,
    event_id: str,
    timestamp: str,
    signature: str,
    body: bytes,
) -> bool:
    if (
        settings.webhook_secret is None
        or len(body) > settings.max_webhook_bytes
        or not EVENT_ID.fullmatch(event_id)
        or not TIMESTAMP.fullmatch(timestamp)
    ):
        return False
    if abs(int(datetime.now(UTC).timestamp()) - int(timestamp)) > (
        settings.webhook_tolerance_seconds
    ):
        return False
    signed = f"{workflow}.{event_id}.{timestamp}.".encode() + body
    key = settings.webhook_secret.get_secret_value().encode()
    expected = "sha256=" + hmac.new(key, signed, sha256).hexdigest()
    return hmac.compare_digest(signature.encode(), expected.encode())
