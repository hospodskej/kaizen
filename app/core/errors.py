"""Domain errors raised by services. Messages are safe to show to the user (or an AI model)."""


class DomainError(Exception):
    """A request that is well-formed but cannot be carried out."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(DomainError):
    def __init__(self, what: str, ident: object) -> None:
        super().__init__(f"{what} {ident} not found")
