"""Command line: ``ukcivic "SW1A 1AA"``."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from typing import List, Optional

from . import __version__
from .client import Client
from .errors import InvalidPostcode, UKCivicError
from .models import CivicProfile
from .postcode import normalise


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ukcivic",
        description="Look up the MP, council, ward and upcoming elections for a UK postcode.",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("postcode", nargs="?", help='UK postcode, e.g. "SW1A 1AA"')
    source.add_argument("--bulk", metavar="FILE", help="read postcodes from CSV or text and write a CSV")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--dc-key", help="Democracy Club API key (or set UKCIVIC_DEMOCRACY_CLUB_KEY)")
    parser.add_argument(
        "--sandbox", action="store_true", help="use Democracy Club's sandbox (AA1x xAA postcodes)"
    )
    parser.add_argument(
        "--foi-body", metavar="URL_NAME", help="council's WhatDoTheyKnow slug, e.g. westminster_city_council"
    )
    parser.add_argument("--version", action="version", version=f"ukcivic {__version__}")
    args = parser.parse_args(argv)
    if args.bulk is not None and args.json:
        parser.error("--bulk writes CSV and cannot be combined with --json")

    client = Client(democracy_club_key=args.dc_key, sandbox=args.sandbox)
    try:
        if args.bulk is not None:
            return bulk(client, args.bulk)
        profile = client.profile(args.postcode, council_foi_url_name=args.foi_body)
    except UKCivicError as exc:
        print(f"ukcivic: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(profile.to_dict(), indent=2, ensure_ascii=False))
    else:
        print(render(profile))
    return 0


def bulk(client: Client, path: str) -> int:
    """Keep input order and duplicates while looking up each valid postcode once."""
    records = []
    status = 0
    try:
        with open(path, encoding="utf-8-sig", newline="") as source:
            reader = csv.reader(source, strict=True)
            column = None
            for row in reader:
                if not row:
                    continue
                if column is None:
                    header = [cell.strip().lower() for cell in row]
                    if "postcode" in header:
                        column = header.index("postcode")
                        continue
                    column = 0
                value = row[column] if column < len(row) else ""
                try:
                    records.append((reader.line_num, normalise(value)))
                except InvalidPostcode as exc:
                    print(f"ukcivic: line {reader.line_num}: {exc}", file=sys.stderr)
                    status = 1
    except (OSError, UnicodeError, csv.Error) as exc:
        print(f"ukcivic: {exc}", file=sys.stderr)
        return 1

    areas = client.areas(dict.fromkeys(code for _, code in records))
    fields = (
        "postcode",
        "constituency",
        "constituency_code",
        "local_authority",
        "local_authority_code",
        "ward",
    )
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(fields)
    for line, code in records:
        area = areas.get(code)
        if area is None:
            print(f"ukcivic: line {line}: unknown postcode {code}", file=sys.stderr)
            status = 1
            continue
        writer.writerow(getattr(area, field) for field in fields)
    return status


def render(p: CivicProfile) -> str:
    a = p.area
    lines = [f"{a.postcode}  ({a.country or 'UK'})", ""]
    lines.append(f"Constituency   {a.constituency or 'unknown'}")
    if p.mp:
        party = f" ({p.mp.party})" if p.mp.party else ""
        lines.append(f"MP             {p.mp.name}{party}, since {p.mp.member_since or '?'}")
        lines.append(f"               {p.mp.profile_url}")
    lines.append(f"Council        {a.local_authority or 'unknown'}")
    if a.county:
        lines.append(f"County         {a.county}")
    lines.append(f"Ward           {a.ward or 'unknown'}")
    if p.ballots is not None:
        lines.append("")
        if not p.ballots:
            lines.append("Elections      none scheduled")
        for b in p.ballots:
            flag = " [CANCELLED]" if b.cancelled else ""
            lines.append(f"Election       {b.poll_date}  {b.title}{flag}")
            for c in b.candidates:
                lines.append(f"                 - {c.name} ({c.party or 'Independent'})")
    if p.council_foi:
        lines.append("")
        lines.append(f"FOI            {p.council_foi.url}")
    elif p.council_foi_search_url:
        lines.append("")
        lines.append(f"FOI            {p.council_foi_search_url}")
    if p.errors:
        lines.append("")
        for k, v in p.errors.items():
            lines.append(f"note: {k}: {v}")
    lines.append("")
    lines.append("Data: " + ", ".join(p.sources))
    return "\n".join(lines)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
