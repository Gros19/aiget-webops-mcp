# 리포트 페이지 표 2개 → JSON/CSV — 실행 리포트

- 시나리오 ID: `table_to_json`
- 실행 시각: 2026-12-01 15:37:57
- 대상: http://127.0.0.1:35635
- 결과: **성공** · 총 소요 **1,235ms** · 단계 10개 · MCP 호출 9회
- 최종 페이지: 리포트 · aiget 데모 — http://127.0.0.1:35635/report
- 시도: 1회

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:35635/report | 261 | ✅ http://127.0.0.1:35635/report · 리포트 · aiget 데모 |
| 2 | 문구 대기 | 월간 리포트 | 150 | ✅ 문구 확인 |
| 3 | 표 추출 | #sales | 133 | ✅ 4행 추출 (#sales) |
| 4 | 표 추출 | #channels | 130 | ✅ 4행 추출 (#channels) |
| 5 | 판정 | rows_eq:sales | 0 | ✅ 판정 통과 (rows_eq) |
| 6 | 판정 | rows_eq:channels | 0 | ✅ 판정 통과 (rows_eq) |
| 7 | 판정 | field_any_eq:sales.월 | 0 | ✅ 판정 통과 (field_any_eq) |
| 8 | 텍스트 읽기 | #note | 106 | ✅ note = 집계 기준: 2026-11-30 마감, 부가세 제외 |
| 9 | 판정 | text_contains:note | 0 | ✅ 판정 통과 (text_contains) |
| 10 | 스크린샷 | report (full_page) | 53 | ✅ 증빙 저장 (report) |

## 2. 추출 결과

### `sales` — 4행 × 3열

| 월 | 매출 | 주문수 |
|---|---|---|
| 2026-08 | 4,120,000원 | 318 |
| 2026-09 | 5,230,000원 | 402 |
| 2026-10 | 4,860,000원 | 377 |
| … (이하 1행 생략) | | |

- 파일: `sales.csv` (UTF-8 BOM, Excel 호환) · `sales.json`

### `channels` — 4행 × 3열

| 채널 | 전환율 | 매출 |
|---|---|---|
| 검색 | 41.5% | 2,610,000원 |
| 직접 | 23.8% | 1,502,000원 |
| SNS | 19.3% | 1,218,000원 |
| … (이하 1행 생략) | | |

- 파일: `channels.csv` (UTF-8 BOM, Excel 호환) · `channels.json`

## 3. 판정

| 종류 | 대상 | 기대 | 관측 | 결과 |
|---|---|---|---|---|
| rows_eq | sales | 4 | 4 | ✅ |
| rows_eq | channels | 4 | 4 | ✅ |
| field_any_eq | sales.월 | 2026-11 | ['2026-08', '2026-09', '2026-10', '2026-11'] | ✅ |
| text_contains | note | 부가세 제외 | 집계 기준: 2026-11-30 마감, 부가세 제외 | ✅ |

## 4. 증빙(스크린샷)

| # | 라벨 | 파일 | 크기(B) | SHA-256 앞 16자 |
|---|---|---|---:|---|
| 1 | report | `evidence/01_report.png` | 54,877 | `02d3b53764e364cb` |

## 5. 실패 · 차단

없음.

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동(이 시나리오가 부담) 0.007s · initialize 1.055s · tools/list 0.013s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run recipes/table_to_json.json --base-url http://127.0.0.1:35635 --out runs/table_to_json
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.