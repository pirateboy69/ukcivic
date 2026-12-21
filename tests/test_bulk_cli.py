import csv
import io
import json

import pytest

from ukcivic import Client
from ukcivic.cli import main


@pytest.fixture
def bulk_transport(transport, fixtures, monkeypatch):
    area = fixtures("postcodes_io_BR87RE.json")["result"]
    area["admin_ward"] = "Example, North"

    def lookup(method, url, body):
        codes = json.loads(body)["postcodes"]
        assert len(codes) == len(set(codes))
        rows = [{"query": code, "result": area if code == "BR8 7RE" else None} for code in codes]
        return 200, {"result": rows}

    transport.routes["api.postcodes.io/postcodes"] = lookup
    monkeypatch.setattr("ukcivic.cli.Client", lambda **kw: Client(transport=transport))
    return transport


def test_bulk_text_keeps_valid_rows_and_reports_bad_ones(tmp_path, bulk_transport, capsys):
    path = tmp_path / "postcodes.txt"
    path.write_text("br87re\ninvalid\n\nZZ1 1ZZ\nBR8 7RE\n", encoding="utf-8")
    assert main(["--bulk", str(path)]) == 1
    out, err = capsys.readouterr()
    header, first, last = csv.reader(io.StringIO(out))
    assert header == [
        "postcode",
        "constituency",
        "constituency_code",
        "local_authority",
        "local_authority_code",
        "ward",
    ]
    assert first == last == ["BR8 7RE", "Sevenoaks", "E14001465", "Sevenoaks", "E07000111", "Example, North"]
    assert "line 2" in err and "invalid" in err
    assert "line 4" in err and "ZZ1 1ZZ" in err
    assert len(bulk_transport.calls) == 1
    assert bulk_transport.calls[0][0] == "POST"


def test_bulk_csv_uses_named_column_and_skips_header(tmp_path, bulk_transport, capsys):
    path = tmp_path / "postcodes.csv"
    path.write_text('note,Postcode\n"first, row",BR87RE\n', encoding="utf-8-sig")
    assert main(["--bulk", str(path)]) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert [row["postcode"] for row in csv.DictReader(io.StringIO(out))] == ["BR8 7RE"]


def test_bulk_missing_file(tmp_path, bulk_transport, capsys):
    assert main(["--bulk", str(tmp_path / "missing.csv")]) == 1
    out, err = capsys.readouterr()
    assert "missing.csv" in err
    assert out == ""
    assert not bulk_transport.calls


def test_bulk_only_invalid_rows_make_no_request(tmp_path, bulk_transport, capsys):
    path = tmp_path / "postcodes.csv"
    path.write_text("label,postcode\nfirst\nsecond,invalid\n", encoding="utf-8")
    assert main(["--bulk", str(path)]) == 1
    out, err = capsys.readouterr()
    assert "line 2" in err and "line 3" in err
    assert len(out.splitlines()) == 1
    assert not bulk_transport.calls


@pytest.mark.parametrize("extra", [["--json"], ["BR8 7RE"]])
def test_bulk_rejects_conflicting_options(extra, bulk_transport):
    with pytest.raises(SystemExit) as exc:
        main(["--bulk", "test.csv", *extra])
    assert exc.value.code == 2
    assert not bulk_transport.calls
