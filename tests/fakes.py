# -*- coding: utf-8 -*-
"""브라우저 없이 러너 로직을 검증하기 위한 가짜 MCP 클라이언트."""
from __future__ import annotations

import json


SNAPSHOT_ADMIN = """## Latest page snapshot
uid=1_0 RootWebArea "주문 관리 · aiget 데모" url="http://127.0.0.1:8811/admin/orders"
  uid=1_1 heading "주문 관리" level="1"
  uid=1_2 navigation
    uid=1_3 link "홈" url="http://127.0.0.1:8811/"
  uid=1_10 form
    uid=1_16 textbox "주문번호" value=""
    uid=1_17 "상태"
    uid=1_18 combobox "상태" expandable haspopup="menu" value="전체"
      uid=1_19 option "전체" selected
      uid=1_20 option "배송중"
    uid=1_24 button "조회"
    uid=1_25 button "초기화"
  uid=1_26 status atomic live="polite"
    uid=1_27 "총 1건"
  uid=1_35 link "20261130-0001" url="http://127.0.0.1:8811/admin/orders/20261130-0001"
  uid=1_41 button "삭제"
"""


class FakeMCP:
    """MCPClient 대역. 스냅샷 텍스트와 스크립트 반환값을 시나리오대로 돌려준다."""

    def __init__(self, snapshot: str = SNAPSHOT_ADMIN, location: dict | None = None,
                 table_rows: list[list[str]] | None = None, texts: dict | None = None,
                 pages: str = "## Pages\n1: 주문 관리 [selected]"):
        self.snapshot = snapshot
        self.location_data = location or {"url": "http://127.0.0.1:8811/admin/orders",
                                          "title": "주문 관리", "body": "주문 관리"}
        self.table_rows = table_rows if table_rows is not None else [
            ["주문번호", "고객", "상태", "금액", "일자", "작업"],
            ["20261130-0001", "가온상회", "배송중", "31,000원", "2026-11-30", "삭제"],
        ]
        self.texts = texts or {"#summary": "총 1건"}
        self.pages = pages
        self.calls = []
        self.startup = {"spawn_s": 0.0, "init_s": 0.0, "tools_list_s": 0.0}
        self.server_info = {"name": "chrome_devtools", "version": "test"}
        self.protocol = "2025-06-18"
        self.tools = []
        self.viewport = "1280x720"
        self.isolated = True
        self.allow_patterns = ["http://127.0.0.1:*/*"]
        self.block_patterns = []
        self.navigations: list[str] = []
        self.clicked_uids: list[str] = []
        self.filled: list[tuple[str, str]] = []
        self.fail_next: dict[str, str] = {}
        self.fail_times: dict[str, int] = {}
        self.resets: list = []
        self.profile_dir = None
        self.runs_served = 0
        self.script_functions: list[str] = []
        #: document.cookie 주입 스크립트의 기본 반환값(테스트가 바꿔 끼운다)
        self.cookie_result = {"requested": [], "set": [], "present": []}

    # ------------------------------------------------------------ 회계
    def begin_run(self) -> dict:
        if self.runs_served == 0:
            info = dict(self.startup)
            info["charged"] = True
        else:
            info = {"charged": False, "reused": True}
        self.runs_served += 1
        return info

    def reset_page(self, page_id=None):
        self.resets.append(page_id)
        return page_id if page_id is not None else 1

    # ---------------------------------------------------------------- API
    def _record(self, tool, args):
        self.calls.append({"tool": tool, "ms": 1, "is_error": False, "chars": 0})

    def call(self, tool, args=None, timeout=60):
        self._record(tool, args)
        args = args or {}
        if tool == "fill":
            self.filled.append((args.get("uid"), args.get("value")))
        elif tool == "click":
            self.clicked_uids.append(args.get("uid"))
        elif tool == "navigate_page":
            self.navigations.append(args.get("url", ""))
        if tool in self.fail_next:
            return {"text": self.fail_next[tool], "is_error": True, "ms": 1,
                    "structured": None, "raw": {"content": [{"type": "text", "text": self.fail_next[tool]}]}}
        if self.fail_times.get(tool, 0) > 0:
            self.fail_times[tool] -= 1
            return {"text": "Error: Timed out after waiting 2000ms.", "is_error": True, "ms": 1,
                    "structured": None,
                    "raw": {"content": [{"type": "text", "text": "Error: Timed out after waiting 2000ms."}]}}
        if tool == "take_screenshot":
            return {"text": "Took a screenshot", "is_error": False, "ms": 1, "structured": None,
                    "raw": {"content": [{"type": "text", "text": "Took a screenshot"},
                                        {"type": "image", "data": "iVBORw0KGgo=", "mimeType": "image/png"}]}}
        return {"text": "ok", "is_error": False, "ms": 1, "structured": None,
                "raw": {"content": [{"type": "text", "text": "ok"}]}}

    def call_ok(self, tool, args=None, timeout=60):
        r = self.call(tool, args, timeout)
        if r["is_error"]:
            from webops.mcp_client import ToolError
            raise ToolError(r["text"])
        if tool == "list_pages":
            r["text"] = self.pages
        elif tool == "take_snapshot":
            r["text"] = self.snapshot
        return r

    def call_json(self, tool, args=None, timeout=60):
        fn = (args or {}).get("function", "")
        self.script_functions.append(fn)
        if "location.href" in fn:
            return self.location_data
        if "document.cookie" in fn:
            return self.cookie_result
        if "localStorage.setItem" in fn:
            return {"keys": ["k1"]}
        if "querySelector" in fn and "tr" in fn:
            return self.table_rows
        if "querySelector" in fn and "innerText" in fn:
            sel = json.loads(fn.split("querySelector(")[1].split(")")[0])
            return self.texts.get(sel)
        if "a[href]" in fn:
            return [{"text": "공개 URL 보기", "href": "http://127.0.0.1:8811/blog/post-0001"}]
        return None

    def close(self, timeout=5):
        pass
