# -*- coding: utf-8 -*-
"""A3 — doctor 의 스키마·호출 판정(SCH-01~04, TE-02, RES-01~03).

감사 지적: doctor 가 경로 4개 + 기동 + 도구 개수만 봤다. 판정 규칙을 순수 함수로 떼어
단위 테스트하고, 가짜 stdio 서버로 doctor 전체를 한 번 돌려 종료 코드까지 확인한다.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from webops import doctor_checks as dc

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "tests" / "fake_stdio_server.py"


def tool(name: str, schema=None, desc: str = "충분히 긴 설명을 넣는다"):
    t = {"name": name, "description": desc}
    if schema is not None:
        t["inputSchema"] = schema
    return t


OBJ = {"type": "object", "properties": {}, "required": []}


# ------------------------------------------------------------ SCH-01 이름
def test_names_ok():
    e = dc.check_tool_names([tool("list_pages", OBJ), tool("get_console_message", OBJ)])
    assert e["status"] == "ok"
    assert "규격 위반 0" in e["detail"]


def test_names_detect_space_korean_and_duplicates():
    e = dc.check_tool_names([tool("list pages", OBJ), tool("한글도구", OBJ),
                             tool("dup", OBJ), tool("dup", OBJ)])
    assert e["status"] == "fail"
    assert "규격 위반 2" in e["detail"]
    assert "중복 1" in e["detail"]
    assert e["ok"] is False


def test_names_length_limit():
    assert dc.check_tool_names([tool("a" * 128, OBJ)])["status"] == "ok"
    assert dc.check_tool_names([tool("a" * 129, OBJ)])["status"] == "fail"


# -------------------------------------------------------- SCH-02 시그니처
def test_schema_ok():
    assert dc.check_tool_schema([tool("x", OBJ)])["status"] == "ok"


def test_schema_missing_input_schema():
    e = dc.check_tool_schema([tool("x", None)])
    assert e["status"] == "fail"
    assert "inputSchema 누락 1" in e["detail"]


def test_schema_wrong_type_and_missing_required():
    e = dc.check_tool_schema([
        tool("x", {"type": "array", "properties": {}}),
        tool("y", {"type": "object", "properties": {"a": {}}, "required": ["b"]}),
    ])
    assert e["status"] == "fail"
    assert "type≠object 1" in e["detail"]
    assert "required 가 properties 에 없음 1" in e["detail"]


# --------------------------------------------------------- SCH-03 설명
def test_short_description_is_warn_not_fail():
    e = dc.check_descriptions([tool("x", OBJ, desc="짧음"), tool("y", OBJ, desc="이 설명은 열두 자가 넘는다")])
    assert e["status"] == "warn"
    assert e["ok"] is True


# ------------------------------------------------------ SCH-04 capability
def test_capability_mismatch_both_ways():
    assert dc.check_capabilities({"tools": {}}, [tool("x", OBJ)])["status"] == "ok"
    assert dc.check_capabilities({}, [tool("x", OBJ)])["status"] == "fail"
    assert dc.check_capabilities({"tools": {}}, [])["status"] == "fail"


# ------------------------------------------------------------- 호출 점검
def test_choose_probe_tool_prefers_safe_read_only():
    tools = [tool("delete_page", OBJ), tool("new_page", OBJ), tool("list_pages", OBJ)]
    assert dc.choose_probe_tool(tools) == "list_pages"


def test_choose_probe_tool_returns_none_when_all_need_args():
    need = {"type": "object", "properties": {"pageId": {}}, "required": ["pageId"]}
    assert dc.choose_probe_tool([tool("click", need)]) is None


def test_call_result_ok():
    e = dc.check_call("list_pages", 320, False, 21, {"content": [{"type": "text", "text": "1: about:blank"}]})
    assert e["status"] == "ok"
    assert "isError=false" in e["detail"]


def test_call_result_error_is_fail():
    e = dc.check_call("list_pages", 100, True, 12, {"content": [{"type": "text", "text": "boom"}]})
    assert e["status"] == "fail"
    assert "boom" in e["detail"]


def test_call_result_without_content_is_fail():
    e = dc.check_call("list_pages", 100, False, 0, {})
    assert e["status"] == "fail"
    assert "content" in e["detail"]


def test_large_or_slow_response_is_warn():
    big = dc.check_call("x", 100, False, 400 * 1024, {"content": [{"type": "text", "text": "a"}]})
    slow = dc.check_call("x", 9000, False, 10, {"content": [{"type": "text", "text": "a"}]})
    assert big["status"] == "warn" and slow["status"] == "warn"


# ---------------------------------------------------------------- stdout
def test_stdout_check():
    assert dc.check_stdout({"count": 0, "first": ""})["status"] == "ok"
    e = dc.check_stdout({"count": 2, "first": "banner"})
    assert e["status"] == "fail" and "banner" in e["detail"]


def test_summarize_counts():
    s = dc.summarize([dc.entry("a", "ok", ""), dc.entry("b", "warn", ""), dc.entry("c", "fail", "")])
    assert s == {"ok": False, "fail": 1, "warn": 1, "pass": 1, "total": 3, "failed_checks": ["c"]}


# ---------------------------------------------------- doctor 종단(가짜 서버)
def run_doctor(**fake_env):
    env = {k: v for k, v in os.environ.items() if not k.startswith("FAKE_")}
    env.update(fake_env)
    proc = subprocess.run(
        [sys.executable, "-m", "webops", "doctor", "--json",
         "--node", sys.executable, "--server", str(SERVER), "--chrome", str(SERVER)],
        cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=180,
    )
    return proc


def test_doctor_clean_server_passes():
    proc = run_doctor()
    assert proc.returncode == 0, proc.stdout + proc.stderr
    rep = json.loads(proc.stdout)
    assert rep["ok"] is True
    by = {c["check"]: c["status"] for c in rep["checks"]}
    assert by["mcp_handshake"] == "ok"
    assert by["tool_names"] == "ok"
    assert by["tool_schema"] == "ok"
    assert by["tool_call"] == "ok"
    assert by["stdout_clean"] == "ok"
    assert rep["probe"]["tool"] == "list_pages"
    assert rep["server"]["capabilities"] == ["tools"]


def test_doctor_flags_stdout_pollution():
    proc = run_doctor(FAKE_POLLUTE="1")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    rep = json.loads(proc.stdout)
    by = {c["check"]: c for c in rep["checks"]}
    assert by["stdout_clean"]["status"] == "fail"
    assert "2개" in by["stdout_clean"]["detail"]
    assert rep["counts"]["fail"] == 1


def test_doctor_flags_bad_tool_schemas():
    proc = run_doctor(FAKE_BAD_TOOLS="1")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    rep = json.loads(proc.stdout)
    by = {c["check"]: c for c in rep["checks"]}
    assert by["tool_names"]["status"] == "fail"
    assert by["tool_schema"]["status"] == "fail"
    assert by["tool_desc"]["status"] == "warn"


def test_doctor_flags_missing_capability_and_call_error():
    proc = run_doctor(FAKE_NO_CAPS="1", FAKE_CALL_ERROR="1")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    rep = json.loads(proc.stdout)
    by = {c["check"]: c["status"] for c in rep["checks"]}
    assert by["tool_caps"] == "fail"
    assert by["tool_call"] == "fail"
