"""App-wide error hierarchy: raise deep, catch only at the CLI boundary."""


class AppError(Exception):
    """Root of all intentional errors in this app."""


class ValidationError(AppError):
    """Raised when an input value fails validation."""


class ExecutionError(AppError):
    """Raised when the native simulator cannot be located, executed, or its output parsed."""
