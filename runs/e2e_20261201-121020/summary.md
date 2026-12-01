# E2E 실측 요약

- 실행: 2026-12-01 12:10:48
- 대상: http://127.0.0.1:8850
- 대표 시나리오 성공 **4/4** · 음성대조 분류 **4/4**
- 합계 러너 소요 **15,933ms** · MCP 호출 **93회** · 증빙 **7장 / 328,965B**

| 시나리오 | 결과 | wall(s) | runner(ms) | 단계 | MCP | 추출 | 증빙 | 실패 분류 |
|---|---|---:|---:|---:|---:|---|---:|---|
| `admin_order_lookup` | ✅ | 3.885 | 2,280 | 13 | 18 | orders:2 | 2 | - |
| `post_publish_verify` | ✅ | 3.773 | 2,526 | 14 | 22 | - | 2 | - |
| `table_to_json` | ✅ | 2.564 | 1,271 | 10 | 9 | sales:5, channels:5 | 1 | - |
| `public_page_check` | ✅ | 3.306 | 1,963 | 8 | 11 | - | 1 | - |
| `neg_index_button` | ❌ | 3.294 | 1,934 | 8 | 14 | orders:13 | 1 | assertion_failed |
| `neg_login_wall` | ❌ | 1.924 | 654 | 1 | 3 | - | 0 | login_required |
| `neg_slow_timeout` | ❌ | 2.607 | 1,364 | 2 | 4 | - | 0 | timeout |
| `neg_destructive_click` | ❌ | 2.033 | 811 | 3 | 6 | - | 0 | policy_blocked |
| `variant_slow_timeout_recovered` | ✅ | 4.344 | 3,130 | 3 | 6 | settle:3 | 0 | - |
