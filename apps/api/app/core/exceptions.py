class CommentFlowException(Exception):
    """Base exception for application-level errors."""

    def __init__(
        self,
        message: str,
        code: str = "INTERNAL_ERROR",
    ):
        self.message = message
        self.code = code
        super().__init__(message)


class ResourceNotFoundError(CommentFlowException):
    def __init__(self, message: str = "Resource not found"):
        super().__init__(message, "RESOURCE_NOT_FOUND")


class PermissionDeniedError(CommentFlowException):
    def __init__(self, message: str = "Permission denied"):
        super().__init__(message, "PERMISSION_DENIED")


class ConflictError(CommentFlowException):
    def __init__(self, message: str = "Resource conflict"):
        super().__init__(message, "RESOURCE_CONFLICT")


class ValidationError(CommentFlowException):
    def __init__(self, message: str = "Invalid request"):
        super().__init__(message, "VALIDATION_ERROR")
