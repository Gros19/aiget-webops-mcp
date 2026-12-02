# -*- coding: utf-8 -*-
"""A1 — stdout 의 비-JSON 줄을 조용히 버리지 않고 드러낸다(LOG-01).

감사 지적: `_read_stdout` 이 `except json.JSONDecodeError: continue` 로 넘겨서 서버가
배너를 섞어도 러너는 정상으로 판정했다. 이제 (1) 줄을 모아 두고, (2) 기동 직후
StdoutPollution 으로 알리며, (3) 진단 목적에서는 모으기만 한다.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from webops.mcp_client import MCPClient, StdoutPollution

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "tests" / "fake_stdio_server.py"


def make_client(**fake_env) -> MCPClient:
    env = {k: v for k, v in os.environ.items() if not k.startswith("FAKE_")}
    env.update(fake_env)
    return MCPClient(node=sys.executable, server=str(SERVER),
                     headless=False, isolated=False, env=env)


def test_polluted_stdout_aborts_start():
    c = make_client(FAKE_POLLUTE="1")
    try:
        with pytest.raises(StdoutPollution) as ei:
            c.start()
        msg = str(ei.value)
        assert "stdout pollution: 2 non-JSON line(s)" in msg
        assert "banner" in msg
        assert "stderr" in msg
    finally:
        c.close()


def test_pollution_is_recorded_not_swallowed():
    c = make_client(FAKE_POLLUTE="1")
    c.fail_on_pollution = False
    try:
        c.start()
        rep = c.pollution_report()
        assert rep["count"] == 2
        assert rep["first"].startswith("fake-stdio starting")
        assert len(rep["lines"]) == 2
        assert [t["name"] for t in c.tools] == ["list_pages"]
        assert c.stats()["stdout_pollution"] == 2
    finally:
        c.close()


def test_json_but_not_object_is_pollution():
    c = make_client(FAKE_POLLUTE="json")
    c.fail_on_pollution = False
    try:
        c.start()
        assert c.pollution_report()["count"] == 1
        assert c.pollution_report()["first"] == "[1, 2]"
    finally:
        c.close()


def test_clean_stdout_reports_zero():
    c = make_client()
    try:
        c.start()
        assert c.pollution_report() == {"count": 0, "first": "", "lines": []}
        assert c.capabilities == {"tools": {}}
    finally:
        c.close()


# --------------------------------------------------------- 실행 경로(`run`) 종단
# 기동에서 끝나지 않고, `run` 명령이 오염을 어떻게 처리해 결과 파일·종료 코드로 남기는지 본다.
def _run_cli(tmp_path: Path, *args: str, **fake_env):
    env = {k: v for k, v in os.environ.items() if not k.startswith("FAKE_")}
    env.update(fake_env)
    recipe = tmp_path / "smoke.json"
    recipe.write_text(json.dumps({
        "id": "smoke",
        "allow_hosts": ["127.0.0.1"],
        "server_allow_patterns": ["http://127.0.0.1:*/*"],
        "steps": [{"action": "goto", "url": "{base}/"}],
    }, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    proc = subprocess.run(
        [sys.executable, "-m", "webops", "run", str(recipe),
         "--base-url", "http://127.0.0.1:1", "--out", str(out),
         "--node", sys.executable, "--server", str(SERVER), "--chrome", str(SERVER),
         *args],
        cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=180,
    )
    payload = json.loads((out / "result.json").read_text(encoding="utf-8"))
    return proc, payload


def test_run_aborts_when_stdout_is_polluted(tmp_path):
    proc, payload = _run_cli(tmp_path, FAKE_POLLUTE="1")
    assert proc.returncode == 4, proc.stdout + proc.stderr
    assert "stdout 오염으로 중단" in proc.stderr
    assert payload["status"] == "failed"
    assert payload["steps"] == []
    assert payload["failures"][0]["code"] == "stdout_pollution"
    assert payload["mcp"]["stdout_pollution"]["count"] == 2
    assert payload["mcp"]["stdout_pollution"]["first"].startswith("fake-stdio starting")
    # 결과 파일은 남기되 보고서(report.md)는 만들지 않는다(단계가 없으므로).
    assert (tmp_path / "out" / "result.json").exists()


def test_run_can_tolerate_noise_and_records_it(tmp_path):
    proc, payload = _run_cli(tmp_path, "--tolerate-stdout-noise", FAKE_POLLUTE="1")
    # 통과시키되, 2줄이 stdout 을 더럽혔다는 사실은 결과·보고서에 남는다.
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert payload["status"] == "ok"
    assert payload["mcp"]["server"]["name"] == "fake-stdio"
    assert payload["mcp"]["stdout_pollution"]["count"] == 2
    assert payload["mcp"]["stdout_pollution"]["first"].startswith("fake-stdio starting")
    assert "stdout 오염 2줄" in (tmp_path / "out" / "report.md").read_text(encoding="utf-8")


def test_run_clean_server_has_no_pollution(tmp_path):
    proc, payload = _run_cli(tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert payload["status"] == "ok"
    assert payload["mcp"]["stdout_pollution"] == {"count": 0, "first": "", "lines": []}
    assert "stdout 청결" in (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
