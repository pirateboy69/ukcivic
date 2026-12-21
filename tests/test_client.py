import json

import pytest

from ukcivic import APIError, Client, InvalidPostcode, NotFound, RateLimited, TerminatedPostcode
from ukcivic._http import HTTPClient, redact
from ukcivic.cli import main


def test_profile_joins_every_source(transport):
    p = Client("k", transport=transport).profile("BR8 7RE", council_foi_url_name="sevenoaks_district_council")
    assert p.area.constituency == "Sevenoaks"
    assert p.mp.name == "Laura Trott"
    assert p.ballots[0].title.startswith("Cardiff")
    assert p.council_foi.request_count == 1234
    assert "select_authority?query=Sevenoaks" in p.council_foi_search_url
    assert p.errors == {}
    assert p.sources == [
        "postcodes.io",
        "members-api.parliament.uk",
        "democracyclub.org.uk",
        "whatdotheyknow.com",
    ]


def test_profile_survives_partial_outage(transport, monkeypatch):
    monkeypatch.delenv("UKCIVIC_DEMOCRACY_CLUB_KEY", raising=False)
    transport.routes["Constituency/Search"] = (400, {"error": "bad"})
    p = Client(transport=transport, retries=0).profile("BR8 7RE")
    assert p.mp is None
    assert "mp" in p.errors
    assert "ballots" in p.errors  # no key configured
    assert p.area.postcode == "BR8 7RE"


def test_profile_raises_for_invalid_postcode(transport):
    with pytest.raises(InvalidPostcode):
        Client(transport=transport).profile("not a postcode")
    assert transport.calls == []  # rejected before any network call


def test_unknown_postcode_raises_not_found(transport):
    transport.routes["/postcodes/ZZ11ZZ"] = (404, {"error": "Postcode not found"})
    with pytest.raises(NotFound, match="Postcode not found") as exc:
        Client(transport=transport).area("ZZ1 1ZZ")
    assert type(exc.value) is NotFound


def test_profile_to_dict_is_json_serialisable(transport):
    p = Client("k", transport=transport).profile("BR8 7RE")
    json.dumps(p.to_dict())


def test_retries_then_succeeds():
    responses = iter([(503, None), (429, None), (200, {"ok": True})])
    sleeps = []
    http = HTTPClient(transport=lambda m, u, b: next(responses), retries=2, sleep=sleeps.append)
    assert http.get("https://x", "/y") == {"ok": True}
    assert sleeps == [0.5, 1.0]


def test_rate_limited_after_retries():
    http = HTTPClient(transport=lambda m, u, b: (429, None), retries=1, sleep=lambda s: None)
    with pytest.raises(RateLimited):
        http.get("https://x", "/y")


def test_network_errors_are_wrapped():
    def boom(m, u, b):
        raise ConnectionError("down")

    http = HTTPClient(transport=boom, retries=1, sleep=lambda s: None)
    with pytest.raises(APIError, match="Network error"):
        http.get("https://x", "/y")


def test_cache_avoids_repeat_calls():
    calls = []

    def t(m, u, b):
        calls.append(u)
        return 200, {"n": len(calls)}

    http = HTTPClient(transport=t)
    assert http.get("https://x", "/y") == http.get("https://x", "/y")
    assert len(calls) == 1


def test_errors_never_leak_api_keys():
    http = HTTPClient(transport=lambda m, u, b: (403, None), retries=0)
    with pytest.raises(APIError) as exc:
        http.get("https://x", "/y", {"auth_token": "supersecret"})
    assert "supersecret" not in str(exc.value)
    assert redact("https://x/y?auth_token=abc&a=1") == "https://x/y?auth_token=%2A%2A%2A&a=1"


def test_cli_text(transport, monkeypatch, capsys):
    monkeypatch.setattr(
        "ukcivic.cli.Client", lambda **kw: Client(transport=transport, democracy_club_key="k")
    )
    assert main(["BR8 7RE"]) == 0
    out = capsys.readouterr().out
    assert "Laura Trott (Conservative)" in out
    assert "David Keigwin (Liberal Democrats)" in out


def test_cli_json(transport, monkeypatch, capsys):
    monkeypatch.setattr(
        "ukcivic.cli.Client", lambda **kw: Client(transport=transport, democracy_club_key="k")
    )
    assert main(["BR8 7RE", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["mp"]["name"] == "Laura Trott"


def test_cli_bad_postcode(capsys):
    assert main(["nope"]) == 1
    assert "not a valid UK postcode" in capsys.readouterr().err


def test_whatdotheyknow_403_explains_ip_blocking():
    http = HTTPClient(transport=lambda m, u, b: (403, None), retries=0)
    with pytest.raises(APIError, match="blocks some cloud"):
        http.get("https://www.whatdotheyknow.com", "/body/x.json")


@pytest.fixture
def terminated_transport(transport, fixtures):
    transport.routes["/postcodes/ZZ10ZZ"] = (404, fixtures("postcodes_io_terminated.json"))
    return transport


def test_terminated_postcode_has_retirement_date(terminated_transport):
    client = Client(transport=terminated_transport)
    with pytest.raises(NotFound) as exc:
        client.area("zz10zz")
    assert isinstance(exc.value, TerminatedPostcode)
    assert exc.value.year_terminated == 2004
    assert exc.value.month_terminated == 9
    assert exc.value.status == 404
    assert exc.value.payload["terminated"]["postcode"] == "ZZ1 0ZZ"
    assert terminated_transport.calls == [("GET", "https://api.postcodes.io/postcodes/ZZ10ZZ", None)]


@pytest.mark.parametrize(
    "terminated",
    [None, [], {"year_terminated": 2004}, {"year_terminated": 2004, "month_terminated": 13}],
)
def test_incomplete_termination_still_raises_not_found(transport, terminated):
    transport.routes["/postcodes/ZZ10ZZ"] = (404, {"error": "Postcode not found", "terminated": terminated})
    with pytest.raises(NotFound, match="Postcode not found") as exc:
        Client(transport=transport).area("ZZ1 0ZZ")
    assert type(exc.value) is NotFound


def test_cli_reports_terminated_postcode(terminated_transport, monkeypatch, capsys):
    monkeypatch.setattr("ukcivic.cli.Client", lambda **kw: Client(transport=terminated_transport))
    assert main(["zz10zz"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "ukcivic: Postcode ZZ1 0ZZ was terminated in 2004-09\n"
