"""ukcivic: one postcode in, a joined-up picture of UK democracy out."""

__version__ = "0.1.0"

from .client import Client  # noqa: E402
from .errors import (  # noqa: E402
    APIError,
    InvalidPostcode,
    MissingAPIKey,
    NotFound,
    RateLimited,
    TerminatedPostcode,
    UKCivicError,
)
from .models import MP, Area, Ballot, Candidate, CivicProfile, FOIBody  # noqa: E402
from .postcode import is_valid, normalise  # noqa: E402

__all__ = [
    "Client",
    "Area",
    "MP",
    "Ballot",
    "Candidate",
    "FOIBody",
    "CivicProfile",
    "normalise",
    "is_valid",
    "UKCivicError",
    "InvalidPostcode",
    "APIError",
    "NotFound",
    "TerminatedPostcode",
    "RateLimited",
    "MissingAPIKey",
    "__version__",
]
