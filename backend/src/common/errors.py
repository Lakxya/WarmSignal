"""Application error hierarchy and HTTP status/code mapping."""

from __future__ import annotations


class AppError(Exception):
    """Base domain and HTTP error mapped to the documented API error body."""

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, *, error_code: str | None = None, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if error_code is not None:
            self.error_code = error_code
        if status_code is not None:
            self.status_code = status_code

    def to_dict(self) -> dict[str, str]:
        """Return the documented `{error, message}` JSON payload."""
        return {"error": self.error_code, "message": self.message}


class ValidationError(AppError):
    status_code = 400
    error_code = "VALIDATION_ERROR"


class UnauthenticatedError(AppError):
    status_code = 401
    error_code = "UNAUTHENTICATED"


class ForbiddenError(AppError):
    status_code = 403
    error_code = "FORBIDDEN"


class NotFoundError(AppError):
    status_code = 404
    error_code = "NOT_FOUND"


class ConflictError(AppError):
    status_code = 409
    error_code = "CONFLICT"


class RequestNotOpenError(ConflictError):
    error_code = "REQUEST_NOT_OPEN"


class InsufficientStockError(ConflictError):
    error_code = "INSUFFICIENT_STOCK"


class ProposalMismatchError(ConflictError):
    error_code = "PROPOSAL_MISMATCH"


class AttemptLimitError(ConflictError):
    error_code = "ATTEMPT_LIMIT"


class VolunteerUnavailableError(ConflictError):
    error_code = "VOLUNTEER_UNAVAILABLE"


class AssignmentExpiredError(ConflictError):
    error_code = "ASSIGNMENT_EXPIRED"


class IllegalTransitionError(ConflictError):
    error_code = "ILLEGAL_TRANSITION"
