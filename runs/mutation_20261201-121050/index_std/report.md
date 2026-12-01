# 관리자 주문 조회 (위치 지목 대조군) — 실행 리포트

- 시나리오 ID: `admin_order_lookup_index`
- 실행 시각: 2026-12-01 12:10:54
- 대상: http://127.0.0.1:8851
- 결과: **실패** · 총 소요 **6,717ms** · 단계 6개 · MCP 호출 13회
- 최종 페이지: 주문 관리 · aiget 데모 — http://127.0.0.1:8851/admin/orders?layout=std

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:8851/admin/orders?layout=std | 269 | ✅ http://127.0.0.1:8851/admin/orders?layout=std · 주문 관리 · aiget 데모 |
| 2 | 문구 대기 | 주문 관리 | 180 | ✅ 문구 확인 |
| 3 | 입력 | textbox "주문번호" uid=1_16 | 274 | ✅ 입력 완료 (textbox "주문번호" ← 20261130) |
| 4 | 입력 | combobox "상태" uid=1_18 | 247 | ✅ 입력 완료 (combobox "상태" ← 배송중) |
| 5 | 클릭 | button "초기화" uid=1_25 | 371 | ✅ 클릭 완료 (button "초기화") |
| 6 | 문구 대기 | 총 1건 | 5006 | ❌ wait_for: Error: Timed out after waiting 5000ms. Text matching is case-sensitive |

## 5. 실패 · 차단

| 코드 | 단계 | 내용 |
|---|---|---|
| `timeout` | 6 | 제한 시간 초과(느린 화면·로딩 지연) — wait_for: Error: Timed out after waiting 5000ms. Text matching is case-sensitive. DOM text must preserve spaces and newlines, whereas snapshot text may normalize whitespace. Try a shorter distinctive substring. |

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동 0.006s · initialize 0.969s · tools/list 0.015s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run /workspace/demos/aiget-webops-mcp/runs/mutation_20261201-121050/recipe_index_variant.json --base-url http://127.0.0.1:8851 --out runs/admin_order_lookup_index
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.