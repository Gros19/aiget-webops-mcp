# [음성대조] 위치(인덱스)로 버튼을 지목 — 실행 리포트

- 시나리오 ID: `neg_index_button`
- 실행 시각: 2026-12-01 12:10:35
- 대상: http://127.0.0.1:8850
- 결과: **실패** · 총 소요 **1,934ms** · 단계 8개 · MCP 호출 14회
- 최종 페이지: 주문 관리 · aiget 데모 — http://127.0.0.1:8850/admin/orders?layout=std

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:8850/admin/orders?layout=std | 294 | ✅ http://127.0.0.1:8850/admin/orders?layout=std · 주문 관리 · aiget 데모 |
| 2 | 문구 대기 | 주문 관리 | 166 | ✅ 문구 확인 |
| 3 | 입력 | textbox "주문번호" uid=1_16 | 262 | ✅ 입력 완료 (textbox "주문번호" ← 20261130) |
| 4 | 입력 | combobox "상태" uid=1_18 | 237 | ✅ 입력 완료 (combobox "상태" ← 배송중) |
| 5 | 클릭 | button "초기화" uid=1_25 | 375 | ✅ 클릭 완료 (button "초기화") |
| 6 | 스크린샷 | wrong_button | 62 | ✅ 증빙 저장 (wrong_button) |
| 7 | 표 추출 | #orders | 141 | ✅ 12행 추출 (#orders) |
| 8 | 판정 | rows_eq:orders | 0 | ❌ rows_eq 불만족 — 기대 1, 관측 12 |

## 2. 추출 결과

### `orders` — 12행 × 6열

| 주문번호 | 고객 | 상태 | 금액 | 일자 | 작업 |
|---|---|---|---|---|---|
| 20261130-0001 | 가온상회 | 배송중 | 31,000원 | 2026-11-30 | 삭제 |
| 20261130-0002 | 누리물산 | 결제완료 | 128,000원 | 2026-11-30 | 삭제 |
| 20261129-0007 | 다온테크 | 배송완료 | 8,500원 | 2026-11-29 | 삭제 |
| … (이하 9행 생략) | | | | | |

- 파일: `orders.csv` (UTF-8 BOM, Excel 호환) · `orders.json`

## 3. 판정

| 종류 | 대상 | 기대 | 관측 | 결과 |
|---|---|---|---|---|
| rows_eq | orders | 1 | 12 | ❌ |

## 4. 증빙(스크린샷)

| # | 라벨 | 파일 | 크기(B) | SHA-256 앞 16자 |
|---|---|---|---:|---|
| 1 | wrong_button | `evidence/01_wrong_button.png` | 88,076 | `1b8b4f54cf617f6f` |

## 5. 실패 · 차단

| 코드 | 단계 | 내용 |
|---|---|---|
| `assertion_failed` | 8 | 판정 불일치(값이 기대와 다름) — rows_eq 불만족 — 기대 1, 관측 12 |

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동 0.006s · initialize 1.052s · tools/list 0.013s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run recipes/negative/neg_index_button.json --base-url http://127.0.0.1:8850 --out runs/neg_index_button
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.