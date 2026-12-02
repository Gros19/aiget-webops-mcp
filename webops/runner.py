# -*- coding: utf-8 -*-
"""시나리오(recipe) 실행기.

한 번의 실행이 남기는 것
  · result.json  : 단계별 소요(ms), MCP 호출 수, 추출 결과, 판정, 실패 분류
  · report.md    : 사람이 읽는 실측 리포트
  · 표 산출물     : CSV(UTF-8 BOM) / JSON
  · evidence/    : 단계 스크린샷 PNG + SHA-256 (증빙 무결성)

설계 원칙
  1. **지목은 역할+이름**으로만 한다(접근성 트리). CSS 위치·좌표·nth-child 는 쓰지 않는다.
  2. 모든 단계는 **새 스냅샷에서 uid 를 다시 받는다**. 클릭 후 DOM 이 바뀌면 이전 uid 는 죽는다.
  3. 되돌릴 수 없는 동작(삭제·결제·발송)은 기본 차단한다.
  4. 숫자는 잰 것만 쓴다. 실패하면 실패했다고 적고 멈춘다(가짜 성공 금지).
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import extract
from .guard import Guard, PolicyViolation, is_login_wall
from .mcp_client import MCPClient, MCPError, MCPTimeout, ToolError
from .retry import RetryPolicy, codes_of
from .session import Injector, SessionError, SessionSpec
from .snapshot import Snapshot, page_id_from

_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


class StepFailure(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _pollution_of(client) -> dict:
    """stdout 오염 보고치(클라이언트 대역이 없으면 0으로 본다)."""
    fn = getattr(client, "pollution_report", None)
    if callable(fn):
        return fn()
    return {"count": 0, "first": "", "lines": []}


@dataclass
class StepResult:
    idx: int
    action: str
    target: str = ""
    status: str = "ok"          # ok | failed | blocked
    ms: int = 0
    detail: str = ""
    code: str = ""

    def to_dict(self) -> dict:
        return {
            "idx": self.idx, "action": self.action, "target": self.target,
            "status": self.status, "ms": self.ms, "detail": self.detail, "code": self.code,
        }


@dataclass
class RunResult:
    recipe_id: str
    title: str
    base_url: str
    out_dir: str
    recipe_file: str = ""
    started_at: str = ""
    total_ms: int = 0
    status: str = "running"     # ok | failed
    steps: list[StepResult] = field(default_factory=list)
    tables: dict = field(default_factory=dict)
    texts: dict = field(default_factory=dict)
    vars: dict = field(default_factory=dict)
    assertions: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    failures: list = field(default_factory=list)
    page: dict = field(default_factory=dict)
    mcp: dict = field(default_factory=dict)
    env: dict = field(default_factory=dict)
    session: dict = field(default_factory=dict)
    attempts: list = field(default_factory=list)
    recovered: bool = False

    def to_dict(self) -> dict:
        return {
            "recipe": self.recipe_id, "title": self.title, "recipe_file": self.recipe_file,
            "base_url": self.base_url,
            "started_at": self.started_at, "total_ms": self.total_ms, "status": self.status,
            "page": self.page, "steps": [s.to_dict() for s in self.steps],
            "tables": {k: {"count": len(v), "rows": v} for k, v in self.tables.items()},
            "texts": self.texts, "assertions": self.assertions,
            "evidence": self.evidence, "failures": self.failures,
            "mcp": self.mcp, "env": self.env, "out_dir": self.out_dir,
            "session": self.session, "attempts": self.attempts, "recovered": self.recovered,
        }


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class Runner:
    def __init__(
        self,
        client: MCPClient,
        recipe: dict,
        *,
        base_url: str,
        out_dir: str | Path,
        vars_override: dict | None = None,
        allow_destructive: bool = False,
        stop_on_failure: bool = True,
        session: SessionSpec | None = None,
        retry: RetryPolicy | None = None,
    ):
        self.c = client
        self.recipe = recipe
        self.base_url = base_url.rstrip("/") if base_url else ""
        self.out = Path(out_dir)
        self.allow_destructive = allow_destructive
        self.stop = stop_on_failure
        self.session = session
        self.retry = retry or RetryPolicy()
        self.attempt = 1
        #: 세션을 준비하는 시나리오(로그인 화면에서 시작)만 True 로 둔다.
        self.allow_login_wall = bool(recipe.get("allow_login_wall"))

        self.vars = dict(recipe.get("vars") or {})
        if vars_override:
            self.vars.update(vars_override)
        self.vars.setdefault("base", self.base_url)

        hosts = recipe.get("allow_hosts")
        if hosts is None:
            hosts = [h for h in [self._host(self.base_url)] if h]
        self.guard = Guard(
            hosts,
            allow_file=bool(recipe.get("allow_file")),
            allow_destructive=allow_destructive,
            blocked_path_fragments=recipe.get("block_paths") or [],
        )
        self.page_id: int | None = None
        self.result = RunResult(
            recipe_id=recipe.get("id", "unnamed"),
            title=recipe.get("title", ""),
            base_url=self.base_url,
            out_dir=str(self.out),
            started_at=_now(),
            vars=self.vars,
        )
        (self.out / "evidence").mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------- 유틸
    @staticmethod
    def _host(url: str) -> str:
        from urllib.parse import urlparse
        return (urlparse(url).hostname or "").lower()

    def fill_vars(self, value):
        if not isinstance(value, str):
            return value

        def sub(m):
            k = m.group(1)
            return str(self.vars.get(k, m.group(0)))
        return _PLACEHOLDER.sub(sub, value)

    def _snap(self) -> Snapshot:
        r = self.c.call_ok("take_snapshot", {"pageId": self.page_id})
        return Snapshot(r["text"])

    def _location(self) -> dict:
        return self.c.call_json("evaluate_script", {
            "pageId": self.page_id,
            "function": extract.location_script(),
            "waitForStableDom": False,
        }) or {}

    def _resolve(self, target: dict, snap: Snapshot | None = None):
        snap = snap or self._snap()
        node = snap.pick(
            target.get("role"), target.get("name"),
            exact=bool(target.get("exact")),
            regex=bool(target.get("regex")),
            index=int(target.get("index", 0)),
        )
        if not node:
            raise StepFailure(
                "element_not_found",
                f'요소를 찾지 못했다: role={target.get("role")} name={target.get("name")} '
                f'index={target.get("index", 0)} (스냅샷 노드 {len(snap.nodes)}개)',
            )
        return node

    @staticmethod
    def _label(target: dict) -> str:
        parts = []
        if target.get("role"):
            parts.append(target["role"])
        if target.get("name"):
            parts.append(f'"{target["name"]}"')
        if target.get("index"):
            parts.append(f'#{target["index"]}')
        return " ".join(parts) or "?"

    def _check_after_nav(self, step_name: str) -> None:
        loc = self._location()
        self.result.page = {"url": loc.get("url", ""), "title": loc.get("title", "")}
        url = loc.get("url", "")
        try:
            self.guard.check_navigation_result(url, step=step_name)
        except PolicyViolation as e:
            raise StepFailure("policy_blocked", str(e)) from e
        if is_login_wall(url, loc.get("body", "")) and not self.allow_login_wall:
            raise StepFailure("login_required", f"로그인 화면으로 이동했다: {url}")

    def _screenshot(self, label: str, full_page: bool = False) -> None:
        args = {"pageId": self.page_id}
        if full_page:
            args["fullPage"] = True
        r = self.c.call_ok("take_screenshot", args)
        data = None
        for part in r["raw"].get("content") or []:
            if part.get("type") == "image" and part.get("data"):
                data = part["data"]
                break
        if data is None:
            raise StepFailure("tool_error", "take_screenshot 응답에 이미지 데이터가 없다")
        raw = base64.b64decode(data)
        idx = len(self.result.evidence) + 1
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", label)[:40] or "shot"
        prefix = "" if self.attempt == 1 else f"a{self.attempt}-"
        path = self.out / "evidence" / f"{prefix}{idx:02d}_{safe}.png"
        path.write_bytes(raw)
        self.result.evidence.append({
            "label": label,
            "attempt": self.attempt,
            "file": str(path.relative_to(self.out)),
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        })

    # ----------------------------------------------------------- 실행
    def run(self) -> RunResult:
        """시나리오 실행. 재시도 정책이 있으면 일시 오류에 한해 복구 후 다시 돈다."""
        startup = (self.c.begin_run() if hasattr(self.c, "begin_run")
                   else dict(getattr(self.c, "startup", {}) or {}))
        attempts: list[dict] = []
        attempt = 1
        res = self._run_once(startup, attempt)
        while True:
            codes = codes_of(res.failures)
            attempts.append({
                "attempt": attempt,
                "status": res.status,
                "total_ms": res.total_ms,
                "steps": len(res.steps),
                "steps_ok": sum(1 for s in res.steps if s.status == "ok"),
                "codes": codes,
                "first_failure": (str(res.failures[0].get("message", ""))[:180]
                                  if res.failures else ""),
            })
            if res.status == "ok":
                break
            again, reason = self.retry.should_retry(
                codes, attempt=attempt, has_session=self.session is not None)
            if not again:
                attempts[-1]["retry_decision"] = f"중단({reason})"
                break
            delay = self.retry.delay_ms(attempt)
            attempts[-1]["retry_decision"] = f"재시도({reason}) · {delay}ms 후"
            self._recover()
            if delay:
                time.sleep(delay / 1000)
            attempt += 1
            res = self._run_once(startup, attempt)

        res.attempts = attempts
        res.recovered = len(attempts) > 1 and res.status == "ok"
        if res.recovered:
            attempts[-1]["recovered"] = True
        return res

    def _recover(self) -> None:
        """재시도 직전 복구: 페이지를 새 탭으로 갈아탄다.

        세션은 다음 시도가 다시 주입한다(_run_once 시작부).
        """
        if hasattr(self.c, "reset_page"):
            self.page_id = self.c.reset_page(self.page_id)

    def _run_once(self, startup: dict, attempt: int) -> RunResult:
        self.attempt = attempt
        self.page_id = None
        t0 = time.perf_counter()
        self.result = RunResult(
            recipe_id=self.recipe.get("id", "unnamed"),
            title=self.recipe.get("title", ""),
            base_url=self.base_url,
            out_dir=str(self.out),
            started_at=_now(),
            vars=self.vars,
        )
        calls_before = len(self.c.calls)
        try:
            pages = self.c.call_ok("list_pages")
            self.page_id = page_id_from(pages["text"])
            if self.page_id is None:
                raise StepFailure("tool_error", f"pageId 를 얻지 못했다: {pages['text'][:200]}")
            if self.session is not None:
                self.result.session = Injector(
                    self.c, self.session, self.guard,
                    base_url=self.base_url, page_id=self.page_id,
                ).apply()
            for i, step in enumerate(self.recipe.get("steps") or [], start=1):
                self._run_step(i, step)
                if self.result.steps and self.result.steps[-1].status != "ok":
                    if self.stop:
                        break
            self.result.status = "failed" if any(
                s.status != "ok" for s in self.result.steps) else "ok"
        except SessionError as e:
            self.result.status = "failed"
            self.result.failures.append({"code": e.code, "message": str(e)})
            self.result.session = {**(self.result.session or {}), "error": str(e)}
        except StepFailure as e:
            self.result.status = "failed"
            self.result.failures.append({"code": e.code, "message": str(e)})
        except (ToolError, MCPTimeout, MCPError) as e:
            self.result.status = "failed"
            code = "timeout" if isinstance(e, MCPTimeout) or "timed out" in str(e).lower() else "tool_error"
            self.result.failures.append({"code": code, "message": str(e)[:600]})
        except PolicyViolation as e:
            self.result.status = "failed"
            self.result.failures.append({"code": "policy_blocked", "message": str(e)})
        finally:
            self.result.total_ms = round((time.perf_counter() - t0) * 1000)
            self.result.mcp = {
                "calls": len(self.c.calls) - calls_before,
                "errors": sum(1 for x in self.c.calls[calls_before:] if x["is_error"]),
                "total_ms": sum(x["ms"] for x in self.c.calls[calls_before:]),
                "server_startup": startup,
                "server": self.c.server_info,
                "stdout_pollution": _pollution_of(self.c),
                "violations": self.guard.violations,
            }
            self.result.env = {
                "page_id": self.page_id,
                "viewport": self.c.viewport,
                "isolated_profile": self.c.isolated,
                "profile_dir": getattr(self.c, "profile_dir", None),
                "allowed_patterns": self.c.allow_patterns,
                "blocked_patterns": self.c.block_patterns,
                "allow_destructive": self.allow_destructive,
                "attempt": attempt,
                "retry": {"max_attempts": self.retry.max_attempts,
                          "backoff_ms": self.retry.backoff_ms,
                          "max_backoff_ms": self.retry.max_backoff_ms},
            }
        return self.result

    def _run_step(self, idx: int, step: dict) -> None:
        action = step.get("action", "")
        t0 = time.perf_counter()
        sr = StepResult(idx=idx, action=action, ms=0)
        try:
            detail = self._dispatch(action, step, sr)
            sr.detail = detail or ""
            sr.status = "ok"
        except StepFailure as e:
            sr.status = "failed"
            sr.code = e.code
            sr.detail = str(e)
            self.result.failures.append({"code": e.code, "step": idx, "action": action,
                                         "message": str(e)})
        except PolicyViolation as e:
            sr.status = "blocked"
            sr.code = "policy_blocked"
            sr.detail = str(e)
            self.result.failures.append({"code": "policy_blocked", "step": idx,
                                         "action": action, "message": str(e)})
        except ToolError as e:
            msg = str(e)
            sr.status = "failed"
            sr.code = "timeout" if "timed out" in msg.lower() else "tool_error"
            sr.detail = msg[:400]
            self.result.failures.append({"code": sr.code, "step": idx, "action": action,
                                         "message": msg[:400]})
        except MCPTimeout as e:
            sr.status = "failed"
            sr.code = "timeout"
            sr.detail = str(e)
            self.result.failures.append({"code": "timeout", "step": idx, "action": action,
                                         "message": str(e)})
        finally:
            sr.ms = round((time.perf_counter() - t0) * 1000)
            self.result.steps.append(sr)

    # --------------------------------------------------------- 단계 구현
    def _dispatch(self, action: str, step: dict, sr: StepResult) -> str:
        page = {"pageId": self.page_id}
        if action == "goto":
            url = self.fill_vars(step["url"])
            sr.target = url
            self.guard.check_url(url, step=action)
            self.c.call_ok("navigate_page", {**page, "url": url,
                                             "timeout": int(step.get("timeout_ms", 15000))})
            try:
                self._check_after_nav(action)
            except StepFailure as e:
                if e.code == "policy_blocked":
                    raise
                raise
            return f"{self.result.page.get('url', '')} · {self.result.page.get('title', '')}"

        if action == "wait_text":
            texts = step.get("text") or []
            if isinstance(texts, str):
                texts = [texts]
            texts = [self.fill_vars(t) for t in texts]
            sr.target = " | ".join(texts)
            self.c.call_ok("wait_for", {**page, "text": texts,
                                        "visible": bool(step.get("visible", False)),
                                        "timeout": int(step.get("timeout_ms", 5000))}, timeout=60)
            self._check_after_nav(action)
            return "문구 확인"

        if action in ("fill", "click", "press"):
            target = step.get("target") or {}
            sr.target = self._label(target)
            snap = self._snap()
            node = self._resolve(target, snap)
            sr.target = f"{node.label()} uid={node.uid}"
            if action == "click":
                # 되돌릴 수 없는 동작은 언제나 가드를 통과해야 한다(시나리오가 "confirmed" 로 명시하지 않는 한).
                self.guard.check_action("click", node.label(), step=action,
                                        confirmed=bool(step.get("confirmed")))
                self.c.call_ok("click", {**page, "uid": node.uid})
                self._check_after_nav(action)
                return f"클릭 완료 ({node.label()})"
            if action == "fill":
                value = self.fill_vars(step.get("value", ""))
                self.c.call_ok("fill", {**page, "uid": node.uid, "value": value})
                return f"입력 완료 ({node.label()} ← {value})"
            keys = self.fill_vars(step.get("keys", "Enter"))
            self.c.call_ok("press_key", {**page, "key": keys})
            self._check_after_nav(action)
            return f"키 입력 {keys}"

        if action == "extract_table":
            for sel in [step.get("selector")] + list(step.get("fallback_selectors") or []):
                if not sel:
                    continue
                rows = self.c.call_json("evaluate_script", {
                    **page, "function": extract.table_script(sel), "waitForStableDom": False})
                if rows:
                    name = step.get("name") or "table"
                    self.result.tables[name] = rows
                    recs = extract.records(rows, header_row=bool(step.get("header_row", True)))
                    self._write_table(name, rows, recs)
                    sr.target = sel
                    return f"{len(recs)}행 추출 ({sel})"
            sr.target = step.get("selector", "")
            raise StepFailure("element_not_found", f"표를 찾지 못했다: {step.get('selector')}")

        if action == "text":
            sel = step.get("selector", "body")
            val = self.c.call_json("evaluate_script", {
                **page, "function": extract.text_script(sel), "waitForStableDom": False})
            name = step.get("name") or "text"
            self.result.texts[name] = val
            sr.target = sel
            return f"{name} = {str(val)[:120]}"

        if action == "capture_link":
            scope = step.get("scope", "body")
            links = self.c.call_json("evaluate_script", {
                **page, "function": extract.link_script(scope), "waitForStableDom": False}) or []
            match = step.get("match", "")
            picked = [x for x in links if match and match in (x.get("href") or "")]
            if not picked:
                raise StepFailure("element_not_found",
                                  f"조건('{match}')에 맞는 링크가 없다. 링크 {len(links)}개 확인")
            href = picked[0]["href"]
            if not href.startswith("http"):
                href = self.base_url + (href if href.startswith("/") else "/" + href)
            self.vars[step.get("name", "link")] = href
            self.result.texts[step.get("name", "link")] = href
            return f"링크 확보 {href}"

        if action == "assert":
            return self._assert(step, sr)

        if action == "http_check":
            url = self.fill_vars(step["url"])
            sr.target = url
            t = time.perf_counter()
            status, body_len = self._http_get(url, timeout=float(step.get("timeout_s", 10)))
            ms = round((time.perf_counter() - t) * 1000)
            expect = int(step.get("expect", 200))
            self.result.texts.setdefault("http", {})
            self.result.texts["http"] = {"url": url, "status": status, "ms": ms, "bytes": body_len}
            if status != expect:
                raise StepFailure("http_error", f"HTTP {status} (기대 {expect}) — {url}")
            return f"HTTP {status} · {ms}ms · {body_len}B"

        if action == "screenshot":
            label = step.get("label") or f"step{sr.idx}"
            sr.target = label + (" (full_page)" if step.get("full_page") else "")
            self._screenshot(label, full_page=bool(step.get("full_page")))
            return f"증빙 저장 ({label})"

        if action == "sleep":
            time.sleep(float(step.get("ms", 500)) / 1000)
            return "대기"

        raise StepFailure("tool_error", f"알 수 없는 action: {action}")

    def _write_table(self, name: str, rows: list[list[str]], recs: list[dict]) -> None:
        csv_text = extract.to_csv(rows, bom=True)
        (self.out / f"{name}.csv").write_text(csv_text, encoding="utf-8")
        payload = {"count": len(recs), "rows": recs,
                   "raw": rows, "selector_source": name}
        (self.out / f"{name}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _http_get(url: str, timeout: float = 10) -> tuple[int, int]:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "aiget-webops/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, len(resp.read(200_000))
        except urllib.error.HTTPError as e:
            return e.code, 0
        except urllib.error.URLError as e:
            raise StepFailure("http_error", f"요청 실패: {e.reason} ({url})") from e

    def _assert(self, step: dict, sr: StepResult) -> str:
        kind = step.get("kind")
        name = step.get("name", "")
        value = self.fill_vars(step.get("value"))
        ok = False
        observed = None
        if kind == "rows_gte":
            rows = self.result.tables.get(name) or []
            observed = max(len(rows) - 1, 0)
            ok = observed >= int(value)
        elif kind == "rows_eq":
            rows = self.result.tables.get(name) or []
            observed = max(len(rows) - 1, 0)
            ok = observed == int(value)
        elif kind == "text_contains":
            observed = str(self.result.texts.get(name, ""))
            ok = str(value) in observed
        elif kind == "text_equals":
            observed = str(self.result.texts.get(name, ""))
            ok = observed == str(value)
        elif kind in ("field_all_eq", "field_any_eq", "field_count_eq"):
            # 표의 특정 열 값 검사: {"kind":"field_all_eq","table":"orders","field":"상태","value":"배송중"}
            rows = self.result.tables.get(step.get("table", "")) or []
            header = rows[0] if rows else []
            field = step.get("field", "")
            if field not in header:
                raise StepFailure("assertion_failed", f"표에 '{field}' 열이 없다: {header}")
            idx = header.index(field)
            values = [r[idx] for r in rows[1:] if idx < len(r)]
            observed = values
            if kind == "field_all_eq":
                ok = bool(values) and all(v == str(value) for v in values)
            elif kind == "field_any_eq":
                ok = any(v == str(value) for v in values)
            else:
                ok = sum(1 for v in values if v == str(value)) == int(value)
        elif kind == "url_contains":
            observed = self.result.page.get("url", "")
            ok = str(value) in observed
        else:
            raise StepFailure("tool_error", f"알 수 없는 assert kind: {kind}")
        label = name or f"{step.get('table', '')}.{step.get('field', '')}".strip(".")
        entry = {"kind": kind, "name": label, "expected": value,
                 "observed": observed, "ok": bool(ok)}
        self.result.assertions.append(entry)
        sr.target = f"{kind}:{label}"
        if not ok:
            raise StepFailure("assertion_failed",
                              f"{kind} 불만족 — 기대 {value!r}, 관측 {str(observed)[:200]}")
        return f"판정 통과 ({kind})"
