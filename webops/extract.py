# -*- coding: utf-8 -*-
"""페이지에서 표·목록·링크를 꺼내 CSV/JSON 으로 만든다.

실측으로 확인한 설계 근거 (2026-12-01, 이 저장소 E2E)
  take_snapshot(접근성 트리)에는 `table`/`row`/`cell` 역할이 나오지 않고 셀 텍스트가
  평탄하게 나열됐다(데모 /admin/orders, /report 모두). 그래서 표는 접근성 트리로
  긁지 않고 evaluate_script 로 DOM 을 읽는다. 반대로 **누르거나 입력할 요소**는
  역할·이름으로 지목하는 편이 구조 변경에 강하다. 두 방법을 용도별로 나눠 쓴다.
"""
from __future__ import annotations

import csv
import io
import json
import re

_NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def table_script(selector: str, header_row: bool = True) -> str:
    """표 1개를 [[셀...], ...] 로 뽑는 브라우저 측 함수 본문."""
    sel = json.dumps(selector)
    return (
        "() => {"
        f" const t = document.querySelector({sel});"
        " if (!t) return null;"
        " const rows = Array.from(t.querySelectorAll('tr'));"
        " return rows.map(tr => Array.from(tr.cells).map(c => c.innerText.replace(/\\s+/g,' ').trim()));"
        "}"
    )


def multi_table_script(selectors: list[str]) -> str:
    sels = json.dumps(selectors)
    return (
        "() => {"
        f" const sels = {sels};"
        " const out = {};"
        " for (const s of sels) {"
        "   const t = document.querySelector(s);"
        "   out[s] = t ? Array.from(t.querySelectorAll('tr')).map(tr =>"
        "     Array.from(tr.cells).map(c => c.innerText.replace(/\\s+/g,' ').trim())) : null;"
        " }"
        " return out;"
        "}"
    )


def records(rows: list[list[str]], header_row: bool = True) -> list[dict]:
    """행렬 → 레코드 목록. 첫 행을 헤더로 쓴다(빈 헤더는 col{i})."""
    if not rows:
        return []
    if not header_row:
        return [{"col%d" % i: v for i, v in enumerate(r)} for r in rows]
    header = [(h or f"col{i}") for i, h in enumerate(rows[0])]
    out = []
    for r in rows[1:]:
        rec = {}
        for i, h in enumerate(header):
            rec[h] = r[i] if i < len(r) else ""
        out.append(rec)
    return out


def numeric(value):
    """'31,000원' → 31000, '41.5%' → 41.5 (숫자로 읽히지 않으면 None)."""
    if value is None:
        return None
    m = _NUM.search(str(value).replace(" ", ""))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def to_csv(rows: list[list[str]], *, bom: bool = True) -> str:
    """CSV 문자열. 기본값은 Excel 한글 깨짐 방지를 위해 UTF-8 BOM 포함."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    for r in rows:
        w.writerow(r)
    text = buf.getvalue()
    return ("\ufeff" + text) if bom else text


def to_json(rows: list[list[str]], *, header_row: bool = True, with_raw: bool = True) -> dict:
    recs = records(rows, header_row=header_row)
    return {"count": len(recs), "rows": recs, "raw": rows if with_raw else None}


def link_script(container: str = "body") -> str:
    sel = json.dumps(container)
    return (
        "() => {"
        f" const root = document.querySelector({sel}) || document.body;"
        " return Array.from(root.querySelectorAll('a[href]'))"
        "   .map(a => ({text: a.innerText.trim(), href: a.href}))"
        "   .filter(x => x.href);"
        "}"
    )


def text_script(selector: str) -> str:
    sel = json.dumps(selector)
    return (
        "() => {"
        f" const e = document.querySelector({sel});"
        " return e ? e.innerText.replace(/\\s+/g,' ').trim() : null;"
        "}"
    )


def location_script() -> str:
    return "() => ({url: location.href, title: document.title, body: document.body ? document.body.innerText.slice(0,4000) : ''})"
