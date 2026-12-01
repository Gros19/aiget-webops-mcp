# -*- coding: utf-8 -*-
"""재시도·복구 가드와 프로세스 재사용 회계 검증(브라우저 없이)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from webops.mcp_client import MCPClient  # noqa: E402
from webops.retry import RetryPolicy, codes_of  # noqa: E402
from webops.runner import Runner  # noqa: E402
from webops.session import Cookie, SessionSpec  # noqa: E402
from tests.fakes import FakeMCP  # noqa: E402

BASE = "http://127.0.0.1:8811"

RECIPE = {
    "id": "retry_unit",
    "allow_hosts": ["127.0.0.1"],
    "steps": [
        {"action": "goto", "url": "{base}/slow"},
        {"action": "wait_text", "text": ["집계 완료"], "timeout_ms": 700},
        {"action": "extract_table", "selector": "#settle", "name": "settle"},
    ],
}


def run(recipe, fake=None, **kw):
    fake = fake or FakeMCP()
    r = Runner(fake, recipe, base_url=BASE, out_dir=kw.pop("out", "/tmp/webops_retry"), **kw)
    return r.run(), fake


# ------------------------------------------------------------------ 정책
def test_backoff_is_exponential_and_capped():
    p = RetryPolicy(max_attempts=5, backoff_ms=500, max_backoff_ms=4000)
    assert [p.delay_ms(i) for i in range(1, 6)] == [500, 1000, 2000, 4000, 4000]


def test_only_transient_codes_are_retried():
    p = RetryPolicy(max_attempts=3)
    assert p.should_retry(["timeout"], attempt=1, has_session=False)[0] is True
    assert p.should_retry(["tool_error"], attempt=1, has_session=False)[0] is True
    assert p.should_retry(["http_error"], attempt=1, has_session=False)[0] is True
    assert p.should_retry(["assertion_failed"], attempt=1, has_session=False)[0] is False
    assert p.should_retry(["element_not_found"], attempt=1, has_session=False)[0] is False
    assert p.should_retry(["policy_blocked"], attempt=1, has_session=False)[0] is False


def test_login_required_needs_session_to_retry():
    p = RetryPolicy(max_attempts=3)
    assert p.should_retry(["login_required"], attempt=1, has_session=False) == \
        (False, "login_required(세션 없음)")
    again, reason = p.should_retry(["login_required"], attempt=1, has_session=True)
    assert again and reason == "login_required+session_reinject"


def test_no_more_attempts_when_max_reached():
    p = RetryPolicy(max_attempts=2)
    assert p.should_retry(["timeout"], attempt=2, has_session=False) == (False, "max_attempts")


def test_codes_of_dedupes_in_order():
    assert codes_of([{"code": "timeout"}, {"code": "timeout"}, {"code": "tool_error"}]) == \
        ["timeout", "tool_error"]


# ------------------------------------------------------------------ 러너
def test_retry_recovers_after_transient_timeout(tmp_path):
    fake = FakeMCP()
    fake.fail_times["wait_for"] = 1          # 첫 시도만 타임아웃
    res, _ = run(RECIPE, fake=fake, out=str(tmp_path),
                 retry=RetryPolicy(max_attempts=2, backoff_ms=1))
    assert res.status == "ok", res.failures
    assert res.recovered is True
    assert len(res.attempts) == 2
    assert res.attempts[0]["codes"] == ["timeout"]
    assert res.attempts[1]["status"] == "ok"
    assert "재시도" in res.attempts[0]["retry_decision"]
    assert fake.resets, "재시도 전에 페이지 초기화가 있어야 한다"


def test_no_retry_without_policy(tmp_path):
    fake = FakeMCP()
    fake.fail_times["wait_for"] = 1
    res, _ = run(RECIPE, fake=fake, out=str(tmp_path))
    assert res.status == "failed"
    assert len(res.attempts) == 1
    assert res.attempts[0]["retry_decision"] == "중단(max_attempts)"


def test_assertion_failure_is_not_retried(tmp_path):
    fake = FakeMCP(table_rows=[["구분", "건수"], ["정상", "1"]])
    recipe = {"id": "ass", "allow_hosts": ["127.0.0.1"], "steps": [
        {"action": "goto", "url": "{base}/report"},
        {"action": "extract_table", "selector": "#settle", "name": "settle"},
        {"action": "assert", "kind": "rows_eq", "name": "settle", "value": 2},
    ]}
    res, fake = run(recipe, fake=fake, out=str(tmp_path),
                    retry=RetryPolicy(max_attempts=3, backoff_ms=1))
    assert res.status == "failed"
    assert len(res.attempts) == 1
    assert not fake.resets


def test_login_required_retried_only_with_session(tmp_path):
    fake = FakeMCP(location={"url": "http://127.0.0.1:8811/login?next=/admin/secure/orders",
                             "title": "로그인", "body": "비밀번호"})
    fake.cookie_result = {"requested": ["sid"], "set": ["sid"], "present": ["sid"]}
    session = SessionSpec(source="file", mode="cookies", path="/tmp/x.json",
                          cookies=[Cookie(name="sid", value="v", domain="127.0.0.1")])
    res, _ = run({"id": "lg", "allow_hosts": ["127.0.0.1"],
                  "steps": [{"action": "goto", "url": "{base}/admin/secure/orders"}]},
                 fake=fake, out=str(tmp_path),
                 retry=RetryPolicy(max_attempts=2, backoff_ms=1), session=session)
    assert res.status == "failed"
    assert res.failures[0]["code"] == "login_required"
    assert len(res.attempts) == 2          # 세션이 있으니 한 번은 다시 시도한다
    assert "session_reinject" in res.attempts[0]["retry_decision"]


# ------------------------------------------------------------ 프로세스 재사용
def test_argv_uses_profile_dir_when_given():
    c = MCPClient(node="node", server="server.js", isolated=False,
                  profile_dir="/secure/chrome-profile")
    argv = c.argv()
    assert "--userDataDir=/secure/chrome-profile" in argv
    assert "--isolated" not in argv


def test_argv_defaults_to_isolated_profile():
    c = MCPClient(node="node", server="server.js", isolated=True)
    assert "--isolated" in c.argv()
    assert not any(a.startswith("--userDataDir=") for a in c.argv())


def test_second_run_reports_reused_server(tmp_path):
    fake = FakeMCP()
    r1 = Runner(fake, RECIPE, base_url=BASE, out_dir=str(tmp_path / "a"))
    res1 = r1.run()
    r2 = Runner(fake, RECIPE, base_url=BASE, out_dir=str(tmp_path / "b"))
    res2 = r2.run()
    assert res1.mcp["server_startup"].get("charged") is True
    assert res2.mcp["server_startup"] == {"charged": False, "reused": True}
    assert fake.runs_served == 2
