import json
import urllib.error

import pytest

from exceptions import NotificationDeliveryError, NotifierConfigurationError
from providers import (
    SesEmailNotifier,
    SlackApiClient,
    SlackBotTokenProvider,
    SlackNotifier,
)


class FakeSecretsManagerClient:
    def __init__(self, secret_string: str) -> None:
        self.secret_string = secret_string
        self.secret_ids = []

    def get_secret_value(self, **kwargs):
        self.secret_ids.append(kwargs["SecretId"])
        return {"SecretString": self.secret_string}


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class FakeSlackApiClient:
    def __init__(self) -> None:
        self.messages = []

    def post_message(self, token: str, channel: str, message: str) -> None:
        self.messages.append(
            {
                "token": token,
                "channel": channel,
                "message": message,
            }
        )


class FakeSESClient:
    def __init__(self) -> None:
        self.email_requests = []

    def send_email(self, **kwargs):
        self.email_requests.append(kwargs)
        return {"MessageId": "message-id"}


class FakeHttpResponse:
    def __init__(self, body: dict[str, object]) -> None:
        self.body = json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self) -> bytes:
        return self.body


def test_slack_token_provider_reads_and_caches_secret() -> None:
    clock = FakeClock()
    secrets_client = FakeSecretsManagerClient('{"bot_token":"xoxb-test"}')
    provider = SlackBotTokenProvider(
        secrets_client=secrets_client,
        secret_name="test/slack-token",
        cache_ttl_seconds=300,
        clock=clock,
    )

    first_token = provider.get_token()
    clock.now += 10
    second_token = provider.get_token()

    assert first_token == "xoxb-test"
    assert second_token == "xoxb-test"
    assert secrets_client.secret_ids == ["test/slack-token"]


def test_slack_token_provider_refreshes_expired_secret() -> None:
    clock = FakeClock()
    secrets_client = FakeSecretsManagerClient('{"bot_token":"xoxb-test"}')
    provider = SlackBotTokenProvider(
        secrets_client=secrets_client,
        secret_name="test/slack-token",
        cache_ttl_seconds=300,
        clock=clock,
    )

    provider.get_token()
    clock.now += 301
    provider.get_token()

    assert secrets_client.secret_ids == ["test/slack-token", "test/slack-token"]


@pytest.mark.parametrize(
    "secret_string, message",
    [
        ("not-json", "valid JSON"),
        ("{}", "bot_token"),
        ('{"bot_token":""}', "bot_token"),
    ],
)
def test_slack_token_provider_rejects_invalid_secret(
    secret_string: str,
    message: str,
) -> None:
    provider = SlackBotTokenProvider(
        secrets_client=FakeSecretsManagerClient(secret_string),
        secret_name="test/slack-token",
        cache_ttl_seconds=300,
    )

    with pytest.raises(NotifierConfigurationError, match=message):
        provider.get_token()


def test_slack_notifier_posts_message_with_token() -> None:
    slack_client = FakeSlackApiClient()

    class FakeTokenProvider:
        def get_token(self) -> str:
            return "xoxb-test"

    notifier = SlackNotifier(
        token_provider=FakeTokenProvider(),
        slack_client=slack_client,
    )

    notifier.send(channel="C0123456789", message="done")

    assert slack_client.messages == [
        {
            "token": "xoxb-test",
            "channel": "C0123456789",
            "message": "done",
        }
    ]


def test_slack_api_client_posts_expected_request(monkeypatch) -> None:
    requests = []

    def fake_urlopen(request, timeout):
        requests.append({"request": request, "timeout": timeout})
        return FakeHttpResponse({"ok": True})

    monkeypatch.setattr("providers.urllib.request.urlopen", fake_urlopen)
    client = SlackApiClient(api_url="https://slack.test/api/chat.postMessage")

    client.post_message(
        token="xoxb-test",
        channel="C0123456789",
        message="done",
    )

    request = requests[0]["request"]
    assert requests[0]["timeout"] == 10
    assert request.full_url == "https://slack.test/api/chat.postMessage"
    assert request.headers["Authorization"] == "Bearer xoxb-test"
    assert json.loads(request.data.decode()) == {
        "channel": "C0123456789",
        "text": "done",
    }


def test_slack_api_client_rejects_slack_error(monkeypatch) -> None:
    monkeypatch.setattr(
        "providers.urllib.request.urlopen",
        lambda request, timeout: FakeHttpResponse(
            {"ok": False, "error": "channel_not_found"}
        ),
    )
    client = SlackApiClient()

    with pytest.raises(NotificationDeliveryError, match="channel_not_found"):
        client.post_message(
            token="xoxb-test",
            channel="C0123456789",
            message="done",
        )


def test_slack_api_client_wraps_transport_error(monkeypatch) -> None:
    def fake_urlopen(request, timeout):
        raise urllib.error.URLError("connection failed")

    monkeypatch.setattr("providers.urllib.request.urlopen", fake_urlopen)
    client = SlackApiClient()

    with pytest.raises(NotificationDeliveryError, match="Slack API request failed"):
        client.post_message(
            token="xoxb-test",
            channel="C0123456789",
            message="done",
        )


def test_ses_email_notifier_sends_plain_text_email() -> None:
    ses_client = FakeSESClient()
    notifier = SesEmailNotifier(
        ses_client=ses_client,
        from_address="notifications@example.com",
    )

    notifier.send(
        to_addresses=["ops@example.com"],
        subject="CAGED finished",
        message="CAGED finished",
    )

    assert ses_client.email_requests == [
        {
            "FromEmailAddress": "notifications@example.com",
            "Destination": {"ToAddresses": ["ops@example.com"]},
            "Content": {
                "Simple": {
                    "Subject": {"Data": "CAGED finished", "Charset": "UTF-8"},
                    "Body": {"Text": {"Data": "CAGED finished", "Charset": "UTF-8"}},
                }
            },
        }
    ]
