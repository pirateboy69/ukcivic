import json

import pytest

from ukcivic import Client, MissingAPIKey, NotFound, Outcode
from ukcivic.sources import parse_area, parse_ballot, parse_foi_body, parse_mp, parse_outcode


def test_parse_area(fixtures):
    area = parse_area(fixtures("postcodes_io_BR87RE.json")["result"])
    assert area.postcode == "BR8 7RE"
    assert area.constituency == "Sevenoaks"
    assert area.constituency_code == "E14001465"
    assert area.local_authority == "Sevenoaks"
    assert area.local_authority_code == "E07000111"
    assert area.county == "Kent"
    assert area.ward_code == "E05009960"


def test_parse_area_drops_pseudo_county_codes(fixtures):
    raw = fixtures("postcodes_io_BR87RE.json")["result"]
    raw["codes"]["admin_county"] = "E99999999"
    raw["admin_county"] = None
    area = parse_area(raw)
    assert area.county is None and area.county_code is None


def test_parse_area_falls_back_to_pre_2024_field(fixtures):
    raw = fixtures("postcodes_io_BR87RE.json")["result"]
    del raw["parliamentary_constituency_2024"]
    del raw["codes"]["parliamentary_constituency_2024"]
    area = parse_area(raw)
    assert area.constituency == "Sevenoaks"
    assert area.constituency_code == "E14001465"


def test_parse_outcode_handles_missing_lists():
    result = parse_outcode({"outcode": "BR8", "admin_ward": None})
    assert result == Outcode(outcode="BR8", constituencies=[], councils=[], wards=[])


def test_mp_picks_current_constituency(transport):
    mp = Client(transport=transport).parliament.mp_for_constituency("sevenoaks")
    assert mp.name == "Laura Trott"
    assert mp.party == "Conservative"
    assert mp.constituency_id == 4280
    assert mp.member_since == "2024-07-04"
    assert mp.profile_url.endswith("/member/4780/contact")


def test_mp_vacant_seat_raises(fixtures):
    data = fixtures("members_api_search_sevenoaks.json")
    data["items"][0]["value"]["currentRepresentation"] = None
    client = Client(transport=lambda m, u, b: (200, data))
    with pytest.raises(NotFound, match="no sitting MP"):
        client.parliament.mp_for_constituency("Sevenoaks")


def test_mp_unknown_constituency_raises():
    client = Client(transport=lambda m, u, b: (200, {"items": []}))
    with pytest.raises(NotFound):
        client.parliament.mp_for_constituency("Atlantis")


def test_parse_mp_handles_missing_party(fixtures):
    item = fixtures("members_api_search_sevenoaks.json")["items"][0]["value"]
    member = dict(item["currentRepresentation"]["member"]["value"], latestParty=None)
    assert parse_mp(member, item, {}).party is None


def test_ballots_need_key_or_sandbox(transport, monkeypatch):
    monkeypatch.delenv("UKCIVIC_DEMOCRACY_CLUB_KEY", raising=False)
    with pytest.raises(MissingAPIKey):
        Client(transport=transport).ballots("BR8 7RE")


def test_ballots_sends_key_and_parses(transport):
    ballots = Client("secret", transport=transport).ballots("br8 7re")
    _, url, _ = transport.calls[-1]
    assert "auth_token=secret" in url
    assert len(ballots) == 1
    b = ballots[0]
    assert b.voting_system == "First-past-the-post"
    assert b.candidates[0].name == "David Keigwin"
    assert b.candidates[0].party == "Liberal Democrats"


def test_ballots_from_env_var(transport, monkeypatch):
    monkeypatch.setenv("UKCIVIC_DEMOCRACY_CLUB_KEY", "envkey")
    Client(transport=transport).ballots("BR8 7RE")
    assert "auth_token=envkey" in transport.calls[-1][1]


def test_sandbox_needs_no_key(monkeypatch):
    monkeypatch.delenv("UKCIVIC_DEMOCRACY_CLUB_KEY", raising=False)
    seen = []

    def t(m, u, b):
        seen.append(u)
        return 200, {"address_picker": False, "dates": []}

    assert Client(sandbox=True, transport=t).ballots("AA1 1AA") == []
    assert "/sandbox/postcode/AA11AA/" in seen[0]
    assert "auth_token" not in seen[0]


def test_address_picker_is_reported(fixtures):
    client = Client("k", transport=lambda m, u, b: (200, {"address_picker": True, "addresses": [{}]}))
    with pytest.raises(Exception, match="full address"):
        client.ballots("AA1 3AA")


def test_parse_ballot_with_string_voting_system():
    b = parse_ballot(
        {"ballot_paper_id": "x", "ballot_title": "T", "voting_system": "FPTP", "cancelled": True}
    )
    assert b.voting_system == "FPTP" and b.cancelled and b.candidates == []


def test_foi_body(transport):
    body = Client(transport=transport).foi_body("sevenoaks_district_council")
    assert body.name == "Sevenoaks District Council"
    assert body.request_count == 1234
    assert body.new_request_url == "https://www.whatdotheyknow.com/new/sevenoaks_district_council"


def test_parse_foi_body_without_counts():
    body = parse_foi_body({"url_name": "abc"})
    assert body.name == "abc" and body.request_count is None


def test_bulk_chunks_at_100():
    posted = []

    def t(method, url, body):
        payload = json.loads(body)
        posted.append(len(payload["postcodes"]))
        result = [
            {"query": p, "result": None if p.startswith("ZZ") else {"postcode": p, "codes": {}}}
            for p in payload["postcodes"]
        ]
        return 200, {"status": 200, "result": result}

    codes = ["SW1A 1AA"] * 150 + ["ZZ1 1ZZ"]
    out = Client(transport=t).areas(codes)
    assert posted == [100, 51]
    assert out["ZZ1 1ZZ"] is None
    assert out["SW1A 1AA"].postcode == "SW1A 1AA"
