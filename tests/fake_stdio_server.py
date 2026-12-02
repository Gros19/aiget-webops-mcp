# -*- coding: utf-8 -*-
"""테스트용 stdio MCP 서버(표준 라이브러리만). 실제 브라우저를 띄우지 않는다.

`python3 tests/fake_stdio_server.py` 로 실행하면 `node <파일>` 자리에 그대로 꽂아 쓸 수 있다
(넘어오는 서버 인자는 무시한다). 결함은 환경변수로 주입한다.

  FAKE_POLLUTE=1     기동 시 stdout 에 비-JSON 배너 2줄을 쓴다(로그는 stderr 로 가야 한다)
  FAKE_POLLUTE=json  기동 시 stdout 에 JSON 이지만 객체가 아닌 줄(`[1, 2]`)을 쓴다
  FAKE_BAD_TOOLS=1   이름 규격 위반·중복·inputSchema 누락이 섞인 도구 목록을 돌려준다
  FAKE_CALL_ERROR=1  도구 호출이 isError=true 로 돌아온다
  FAKE_NO_CAPS=1     initialize 응답에서 capabilities.tools 를 빼고 돌려준다
"""
from __future__ import annotations

import json
import os
import sys

POLLUTE = os.environ.get("FAKE_POLLUTE", "")
BAD_TOOLS = os.environ.get("FAKE_BAD_TOOLS") == "1"
CALL_ERROR = os.environ.get("FAKE_CALL_ERROR") == "1"
NO_CAPS = os.environ.get("FAKE_NO_CAPS") == "1"

CLEAN_TOOLS = [
    {
        "name": "list_pages",
        "description": "브라우저에 열려 있는 페이지 목록을 돌려준다.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    }
]

BAD_TOOL_SET = [
    {
        "name": "list_pages",
        "description": "페이지 목록을 돌려준다.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "bad name",
        "description": "공백이 들어간 이름(규격 위반).",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "한글도구",
        "description": "한글 이름(규격 위반).",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "list_pages",
        "description": "중복 이름.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {"name": "no_schema", "description": "inputSchema 가 아예 없다."},
    {
        "name": "req_missing",
        "description": "required 가 properties 에 없다.",
        "inputSchema": {"type": "object", "properties": {}, "required": ["pageId"]},
    },
    {
        "name": "short",
        "description": "",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
]


def _send(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _tools() -> list[dict]:
    return BAD_TOOL_SET if BAD_TOOLS else CLEAN_TOOLS


def _handle(msg: dict) -> dict | None:
    method = msg.get("method")
    if "id" not in msg:
        return None                                   # notifications/initialized
    rid = msg["id"]
    if method == "initialize":
        caps = {"resources": {}} if NO_CAPS else {"tools": {}}
        return {"jsonrpc": "2.0", "id": rid,
                "result": {"protocolVersion": "2025-06-18", "capabilities": caps,
                           "serverInfo": {"name": "fake-stdio", "version": "0.0.1"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": _tools()}}
    if method == "tools/call":
        if CALL_ERROR:
            content = [{"type": "text", "text": "fake failure"}]
            return {"jsonrpc": "2.0", "id": rid, "result": {"content": content, "isError": True}}
        # `run` 종단 테스트가 끝까지 가도록, 러너가 쓰는 도구 몇 개만 흉내 낸다.
        name = (msg.get("params") or {}).get("name")
        if name == "evaluate_script":
            loc = {"url": "http://127.0.0.1:1/", "title": "fake page", "body": "fake body"}
            text = ("Script ran on page and returned:\n```json\n"
                    + json.dumps(loc, ensure_ascii=False) + "\n```")
        elif name == "navigate_page":
            text = "navigated"
        else:
            text = "1: about:blank"
        return {"jsonrpc": "2.0", "id": rid,
                "result": {"content": [{"type": "text", "text": text}], "isError": False}}
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": -32601, "message": f"unknown method {method}"}}


def main() -> int:
    if POLLUTE == "json":
        sys.stdout.write("[1, 2]\n")
        sys.stdout.flush()
    elif POLLUTE:
        sys.stdout.write("fake-stdio starting (banner should be on stderr)\n")
        sys.stdout.write("loaded 0 recipes\n")
        sys.stdout.flush()
    sys.stderr.write("fake-stdio: ready\n")
    sys.stderr.flush()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        reply = _handle(msg)
        if reply is not None:
            _send(reply)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
