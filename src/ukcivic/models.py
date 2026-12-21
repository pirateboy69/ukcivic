from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


class _Serialisable:
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)  # type: ignore[call-overload]


@dataclass(frozen=True)
class Area(_Serialisable):
    """Administrative and electoral geography for one postcode."""

    postcode: str
    country: Optional[str]
    region: Optional[str]
    constituency: Optional[str]
    constituency_code: Optional[str]
    local_authority: Optional[str]
    local_authority_code: Optional[str]
    ward: Optional[str]
    ward_code: Optional[str]
    county: Optional[str] = None
    county_code: Optional[str] = None
    parish: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None


@dataclass(frozen=True)
class MP(_Serialisable):
    """A sitting Member of Parliament, from the UK Parliament Members API."""

    id: int
    name: str
    party: Optional[str]
    constituency: str
    constituency_id: int
    member_since: Optional[str]
    thumbnail_url: Optional[str]
    profile_url: str


@dataclass(frozen=True)
class Candidate(_Serialisable):
    name: str
    party: Optional[str]
    ynr_id: Optional[int] = None
    profile_url: Optional[str] = None


@dataclass(frozen=True)
class Ballot(_Serialisable):
    """An upcoming ballot, from Democracy Club."""

    id: str
    title: str
    poll_date: Optional[str]
    cancelled: bool
    voting_system: Optional[str]
    candidates: List[Candidate] = field(default_factory=list)
    info_url: Optional[str] = None


@dataclass(frozen=True)
class FOIBody(_Serialisable):
    """A public authority on WhatDoTheyKnow."""

    name: str
    url_name: str
    url: str
    new_request_url: str
    request_count: Optional[int] = None


@dataclass
class CivicProfile(_Serialisable):
    """Everything ukcivic could find for a postcode.

    Sources fail independently. If one is down or unconfigured, its field
    stays empty and the reason goes in ``errors`` instead of raising.
    """

    area: Area
    mp: Optional[MP] = None
    ballots: Optional[List[Ballot]] = None
    council_foi: Optional[FOIBody] = None
    council_foi_search_url: Optional[str] = None
    errors: Dict[str, str] = field(default_factory=dict)
    sources: List[str] = field(default_factory=list)

    def __repr__(self) -> str:
        parts = []
        if self.area.constituency:
            parts.append(self.area.constituency)
        if self.mp:
            parts.append(f"MP {self.mp.name}")
        if self.area.local_authority and self.area.local_authority != self.area.constituency:
            parts.append(self.area.local_authority)
        summary = f": {', '.join(parts)}" if parts else ""
        return f"<CivicProfile {self.area.postcode}{summary}>"
