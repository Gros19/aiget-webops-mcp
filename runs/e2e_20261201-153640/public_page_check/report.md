# 공개 테스트 페이지에서 폼 입력·HTTP 확인 — 실행 리포트

- 시나리오 ID: `public_page_check`
- 실행 시각: 2026-12-01 15:36:52
- 대상: https://httpbin.org
- 결과: **성공** · 총 소요 **2,110ms** · 단계 8개 · MCP 호출 11회
- 최종 페이지:  — https://httpbin.org/forms/post
- 시도: 1회

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | https://httpbin.org/forms/post | 647 | ✅ https://httpbin.org/forms/post ·  |
| 2 | 문구 대기 | Customer name | 189 | ✅ 문구 확인 |
| 3 | 입력 | textbox "Customer name:" uid=1_3 | 265 | ✅ 입력 완료 (textbox "Customer name:" ← aiget-check) |
| 4 | 입력 | textbox "Telephone:" uid=1_5 | 265 | ✅ 입력 완료 (textbox "Telephone:" ← 010-0000-0000) |
| 5 | 스크린샷 | form_filled | 43 | ✅ 증빙 저장 (form_filled) |
| 6 | 텍스트 읽기 | body | 109 | ✅ body = Customer name: Telephone: E-mail address: Pizza Size Small Medium Large P |
| 7 | 판정 | text_contains:body | 0 | ✅ 판정 통과 (text_contains) |
| 8 | HTTP 확인 | https://httpbin.org/status/200 | 227 | ✅ HTTP 200 · 227ms · 0B |

## 3. 판정

| 종류 | 대상 | 기대 | 관측 | 결과 |
|---|---|---|---|---|
| text_contains | body | Customer name | Customer name: Telephone: E-mail address: Pizza Size Smal… | ✅ |

## 4. 증빙(스크린샷)

| # | 라벨 | 파일 | 크기(B) | SHA-256 앞 16자 |
|---|---|---|---:|---|
| 1 | form_filled | `evidence/01_form_filled.png` | 40,667 | `a7c922fce4e2be04` |

## 5. 실패 · 차단

없음.

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동(이 시나리오가 부담) 0.007s · initialize 1.067s · tools/list 0.012s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `https://httpbin.org:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run recipes/public_page_check.json --base-url https://httpbin.org --out runs/public_page_check
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.