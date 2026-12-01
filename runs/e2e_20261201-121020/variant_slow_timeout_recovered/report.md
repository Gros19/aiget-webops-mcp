# [음성대조] 지연 페이지 + 짧은 대기 (변형) — 실행 리포트

- 시나리오 ID: `variant_slow_timeout_recovered`
- 실행 시각: 2026-12-01 12:10:44
- 대상: http://127.0.0.1:8850
- 결과: **성공** · 총 소요 **3,130ms** · 단계 3개 · MCP 호출 6회
- 최종 페이지: 지연 페이지 — http://127.0.0.1:8850/slow?delay=2500

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:8850/slow?delay=2500 | 259 | ✅ http://127.0.0.1:8850/slow?delay=2500 · 지연 페이지 |
| 2 | 문구 대기 | 집계 완료 | 2396 | ✅ 문구 확인 |
| 3 | 표 추출 | #settle | 131 | ✅ 2행 추출 (#settle) |

## 2. 추출 결과

### `settle` — 2행 × 2열

| 구분 | 건수 |
|---|---|
| 정상 | 128 |
| 보류 | 4 |

- 파일: `settle.csv` (UTF-8 BOM, Excel 호환) · `settle.json`

## 5. 실패 · 차단

없음.

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동 0.006s · initialize 0.912s · tools/list 0.012s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run /workspace/demos/aiget-webops-mcp/runs/e2e_20261201-121020/recipes/variant_slow_timeout_recovered.json --base-url http://127.0.0.1:8850 --out runs/variant_slow_timeout_recovered
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.