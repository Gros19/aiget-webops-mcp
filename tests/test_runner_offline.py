# -*- coding: utf-8 -*-
"""브라우저 없이 러너의 실행·판정·실패 분류를 검증한다."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from webops.runner import Runner  # noqa: E402
from tests.fakes import FakeMCP, SNAPSHOT_ADMIN  # noqa: E402

BASE = "http://127.0.0.1:8811"

RECIPE = {
    "id": "unit_lookup",
    "title": "단위 테스트 시나리오",
    "allow_hosts": ["127.0.0.1"],
    "vars": {"order_id": "20261130"},
    "steps": [
        {"action": "goto", "url": "{base}/admin/orders"},
        {"action": "wait_text", "text": ["주문 관리"], "timeout_ms": 1000},
        {"action": "fill", "target": {"role": "textbox", "name": "주문번호"}, "value": "{order_id}"},
        {"action": "click", "target": {"role": "button", "name": "조회", "exact": True}},
        {"action": "text", "selector": "#summary", "name": "summary"},
        {"action": "extract_table", "selector": "#orders", "name": "orders"},
        {"action": "assert", "kind": "rows_eq", "name": "orders", "value": 1},
        {"action": "assert", "kind": "field_all_eq", "table": "orders", "field": "상태", "value": "배송중"},
        {"action": "screenshot", "label": "done"},
    ],
}


def run(recipe, fake=None, **kw):
    fake = fake or FakeMCP()
    r = Runner(fake, recipe, base_url=BASE, out_dir=kw.pop("out", "/tmp/webops_unit"), **kw)
    res = r.run()
    return res, fake


def test_happy_path_extracts_and_asserts(tmp_path):
    res, fake = run(RECIPE, out=str(tmp_path))
    assert res.status == "ok", res.failures
    assert res.tables["orders"][0][0] == "주문번호"
    assert (tmp_path / "orders.csv").exists()
    assert (tmp_path / "orders.csv").read_text(encoding="utf-8").startswith("\ufeff")
    assert (tmp_path / "orders.json").exists()
    assert res.evidence and res.evidence[0]["sha256"]
    assert (tmp_path / res.evidence[0]["file"]).exists()
    # 입력값이 변수로 치환됐는지
    assert ("1_16", "20261130") in [(u, v) for u, v in fake.filled]
    assert "1_24" in fake.clicked_uids


def test_element_not_found(tmp_path):
    recipe = {"id": "nf", "allow_hosts": ["127.0.0.1"], "steps": [
        {"action": "goto", "url": "{base}/x"},
        {"action": "click", "target": {"role": "button", "name": "없는버튼"}},
    ]}
    res, _ = run(recipe, out=str(tmp_path))
    assert res.status == "failed"
    assert res.failures[0]["code"] == "element_not_found"
    assert len(res.steps) == 2          # 실패한 단계에서 멈춘다


def test_assertion_failure_keeps_evidence(tmp_path):
    fake = FakeMCP(table_rows=[["주문번호", "상태"], ["20261130-0001", "배송중"],
                               ["20261129-0007", "배송완료"]])
    res, _ = run(RECIPE, fake=fake, out=str(tmp_path))
    assert res.status == "failed"
    assert res.failures[-1]["code"] == "assertion_failed"
    assert res.assertions[0]["observed"] == 2


def test_policy_blocked_on_foreign_host(tmp_path):
    recipe = {"id": "pol", "allow_hosts": ["127.0.0.1"], "steps": [
        {"action": "goto", "url": "https://example.com/"},
    ]}
    res, _ = run(recipe, out=str(tmp_path))
    assert res.status == "failed"
    assert res.failures[0]["code"] == "policy_blocked"


def test_destructive_click_blocked(tmp_path):
    recipe = {"id": "del", "allow_hosts": ["127.0.0.1"], "steps": [
        {"action": "goto", "url": "{base}/admin/orders"},
        {"action": "click", "target": {"role": "button", "name": "삭제", "exact": True}},
    ]}
    res, _ = run(recipe, out=str(tmp_path))
    assert res.status == "failed"
    assert res.steps[-1].status == "blocked"
    assert res.failures[0]["code"] == "policy_blocked"


def test_login_redirect_classified(tmp_path):
    fake = FakeMCP(location={"url": "http://127.0.0.1:8811/login?next=/admin",
                             "title": "로그인", "body": "비밀번호를 입력하세요"})
    recipe = {"id": "login", "allow_hosts": ["127.0.0.1"], "steps": [
        {"action": "goto", "url": "{base}/admin/protected"},
    ]}
    res, _ = run(recipe, fake=fake, out=str(tmp_path))
    assert res.failures[0]["code"] == "login_required"


def test_timeout_tool_error_classified(tmp_path):
    fake = FakeMCP()
    fake.fail_next["wait_for"] = "Error: Timed out after waiting 700ms."
    recipe = {"id": "slow", "allow_hosts": ["127.0.0.1"], "steps": [
        {"action": "goto", "url": "{base}/slow"},
        {"action": "wait_text", "text": ["집계 완료"], "timeout_ms": 700},
    ]}
    res, _ = run(recipe, fake=fake, out=str(tmp_path))
    assert res.failures[0]["code"] == "timeout"


def test_report_markdown_contains_measured_numbers(tmp_path):
    from webops import report
    res, _ = run(RECIPE, out=str(tmp_path))
    md = report.render(res, RECIPE)
    assert "## 1. 단계 요약" in md
    assert f"{res.total_ms:,}ms" in md
    assert "SHA-256" in md
    assert "`unit_lookup`" in md


def test_table_missing_reports_element_not_found(tmp_path):
    fake = FakeMCP(table_rows=[])
    recipe = {"id": "tbl", "allow_hosts": ["127.0.0.1"], "steps": [
        {"action": "goto", "url": "{base}/x"},
        {"action": "extract_table", "selector": "#nope", "name": "t"},
    ]}
    res, _ = run(recipe, fake=fake, out=str(tmp_path))
    assert res.failures[0]["code"] == "element_not_found"
