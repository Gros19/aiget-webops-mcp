# -*- coding: utf-8 -*-
"""일시 오류 재시도와 복구 가드.

무엇을 다시 돌리는가 (그리고 무엇은 안 돌리는가)
  다시 돌린다(일시적):
    · `timeout`      — 느린 로딩, 일시적 503
    · `tool_error`   — 브라우저·도구가 잠깐 실패
    · `http_error`   — 점검 페이지(502/503/504)
    · `session_injection_failed` — 첫 이동이 실패해 쿠키를 못 넣은 경우
  다시 돌리지 않는다(고치지 않으면 같은 결과):
    · `assertion_failed` — 업무 규칙·데이터가 다르다
    · `element_not_found` — 화면 구조·라벨이 바뀌었다
    · `policy_blocked`   — 가드가 막았다(의도된 차단)
  `login_required` 는 세션을 **다시 넣을 수 있을 때만** 한 번 더 시도한다
  (만료된 세션을 새로 주입하면 살아날 수 있다).

복구 절차(재시도 1회마다)
  1) 페이지 초기화 — 대화상자를 닫고 새 탭으로 갈아탄다(이전 시도의 DOM·상태를 물려받지 않는다).
  2) 실패가 `login_required` 이고 세션 정의가 있으면 세션을 다시 주입한다.
  3) 지수 백오프(기본 500ms → 2배, 상한 4s)로 기다린다. 대상 사이트에 부하를 주지 않는다.
"""
from __future__ import annotations

from dataclasses import dataclass

TRANSIENT_CODES = ("timeout", "tool_error", "http_error", "session_injection_failed")
NON_RETRYABLE_CODES = ("assertion_failed", "element_not_found", "policy_blocked")


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 1
    backoff_ms: int = 500
    max_backoff_ms: int = 4000
    retry_login: bool = True          # 세션 재주입으로 살릴 수 있는 login_required 만

    @property
    def enabled(self) -> bool:
        return self.max_attempts > 1

    def delay_ms(self, attempt: int) -> int:
        """attempt 는 방금 실패한 시도 번호(1부터). 500, 1000, 2000, 4000, 4000…"""
        if attempt <= 0:
            return 0
        return min(self.backoff_ms * (2 ** (attempt - 1)), self.max_backoff_ms)

    @staticmethod
    def transient(code: str) -> bool:
        return code in TRANSIENT_CODES

    def should_retry(self, codes: list[str], *, attempt: int, has_session: bool) -> tuple[bool, str]:
        """(재시도할지, 이유). 이유는 리포트에 그대로 남는다."""
        if attempt >= self.max_attempts:
            return False, "max_attempts"
        if not codes:
            return False, "no_failure"
        if "policy_blocked" in codes:
            return False, "policy_blocked"
        if "assertion_failed" in codes:
            return False, "assertion_failed"
        if "element_not_found" in codes:
            return False, "element_not_found"
        if "login_required" in codes:
            if self.retry_login and has_session:
                return True, "login_required+session_reinject"
            return False, "login_required(세션 없음)"
        if any(c in TRANSIENT_CODES for c in codes):
            return True, "transient"
        return False, "unknown_code"


def codes_of(failures: list[dict]) -> list[str]:
    seen: list[str] = []
    for f in failures or []:
        c = f.get("code")
        if c and c not in seen:
            seen.append(c)
    return seen
