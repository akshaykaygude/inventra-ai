"""Delivery contracts for approved notification channels."""

import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Literal, Protocol

from pydantic import EmailStr, TypeAdapter, ValidationError

from inventra_ai.automation.config import AutomationSettings

Status = Literal["DELIVERED", "DISABLED", "FAILED", "UNCERTAIN", "REJECTED"]
ADDRESS = TypeAdapter(EmailStr)


@dataclass(frozen=True)
class Message:
    destination: str
    subject: str
    text: str


@dataclass(frozen=True)
class Delivery:
    status: Status
    retry_eligible: bool = False


class Provider(Protocol):
    def deliver(self, message: Message) -> Delivery: ...


class InAppProvider:
    """Delivery takes effect when the caller commits the inbox record."""

    def deliver(self, message: Message) -> Delivery:
        return Delivery("DELIVERED")


class TestProvider:
    def __init__(self):
        self.messages: list[Message] = []

    def deliver(self, message: Message) -> Delivery:
        self.messages.append(message)
        return Delivery("DELIVERED")


class SMTPProvider:
    def __init__(self, settings: AutomationSettings):
        self.settings = settings

    def deliver(self, message: Message) -> Delivery:
        settings = self.settings
        if not settings.external_delivery:
            return Delivery("DISABLED")
        recipient = settings.notification_destinations.get(message.destination)
        if not recipient or not settings.smtp_host or not settings.smtp_sender:
            return Delivery("REJECTED")
        try:
            outbound = EmailMessage()
            outbound["From"] = ADDRESS.validate_python(settings.smtp_sender)
            outbound["To"] = ADDRESS.validate_python(recipient)
            outbound["Subject"] = message.subject
            outbound.set_content(message.text)
        except (ValidationError, ValueError):
            return Delivery("REJECTED")
        client = None
        try:
            tls = ssl.create_default_context()
            options = {"timeout": min(settings.timeout_seconds, 30)}
            if settings.smtp_starttls:
                client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, **options)
                client.starttls(context=tls)
            else:
                client = smtplib.SMTP_SSL(
                    settings.smtp_host, settings.smtp_port, context=tls, **options
                )
            if settings.smtp_user:
                if settings.smtp_password is None:
                    client.close()
                    return Delivery("REJECTED")
                client.login(
                    settings.smtp_user, settings.smtp_password.get_secret_value()
                )
        except (OSError, smtplib.SMTPException):
            if client is not None:
                client.close()
            return Delivery("FAILED", retry_eligible=True)
        try:
            return Delivery(
                "REJECTED" if client.send_message(outbound) else "DELIVERED"
            )
        except (OSError, smtplib.SMTPException):
            return Delivery("UNCERTAIN")
        finally:
            if client is not None:
                client.close()
