# ukcivic

[![CI](https://github.com/pirateboy69/ukcivic/actions/workflows/ci.yml/badge.svg)](https://github.com/pirateboy69/ukcivic/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/ukcivic.svg)](https://pypi.org/project/ukcivic/)
[![Python](https://img.shields.io/pypi/pyversions/ukcivic.svg)](https://pypi.org/project/ukcivic/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**One UK postcode in. Constituency, MP, council, ward, upcoming elections and FOI links out.**

UK civic data is good but scattered. Your constituency comes from postcodes.io, your MP from Parliament's Members API, your ballots and candidates from Democracy Club, and FOI history from WhatDoTheyKnow. Every civic app, newsroom tool and campaign site ends up writing the same glue code to join them. `ukcivic` is that glue, written once, tested, and with zero runtime dependencies.

```console
$ pip install ukcivic
$ ukcivic "BR8 7RE"
BR8 7RE  (England)

Constituency   Sevenoaks
MP             Laura Trott (Conservative), since 2024-07-04
               https://members.parliament.uk/member/4780/contact
Council        Sevenoaks
County         Kent
Ward           Hextable

FOI            https://www.whatdotheyknow.com/select_authority?query=Sevenoaks

note: ballots: Skipped: no Democracy Club API key configured

Data: postcodes.io, members-api.parliament.uk
```

## Bulk lookup

```console
$ ukcivic --bulk postcodes.txt > areas.csv
```

Supply one postcode per line or a CSV with a `postcode` column. Without a
header the first column is used. The output columns are `postcode`,
`constituency`, `constituency_code`, `local_authority`, `local_authority_code`
and `ward`. Valid rows stay in input order, including duplicates. Invalid or
unknown postcodes are skipped and reported on stderr with their line numbers;
the command exits with status 1 if any were skipped.

## Python

```python
from ukcivic import Client

client = Client()                       # no keys needed for the core lookups
profile = client.profile("SW1A 1AA")

profile.area.constituency               # "Cities of London and Westminster"
profile.area.local_authority_code       # GSS code, e.g. "E09000033"
profile.mp.name, profile.mp.party
profile.to_dict()                       # plain dict, ready for JSON
```

Single lookups if you only need one thing:

```python
client.area("M1 1AE")                   # geography only, one request
client.mp("EH1 2NG")                    # postcode to sitting MP
client.areas(["PR3 0SG", "M45 6GN"])    # bulk, auto-chunked to 100 per request
```

### Upcoming elections and candidates

Democracy Club's API needs a free key ([request one here](https://developers.democracyclub.org.uk/)).

```python
client = Client(democracy_club_key="...")   # or set UKCIVIC_DEMOCRACY_CLUB_KEY
for ballot in client.ballots("SW1A 1AA"):
    print(ballot.poll_date, ballot.title)
    for c in ballot.candidates:
        print("  ", c.name, c.party)
```

Building without a key? Use Democracy Club's sandbox postcodes (`AA1 1AA` to `AA1 5AA`):

```python
Client(sandbox=True).ballots("AA1 2AA")
```

### FOI

```python
client.foi_body("westminster_city_council")   # name, request count, "make a request" link
profile.council_foi_search_url                # always set: search link for the council on WhatDoTheyKnow
```

WhatDoTheyKnow blocks some cloud and data-centre IP ranges, so `foi_body()` can return HTTP 403 when run from CI or a hosted server even though it works from a home connection. The search link is for people to click, so it's unaffected.

## Design choices

- **Partial failure is normal.** `profile()` only raises for a bad or unknown postcode. If Parliament's API is down or you have no Democracy Club key, you still get everything else, and the reason lands in `profile.errors`.
- **Validate before the network.** `ukcivic.normalise("sw1a1aa")` returns `"SW1A 1AA"` and rejects malformed input offline.
- **No dependencies.** Standard library only, Python 3.10+. Retries with backoff on 429 and 5xx, a small TTL cache, and API keys are scrubbed from every error message.
- **Testable.** Pass `transport=` to `Client` to stub all HTTP. The test suite never touches the network.
- **Checked against the real APIs weekly.** A scheduled [live check](.github/workflows/live.yml) calls every upstream service, so API changes get caught early.

## Sources and attribution

| Data | Source | Key |
|---|---|---|
| Postcode, constituency, council, ward, GSS codes | [postcodes.io](https://postcodes.io) | No |
| Sitting MP | [UK Parliament Members API](https://members-api.parliament.uk) | No |
| Upcoming ballots, candidates | [Democracy Club](https://democracyclub.org.uk) | Yes, free |
| FOI bodies and requests | [WhatDoTheyKnow](https://www.whatdotheyknow.com) (mySociety) | No |

If you publish data from `ukcivic`, credit the upstream source. Democracy Club's [terms](https://developers.democracyclub.org.uk/terms/) require attribution, and the other services ask for it too. Please be gentle with these services: they're run by small teams and charities.

## Roadmap

Planned work is in [docs/ROADMAP.md](docs/ROADMAP.md). The big ones: councillors by ward, schools by postcode (Get Information About Schools), devolved parliaments (Senedd, Holyrood, Stormont) and an async client. Issues tagged `good first issue` are scoped for a first PR.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Run the tests with:

```console
pip install -e ".[dev]"
pytest
```

## License

MIT. See [LICENSE](LICENSE).
