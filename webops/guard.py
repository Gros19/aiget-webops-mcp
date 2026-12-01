# -*- coding: utf-8 -*-
"""시나리오 실행 전·중에 거는 안전장치.

납품형 자동화에서 사고는 대개 두 종류다.
  1. 자동화가 **고객이 아닌 사이트**로 나가거나, 로그인된 다른 업무 화면을 건드린다.
  2. 자동화가 **되돌릴 수 없는 버튼**(삭제·결제·발송)을 누른다.

이 모듈은 그 둘을 시나리오 수준에서 막는다. 기본값은 '차단'이고, 시나리오가
`"confirmed": true` 로 명시하고 러너가 `--allow-destructive` 로 실행할 때만 통과한다.
"""
from __future__ import annotations

from urllib.parse import urlparse

DESTRUCTIVE_WORDS = (
    "삭제", "제거", "결제", "송금", "이체", "발주", "주문취소", "취소하기", "탈퇴",
    "해지", "전송", "발송", "확정", "승인", "삭제하기",
    "delete", "remove", "pay", "purchase", "checkout", "unsubscribe", "submit payment",
)


class PolicyViolation(RuntimeError):
    """시나리오가 정책(호스트 허용목록·파괴적 동작)을 어겼다."""


class Guard:
    def __init__(
        self,
        allowed_hosts: list[str] | None = None,
        *,
        allow_file: bool = False,
        allow_destructive: bool = False,
        blocked_path_fragments: list[str] | None = None,
    ):
        self.allowed_hosts = [h.lower() for h in (allowed_hosts or [])]
        self.allow_file = allow_file
        self.allow_destructive = allow_destructive
        self.blocked_path_fragments = blocked_path_fragments or []
        self.violations: list[dict] = []

    # -------------------------------------------------------------- URL
    def check_url(self, url: str, *, step: str = "") -> None:
        scheme = urlparse(url).scheme.lower()
        if scheme in ("file", "data", "javascript"):
            if not self.allow_file:
                self._reject("url_scheme_blocked", url, step,
                             f"{scheme}: 스킴은 시나리오에서 허용되지 않았다")
            return
        host = (urlparse(url).hostname or "").lower()
        if self.allowed_hosts and host not in self.allowed_hosts:
            self._reject("url_host_not_allowed", url, step,
                         f"host '{host}' 가 allow_hosts {self.allowed_hosts} 에 없다")
        path = urlparse(url).path or "/"
        for frag in self.blocked_path_fragments:
            if frag and frag in path:
                self._reject("url_path_blocked", url, step, f"path 에 '{frag}' 가 포함됐다")

    def check_navigation_result(self, url: str, *, step: str = "") -> None:
        """이동·클릭 뒤 실제 location 을 다시 검사한다(리다이렉트 우회 차단)."""
        self.check_url(url, step=step)

    # ----------------------------------------------------------- 동작
    def check_action(self, action: str, node_label: str, *, confirmed: bool, step: str = "") -> None:
        if action not in ("click", "press"):
            return
        lowered = node_label.lower()
        hit = next((w for w in DESTRUCTIVE_WORDS if w in lowered), None)
        if hit and not (confirmed and self.allow_destructive):
            self._reject(
                "destructive_action_blocked", node_label, step,
                f"'{hit}' 가 포함된 요소는 기본 차단이다 "
                f"(시나리오 confirmed={confirmed}, 러너 allow_destructive={self.allow_destructive})",
            )

    def _reject(self, code: str, subject: str, step: str, detail: str) -> None:
        self.violations.append({"code": code, "subject": subject, "step": step, "detail": detail})
        raise PolicyViolation(f"[{code}] {detail} (대상: {subject})")


def is_login_wall(url: str, body_text: str) -> bool:
    """로그인 화면으로 튕겼는지 판정(실패 분류 'login_required' 근거)."""
    u = url.lower()
    if any(k in u for k in ("/login", "/signin", "/sign-in", "/auth/", "sso")):
        return True
    t = body_text.replace(" ", "")
    return ("비밀번호" in body_text or "password" in body_text.lower()) and (
        "로그인" in t or "login" in t.lower() or "sign in" in t.lower()
    )
