# -*- coding: utf-8 -*-
"""로그인 세션 주입 — 쿠키 / storage_state / 프로필 경로.

왜 필요한가
  사내 관리자 페이지는 로그인 뒤에만 열린다. 세션이 없으면 러너는 `login_required` 로
  멈춘다(그건 정확한 분류다). 하지만 실제 업무 자동화는 **로그인된 상태에서** 시작해야 한다.

비밀값을 어디에 두는가 (하드코딩 금지)
  · 시나리오(JSON)·코드에는 쿠키 값·비밀번호를 넣지 않는다. 넣을 수 있는 자리는 다음 셋뿐이다.
      1) 쿠키 JSON 파일          `--session-file  /secure/cookies.json`
      2) storage_state JSON 파일 `--session-file  /secure/state.json`  (Playwright 형식 호환)
      3) Chrome 프로필 디렉터리  `--session-profile /secure/chrome-profile`
    모두 저장소 밖 경로를 전제로 하고, 환경변수(`WEBOPS_SESSION_FILE`·`WEBOPS_SESSION_PROFILE`)로도 준다.
  · 저장소 안 경로를 주면 기본적으로 **거부**한다(실수로 commit 되는 사고 방지). 정말 필요하면
    `--allow-session-in-repo` 를 명시한다.
  · 결과 JSON·리포트에는 **쿠키 이름과 개수만** 남긴다. 값은 절대 쓰지 않는다(증빙 공유 대비).

세 경로의 능력 차이(실측 근거는 docs/실측리포트)
  | 경로 | HttpOnly 쿠키 | localStorage | 프로세스 재시작 후 유지 |
  |---|---|---|---|
  | 쿠키/storage_state 파일 | ❌ (페이지 JS 로는 설정 불가) | ✅ | 파일이 있으면 ✅ |
  | 프로필 디렉터리 | ✅ (브라우저가 직접 보관) | ✅ | ✅ |

  그래서 기본 권장은 **프로필**이다. 파일 모드는 HttpOnly 쿠키를 만나면 조용히 넘어가지 않고
  `http_only` 로 목록에 남겨, 왜 로그인이 안 되는지 리포트에서 바로 보이게 한다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent

ENV_FILE = "WEBOPS_SESSION_FILE"
ENV_PROFILE = "WEBOPS_SESSION_PROFILE"
ENV_COOKIES = "WEBOPS_SESSION_COOKIES"

_BAD_VALUE = re.compile(r"[;\r\n]")


class SessionError(RuntimeError):
    """세션 준비·주입 실패. code 로 실패 분류에 쓴다."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Cookie:
    name: str
    value: str
    domain: str = ""
    path: str = "/"
    http_only: bool = False
    secure: bool = False
    same_site: str = ""
    expires: float | None = None

    @classmethod
    def from_dict(cls, d: dict) -> "Cookie":
        name = str(d.get("name") or "").strip()
        if not name:
            raise SessionError("session_file_invalid", "쿠키 항목에 name 이 없다")
        if "value" not in d or d.get("value") is None:
            raise SessionError("session_file_invalid", f"쿠키 '{name}' 에 value 가 없다")
        value = str(d["value"])
        if _BAD_VALUE.search(value):
            raise SessionError(
                "session_file_invalid",
                f"쿠키 '{name}' 값에 ';' 또는 개행이 있다 — Set-Cookie 원문 값을 그대로 넣어야 한다",
            )
        same = str(d.get("sameSite") or d.get("same_site") or "").strip()
        same = {"lax": "Lax", "strict": "Strict", "none": "None"}.get(same.lower(), same)
        exp = d.get("expires")
        return cls(
            name=name, value=value,
            domain=str(d.get("domain") or "").strip(),
            path=str(d.get("path") or "/"),
            http_only=bool(d.get("httpOnly", d.get("http_only", False))),
            secure=bool(d.get("secure", False)),
            same_site=same,
            expires=float(exp) if isinstance(exp, (int, float)) and exp > 0 else None,
        )

    def public(self) -> dict:
        """값을 뺀 공개 정보(리포트·결과 JSON 용)."""
        return {
            "name": self.name,
            "domain": self.domain,
            "path": self.path,
            "http_only": self.http_only,
            "secure": self.secure,
            "same_site": self.same_site,
            "has_expiry": self.expires is not None,
            "value_len": len(self.value),
        }


@dataclass
class SessionSpec:
    source: str                      # 'file' | 'profile' | 'env'
    mode: str                        # 'cookies' | 'storage_state' | 'profile'
    path: str = ""
    fingerprint: str = ""
    file_mode: str = ""
    cookies: list[Cookie] = field(default_factory=list)
    origins: list[dict] = field(default_factory=list)
    profile_dir: str = ""
    warnings: list[str] = field(default_factory=list)
    verify: bool = False             # 프로필 모드에서도 브라우저가 들고 있는 쿠키 이름을 읽어 기록

    # ------------------------------------------------------------ 공개 정보
    def describe(self) -> dict:
        """값을 제외한 세션 설명. 결과 JSON·리포트·콘솔 출력에 이것만 쓴다."""
        d = {
            "source": self.source,
            "mode": self.mode,
            "path": self.path or None,
            "profile_dir": self.profile_dir or None,
            "fingerprint": self.fingerprint or None,
            "file_mode": self.file_mode or None,
            "cookies": [c.public() for c in self.cookies],
            "cookie_count": len(self.cookies),
            "http_only_count": sum(1 for c in self.cookies if c.http_only),
            "origins": [
                {"origin": o.get("origin", ""),
                 "local_storage_keys": [e.get("name") for e in (o.get("localStorage") or [])]}
                for o in self.origins
            ],
            "warnings": list(self.warnings),
        }
        return d


# --------------------------------------------------------------------- 로딩
def _split_cookie_string(raw: str) -> list[Cookie]:
    out = []
    for part in raw.split(";"):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise SessionError("session_env_invalid", f"쿠키 형식이 아니다(name=value 아님): {part[:20]}")
        name, value = part.split("=", 1)
        out.append(Cookie.from_dict({"name": name.strip(), "value": value.strip()}))
    return out


def from_file(path: str | Path, *, allow_in_repo: bool = False) -> SessionSpec:
    p = Path(path).expanduser()
    try:
        p = p.resolve()
    except OSError as e:                                   # pragma: no cover - 경로 오류
        raise SessionError("session_file_not_found", f"세션 파일 경로를 해석하지 못했다: {e}") from e
    if not p.exists():
        raise SessionError("session_file_not_found", f"세션 파일이 없다: {p}")
    if not allow_in_repo and _is_inside(p, ROOT):
        raise SessionError(
            "session_in_repo",
            f"세션 파일이 저장소 안에 있다({p}). 저장소 밖 경로를 쓰거나 --allow-session-in-repo 를 명시하라",
        )
    try:
        raw = p.read_text(encoding="utf-8")
    except OSError as e:
        raise SessionError("session_file_unreadable", f"세션 파일을 읽지 못했다: {e}") from e
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise SessionError("session_file_invalid", f"세션 파일이 JSON 이 아니다: {e}") from e
    if not isinstance(data, dict):
        raise SessionError("session_file_invalid", "세션 파일 최상위는 객체여야 한다")

    cookies_in = data.get("cookies") or []
    if not isinstance(cookies_in, list):
        raise SessionError("session_file_invalid", "cookies 는 배열이어야 한다")
    cookies = [Cookie.from_dict(c) for c in cookies_in if isinstance(c, dict)]
    if len(cookies) != len(cookies_in):
        raise SessionError("session_file_invalid", "cookies 배열에 객체가 아닌 항목이 있다")

    origins = []
    for o in data.get("origins") or []:
        if not isinstance(o, dict) or not o.get("origin"):
            raise SessionError("session_file_invalid", "origins 항목에 origin 이 없다")
        origins.append(o)

    if not cookies and not origins:
        raise SessionError("session_file_invalid", "cookies·origins 가 모두 비어 있다")

    warnings = []
    try:
        mode = p.stat().st_mode & 0o777
        file_mode = oct(mode)
        if mode & 0o077:
            warnings.append(f"파일 권한이 열려 있다({file_mode}) — chmod 600 권장")
    except OSError:                                        # pragma: no cover
        file_mode = ""

    return SessionSpec(
        source="file",
        mode="storage_state" if "origins" in data else "cookies",
        path=str(p),
        fingerprint=hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16],
        file_mode=file_mode,
        cookies=cookies,
        origins=origins,
        warnings=warnings,
    )


def from_profile(path: str | Path) -> SessionSpec:
    p = Path(path).expanduser()
    p = p.resolve() if p.exists() else p.absolute()
    warnings = []
    if not p.exists():
        warnings.append("프로필 디렉터리가 없어 새로 만든다(첫 실행은 로그인 시나리오로 세션을 준비해야 한다)")
    return SessionSpec(source="profile", mode="profile", profile_dir=str(p), warnings=warnings)


def from_cookie_string(raw: str) -> SessionSpec:
    cookies = _split_cookie_string(raw)
    return SessionSpec(source="env", mode="cookies", cookies=cookies,
                       fingerprint=hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16])


def resolve(*, file: str | None = None, profile: str | None = None,
            cookies: list[str] | None = None, allow_in_repo: bool = False,
            env: dict | None = None) -> SessionSpec | None:
    """명령행 인자 > 환경변수 순으로 세션 경로를 고른다. 아무것도 없으면 None."""
    env = os.environ if env is None else env
    cookie_arg = list(cookies or [])
    src_file = file or (env.get(ENV_FILE) if not cookie_arg else None) or None
    src_profile = profile or env.get(ENV_PROFILE) or None
    env_cookies = env.get(ENV_COOKIES) if not cookie_arg and not src_file and not src_profile else None

    given = [x for x in (file, profile, " ".join(cookies or []), env_cookies) if x]
    if len([x for x in (bool(file), bool(profile), bool(cookies), bool(env_cookies)) if x]) > 1:
        raise SessionError("session_source_conflict",
                           "세션 경로를 두 가지 이상 지정했다. --session-file / --session-profile / --session-cookie 중 하나만")

    if src_file:
        return from_file(src_file, allow_in_repo=allow_in_repo)
    if src_profile:
        return from_profile(src_profile)
    if cookie_arg:
        return from_cookie_string("; ".join(cookie_arg))
    if env_cookies:
        return from_cookie_string(env_cookies)
    return None


def _is_inside(p: Path, parent: Path) -> bool:
    try:
        p.relative_to(parent)
        return True
    except ValueError:
        return False


# -------------------------------------------------------------------- 주입
def _origin(url: str) -> str:
    u = urlparse(url)
    if not u.scheme or not u.hostname:
        raise SessionError("session_injection_failed", f"기준 URL 에서 origin 을 뽑지 못했다: {url}")
    port = f":{u.port}" if u.port else ""
    return f"{u.scheme}://{u.hostname}{port}"


def _host_matches(host: str, domain: str) -> bool:
    """쿠키 domain 과 현재 호스트 비교(선행 점 = 서브도메인 포함)."""
    host = (host or "").lower()
    domain = (domain or "").lower().lstrip(".")
    if not domain:
        return True                       # domain 미지정 = 현재 호스트
    return host == domain or host.endswith("." + domain)


def cookies_js(cookies: list[Cookie]) -> str:
    """페이지 JS 로 document.cookie 에 넣는 함수 본문(HttpOnly 는 애초에 넣을 수 없다)."""
    payload = [
        {"name": c.name, "value": c.value, "path": c.path or "/",
         "expires": c.expires, "same_site": c.same_site, "secure": bool(c.secure)}
        for c in cookies
    ]
    body = json.dumps(payload, ensure_ascii=False)
    return (
        "() => {"
        f" const list = {body};"
        " const set = [];"
        " for (const c of list) {"
        "   let s = c.name + '=' + c.value + '; path=' + (c.path || '/');"
        "   if (c.expires) s += '; expires=' + new Date(c.expires * 1000).toUTCString();"
        "   if (c.same_site) s += '; SameSite=' + c.same_site;"
        "   if (c.secure) s += '; Secure';"
        "   document.cookie = s; set.push(c.name);"
        " }"
        " const present = document.cookie.split(';').map(x => x.trim().split('=')[0]).filter(Boolean);"
        " return {requested: list.map(c => c.name), set: set, present: present};"
        "}"
    )


def storage_js(entries: list[dict]) -> str:
    payload = [[str(e.get("name")), str(e.get("value", ""))] for e in entries]
    return (
        "() => {"
        f" const e = {json.dumps(payload, ensure_ascii=False)};"
        " const keys = [];"
        " for (const [k, v] of e) { localStorage.setItem(k, v); keys.push(k); }"
        " return {keys: keys, count: keys.length};"
        "}"
    )


class Injector:
    """한 번의 실행 시작 시점에 세션을 페이지에 넣는다. 결과는 값 없이 dict 로 남는다."""

    def __init__(self, client, spec: SessionSpec, guard, *, base_url: str, page_id: int | None):
        self.c = client
        self.spec = spec
        self.guard = guard
        self.base_url = base_url
        self.page_id = page_id

    def apply(self) -> dict:
        report = self.spec.describe()
        report.update({"applied": False, "verified": [], "skipped": [], "missing": []})

        if self.spec.mode == "profile":
            report["applied"] = True
            report["note"] = "프로필 디렉터리를 브라우저가 직접 열었다 — 쿠키는 브라우저 저장소에 있다(HttpOnly 포함)"
            if self.spec.verify:
                self._goto(_origin(self.base_url))
                res = self.c.call_json("evaluate_script", {
                    "pageId": self.page_id,
                    "function": "() => ({present: document.cookie.split(';').map(x => x.trim().split('=')[0]).filter(Boolean)})",
                    "waitForStableDom": False,
                }) or {}
                report["visible_cookies"] = res.get("present") or []
            return report

        origin = _origin(self.base_url)
        host = (urlparse(origin).hostname or "").lower()
        self._goto(origin)

        here, elsewhere = [], []
        for c in self.spec.cookies:
            (here if _host_matches(host, c.domain) else elsewhere).append(c)

        skipped = [{"name": c.name, "reason": "other_domain", "domain": c.domain} for c in elsewhere]
        http_only = [c for c in here if c.http_only]
        settable = [c for c in here if not c.http_only]
        skipped += [{"name": c.name, "reason": "http_only"} for c in http_only]

        verified: list[str] = []
        missing: list[str] = []
        if settable:
            res = self.c.call_json("evaluate_script", {
                "pageId": self.page_id,
                "function": cookies_js(settable),
                "waitForStableDom": False,
            }) or {}
            present = res.get("present") or []
            verified = [c.name for c in settable if c.name in present]
            missing = [c.name for c in settable if c.name not in present]
            report["visible_cookies"] = present

        storage_keys: list[str] = []
        for o in self.spec.origins:
            entries = o.get("localStorage") or []
            if not entries:
                continue
            if _origin(o.get("origin", "")) != origin:
                for e in entries:
                    skipped.append({"name": e.get("name"), "reason": "other_origin",
                                    "origin": o.get("origin")})
                continue
            res = self.c.call_json("evaluate_script", {
                "pageId": self.page_id,
                "function": storage_js(entries),
                "waitForStableDom": False,
            }) or {}
            storage_keys.extend(res.get("keys") or [])

        report.update({
            "applied": bool(verified) or bool(storage_keys),
            "verified": verified,
            "skipped": skipped,
            "missing": missing,
            "local_storage_keys": storage_keys,
            "http_only_skipped": [c.name for c in http_only],
        })
        if http_only:
            report["note"] = (
                "HttpOnly 쿠키는 페이지 JS 로 설정할 수 없다 — 이 쿠키가 세션의 핵심이면 "
                "--session-profile(프로필) 방식으로 실행해야 한다"
            )
        if missing:
            raise SessionError(
                "session_injection_failed",
                f"쿠키 {len(missing)}개가 브라우저에 자리잡지 않았다: {', '.join(missing)} "
                f"(SameSite=None+Secure 조합이 http 에서 거부되는 경우가 흔하다)",
            )
        if not verified and not storage_keys and not http_only and not elsewhere:
            raise SessionError("session_injection_failed", "주입할 쿠키·localStorage 가 비어 있다")
        return report

    def _goto(self, origin: str) -> None:
        url = origin + "/"
        self.guard.check_url(url, step="session_inject")
        self.c.call_ok("navigate_page", {"pageId": self.page_id, "url": url, "timeout": 15000})
