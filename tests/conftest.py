import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text())


class FakeTransport:
    """Routes requests to canned responses by URL substring. Records every call."""

    def __init__(self, routes=None):
        self.routes = routes or {}
        self.calls = []

    def __call__(self, method, url, body):
        self.calls.append((method, url, body))
        for fragment, response in self.routes.items():
            if fragment in url:
                if callable(response):
                    return response(method, url, body)
                return response
        return 404, {"error": "no fixture for " + url}


@pytest.fixture
def fixtures():
    return load


@pytest.fixture
def transport():
    return FakeTransport(
        {
            "api.postcodes.io/postcodes/BR87RE": (200, load("postcodes_io_BR87RE.json")),
            "api.postcodes.io/outcodes/SW1A": (200, load("postcodes_io_SW1A.json")),
            "Constituency/Search": (200, load("members_api_search_sevenoaks.json")),
            "/postcode/BR87RE/": (200, load("democracy_club_postcode.json")),
            "/body/sevenoaks_district_council.json": (200, load("wdtk_body.json")),
        }
    )
