"""Errors raised by the COBOL front end."""


class CobolError(Exception):
    """Base class. ``line`` is the 1-based source line (0 if unknown)."""

    def __init__(self, message: str, line: int = 0):
        super().__init__(message)
        self.message = message
        self.line = line

    def __str__(self) -> str:
        return f"line {self.line}: {self.message}" if self.line else self.message


class ParseError(CobolError):
    """The source is not valid COBOL as far as this front end can tell."""


class UnsupportedFeature(CobolError):
    """A construct outside the documented v1 subset. Never guessed at."""

    def __init__(self, feature: str, line: int = 0):
        super().__init__(f"unsupported COBOL feature: {feature}", line)
        self.feature = feature
