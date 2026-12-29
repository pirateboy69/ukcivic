"""Postcode parsing that works offline, before any network call."""

from __future__ import annotations

import re

from .errors import InvalidPostcode

# Outward code: A9, A99, AA9, AA99, A9A, AA9A. Inward code: 9AA.
# Inward letters never use C, I, K, M, O or V.
_OUTWARD = r"[A-Z]{1,2}[0-9][A-Z0-9]?"
_POSTCODE = re.compile(rf"^(GIR0AA|{_OUTWARD}[0-9][ABD-HJLNP-UW-Z]{{2}})$")


def normalise_outcode(outcode: str) -> str:
    """Validate the outward part alone, e.g. SW1A or BR8."""
    if not isinstance(outcode, str):
        raise InvalidPostcode(f"Outcode must be a string, got {type(outcode).__name__}")
    code = outcode.strip().upper()
    if code != "GIR" and not re.fullmatch(_OUTWARD, code):
        raise InvalidPostcode(f"{outcode!r} is not a valid UK outcode")
    return code


def normalise(postcode: str) -> str:
    """Return the canonical "OUTWARD INWARD" form, e.g. ``"sw1a1aa"`` -> ``"SW1A 1AA"``.

    Raises :class:`InvalidPostcode` if the input can't be a UK postcode.
    """
    if not isinstance(postcode, str):
        raise InvalidPostcode(f"Postcode must be a string, got {type(postcode).__name__}")
    compact = re.sub(r"\s+", "", postcode).upper()
    if not _POSTCODE.match(compact):
        raise InvalidPostcode(f"{postcode!r} is not a valid UK postcode")
    return f"{compact[:-3]} {compact[-3:]}"


def is_valid(postcode: str) -> bool:
    try:
        normalise(postcode)
    except InvalidPostcode:
        return False
    return True


def outward(postcode: str) -> str:
    return normalise(postcode).split(" ")[0]


def nation(gss_code: str | None) -> str | None:
    """Map a GSS code prefix to its nation (E, W, S, N)."""
    if not gss_code:
        return None
    return {"E": "England", "W": "Wales", "S": "Scotland", "N": "Northern Ireland"}.get(gss_code[0].upper())
