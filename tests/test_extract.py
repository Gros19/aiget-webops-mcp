# -*- coding: utf-8 -*-
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from webops import extract  # noqa: E402

ROWS = [
    ["월", "매출", "주문수"],
    ["2026-11", "6,310,000원", "455"],
    ["2026-10", "4,860,000원", "377"],
]


def test_records_use_first_row_as_header():
    recs = extract.records(ROWS)
    assert len(recs) == 2
    assert recs[0]["월"] == "2026-11"
    assert recs[1]["주문수"] == "377"


def test_records_without_header():
    recs = extract.records(ROWS, header_row=False)
    assert recs[0]["col0"] == "월"
    assert len(recs) == 3


def test_numeric_handles_korean_units():
    assert extract.numeric("6,310,000원") == 6310000
    assert extract.numeric("41.5%") == 41.5
    assert extract.numeric("배송중") is None
    assert extract.numeric(None) is None


def test_csv_has_bom_for_excel():
    text = extract.to_csv(ROWS)
    assert text.startswith("\ufeff")
    assert "2026-11" in text
    plain = extract.to_csv(ROWS, bom=False)
    assert not plain.startswith("\ufeff")


def test_to_json_counts_rows():
    d = extract.to_json(ROWS)
    assert d["count"] == 2
    assert d["rows"][0]["매출"] == "6,310,000원"


def test_table_script_quotes_selector():
    js = extract.table_script("#orders")
    assert 'document.querySelector("#orders")' in js
