# E2E 실측 요약

- 실행: 2026-12-01 15:37:34
- 대상: http://127.0.0.1:38317
- 대표 **4/4** · 음성대조 **4/4** · 세션 **5/5** · 재시도 **2/2**
- 러너 소요 합계 **28,466ms** · MCP **168회** · 증빙 **11장 / 537,485B**

| 사례 | 묶음 | 결과 | wall(s) | runner(ms) | 단계 | MCP | 시도 | 실패 분류 | 판정 |
|---|---|---|---:|---:|---:|---:|---:|---|---|
| `admin_order_lookup` | 대표 | ✅ | 4.035 | 2,308 | 13 | 18 | 1 | - | 일치 |
| `post_publish_verify` | 대표 | ✅ | 4.009 | 2,631 | 14 | 22 | 1 | - | 일치 |
| `table_to_json` | 대표 | ✅ | 2.709 | 1,348 | 10 | 9 | 1 | - | 일치 |
| `public_page_check` | 대표 | ✅ | 3.584 | 2,110 | 8 | 11 | 1 | - | 일치 |
| `neg_index_button` | 음성대조 | ❌ | 3.185 | 1,902 | 8 | 14 | 1 | assertion_failed | 일치 |
| `neg_login_wall` | 음성대조 | ❌ | 2.062 | 754 | 1 | 3 | 1 | login_required | 일치 |
| `neg_slow_timeout` | 음성대조 | ❌ | 2.557 | 1,316 | 2 | 4 | 1 | timeout | 일치 |
| `neg_destructive_click` | 음성대조 | ❌ | 2.296 | 899 | 3 | 6 | 1 | policy_blocked | 일치 |
| `variant_slow_timeout_recovered` | 변형 | ✅ | 4.554 | 3,201 | 3 | 6 | 1 | - | 일치 |
| `session_none` | 세션 | ❌ | 1.932 | 683 | 1 | 3 | 1 | login_required | 일치 |
| `session_cookie_inject` | 세션 | ✅ | 3.778 | 2,487 | 13 | 20 | 1 | - | 일치 |
| `session_expired` | 세션 | ❌ | 2.387 | 1,003 | 1 | 5 | 1 | login_required | 일치 |
| `session_profile_seed` | 세션 | ✅ | 3.423 | 2,052 | 9 | 16 | 1 | - | 일치 |
| `session_profile_reuse` | 세션 | ✅ | 3.827 | 2,484 | 13 | 20 | 1 | - | 일치 |
| `flaky_no_retry` | 재시도 | ❌ | 4.161 | 2,735 | 2 | 4 | 1 | timeout | 일치 |
| `flaky_retry` | 재시도 | ✅ | 5.028 | 553 | 6 | 7 | 2 | - | 일치 |
