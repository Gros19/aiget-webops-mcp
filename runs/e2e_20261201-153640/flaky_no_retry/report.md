# 일시 오류(503) 페이지 — 재시도로 복구 — 실행 리포트

- 시나리오 ID: `flaky_settle_retry`
- 실행 시각: 2026-12-01 15:37:26
- 대상: http://127.0.0.1:38317
- 결과: **실패** · 총 소요 **2,735ms** · 단계 2개 · MCP 호출 4회
- 최종 페이지: 일시 오류 — http://127.0.0.1:38317/flaky?key=no-retry&fail=1
- 시도: 1회

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:38317/flaky?key=no-retry&fail=1 | 269 | ✅ http://127.0.0.1:38317/flaky?key=no-retry&fail=1 · 일시 오류 |
| 2 | 문구 대기 | 집계 완료 | 2007 | ❌ wait_for: Error: Timed out after waiting 2000ms. Text matching is case-sensitive |

## 5. 실패 · 차단

| 코드 | 단계 | 내용 |
|---|---|---|
| `timeout` | 2 | 제한 시간 초과(느린 화면·로딩 지연) — wait_for: Error: Timed out after waiting 2000ms. Text matching is case-sensitive. DOM text must preserve spaces and newlines, whereas snapshot text may normalize whitespace. Try a shorter distinctive substring. |

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동(이 시나리오가 부담) 0.008s · initialize 1.184s · tools/list 0.013s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run recipes/flaky_settle_retry.json --base-url http://127.0.0.1:38317 --out runs/flaky_settle_retry
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.