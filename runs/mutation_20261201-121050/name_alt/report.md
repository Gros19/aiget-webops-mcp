# 관리자 주문 조회 → CSV — 실행 리포트

- 시나리오 ID: `admin_order_lookup`
- 실행 시각: 2026-12-01 12:11:03
- 대상: http://127.0.0.1:8851
- 결과: **성공** · 총 소요 **2,146ms** · 단계 13개 · MCP 호출 18회
- 최종 페이지: 주문 관리 · aiget 데모 — http://127.0.0.1:8851/admin/orders?layout=alt

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:8851/admin/orders?layout=alt | 268 | ✅ http://127.0.0.1:8851/admin/orders?layout=alt · 주문 관리 · aiget 데모 |
| 2 | 문구 대기 | 주문 관리 | 157 | ✅ 문구 확인 |
| 3 | 입력 | textbox "주문번호" uid=1_109 | 255 | ✅ 입력 완료 (textbox "주문번호" ← 20261130) |
| 4 | 입력 | combobox "상태" uid=1_111 | 251 | ✅ 입력 완료 (combobox "상태" ← 배송중) |
| 5 | 클릭 | button "조회" uid=1_118 | 389 | ✅ 클릭 완료 (button "조회") |
| 6 | 문구 대기 | 총 1건 | 121 | ✅ 문구 확인 |
| 7 | 텍스트 읽기 | #summary | 105 | ✅ summary = 총 1건 |
| 8 | 스크린샷 | after_search | 40 | ✅ 증빙 저장 (after_search) |
| 9 | 표 추출 | #orders | 134 | ✅ 1행 추출 (#orders) |
| 10 | 판정 | rows_eq:orders | 0 | ✅ 판정 통과 (rows_eq) |
| 11 | 판정 | field_all_eq:orders.상태 | 0 | ✅ 판정 통과 (field_all_eq) |
| 12 | 판정 | text_contains:summary | 0 | ✅ 판정 통과 (text_contains) |
| 13 | 스크린샷 | final (full_page) | 62 | ✅ 증빙 저장 (final) |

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
| text_contains | summary | 총 1건 | 총 1건 | ✅ |

## 4. 증빙(스크린샷)

| # | 라벨 | 파일 | 크기(B) | SHA-256 앞 16자 |
|---|---|---|---:|---|
| 1 | after_search | `evidence/01_after_search.png` | 37,507 | `62174ac5c7c97c89` |
| 2 | final | `evidence/02_final.png` | 37,507 | `62174ac5c7c97c89` |

## 5. 실패 · 차단

없음.

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동 0.006s · initialize 1.154s · tools/list 0.011s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run /workspace/demos/aiget-webops-mcp/recipes/admin_order_lookup.json --base-url http://127.0.0.1:8851 --out runs/admin_order_lookup
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.