# 로그인 세션 주입 후 관리자 주문 조회 → CSV — 실행 리포트

- 시나리오 ID: `session_admin_lookup`
- 실행 시각: 2026-12-01 15:37:12
- 대상: http://127.0.0.1:38317
- 결과: **성공** · 총 소요 **2,487ms** · 단계 13개 · MCP 호출 20회
- 최종 페이지: 주문 관리 · aiget 데모 — http://127.0.0.1:38317/admin/secure/orders
- 시도: 1회
- 세션: cookies (file) · 쿠키 2개 중 검증 1개 · HttpOnly 1개

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:38317/admin/secure/orders | 242 | ✅ http://127.0.0.1:38317/admin/secure/orders · 주문 관리 · aiget 데모 |
| 2 | 문구 대기 | 주문 관리 | 163 | ✅ 문구 확인 |
| 3 | 텍스트 읽기 | #session-user | 105 | ✅ who = 로그인 사용자: aiget-demo · 로그아웃 |
| 4 | 입력 | textbox "주문번호" uid=1_26 | 275 | ✅ 입력 완료 (textbox "주문번호" ← 20261130) |
| 5 | 입력 | combobox "상태" uid=1_28 | 244 | ✅ 입력 완료 (combobox "상태" ← 배송중) |
| 6 | 클릭 | button "조회" uid=1_34 | 374 | ✅ 클릭 완료 (button "조회") |
| 7 | 문구 대기 | 총 1건 | 124 | ✅ 문구 확인 |
| 8 | 텍스트 읽기 | #summary | 105 | ✅ summary = 총 1건 |
| 9 | 표 추출 | #orders | 134 | ✅ 1행 추출 (#orders) |
| 10 | 판정 | rows_eq:orders | 0 | ✅ 판정 통과 (rows_eq) |
| 11 | 판정 | field_all_eq:orders.상태 | 0 | ✅ 판정 통과 (field_all_eq) |
| 12 | 판정 | text_contains:who | 0 | ✅ 판정 통과 (text_contains) |
| 13 | 스크린샷 | secure_orders (full_page) | 72 | ✅ 증빙 저장 (secure_orders) |

## 2. 추출 결과

### `orders` — 1행 × 6열

| 주문번호 | 고객 | 상태 | 금액 | 일자 | 작업 |
|---|---|---|---|---|---|
| 20261130-0001 | 가온상회 | 배송중 | 31,000원 | 2026-11-30 | 삭제 |

- 파일: `orders.csv` (UTF-8 BOM, Excel 호환) · `orders.json`

## 3. 판정

| 종류 | 대상 | 기대 | 관측 | 결과 |
|---|---|---|---|---|
| rows_eq | orders | 1 | 1 | ✅ |
| field_all_eq | orders.상태 | 배송중 | ['배송중'] | ✅ |
| text_contains | who | 로그인 사용자 | 로그인 사용자: aiget-demo · 로그아웃 | ✅ |

## 4. 증빙(스크린샷)

| # | 라벨 | 파일 | 크기(B) | SHA-256 앞 16자 |
|---|---|---|---:|---|
| 1 | secure_orders | `evidence/01_secure_orders.png` | 45,867 | `3d95c38abae317c8` |

## 5. 실패 · 차단

없음.

## 5-2. 세션 주입 상세(값 제외)

| 쿠키 | domain | HttpOnly | 주입 |
|---|---|---|---|
| `aiget_demo_session` | 127.0.0.1 | 아니오 | 검증됨 |
| `aiget_demo_rt` | 127.0.0.1 | 예 | http_only |

> HttpOnly 쿠키는 페이지 JS 로 설정할 수 없다 — 이 쿠키가 세션의 핵심이면 --session-profile(프로필) 방식으로 실행해야 한다

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동(이 시나리오가 부담) 0.007s · initialize 0.996s · tools/list 0.015s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run recipes/session_admin_lookup.json --base-url http://127.0.0.1:38317 --out runs/session_admin_lookup
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.