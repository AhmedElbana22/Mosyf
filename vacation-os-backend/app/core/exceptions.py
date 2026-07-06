class AppError(Exception):
    """Base class for all domain errors. Services raise these, the API layer translates them."""


class NotFoundError(AppError):
    pass


class ConflictError(AppError):
    """Raised for state conflicts, e.g. a double-booked unit or a duplicate email."""


class InvalidCredentialsError(AppError):
    pass


class UnauthorizedError(AppError):
    pass


class ValidationError(AppError):
    pass
