class NotifierError(Exception):
    """Base class for notifier domain errors."""


class InvalidNotifierEventError(ValueError):
    """Raised when a notification payload does not match the expected contract."""


class NotifierConfigurationError(NotifierError):
    """Raised when runtime notification configuration is invalid."""


class NotificationDeliveryError(NotifierError):
    """Raised when a provider rejects or fails a notification delivery."""
