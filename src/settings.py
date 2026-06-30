import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    """Runtime configuration loaded from environment variables."""

    ENVIRONMENT: str = field(default_factory=lambda: os.getenv("ENVIRONMENT", "local"))
    SOURCE_NAME: str = field(
        default_factory=lambda: os.getenv("SOURCE_NAME", "caged-notifier")
    )
    SLACK_BOT_TOKEN_SECRET_NAME: str = field(
        default_factory=lambda: os.getenv("SLACK_BOT_TOKEN_SECRET_NAME", "")
    )
    SES_FROM_ADDRESS: str = field(
        default_factory=lambda: os.getenv("SES_FROM_ADDRESS", "")
    )
    SECRETS_CACHE_TTL_SECONDS: int = field(
        default_factory=lambda: int(os.getenv("SECRETS_CACHE_TTL_SECONDS", "300"))
    )

    def __post_init__(self) -> None:
        required_values = {
            "ENVIRONMENT": self.ENVIRONMENT,
            "SOURCE_NAME": self.SOURCE_NAME,
            "SLACK_BOT_TOKEN_SECRET_NAME": self.SLACK_BOT_TOKEN_SECRET_NAME,
            "SES_FROM_ADDRESS": self.SES_FROM_ADDRESS,
        }
        for name, value in required_values.items():
            if not value.strip():
                msg = f"{name} must be configured"
                raise ValueError(msg)

        if self.SECRETS_CACHE_TTL_SECONDS < 0:
            msg = "SECRETS_CACHE_TTL_SECONDS cannot be negative"
            raise ValueError(msg)
