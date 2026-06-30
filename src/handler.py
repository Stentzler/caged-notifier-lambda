import json
from typing import Any

from serverless_toolkit.aws.secretsmanager import get_secretsmanager_client
from serverless_toolkit.aws.ses import get_ses_client
from serverless_toolkit.observability.lambda_logger import (
    get_lambda_logger,
    inject_lambda_context,
)

from exceptions import InvalidNotifierEventError
from providers import (
    SesEmailNotifier,
    SlackApiClient,
    SlackBotTokenProvider,
    SlackNotifier,
)
from service import NotifierService
from settings import Settings

settings = Settings()
logger = get_lambda_logger()
slack_token_provider = SlackBotTokenProvider(
    secrets_client=get_secretsmanager_client(),
    secret_name=settings.SLACK_BOT_TOKEN_SECRET_NAME,
    cache_ttl_seconds=settings.SECRETS_CACHE_TTL_SECONDS,
)
service = NotifierService(
    slack_notifier=SlackNotifier(
        token_provider=slack_token_provider,
        slack_client=SlackApiClient(),
    ),
    email_notifier=SesEmailNotifier(
        ses_client=get_ses_client(),
        from_address=settings.SES_FROM_ADDRESS,
    ),
)


@inject_lambda_context(logger)
def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    records = event.get("Records", [])
    logger.info("Starting notifier Lambda", record_count=len(records))

    batch_item_failures: list[dict[str, str]] = []
    for record in records:
        message_id = record.get("messageId", "")
        try:
            payload = _parse_sqs_record(record)
            result = service.execute(payload)
            logger.info(
                "Processed notification",
                message_id=message_id,
                action=result["action"],
                provider=result["provider"],
            )
        except InvalidNotifierEventError as error:
            logger.warning(
                "Rejected invalid notification",
                message_id=message_id,
                error=str(error),
            )
            batch_item_failures.append({"itemIdentifier": message_id})
        except Exception:
            logger.exception("Failed to process notification", message_id=message_id)
            batch_item_failures.append({"itemIdentifier": message_id})

    logger.info(
        "Finished notifier Lambda",
        failed_record_count=len(batch_item_failures),
    )
    return {"batchItemFailures": batch_item_failures}


def _parse_sqs_record(record: dict[str, Any]) -> dict[str, Any]:
    body = record.get("body")
    if not isinstance(body, str) or not body.strip():
        msg = "SQS record body must be a JSON object"
        raise InvalidNotifierEventError(msg)

    try:
        payload = json.loads(body)
    except json.JSONDecodeError as error:
        msg = "SQS record body must be valid JSON"
        raise InvalidNotifierEventError(msg) from error

    if not isinstance(payload, dict):
        msg = "SQS record body must be a JSON object"
        raise InvalidNotifierEventError(msg)

    return payload


lambda_handler = handler
