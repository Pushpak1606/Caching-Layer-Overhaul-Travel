"""Domain exceptions using translation keys rather than hard-coded text."""

from typing import Any


class AppException(Exception):
    """Base application exception carrying a machine code and i18n key."""

    def __init__(
        self,
        status_code: int,
        error_code: str,
        message_key: str,
        params: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message_key)
        self.status_code = status_code
        self.error_code = error_code
        self.message_key = message_key
        self.params = params or {}


class NotFoundException(AppException):
    def __init__(self, message_key: str, error_code: str = "NOT_FOUND") -> None:
        super().__init__(status_code=404, error_code=error_code, message_key=message_key)


class ConflictException(AppException):
    def __init__(self, message_key: str, error_code: str = "CONFLICT") -> None:
        super().__init__(status_code=409, error_code=error_code, message_key=message_key)


class ValidationAppException(AppException):
    def __init__(self, message_key: str, error_code: str = "VALIDATION_ERROR") -> None:
        super().__init__(status_code=422, error_code=error_code, message_key=message_key)


class UnauthorizedException(AppException):
    def __init__(self, message_key: str = "error.unauthorized") -> None:
        super().__init__(status_code=401, error_code="UNAUTHORIZED", message_key=message_key)


class ServiceUnavailableException(AppException):
    def __init__(self, message_key: str = "error.service_unavailable") -> None:
        super().__init__(status_code=503, error_code="SERVICE_UNAVAILABLE", message_key=message_key)
