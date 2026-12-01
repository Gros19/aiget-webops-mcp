# 세션 준비(로그인 1회) — 프로필에 세션 저장 — 실행 리포트

- 시나리오 ID: `session_login`
- 실행 시각: 2026-12-01 15:37:19
- 대상: http://127.0.0.1:38317
- 결과: **성공** · 총 소요 **2,052ms** · 단계 9개 · MCP 호출 16회
- 최종 페이지: 주문 관리 · aiget 데모 — http://127.0.0.1:38317/admin/secure/orders
- 시도: 1회
- 세션: profile (profile) · 쿠키 0개 중 검증 0개 · HttpOnly 0개

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:38317/login?next=/admin/secure/orders | 313 | ✅ http://127.0.0.1:38317/login?next=/admin/secure/orders · 로그인 |
| 2 | 문구 대기 | 관리자 페이지는 로그인이 필요합니다 | 158 | ✅ 문구 확인 |
| 3 | 입력 | textbox "아이디" uid=1_6 | 260 | ✅ 입력 완료 (textbox "아이디" ← aiget-demo) |
| 4 | 입력 | textbox "비밀번호" uid=1_9 | 254 | ✅ 입력 완료 (textbox "비밀번호" ← ga-t_lc5oM0-Y1ZK) |
| 5 | 클릭 | button "로그인" uid=1_10 | 289 | ✅ 클릭 완료 (button "로그인") |
| 6 | 문구 대기 | 주문 관리 | 142 | ✅ 문구 확인 |
| 7 | 텍스트 읽기 | #session-user | 111 | ✅ who = 로그인 사용자: aiget-demo · 로그아웃 |
| 8 | 판정 | text_contains:who | 0 | ✅ 판정 통과 (text_contains) |
| 9 | 스크린샷 | logged_in | 56 | ✅ 증빙 저장 (logged_in) |

## 3. 판정

| 종류 | 대상 | 기대 | 관측 | 결과 |
|---|---|---|---|---|
| text_contains | who | 로그인 사용자 | 로그인 사용자: aiget-demo · 로그아웃 | ✅ |

## 4. 증빙(스크린샷)

| # | 라벨 | 파일 | 크기(B) | SHA-256 앞 16자 |
|---|---|---|---:|---|
| 1 | logged_in | `evidence/01_logged_in.png` | 85,739 | `9342e654f0384f79` |

## 5. 실패 · 차단

없음.

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동(이 시나리오가 부담) 0.008s · initialize 1.06s · tools/list 0.016s
- viewport 1280x720 · 격리 프로필 False
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run recipes/session_login.json --base-url http://127.0.0.1:38317 --out runs/session_login
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.