import pytest

from exceptions import InvalidNotifierEventError
from service import NotifierService


class FakeSlackNotifier:
    def __init__(self) -> None:
        self.messages = []

    def send(self, channel: str, message: str) -> None:
        self.messages.append({"channel": channel, "message": message})


class FakeEmailNotifier:
    def __init__(self) -> None:
        self.messages = []

    def send(self, to_addresses: list[str], subject: str, message: str) -> None:
        self.messages.append(
            {
                "to_addresses": to_addresses,
                "subject": subject,
                "message": message,
            }
        )


def build_service() -> tuple[NotifierService, FakeSlackNotifier, FakeEmailNotifier]:
    slack_notifier = FakeSlackNotifier()
    email_notifier = FakeEmailNotifier()
    service = NotifierService(
        slack_notifier=slack_notifier,
        email_notifier=email_notifier,
    )
    return service, slack_notifier, email_notifier


def test_execute_sends_slack_notification() -> None:
    service, slack_notifier, email_notifier = build_service()

    response = service.execute(
        {
            "action": "notify-slack",
            "channel": "C0123456789",
            "message": "CAGED finished",
        }
    )

    assert response == {
        "status": "sent",
        "action": "notify-slack",
        "provider": "slack",
    }
    assert slack_notifier.messages == [
        {"channel": "C0123456789", "message": "CAGED finished"}
    ]
    assert email_notifier.messages == []


def test_execute_sends_email_notification() -> None:
    service, slack_notifier, email_notifier = build_service()

    response = service.execute(
        {
            "action": "send-email",
            "to": ["ops@example.com"],
            "subject": "CAGED finished",
            "message": "CAGED finished",
        }
    )

    assert response == {
        "status": "sent",
        "action": "send-email",
        "provider": "ses",
    }
    assert slack_notifier.messages == []
    assert email_notifier.messages == [
        {
            "to_addresses": ["ops@example.com"],
            "subject": "CAGED finished",
            "message": "CAGED finished",
        }
    ]


@pytest.mark.parametrize(
    "payload, message",
    [
        (["not", "an", "object"], "JSON object"),
        ({}, "action must be a non-empty string"),
        ({"action": "notify-teams"}, "Unsupported notification action"),
        (
            {"action": "notify-slack", "message": "hello"},
            "channel must be a non-empty string",
        ),
        (
            {"action": "notify-slack", "channel": "C0123456789"},
            "message must be a non-empty string",
        ),
        (
            {
                "action": "send-email",
                "to": "ops@example.com",
                "subject": "hello",
                "message": "hello",
            },
            "to must be a non-empty list of strings",
        ),
        (
            {
                "action": "send-email",
                "to": ["ops@example.com"],
                "message": "hello",
            },
            "subject must be a non-empty string",
        ),
    ],
)
def test_execute_rejects_invalid_payloads(payload, message: str) -> None:
    service, _, _ = build_service()

    with pytest.raises(InvalidNotifierEventError, match=message):
        service.execute(payload)
