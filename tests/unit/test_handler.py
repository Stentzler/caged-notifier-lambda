import importlib
import io
import json
import sys
from types import ModuleType


class FakeLambdaContext:
    function_name = "caged-notifier-test"
    function_version = "$LATEST"
    invoked_function_arn = (
        "arn:aws:lambda:us-east-1:123456789012:function:caged-notifier-test"
    )
    memory_limit_in_mb = 128
    aws_request_id = "test-request-id"
    log_group_name = "/aws/lambda/caged-notifier-test"
    log_stream_name = "2026/01/01/[$LATEST]abcdef"


class FakeSecretsManagerClient:
    def get_secret_value(self, **kwargs):
        return {"SecretString": '{"bot_token":"xoxb-test"}'}


class FakeSESClient:
    def send_email(self, **kwargs):
        return {"MessageId": "message-id"}


def load_handler_module(monkeypatch) -> ModuleType:
    monkeypatch.setenv("SOURCE_NAME", "caged-notifier-test")
    monkeypatch.setenv("SLACK_BOT_TOKEN_SECRET_NAME", "test/slack-token")
    monkeypatch.setenv("SES_FROM_ADDRESS", "notifications@example.com")
    monkeypatch.setenv("SECRETS_CACHE_TTL_SECONDS", "300")
    monkeypatch.setenv("POWERTOOLS_SERVICE_NAME", "caged-notifier-test")
    monkeypatch.setenv("POWERTOOLS_LOG_LEVEL", "INFO")
    monkeypatch.setenv("POWERTOOLS_LOG_EVENT", "false")
    monkeypatch.setattr(
        "serverless_toolkit.aws.secretsmanager.get_secretsmanager_client",
        lambda: FakeSecretsManagerClient(),
    )
    monkeypatch.setattr(
        "serverless_toolkit.aws.ses.get_ses_client",
        lambda: FakeSESClient(),
    )
    sys.modules.pop("handler", None)

    return importlib.import_module("handler")


def test_handler_processes_all_sqs_records(monkeypatch) -> None:
    handler_module = load_handler_module(monkeypatch)
    processed_payloads = []

    class FakeService:
        def execute(self, payload):
            processed_payloads.append(payload)
            return {
                "status": "sent",
                "action": payload["action"],
                "provider": "slack",
            }

    monkeypatch.setattr(handler_module, "service", FakeService())

    response = handler_module.handler(
        {
            "Records": [
                {
                    "messageId": "message-1",
                    "body": json.dumps(
                        {
                            "action": "notify-slack",
                            "channel": "C0123456789",
                            "message": "done",
                        }
                    ),
                },
                {
                    "messageId": "message-2",
                    "body": json.dumps(
                        {
                            "action": "send-email",
                            "to": ["ops@example.com"],
                            "subject": "done",
                            "message": "done",
                        }
                    ),
                },
            ]
        },
        FakeLambdaContext(),
    )

    assert response == {"batchItemFailures": []}
    assert processed_payloads == [
        {
            "action": "notify-slack",
            "channel": "C0123456789",
            "message": "done",
        },
        {
            "action": "send-email",
            "to": ["ops@example.com"],
            "subject": "done",
            "message": "done",
        },
    ]


def test_handler_returns_failed_record_ids(monkeypatch) -> None:
    handler_module = load_handler_module(monkeypatch)

    class FakeService:
        def execute(self, payload):
            if payload["message"] == "fail":
                raise RuntimeError("provider failed")
            return {
                "status": "sent",
                "action": payload["action"],
                "provider": "slack",
            }

    monkeypatch.setattr(handler_module, "service", FakeService())

    response = handler_module.handler(
        {
            "Records": [
                {
                    "messageId": "message-1",
                    "body": json.dumps(
                        {
                            "action": "notify-slack",
                            "channel": "C0123456789",
                            "message": "ok",
                        }
                    ),
                },
                {
                    "messageId": "message-2",
                    "body": json.dumps(
                        {
                            "action": "notify-slack",
                            "channel": "C0123456789",
                            "message": "fail",
                        }
                    ),
                },
                {"messageId": "message-3", "body": "not-json"},
            ]
        },
        FakeLambdaContext(),
    )

    assert response == {
        "batchItemFailures": [
            {"itemIdentifier": "message-2"},
            {"itemIdentifier": "message-3"},
        ]
    }


def test_lambda_handler_uses_toolkit_logger_with_lambda_context(monkeypatch) -> None:
    handler_module = load_handler_module(monkeypatch)

    log_stream = io.StringIO()
    original_stream = handler_module.logger.registered_handler.stream

    try:
        handler_module.logger.registered_handler.setStream(log_stream)

        handler_module.lambda_handler({"Records": []}, FakeLambdaContext())

        logs = [
            json.loads(line)
            for line in log_stream.getvalue().splitlines()
            if line.strip()
        ]

        assert logs

        first_log = logs[0]

        assert first_log["message"] == "Starting notifier Lambda"
        assert first_log["service"] == "caged-notifier-test"
        assert first_log["function_name"] == "caged-notifier-test"
        assert first_log["function_request_id"] == "test-request-id"
        assert first_log["function_memory_size"] == 128
        assert first_log["function_arn"] == (
            "arn:aws:lambda:us-east-1:123456789012:function:caged-notifier-test"
        )
    finally:
        handler_module.logger.registered_handler.setStream(original_stream)
