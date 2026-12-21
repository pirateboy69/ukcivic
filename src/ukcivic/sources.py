"""One adapter per upstream service. Each turns raw JSON into ukcivic models."""

from __future__ import annotations

import urllib.parse
from typing import Any, Dict, Iterable, List, Optional, Tuple

from ._http import HTTPClient
from .errors import APIError, MissingAPIKey, NotFound, TerminatedPostcode
from .models import MP, Area, Ballot, Candidate, FOIBody
from .postcode import normalise

POSTCODES_IO = "https://api.postcodes.io"
MEMBERS_API = "https://members-api.parliament.uk/api"
DEMOCRACY_CLUB = "https://developers.democracyclub.org.uk/api/v1"
DEMOCRACY_CLUB_SANDBOX = "https://developers.democracyclub.org.uk/api/v1/sandbox"
WHATDOTHEYKNOW = "https://www.whatdotheyknow.com"

BULK_LIMIT = 100  # postcodes.io accepts up to 100 postcodes per bulk request


class Postcodes:
    """postcodes.io: free, open source, no key needed."""

    name = "postcodes.io"

    def __init__(self, http: HTTPClient, base: str = POSTCODES_IO) -> None:
        self._http = http
        self._base = base

    def lookup(self, postcode: str) -> Area:
        pc = normalise(postcode)
        try:
            data = self._http.get(self._base, "/postcodes/" + urllib.parse.quote(pc.replace(" ", "")))
        except NotFound as exc:
            termination = parse_termination(exc.payload)
            if termination is None:
                raise
            year, month = termination
            raise TerminatedPostcode(
                f"Postcode {pc} was terminated in {year:04d}-{month:02d}",
                year_terminated=year,
                month_terminated=month,
                payload=exc.payload,
            ) from exc
        return parse_area(data["result"])

    def bulk(self, postcodes: Iterable[str]) -> Dict[str, Optional[Area]]:
        """Look up many postcodes, chunked to the API's limit.

        Returns a dict keyed by normalised postcode. Unknown postcodes map to None.
        """
        cleaned = [normalise(p) for p in postcodes]
        out: Dict[str, Optional[Area]] = {}
        for start in range(0, len(cleaned), BULK_LIMIT):
            chunk = cleaned[start : start + BULK_LIMIT]
            data = self._http.post(self._base, "/postcodes", {"postcodes": chunk})
            for item in data["result"]:
                result = item.get("result")
                out[normalise(item["query"])] = parse_area(result) if result else None
        return out


class Parliament:
    """UK Parliament Members API: free, no key needed."""

    name = "members-api.parliament.uk"

    def __init__(self, http: HTTPClient, base: str = MEMBERS_API) -> None:
        self._http = http
        self._base = base

    def mp_for_constituency(self, constituency: str) -> MP:
        data = self._http.get(
            self._base, "/Location/Constituency/Search", {"searchText": constituency, "take": 20}
        )
        items = [i.get("value", {}) for i in data.get("items", [])]
        current = [i for i in items if not i.get("endDate")]
        wanted = constituency.strip().casefold()
        exact = [i for i in current if str(i.get("name", "")).casefold() == wanted]
        match = (exact or current or [None])[0]
        if not match:
            raise NotFound(f"No current constituency called {constituency!r}")
        rep = match.get("currentRepresentation") or {}
        member = (rep.get("member") or {}).get("value")
        if not member:
            raise NotFound(f"{match.get('name')} has no sitting MP (seat may be vacant)")
        return parse_mp(member, match, rep.get("representation") or {})


class DemocracyClub:
    """Democracy Club developer API: upcoming ballots and candidates. Needs a key."""

    name = "democracyclub.org.uk"

    def __init__(self, http: HTTPClient, api_key: Optional[str] = None, sandbox: bool = False) -> None:
        self._http = http
        self._api_key = api_key
        self._base = DEMOCRACY_CLUB_SANDBOX if sandbox else DEMOCRACY_CLUB
        self._sandbox = sandbox

    @property
    def configured(self) -> bool:
        return bool(self._api_key) or self._sandbox

    def ballots(self, postcode: str) -> List[Ballot]:
        if not self.configured:
            raise MissingAPIKey(
                "Democracy Club needs an API key. Request one at "
                "https://developers.democracyclub.org.uk/ and pass democracy_club_key=..."
            )
        pc = normalise(postcode).replace(" ", "")
        params = {"auth_token": self._api_key} if self._api_key else None
        data = self._http.get(self._base, f"/postcode/{pc}/", params)
        if data.get("address_picker"):
            raise APIError(
                "This postcode is split across polling districts. "
                "Democracy Club needs a full address to choose the right ballots."
            )
        return [parse_ballot(b) for d in data.get("dates", []) for b in d.get("ballots", [])]


class WhatDoTheyKnow:
    """WhatDoTheyKnow (mySociety's FOI site): public JSON, no key needed."""

    name = "whatdotheyknow.com"

    def __init__(self, http: HTTPClient, base: str = WHATDOTHEYKNOW) -> None:
        self._http = http
        self._base = base

    def body(self, url_name: str) -> FOIBody:
        data = self._http.get(self._base, f"/body/{urllib.parse.quote(url_name)}.json")
        return parse_foi_body(data, self._base)

    def search_url(self, authority_name: str) -> str:
        return f"{self._base}/select_authority?" + urllib.parse.urlencode({"query": authority_name})


# Parsers live outside the classes so they can be tested on fixtures directly.


def parse_termination(data: Any) -> Optional[Tuple[int, int]]:
    terminated = data.get("terminated") if isinstance(data, dict) else None
    if not isinstance(terminated, dict):
        return None
    year = terminated.get("year_terminated")
    month = terminated.get("month_terminated")
    if type(year) is int and year > 0 and type(month) is int and 1 <= month <= 12:
        return year, month
    return None


def parse_area(r: Dict[str, Any]) -> Area:
    codes = r.get("codes") or {}
    constituency = r.get("parliamentary_constituency_2024") or r.get("parliamentary_constituency")
    constituency_code = codes.get("parliamentary_constituency_2024") or codes.get(
        "parliamentary_constituency"
    )
    county_code = codes.get("admin_county")
    # postcodes.io uses E99999999-style pseudo codes where no county tier exists.
    if county_code and county_code.endswith("99999999"):
        county_code = None
    return Area(
        postcode=r["postcode"],
        country=r.get("country"),
        region=r.get("region"),
        constituency=constituency,
        constituency_code=constituency_code,
        local_authority=r.get("admin_district"),
        local_authority_code=codes.get("admin_district"),
        ward=r.get("admin_ward"),
        ward_code=codes.get("admin_ward"),
        county=r.get("admin_county") if county_code else None,
        county_code=county_code,
        parish=r.get("parish"),
        latitude=r.get("latitude"),
        longitude=r.get("longitude"),
    )


def parse_mp(member: Dict[str, Any], constituency: Dict[str, Any], representation: Dict[str, Any]) -> MP:
    party = (member.get("latestParty") or {}).get("name")
    since = representation.get("membershipStartDate") or (member.get("latestHouseMembership") or {}).get(
        "membershipStartDate"
    )
    return MP(
        id=int(member["id"]),
        name=member.get("nameDisplayAs") or member.get("nameListAs") or "",
        party=party,
        constituency=constituency.get("name", ""),
        constituency_id=int(constituency["id"]),
        member_since=since[:10] if since else None,
        thumbnail_url=member.get("thumbnailUrl"),
        profile_url=f"https://members.parliament.uk/member/{member['id']}/contact",
    )


def parse_ballot(b: Dict[str, Any]) -> Ballot:
    vs = b.get("voting_system")
    voting_system = vs.get("name") if isinstance(vs, dict) else vs
    candidates = []
    for c in b.get("candidates") or []:
        person = c.get("person") or {}
        party = c.get("party") or {}
        candidates.append(
            Candidate(
                name=person.get("name", ""),
                party=party.get("party_name"),
                ynr_id=person.get("ynr_id"),
                profile_url=person.get("absolute_url"),
            )
        )
    return Ballot(
        id=b.get("ballot_paper_id", ""),
        title=b.get("ballot_title", ""),
        poll_date=b.get("poll_open_date"),
        cancelled=bool(b.get("cancelled")),
        voting_system=voting_system,
        candidates=candidates,
        info_url=b.get("wcivf_url"),
    )


def parse_foi_body(data: Dict[str, Any], base: str = WHATDOTHEYKNOW) -> FOIBody:
    url_name = data["url_name"]
    info = data.get("info") or {}
    count = info.get("requests_count", data.get("requests_count"))
    return FOIBody(
        name=data.get("name", url_name),
        url_name=url_name,
        url=f"{base}/body/{url_name}",
        new_request_url=f"{base}/new/{url_name}",
        request_count=int(count) if count is not None else None,
    )
