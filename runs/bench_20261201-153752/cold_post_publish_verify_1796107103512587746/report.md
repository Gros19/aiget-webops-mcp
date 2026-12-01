# 글 발행 → 공개 URL HTTP 200 확인 — 실행 리포트

- 시나리오 ID: `post_publish_verify`
- 실행 시각: 2026-12-01 15:38:24
- 대상: http://127.0.0.1:35635
- 결과: **성공** · 총 소요 **2,556ms** · 단계 14개 · MCP 호출 22회
- 최종 페이지: aiget 웹 자동화 검증 글 — http://127.0.0.1:35635/blog/post-0003
- 시도: 1회

## 1. 단계 요약

| # | 동작 | 대상 | 소요(ms) | 결과 |
|---|---|---|---:|---|
| 1 | 이동 | http://127.0.0.1:35635/blog/new | 269 | ✅ http://127.0.0.1:35635/blog/new · 글쓰기 · aiget 데모 |
| 2 | 문구 대기 | 글쓰기 | 147 | ✅ 문구 확인 |
| 3 | 입력 | textbox "제목" uid=1_16 | 261 | ✅ 입력 완료 (textbox "제목" ← aiget 웹 자동화 검증 글) |
| 4 | 입력 | textbox "본문" uid=1_19 | 314 | ✅ 입력 완료 (textbox "본문" ← chrome-devtools-mcp 기반 발행·검증 자동화의 E2E 확인용 본문입니다.) |
| 5 | 클릭 | button "발행" uid=1_20 | 354 | ✅ 클릭 완료 (button "발행") |
| 6 | 문구 대기 | 발행 완료 | 131 | ✅ 문구 확인 |
| 7 | 링크 확인 |  | 106 | ✅ 링크 확보 http://127.0.0.1:35635/blog/post-0003 |
| 8 | 스크린샷 | published | 46 | ✅ 증빙 저장 (published) |
| 9 | HTTP 확인 | http://127.0.0.1:35635/blog/post-0003 | 19 | ✅ HTTP 200 · 19ms · 229B |
| 10 | 이동 | http://127.0.0.1:35635/blog/post-0003 | 237 | ✅ http://127.0.0.1:35635/blog/post-0003 · aiget 웹 자동화 검증 글 |
| 11 | 문구 대기 | aiget 웹 자동화 검증 글 | 126 | ✅ 문구 확인 |
| 12 | 텍스트 읽기 | h1 | 106 | ✅ post_heading = aiget 웹 자동화 검증 글 |
| 13 | 판정 | text_equals:post_heading | 0 | ✅ 판정 통과 (text_equals) |
| 14 | 스크린샷 | public_page | 38 | ✅ 증빙 저장 (public_page) |

## 3. 판정

| 종류 | 대상 | 기대 | 관측 | 결과 |
|---|---|---|---|---|
| text_equals | post_heading | aiget 웹 자동화 검증 글 | aiget 웹 자동화 검증 글 | ✅ |

## 4. 증빙(스크린샷)

| # | 라벨 | 파일 | 크기(B) | SHA-256 앞 16자 |
|---|---|---|---:|---|
| 1 | published | `evidence/01_published.png` | 34,272 | `7a5adbec8b9f6c43` |
| 2 | public_page | `evidence/02_public_page.png` | 31,011 | `47666022fc2cc05c` |

## 5. 실패 · 차단

없음.

## 6. 실행 환경

- chrome-devtools-mcp: `chrome_devtools` 1.14.0 (프로토콜 2025-06-18)
- 서버 기동(이 시나리오가 부담) 0.009s · initialize 1.064s · tools/list 0.012s
- viewport 1280x720 · 격리 프로필 True
- 허용 URL 패턴: `http://127.0.0.1:*/*`
- 파괴적 동작 허용: False

## 7. 재현 명령

```bash
python3 -m webops run recipes/post_publish_verify.json --base-url http://127.0.0.1:35635 --out runs/post_publish_verify
```

> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.