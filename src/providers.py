from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Protocol

from exceptions import NotificationDeliveryError, NotifierConfigurationError

SLACK_POST_MESSAGE_URL = "https://slack.com/api/chat.postMessage"
UTF_8 = "UTF-8"


class SecretsManagerClientProtocol(Protocol):
    def get_secret_value(self, **kwargs: Any) -> dict[str, Any]: ...


class SESClientProtocol(Protocol):
    def send_email(self, **kwargs: Any) -> dict[str, Any]: ...


class SlackTokenProviderProtocol(Protocol):
    def get_token(self) -> str: ...


class SlackBotTokenProvider:
    def __init__(
        self,
        secrets_client: SecretsManagerClientProtocol,
        secret_name: str,
        cache_ttl_seconds: int,
        clock: Any = time.monotonic,
    ) -> None:
        self._secrets_client = secrets_client
        self._secret_name = secret_name
        self._cache_ttl_seconds = cache_ttl_seconds
        self._clock = clock
        self._cached_token: str | None = None
        self._cached_until = 0.0

    def get_token(self) -> str:
        now = self._clock()
        if self._cached_token and now < self._cached_until:
            return self._cached_token

        response = self._secrets_client.get_secret_value(SecretId=self._secret_name)
        secret_string = response.get("SecretString")
        if not isinstance(secret_string, str) or not secret_string.strip():
            msg = "Slack bot token secret must contain SecretString"
            raise NotifierConfigurationError(msg)

        token = _parse_slack_bot_token(secret_string)
        self._cached_token = token
        self._cached_until = now + self._cache_ttl_seconds
        return token


class SlackApiClient:
    def __init__(self, api_url: str = SLACK_POST_MESSAGE_URL) -> None:
        self._api_url = api_url

    def post_message(self, token: str, channel: str, message: str) -> None:
        request_body = json.dumps(
            {"channel": channel, "text": message},
            separators=(",", ":"),
        ).encode(UTF_8)
        request = urllib.request.Request(
            self._api_url,
            data=request_body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json; charset=utf-8",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                response_body = response.read().decode(UTF_8)
        except urllib.error.URLError as error:
            msg = "Slack API request failed"
            raise NotificationDeliveryError(msg) from error

        _validate_slack_response(response_body)


class SlackNotifier:
    def __init__(
        self,
        token_provider: SlackTokenProviderProtocol,
        slack_client: SlackApiClient,
    ) -> None:
        self._token_provider = token_provider
        self._slack_client = slack_client

    def send(self, channel: str, message: str) -> None:
        token = self._token_provider.get_token()
        self._slack_client.post_message(
            token=token,
            channel=channel,
            message=message,
        )


class SesEmailNotifier:
    def __init__(self, ses_client: SESClientProtocol, from_address: str) -> None:
        self._ses_client = ses_client
        self._from_address = from_address

    def send(self, to_addresses: list[str], subject: str, message: str) -> None:
        self._ses_client.send_email(
            FromEmailAddress=self._from_address,
            Destination={"ToAddresses": to_addresses},
            Content={
                "Simple": {
                    "Subject": {"Data": subject, "Charset": UTF_8},
                    "Body": {"Text": {"Data": message, "Charset": UTF_8}},
                }
            },
        )


def _parse_slack_bot_token(secret_string: str) -> str:
    try:
        secret = json.loads(secret_string)
    except json.JSONDecodeError as error:
        msg = "Slack bot token secret must be valid JSON"
        raise NotifierConfigurationError(msg) from error

    token = secret.get("bot_token")
    if not isinstance(token, str) or not token.strip():
        msg = "Slack bot token secret must contain bot_token"
        raise NotifierConfigurationError(msg)

    return token.strip()


def _validate_slack_response(response_body: str) -> None:
    try:
        response = json.loads(response_body)
    except json.JSONDecodeError as error:
        msg = "Slack API returned invalid JSON"
        raise NotificationDeliveryError(msg) from error

    if response.get("ok") is True:
        return

    error_message = response.get("error", "unknown_error")
    msg = f"Slack API rejected message: {error_message}"
    raise NotificationDeliveryError(msg)
