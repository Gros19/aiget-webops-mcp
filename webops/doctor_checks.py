# -*- coding: utf-8 -*-
"""`webops doctor` 의 진단 항목 — 도구 스키마·광고·호출·stdout 위생.

왜 별도 모듈인가
  판정은 모두 순수 함수(도구 목록·응답 dict → 판정 dict)로 둔다. 실제 서버를 띄우는
  일은 cli 가 하고, 여기서는 "무엇이 결함인가"만 정한다. 그래야 표준 라이브러리만으로
  단위 테스트할 수 있고, 판정 기준이 한 곳에 모인다.

무엇을 보나 (MCP 장애점검 체크리스트 2026-12-02 대응)
  SCH-01 도구 이름 규격·중복          → check_tool_names
  SCH-02 inputSchema 시그니처          → check_tool_schema
  SCH-03 도구 설명                     → check_descriptions
  SCH-04 capability 광고와 목록 일치   → check_capabilities
  TE-02·RES-01·02·03 호출·응답 형태    → check_call
  LOG-01 stdout 청결                   → check_stdout

상태는 ok / warn / fail 3단계다. fail 은 "클라이언트에서 붙지 않거나 도구를 못 고르는" 결함,
warn 은 "붙지만 모델·사람이 오해하는" 결함이다. warn 만으로는 doctor 종료 코드를 바꾸지 않는다.
"""
from __future__ import annotations

import re

NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
MIN_DESCRIPTION_CHARS = 12
MAX_RESPONSE_BYTES = 256 * 1024
SLOW_CALL_MS = 5000

#: 인자 없이 불러도 서버 상태를 바꾸지 않는 도구(있으면 우선 고른다).
PREFERRED_PROBE_TOOLS = ("list_pages", "list_tools", "server_info", "get_status", "health", "ping")
#: 이름에 이 조각이 들어가면 호출 점검 대상에서 뺀다(읽기 전용이 아닐 수 있다).
UNSAFE_PROBE_WORDS = (
    "delete", "remove", "close", "quit", "kill", "navigate", "click", "fill", "type",
    "upload", "evaluate", "screenshot", "trace", "performance", "reset", "clear",
    "write", "create", "run_", "execute", "set_", "press", "select", "drag",
)


def entry(check: str, status: str, detail: str, **extra) -> dict:
    """판정 1건. `ok` 는 구버전 JSON 소비자를 위해 남긴다(status != fail)."""
    out = {"check": check, "status": status, "ok": status != "fail", "detail": detail}
    out.update(extra)
    return out


# ------------------------------------------------------------------ 스키마
def check_tool_names(tools: list[dict]) -> dict:
    names = [str(t.get("name") or "") for t in tools]
    bad = [n for n in names if not NAME_RE.match(n)]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if bad or dupes:
        bits = []
        if bad:
            bits.append(f"규격 위반 {len(bad)} ({', '.join(repr(n) for n in bad[:3])})")
        if dupes:
            bits.append(f"중복 {len(dupes)} ({', '.join(repr(n) for n in dupes[:3])})")
        return entry("tool_names", "fail", f"도구 {len(names)}개 · " + " · ".join(bits),
                     violations=bad[:20], duplicates=dupes[:20])
    if not names:
        return entry("tool_names", "warn", "도구 0개 — tools/list 가 비어 있다")
    return entry("tool_names", "ok", f"도구 {len(names)}개 · 규격 위반 0 · 중복 0")


def check_tool_schema(tools: list[dict]) -> dict:
    missing: list[str] = []
    not_object: list[str] = []
    wrong_type: list[str] = []
    bad_required: list[str] = []
    for t in tools:
        name = str(t.get("name") or "?")
        schema = t.get("inputSchema")
        if not isinstance(schema, dict):
            missing.append(name)
            continue
        if schema.get("type") != "object":
            wrong_type.append(f"{name}(type={schema.get('type')!r})")
        props = schema.get("properties")
        if props is None:
            props = {}
        if not isinstance(props, dict):
            not_object.append(f"{name}(properties={type(props).__name__})")
            continue
        required = schema.get("required") or []
        if not isinstance(required, list):
            not_object.append(f"{name}(required={type(required).__name__})")
            continue
        lacking = [str(r) for r in required if r not in props]
        if lacking:
            bad_required.append(f"{name}:{','.join(lacking[:3])}")

    problems = [
        (len(missing), "inputSchema 누락", missing),
        (len(wrong_type), "type≠object", wrong_type),
        (len(not_object), "properties/required 형식", not_object),
        (len(bad_required), "required 가 properties 에 없음", bad_required),
    ]
    active = [(n, label, items) for n, label, items in problems if n]
    if active:
        detail = " · ".join(f"{label} {n} ({', '.join(items[:2])})" for n, label, items in active)
        return entry("tool_schema", "fail", detail,
                     missing=missing[:20], bad_required=bad_required[:20])
    if not tools:
        return entry("tool_schema", "warn", "검사할 도구가 없다")
    return entry("tool_schema", "ok", f"inputSchema {len(tools)}개 · required 정합")


def check_descriptions(tools: list[dict]) -> dict:
    short = []
    for t in tools:
        name = str(t.get("name") or "?")
        desc = str(t.get("description") or "").strip()
        if len(desc) < MIN_DESCRIPTION_CHARS:
            short.append(name)
    if short:
        return entry("tool_desc", "warn",
                     f"설명 {MIN_DESCRIPTION_CHARS}자 미만 {len(short)}/{len(tools)} "
                     f"({', '.join(short[:3])}) — 모델이 인자를 못 만든다",
                     short=short[:20])
    if not tools:
        return entry("tool_desc", "warn", "검사할 도구가 없다")
    return entry("tool_desc", "ok", f"설명 {len(tools)}개 · {MIN_DESCRIPTION_CHARS}자 이상")


def check_capabilities(capabilities: dict | None, tools: list[dict]) -> dict:
    caps = capabilities if isinstance(capabilities, dict) else {}
    advertises = caps.get("tools") is not None
    if tools and not advertises:
        return entry("tool_caps", "fail",
                     f"capabilities.tools 미광고 · tools/list {len(tools)}개 — 클라이언트가 도구를 안 볼 수 있다")
    if advertises and not tools:
        return entry("tool_caps", "fail",
                     "capabilities.tools 광고 · tools/list 0개 — 등록 예외가 삼켜졌는지 확인")
    return entry("tool_caps", "ok", f"capabilities.tools 광고 = tools/list {len(tools)}개")


# -------------------------------------------------------------- 호출 점검
def choose_probe_tool(tools: list[dict]) -> str | None:
    """인자 없이 부를 수 있는 안전한 도구 1개. 없으면 None."""
    usable = []
    for t in tools:
        name = str(t.get("name") or "")
        if not name:
            continue
        schema = t.get("inputSchema")
        required = schema.get("required") if isinstance(schema, dict) else None
        if required:
            continue
        usable.append(name)
    for name in usable:
        if name in PREFERRED_PROBE_TOOLS:
            return name
    for name in usable:
        if not any(w in name.lower() for w in UNSAFE_PROBE_WORDS):
            return name
    return None


def check_call(tool: str, ms: int, is_error: bool, text_bytes: int,
               result: dict | None = None, *,
               max_bytes: int = MAX_RESPONSE_BYTES, slow_ms: int = SLOW_CALL_MS) -> dict:
    """도구 1회 호출의 결과 형태·응답 크기·소요 시간 판정(TE-02·RES-01~03)."""
    kb = text_bytes / 1024
    if is_error:
        text = _text_of(result).strip().replace("\n", " ")[:120]
        return entry("tool_call", "fail", f"{tool} isError=true — {text or '원인 메시지 없음'}",
                     tool=tool, ms=ms, bytes=text_bytes)
    if not isinstance((result or {}).get("content"), list) or not (result or {}).get("content"):
        return entry("tool_call", "fail", f"{tool} 응답에 content 배열이 없다 — 클라이언트가 읽지 못한다",
                     tool=tool, ms=ms, bytes=text_bytes)
    bad_types = [c for c in result["content"]
                 if not isinstance(c, dict) or not c.get("type")]
    notes = []
    status = "ok"
    if bad_types:
        status = "warn"
        notes.append(f"content 항목 형식 위반 {len(bad_types)}")
    if text_bytes > max_bytes:
        status = "warn"
        notes.append(f"응답 {kb:.1f}KB > {max_bytes / 1024:.0f}KB")
    if ms > slow_ms:
        status = "warn"
        notes.append(f"{ms}ms > {slow_ms}ms")
    detail = f"{tool} {ms}ms · {kb:.1f}KB · isError=false"
    if notes:
        detail += " · " + " · ".join(notes)
    return entry("tool_call", status, detail, tool=tool, ms=ms, bytes=text_bytes)


def check_stdout(report: dict) -> dict:
    """LOG-01 — stdout 청결. report 는 MCPClient.pollution_report()."""
    count = int((report or {}).get("count") or 0)
    first = str((report or {}).get("first") or "")
    if count:
        return entry("stdout_clean", "fail",
                     f"비-JSON 줄 {count}개 (예: {first[:80]!r}) — 서버 로그를 stderr 로 보내야 한다",
                     count=count, first=first[:200])
    return entry("stdout_clean", "ok", "비-JSON 줄 0 — stdout 이 JSON-RPC 전용")


def summarize(entries: list[dict]) -> dict:
    fail = [e for e in entries if e.get("status") == "fail"]
    warn = [e for e in entries if e.get("status") == "warn"]
    return {"ok": not fail, "fail": len(fail), "warn": len(warn),
            "pass": len(entries) - len(fail) - len(warn), "total": len(entries),
            "failed_checks": [e.get("check") for e in fail]}


def _text_of(result: dict | None) -> str:
    parts = []
    for c in (result or {}).get("content") or []:
        if isinstance(c, dict) and c.get("type") == "text":
            parts.append(str(c.get("text") or ""))
    return "\n".join(parts)
