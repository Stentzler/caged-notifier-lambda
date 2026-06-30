from typing import Any, Protocol

from exceptions import InvalidNotifierEventError

NOTIFY_SLACK = "notify-slack"
SEND_EMAIL = "send-email"


class SlackNotifierProtocol(Protocol):
    def send(self, channel: str, message: str) -> None: ...


class EmailNotifierProtocol(Protocol):
    def send(self, to_addresses: list[str], subject: str, message: str) -> None: ...


class NotifierService:
    def __init__(
        self,
        slack_notifier: SlackNotifierProtocol,
        email_notifier: EmailNotifierProtocol,
    ) -> None:
        self._slack_notifier = slack_notifier
        self._email_notifier = email_notifier

    def execute(self, event: object) -> dict[str, Any]:
        if not isinstance(event, dict):
            raise InvalidNotifierEventError("Notifier event must be a JSON object")

        action = _required_text(event, "action")
        if action == NOTIFY_SLACK:
            channel = _required_text(event, "channel")
            message = _required_text(event, "message")
            self._slack_notifier.send(channel=channel, message=message)
            return {"status": "sent", "action": action, "provider": "slack"}

        if action == SEND_EMAIL:
            to_addresses = _required_string_list(event, "to")
            subject = _required_text(event, "subject")
            message = _required_text(event, "message")
            self._email_notifier.send(
                to_addresses=to_addresses,
                subject=subject,
                message=message,
            )
            return {"status": "sent", "action": action, "provider": "ses"}

        msg = f"Unsupported notification action: {action}"
        raise InvalidNotifierEventError(msg)


def _required_text(payload: dict[str, Any], field_name: str) -> str:
    value = payload.get(field_name)
    if not isinstance(value, str) or not value.strip():
        msg = f"{field_name} must be a non-empty string"
        raise InvalidNotifierEventError(msg)

    return value.strip()


def _required_string_list(payload: dict[str, Any], field_name: str) -> list[str]:
    value = payload.get(field_name)
    if not isinstance(value, list):
        msg = f"{field_name} must be a non-empty list of strings"
        raise InvalidNotifierEventError(msg)

    cleaned_values = [
        item.strip() for item in value if isinstance(item, str) and item.strip()
    ]
    if len(cleaned_values) != len(value) or not cleaned_values:
        msg = f"{field_name} must be a non-empty list of strings"
        raise InvalidNotifierEventError(msg)

    return cleaned_values
