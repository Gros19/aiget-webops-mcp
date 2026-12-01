# 사용한 외부 소프트웨어 / 라이선스

| 구성 | 역할 | 라이선스 | 배포 형태 |
|---|---|---|---|
| [`chrome-devtools-mcp`](https://github.com/ChromeDevTools/chrome-devtools-mcp) 1.14.0 (ChromeDevTools, Google) | 브라우저를 MCP 도구 33개로 노출하는 서버. 이 러너가 stdio JSON-RPC 로 호출한다. | Apache-2.0 | **번들하지 않음** — `npm i chrome-devtools-mcp@1.14.0` 으로 설치해 경로만 지정한다(별도 프로세스). Apache-2.0 이므로 납품물에 함께 넣어도 되지만, 이 저장소는 설치 절차를 문서화하는 방식(별도 프로세스 실행)을 기본으로 한다. |
| Google Chrome for Testing / chrome-headless-shell 159.0.8154.6 | 실제 브라우저 실행 | Google Chrome 약관(Chromium BSD 계열) | 번들하지 않음 — 고객 장비의 Chrome 을 쓰거나 Playwright 캐시를 쓴다. |
| Python 3.12 표준 라이브러리 | 러너(이 저장소 코드) | 이 저장소 라이선스(Apache-2.0) | `webops/` 폴더 전체 |
| pytest 9.2.0 | 테스트 전용 | MIT | 개발 의존성(`requirements-dev.txt`), 납품물 실행에는 불필요 |

## Apache-2.0 준수 체크리스트

- [x] `LICENSE` 전문 포함 (Apache License 2.0)
- [x] `NOTICE` 에 chrome-devtools-mcp 저작권·출처 표기
- [x] 수정한 파일 표시: 이 저장소는 chrome-devtools-mcp 소스를 **수정·재배포하지 않는다**(별도 프로세스 호출). 따라서 "변경 파일 고지" 대상 없음.
- [x] 상표 고지: "Chrome", "Google" 은 Google LLC 의 상표다. 이 저장소는 Google 과 제휴·보증 관계가 없다.
- [x] 러너 코드는 Apache-2.0 으로 배포(고객이 사내 재배포·수정 가능)

## 텔레메트리 기본값

이 러너는 서버를 띄울 때 아래 플래그를 **항상** 붙인다.

```
--no-usage-statistics   # Google 사용 통계 전송 차단
--no-performance-crux   # 성능 트레이스 URL 의 CrUX 외부 전송 차단
--isolated              # 임시 프로필(종료 시 삭제)
```

고객 환경에서 외부로 나가는 것은 **대상 사이트 요청뿐**이다. 예외는 시나리오가 `performance_*` 도구를 쓰는 경우이며, 그때도 `--no-performance-crux` 가 붙어 있다.
