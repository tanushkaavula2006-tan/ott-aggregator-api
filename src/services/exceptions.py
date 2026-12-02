"""Domain exceptions raised by services. The API layer maps them to HTTP codes,
so services never import FastAPI."""


class ServiceError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(ServiceError):
    pass


class ConflictError(ServiceError):
    pass


class AuthenticationError(ServiceError):
    pass


class InvalidReferenceError(ServiceError):
    """A payload referenced ids (genres/platforms) that do not exist."""
