# [음성대조] 만료·위조 세션 쿠키로 보호 페이지 접근 — 실행 리포트

- 시나리오 ID: `neg_session_expired`
- 실행 시각: 2026-12-01 15:37:16
- 대상: http://127.0.0.1:38317
- 결과: **실패** · 총 소요 **1,003ms** · 단계 1개 · MCP 호출 5회
- 최종 페이지: 로그인 — http://127.0.0.1:38317/login?next=/admin/secure/orders
- 시도: 1회
- 세션: cookies (file) · 쿠키 1개 중 검증 1개 · HttpOnly 0개

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:38317/admin/secure/orders | 243 | ❌ 로그인 화면으로 이동했다: http://127.0.0.1:38317/login?next=/admin/secure/orders |

## 5. 실패 · 차단

| 코드 | 단계 | 내용 |
|---|---|---|
| `login_required` | 1 | 로그인 화면으로 이동(세션 없음·만료) — 로그인 화면으로 이동했다: http://127.0.0.1:38317/login?next=/admin/secure/orders |

## 5-2. 세션 주입 상세(값 제외)

| 쿠키 | domain | HttpOnly | 주입 |
|---|---|---|---|
| `aiget_demo_session` | 127.0.0.1 | 아니오 | 검증됨 |

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동(이 시나리오가 부담) 0.007s · initialize 1.046s · tools/list 0.017s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run recipes/neg_session_expired.json --base-url http://127.0.0.1:38317 --out runs/neg_session_expired
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.