"""Domain errors. The HTTP layer maps each one to a status code in a single place."""


class AppError(Exception):
    status = 400
    detail = "Request failed"

    def __init__(self, detail: str | None = None, headers: dict | None = None):
        super().__init__(detail or self.detail)
        self.detail = detail or self.detail
        self.headers = headers


class AuthenticationError(AppError):
    status = 401
    detail = "Invalid credentials"


class PermissionDeniedError(AppError):
    status = 403
    detail = "You do not have permission to do this"


class NotFoundError(AppError):
    status = 404
    detail = "Not found"


class ConflictError(AppError):
    status = 409
    detail = "Already exists"


class InvalidInputError(AppError):
    status = 422
    detail = "Invalid input"


class UnavailableError(AppError):
    status = 503
    detail = "Not available"


class RateLimitedError(AppError):
    status = 429
    detail = "Too many requests"
