# 일시 오류(503) 페이지 — 재시도로 복구 — 실행 리포트

- 시나리오 ID: `flaky_settle_retry`
- 실행 시각: 2026-12-01 15:37:33
- 대상: http://127.0.0.1:38317
- 결과: **성공** · 총 소요 **553ms** · 단계 6개 · MCP 호출 7회
- 최종 페이지: 정산 집계 — http://127.0.0.1:38317/flaky?key=retry&fail=1
- 시도: 2회 · **재시도로 복구**

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:38317/flaky?key=retry&fail=1 | 237 | ✅ http://127.0.0.1:38317/flaky?key=retry&fail=1 · 정산 집계 |
| 2 | 문구 대기 | 집계 완료 | 132 | ✅ 문구 확인 |
| 3 | 표 추출 | #settle | 130 | ✅ 2행 추출 (#settle) |
| 4 | 판정 | rows_eq:settle | 0 | ✅ 판정 통과 (rows_eq) |
| 5 | 판정 | field_any_eq:settle.건수 | 0 | ✅ 판정 통과 (field_any_eq) |
| 6 | 스크린샷 | settled | 51 | ✅ 증빙 저장 (settled) |

## 2. 추출 결과

### `settle` — 2행 × 2열

| 구분 | 건수 |
|---|---|
| 정상 | 128 |
| 보류 | 4 |

- 파일: `settle.csv` (UTF-8 BOM, Excel 호환) · `settle.json`

## 3. 판정

| 종류 | 대상 | 기대 | 관측 | 결과 |
|---|---|---|---|---|
| rows_eq | settle | 2 | 2 | ✅ |
| field_any_eq | settle.건수 | 128 | ['128', '4'] | ✅ |

## 4. 증빙(스크린샷)

| # | 라벨 | 파일 | 크기(B) | SHA-256 앞 16자 |
|---|---|---|---:|---|
| 1 | settled | `evidence/a2-01_settled.png` | 24,575 | `3b96c759ab287a3e` |

## 5. 실패 · 차단

없음.

## 5-1. 재시도 기록

| 시도 | 결과 | 소요(ms) | 단계 성공/전체 | 실패 분류 | 다음 동작 |
|---|---|---:|---|---|---|
| 1 | ❌ | 2,630 | 1/2 | timeout | 재시도(transient) · 400ms 후 |
| 2 | ✅ | 553 | 6/6 | - | - |

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동(이 시나리오가 부담) 0.006s · initialize 0.966s · tools/list 0.012s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run recipes/flaky_settle_retry.json --base-url http://127.0.0.1:38317 --out runs/flaky_settle_retry
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.