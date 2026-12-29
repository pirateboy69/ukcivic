from __future__ import annotations

import os
from typing import Dict, Iterable, List, Optional

from ._http import HTTPClient, Transport
from .errors import UKCivicError
from .models import MP, Area, Ballot, CivicProfile, FOIBody, Outcode
from .sources import DemocracyClub, Parliament, Postcodes, WhatDoTheyKnow


class Client:
    """Join UK civic data sources behind one postcode lookup.

    >>> from ukcivic import Client
    >>> profile = Client().profile("SW1A 1AA")   # doctest: +SKIP
    >>> profile.mp.name                           # doctest: +SKIP

    Democracy Club data needs a free API key. Pass ``democracy_club_key`` or set
    ``UKCIVIC_DEMOCRACY_CLUB_KEY``. Everything else works without keys.
    """

    def __init__(
        self,
        democracy_club_key: Optional[str] = None,
        *,
        sandbox: bool = False,
        transport: Optional[Transport] = None,
        retries: int = 2,
        cache_ttl: float = 300.0,
    ) -> None:
        http = HTTPClient(transport=transport, retries=retries, cache_ttl=cache_ttl)
        key = democracy_club_key or os.environ.get("UKCIVIC_DEMOCRACY_CLUB_KEY")
        self.postcodes = Postcodes(http)
        self.parliament = Parliament(http)
        self.elections = DemocracyClub(http, api_key=key, sandbox=sandbox)
        self.foi = WhatDoTheyKnow(http)

    def area(self, postcode: str) -> Area:
        return self.postcodes.lookup(postcode)

    def outcode(self, outcode: str) -> Outcode:
        """Look up the constituencies, councils and wards for an outward code."""
        return self.postcodes.outcode(outcode)

    def areas(self, postcodes: Iterable[str]) -> Dict[str, Optional[Area]]:
        return self.postcodes.bulk(postcodes)

    def mp(self, postcode: str) -> MP:
        area = self.area(postcode)
        if not area.constituency:
            raise UKCivicError(f"{area.postcode} has no Westminster constituency on record")
        return self.parliament.mp_for_constituency(area.constituency)

    def ballots(self, postcode: str) -> List[Ballot]:
        return self.elections.ballots(postcode)

    def foi_body(self, url_name: str) -> FOIBody:
        return self.foi.body(url_name)

    def profile(self, postcode: str, *, council_foi_url_name: Optional[str] = None) -> CivicProfile:
        """Build a full civic profile. Only an invalid or unknown postcode raises.

        ``council_foi_url_name`` is the council's WhatDoTheyKnow slug (the part after
        ``/body/`` in its URL). Without it you get a search link instead.
        """
        area = self.area(postcode)
        profile = CivicProfile(area=area, sources=[self.postcodes.name])

        if area.constituency:
            try:
                profile.mp = self.parliament.mp_for_constituency(area.constituency)
                profile.sources.append(self.parliament.name)
            except UKCivicError as exc:
                profile.errors["mp"] = str(exc)

        if self.elections.configured:
            try:
                profile.ballots = self.elections.ballots(postcode)
                profile.sources.append(self.elections.name)
            except UKCivicError as exc:
                profile.errors["ballots"] = str(exc)
        else:
            profile.errors["ballots"] = "Skipped: no Democracy Club API key configured"

        if area.local_authority:
            profile.council_foi_search_url = self.foi.search_url(area.local_authority)
        if council_foi_url_name:
            try:
                profile.council_foi = self.foi.body(council_foi_url_name)
                profile.sources.append(self.foi.name)
            except UKCivicError as exc:
                profile.errors["council_foi"] = str(exc)

        return profile
