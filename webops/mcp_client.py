# -*- coding: utf-8 -*-
"""chrome-devtools-mcp 를 stdio JSON-RPC 로 부르는 최소·강건 클라이언트.

왜 직접 구현했나
  공식 MCP SDK(파이썬)를 넣으면 납품물의 설치 의존성이 늘어난다. 이 러너는
  MCP stdio 프로토콜(initialize → tools/list → tools/call)만 쓰므로 표준 라이브러리로
  충분하고, 고객 환경에 `pip install` 없이 폴더째 복사해 쓸 수 있다.

이 클라이언트가 추가로 보장하는 것
  · 모든 도구 호출의 지연(ms)과 오류 여부를 기록한다(실측 리포트의 근거).
  · 호출 타임아웃을 강제한다(서버가 멈춰도 러너가 끝난다).
  · 서버가 보내는 요청(roots/list 등)에 응답한다.
  · 프로세스 stderr 를 모아 두고, 실패 시 분류 근거로 남긴다.
"""
from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import threading
import time

from . import __version__

PROTOCOL_VERSION = "2025-06-18"


class MCPError(RuntimeError):
    """MCP 계층 오류(기동 실패, 프로토콜 오류)."""


class MCPTimeout(MCPError):
    """도구 호출이 제한 시간을 넘겼다."""


class ToolError(MCPError):
    """도구가 isError=true 로 돌아왔다(페이지 쪽 실패)."""


class StdoutPollution(MCPError):
    """서버 stdout 에 JSON-RPC 가 아닌 줄이 섞였다(LOG-01 · protocol output isolation).

    MCP stdio 전송에서 stdout 은 JSON-RPC 메시지 전용이다. 배너·print·console.log 가
    한 줄이라도 섞이면 클라이언트 파서에 따라 핸드셰이크가 멈춘다. 이 러너는 그 줄을
    버리지 않고 모아 두었다가 기동 직후 알린다.
    """


def _text_of(result: dict) -> str:
    """tools/call 결과 객체(={content:[...]})에서 텍스트 파트를 합친다."""
    content = result.get("content") or []
    parts = []
    for c in content:
        if isinstance(c, dict) and c.get("type") == "text":
            parts.append(c.get("text") or "")
    return "\n".join(parts)


class MCPClient:
    """chrome-devtools-mcp 서버 1개를 소유하는 클라이언트."""

    def __init__(
        self,
        *,
        node: str,
        server: str,
        chrome: str | None = None,
        workspace: str | None = None,
        allow_patterns: list[str] | None = None,
        block_patterns: list[str] | None = None,
        headless: bool = True,
        isolated: bool = True,
        viewport: str = "1280x720",
        extra_args: list[str] | None = None,
        env: dict | None = None,
        ld_library_path: str | None = None,
        profile_dir: str | None = None,
        fail_on_pollution: bool = True,
    ):
        self.node = node
        self.server = server
        self.chrome = chrome
        self.workspace = workspace
        self.allow_patterns = allow_patterns or []
        self.block_patterns = block_patterns or []
        self.headless = headless
        self.isolated = isolated
        self.viewport = viewport
        self.extra_args = extra_args or []
        self.env = env
        self.ld_library_path = ld_library_path
        self.profile_dir = profile_dir
        #: stdout 에 섞인 비-JSON 줄을 만나면 기동을 중단할지(진단 목적으로만 끈다).
        self.fail_on_pollution = fail_on_pollution

        self.proc: subprocess.Popen | None = None
        self._q: queue.Queue = queue.Queue()
        self._id = 0
        self._lock = threading.Lock()
        self.server_info: dict = {}
        self.protocol: str = ""
        self.capabilities: dict = {}         # initialize 응답의 capabilities(도구 광고 여부 판정용)
        self.tools: list[dict] = []
        self.calls: list[dict] = []          # {"tool","ms","is_error","chars"}
        self.startup: dict = {}              # {"spawn_s","init_s","tools_list_s"}
        self.runs_served: int = 0            # 이 프로세스로 끝낸 시나리오 수(프로세스 재사용 실측용)
        self._stderr_lines: list[str] = []
        #: stdout 에 섞여 들어온 비-JSON 줄(최대 200자 × 100줄). 조용히 버리지 않는다.
        self.stdout_pollution: list[str] = []
        self.stdout_pollution_total: int = 0
        self._pollution_lock = threading.Lock()

    # ---------------------------------------------------------------- 기동
    def argv(self) -> list[str]:
        argv = [self.node, self.server]
        if self.headless:
            argv.append("--headless")
        if self.isolated:
            argv.append("--isolated")
        if self.profile_dir:
            # 프로필 경로 기반 세션: 브라우저가 이 디렉터리의 쿠키(HttpOnly 포함)를 그대로 쓴다.
            argv.append(f"--userDataDir={self.profile_dir}")
        if self.chrome:
            argv.append(f"--executablePath={self.chrome}")
        argv += [
            "--chromeArg=--no-sandbox",
            "--chromeArg=--disable-gpu",
            "--chromeArg=--disable-dev-shm-usage",
            f"--viewport={self.viewport}",
            "--no-usage-statistics",     # 텔레메트리 차단(납품 기본값)
            "--no-performance-crux",     # 외부 CrUX 호출 차단
        ]
        if self.workspace:
            argv.append(f"--workspace={self.workspace}")
        for p in self.allow_patterns:
            argv.append(f"--allowedUrlPattern={p}")
        for p in self.block_patterns:
            argv.append(f"--blockedUrlPattern={p}")
        argv += self.extra_args
        return argv

    def start(self) -> None:
        env = dict(self.env or os.environ)
        if self.ld_library_path:
            env["LD_LIBRARY_PATH"] = self.ld_library_path
        t0 = time.perf_counter()
        self.proc = subprocess.Popen(
            self.argv(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        self.startup["spawn_s"] = round(time.perf_counter() - t0, 3)

        t1 = time.perf_counter()
        init = self._request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"roots": {"listChanged": True}},
                "clientInfo": {"name": "aiget-webops", "version": __version__},
            },
            timeout=60,
        )
        self.startup["init_s"] = round(time.perf_counter() - t1, 3)
        res = init.get("result") or {}
        self.server_info = res.get("serverInfo") or {}
        self.protocol = res.get("protocolVersion") or ""
        self.capabilities = res.get("capabilities") or {}
        self._notify("notifications/initialized")

        t2 = time.perf_counter()
        tl = self._request("tools/list", {}, timeout=30)
        self.startup["tools_list_s"] = round(time.perf_counter() - t2, 3)
        self.tools = (tl.get("result") or {}).get("tools") or []

        # stdout 청결 판정은 핸드셰이크가 끝난 뒤에 한다(그 사이 들어온 줄까지 포함).
        if self.fail_on_pollution and self.stdout_pollution_total:
            raise StdoutPollution(self.pollution_message())

    # -------------------------------------------------------- 실행 회계
    def begin_run(self) -> dict:
        """시나리오 1회 시작 시점의 기동 비용 회계.

        같은 프로세스로 두 번째 이후 시나리오를 돌리면 spawn·initialize·tools/list 를
        다시 치르지 않는다. 그 사실을 결과 JSON 에 남겨 '고정비 절감'을 실측으로 보인다.
        """
        if self.runs_served == 0:
            info = dict(self.startup)
            info["charged"] = True
        else:
            info = {"charged": False, "reused": True}
        self.runs_served += 1
        return info

    def reset_page(self, page_id: int | None) -> int | None:
        """시도·시나리오 사이의 페이지 초기화.

        남아 있는 대화상자를 닫고, 새 탭으로 갈아탄 뒤 이전 탭을 닫는다.
        이전 실행의 DOM·입력값·모달을 물려받지 않게 하는 것이 목적이다.
        """
        try:
            self.call("handle_dialog", {"action": "accept", "pageId": page_id})
        except MCPError:
            pass
        try:
            self.call("new_page", {"url": "about:blank", "timeout": 15000})
        except MCPError:
            return page_id
        from .snapshot import page_id_from
        newest = page_id_from(self.call_ok("list_pages")["text"])
        if newest is None or newest == page_id:
            return newest or page_id
        if page_id is not None:
            try:
                self.call("close_page", {"pageId": page_id})
            except MCPError:
                pass
        return newest

    # ------------------------------------------------------------- I/O 층
    def _read_stdout(self) -> None:
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                self._record_pollution(line)
                continue
            if not isinstance(msg, dict):
                # JSON 이지만 객체가 아니면 JSON-RPC 메시지가 될 수 없다.
                self._record_pollution(line)
                continue
            if "id" in msg and "method" in msg:
                self._answer_server_request(msg)
                continue
            self._q.put(msg)

    def _record_pollution(self, line: str) -> None:
        """stdout 에 섞인 비-JSON 줄을 보관한다(로그는 stderr 로 가야 한다)."""
        with self._pollution_lock:
            self.stdout_pollution_total += 1
            if len(self.stdout_pollution) < 100:
                self.stdout_pollution.append(line[:200])

    def pollution_report(self) -> dict:
        """stdout 오염 요약(결과 JSON·doctor 출력용)."""
        with self._pollution_lock:
            lines = list(self.stdout_pollution)
            total = self.stdout_pollution_total
        return {"count": total, "first": lines[0] if lines else "", "lines": lines[:5]}

    def pollution_message(self) -> str:
        first = self.stdout_pollution[0][:120] if self.stdout_pollution else ""
        n = self.stdout_pollution_total
        return (f"stdout pollution: {n} non-JSON line(s) on stdout; first={first!r} "
                f"— server logs must go to stderr (LOG-01)")

    def _read_stderr(self) -> None:
        assert self.proc and self.proc.stderr
        for line in self.proc.stderr:
            line = line.rstrip("\n")
            if line:
                self._stderr_lines.append(line)

    def _answer_server_request(self, msg: dict) -> None:
        """서버 → 클라이언트 요청(roots/list 등) 처리."""
        method = msg.get("method")
        if method == "roots/list":
            roots = []
            if self.workspace:
                roots.append({"uri": "file://" + os.path.abspath(self.workspace), "name": "workspace"})
            reply = {"jsonrpc": "2.0", "id": msg["id"], "result": {"roots": roots}}
        elif method in ("ping",):
            reply = {"jsonrpc": "2.0", "id": msg["id"], "result": {}}
        else:
            reply = {
                "jsonrpc": "2.0",
                "id": msg["id"],
                "error": {"code": -32601, "message": f"unsupported client method: {method}"},
            }
        self._send(reply)

    def _send(self, obj: dict) -> None:
        if not self.proc or not self.proc.stdin:
            raise MCPError("server process is not running")
        with self._lock:
            self.proc.stdin.write(json.dumps(obj) + "\n")
            self.proc.stdin.flush()

    def _notify(self, method: str, params: dict | None = None) -> None:
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self._send(msg)

    def _request(self, method: str, params: dict | None, timeout: float = 60) -> dict:
        self._id += 1
        mid = self._id
        msg = {"jsonrpc": "2.0", "id": mid, "method": method}
        if params is not None:
            msg["params"] = params
        self._send(msg)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc and self.proc.poll() is not None and self._q.empty():
                tail = " | ".join(self._stderr_lines[-3:])
                raise MCPError(f"server exited (code={self.proc.returncode}) during {method}: {tail}")
            try:
                m = self._q.get(timeout=0.5)
            except queue.Empty:
                continue
            if m.get("id") == mid:
                if "error" in m:
                    raise MCPError(f"{method} failed: {m['error']}")
                return m
        raise MCPTimeout(f"{method} timed out after {timeout}s")

    # ------------------------------------------------------------ 도구 호출
    def call(self, tool: str, args: dict | None = None, timeout: float = 60) -> dict:
        """도구 1개 호출. 반환: {"text","is_error","ms","structured"}"""
        t0 = time.perf_counter()
        try:
            raw = self._request("tools/call", {"name": tool, "arguments": args or {}}, timeout=timeout)
        except MCPTimeout as e:
            self.calls.append({"tool": tool, "ms": round((time.perf_counter() - t0) * 1000),
                               "is_error": True, "error": "timeout"})
            raise MCPTimeout(str(e)) from e
        ms = round((time.perf_counter() - t0) * 1000)
        result = raw.get("result") or {}
        is_error = bool(result.get("isError"))
        text = _text_of(result)
        structured = result.get("structuredContent")
        self.calls.append({"tool": tool, "ms": ms, "is_error": is_error, "chars": len(text)})
        return {"text": text, "is_error": is_error, "ms": ms, "structured": structured, "raw": result}

    def call_ok(self, tool: str, args: dict | None = None, timeout: float = 60) -> dict:
        """isError 면 ToolError 를 던지는 편의 호출."""
        r = self.call(tool, args, timeout=timeout)
        if r["is_error"]:
            raise ToolError(f"{tool}: {r['text'][:400]}")
        return r

    def call_json(self, tool: str, args: dict | None = None, timeout: float = 60):
        """evaluate_script 처럼 JSON 페이로드를 돌려주는 도구의 결과를 파싱."""
        r = self.call_ok(tool, args, timeout=timeout)
        return parse_script_result(r["text"])

    def stderr_tail(self, n: int = 12) -> str:
        return "\n".join(self._stderr_lines[-n:])

    def stats(self) -> dict:
        by_tool: dict[str, list[int]] = {}
        for c in self.calls:
            by_tool.setdefault(c["tool"], []).append(c["ms"])
        return {
            "calls": len(self.calls),
            "errors": sum(1 for c in self.calls if c["is_error"]),
            "total_ms": sum(c["ms"] for c in self.calls),
            "stdout_pollution": self.stdout_pollution_total,
            "by_tool": {
                k: {"n": len(v), "total_ms": sum(v), "avg_ms": round(sum(v) / len(v), 1)}
                for k, v in sorted(by_tool.items())
            },
        }

    def close(self, timeout: float = 5) -> None:
        if not self.proc:
            return
        try:
            self.proc.terminate()
            self.proc.wait(timeout=timeout)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


_JSON_BLOCK = re.compile(r"```json\s*(.*?)```", re.S)
_RETURNED = re.compile(r"returned:\s*(.*)$", re.S)


def parse_script_result(text: str):
    """evaluate_script 결과 텍스트에서 JSON 본문을 꺼낸다.

    실제 응답 예:
        Script ran on page and returned:
        ```json
        {"rows": [...]}
        ```
    """
    m = _JSON_BLOCK.search(text)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    m = _RETURNED.search(text)
    body = (m.group(1) if m else text).strip()
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return body
