from __future__ import annotations

from typing import Any, Optional


class UKCivicError(Exception):
    """Base class for every error ukcivic raises."""


class InvalidPostcode(UKCivicError, ValueError):
    """The input is not shaped like a UK postcode."""


class APIError(UKCivicError):
    def __init__(self, message: str, status: Optional[int] = None, payload: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.payload = payload


class NotFound(APIError):
    """The upstream service has no record for this query."""


class TerminatedPostcode(NotFound):
    """The postcode was previously valid and is no longer in use."""

    def __init__(
        self, message: str, *, year_terminated: int, month_terminated: int, payload: Any = None
    ) -> None:
        super().__init__(message, status=404, payload=payload)
        self.year_terminated = year_terminated
        self.month_terminated = month_terminated


class RateLimited(APIError):
    """The upstream service is throttling requests."""


class MissingAPIKey(UKCivicError):
    """A source that needs a key was called without one."""
