# 구조 변경 대조 실험 (역할+이름 vs 위치)

- 실행: 2026-12-01 15:39:04
- 대상: http://127.0.0.1:35655/admin/orders (layout=std|alt)

| 전략 | 레이아웃 | 결과 | 누른 요소 | 나온 행 수 | 요약 문구 | 실패 |
|---|---|---|---|---:|---|---|
| name | std | ✅ | button "조회" uid=1_30 | 1 | 총 1건 | - |
| index | std | ❌ | button "초기화" uid=1_31 | None | None | timeout |
| name | alt | ✅ | button "조회" uid=1_124 | 1 | 총 1건 | - |
| index | alt | ❌ | button "삭제" uid=1_42 | None | None | policy_blocked |

- 역할+이름 지목: **2/2 통과**
- 위치(인덱스) 지목: **0/2 통과**
