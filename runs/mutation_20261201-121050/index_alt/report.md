# 관리자 주문 조회 (위치 지목 대조군) — 실행 리포트

- 시나리오 ID: `admin_order_lookup_index`
- 실행 시각: 2026-12-01 12:11:06
- 대상: http://127.0.0.1:8851
- 결과: **실패** · 총 소요 **1,299ms** · 단계 5개 · MCP 호출 10회
- 최종 페이지: 주문 관리 · aiget 데모 — http://127.0.0.1:8851/admin/orders?layout=alt

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:8851/admin/orders?layout=alt | 270 | ✅ http://127.0.0.1:8851/admin/orders?layout=alt · 주문 관리 · aiget 데모 |
| 2 | 문구 대기 | 주문 관리 | 162 | ✅ 문구 확인 |
| 3 | 입력 | textbox "주문번호" uid=1_109 | 256 | ✅ 입력 완료 (textbox "주문번호" ← 20261130) |
| 4 | 입력 | combobox "상태" uid=1_111 | 249 | ✅ 입력 완료 (combobox "상태" ← 배송중) |
| 5 | 클릭 | button "삭제" uid=1_36 | 12 | ⛔ [destructive_action_blocked] '삭제' 가 포함된 요소는 기본 차단이다 (시나리오 confirmed=False, 러너 al |

## 5. 실패 · 차단

| 코드 | 단계 | 내용 |
|---|---|---|
| `policy_blocked` | 5 | 정책 차단(호스트 허용목록·파괴적 동작) — [destructive_action_blocked] '삭제' 가 포함된 요소는 기본 차단이다 (시나리오 confirmed=False, 러너 allow_destructive=False) (대상: button "삭제") |

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동 0.005s · initialize 0.966s · tools/list 0.011s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run /workspace/demos/aiget-webops-mcp/runs/mutation_20261201-121050/recipe_index_variant.json --base-url http://127.0.0.1:8851 --out runs/admin_order_lookup_index
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.