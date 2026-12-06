from fastapi import HTTPException, status


class SmartFuelError(HTTPException):
    """Base domain exception mapped cleanly to HTTP JSON errors."""

    def __init__(
        self,
        detail: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        error_code: str = "BAD_REQUEST",
    ) -> None:
        super().__init__(status_code=status_code, detail=detail)
        self.error_code = error_code


class NotFoundError(SmartFuelError):
    def __init__(self, detail: str = "Resource not found") -> None:
        super().__init__(
            detail=detail,
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="NOT_FOUND",
        )


class ForbiddenError(SmartFuelError):
    def __init__(self, detail: str = "Not authorized to perform this action") -> None:
        super().__init__(
            detail=detail,
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="FORBIDDEN",
        )


class ConflictError(SmartFuelError):
    def __init__(self, detail: str = "Conflict with current resource state") -> None:
        super().__init__(
            detail=detail,
            status_code=status.HTTP_409_CONFLICT,
            error_code="CONFLICT",
        )


class ValidationError(SmartFuelError):
    def __init__(self, detail: str = "Validation failed") -> None:
        super().__init__(
            detail=detail,
            status_code=422,
            error_code="VALIDATION_ERROR",
        )


class AccountLockedError(SmartFuelError):
    def __init__(self, detail: str = "Account is temporarily locked.") -> None:
        super().__init__(
            detail=detail,
            status_code=423,
            error_code="ACCOUNT_LOCKED",
        )


class TooManyRequestsError(SmartFuelError):
    def __init__(self, detail: str = "Too many requests. Please try again later.") -> None:
        super().__init__(
            detail=detail,
            status_code=429,
            error_code="RATE_LIMIT_EXCEEDED",
        )
