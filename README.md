# CAGED Notifier Lambda

CAGED notification Lambda packaged as a Python ZIP artifact. The Lambda is the
single outbound notification boundary for CAGED workflows.

This repository follows the same contract used by the other project Lambdas:

- Python 3.14
- `uv` for dependency management
- `ruff` for linting and formatting
- `pytest` for tests
- `pre-commit` for local checks
- `debugpy` support for local debugging
- `serverless-toolkit` for shared Lambda utilities
- `make package` for the ZIP artifact consumed by `caged-lambda-cicd`

## Structure

```text
src/handler.py
src/service.py
src/providers.py
src/settings.py
src/exceptions.py
tests/
events/
debug_handler.py
```

The IaC Lambda module defaults to `handler.lambda_handler`, so the production
entry point lives in `src/handler.py` and exposes both `handler` and
`lambda_handler`.

## Setup

```bash
uv sync --all-groups
uv run pre-commit install
```

## Environment Variables

Use `.env.example` as reference:

```env
ENVIRONMENT=local
SOURCE_NAME=caged-notifier
SLACK_BOT_TOKEN_SECRET_NAME=caged/notifier/slack-bot-token
SES_FROM_ADDRESS=notifications@example.com
SECRETS_CACHE_TTL_SECONDS=300
POWERTOOLS_SERVICE_NAME=caged-notifier
POWERTOOLS_LOG_LEVEL=INFO
POWERTOOLS_LOG_EVENT=false
```

Logging is handled by `serverless-toolkit`, which uses AWS Lambda Powertools to
generate structured JSON logs.

AWS service clients must come from `serverless-toolkit`; this repository should
not create boto3 clients directly.

## Notification Payloads

SNS subscriptions should enable raw message delivery to SQS. The Lambda expects
each SQS record body to be one notification JSON object.

Slack notifications use Slack Bot API `chat.postMessage`:

```json
{
  "action": "notify-slack",
  "channel": "C0123456789",
  "message": "CAGED processing finished successfully"
}
```

Email notifications use AWS SES plain text email:

```json
{
  "action": "send-email",
  "to": ["ops@example.com"],
  "subject": "CAGED processing finished",
  "message": "CAGED processing finished successfully"
}
```

The Slack bot token is read from AWS Secrets Manager. The secret value must be:

```json
{
  "bot_token": "xoxb-..."
}
```

The SES sender address is configured by `SES_FROM_ADDRESS` and must be verified
in SES for the target AWS account and region.

## Failure Handling

The Lambda returns SQS partial batch failures:

```json
{
  "batchItemFailures": [
    {"itemIdentifier": "failed-message-id"}
  ]
}
```

Successful records are not retried. Failed records are retried by the SQS event
source mapping and should move to the queue DLQ according to the queue redrive
policy.

## Development

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Run the local Lambda runner with:

```bash
uv run python debug_handler.py
```

## Packaging

```bash
make package
```

The package target creates:

```text
dist/caged-notifier-lambda.zip
```

## Deployment

The caller workflow uses:

```yaml
uses: Stentzler/caged-lambda-cicd/.github/workflows/lambda-python-zip.yml@main
```

The `zip_path` input must match the artifact created by `make package`.

## Notes

This repository should contain only Lambda application code. Infrastructure as
Code should live in the global IaC repository, and shared utilities should live
in `serverless-toolkit`.
