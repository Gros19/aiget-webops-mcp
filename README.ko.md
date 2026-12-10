# aiget-webops-mcp — chrome-devtools-mcp 기반 웹 자동화 러너

> English README: [README.md](README.md)

[![tests](https://github.com/Gros19/aiget-webops-mcp/actions/workflows/tests.yml/badge.svg)](https://github.com/Gros19/aiget-webops-mcp/actions/workflows/tests.yml)
Apache-2.0 · Python 표준 라이브러리만 · `pytest` 85 passed

> 공개 저장소: **https://github.com/Gros19/aiget-webops-mcp**

관리자 페이지에서 매일 손으로 하던 **조회 → 표 복사 → 발행 → 링크 확인**을, 시나리오 파일(JSON) 하나로
반복 실행하고 **결과·증빙·실패 분류**를 남기는 CLI 입니다. 브라우저 엔진은 Chrome DevTools 팀의
공식 MCP 서버 [`chrome-devtools-mcp`](https://github.com/ChromeDevTools/chrome-devtools-mcp) (Apache-2.0)를
그대로 쓰고, 이 저장소는 그 위의 **업무 계층**(지목·판정·증빙·가드·리포트)만 제공합니다.

- 코드 의존성: **Python 표준 라이브러리만** (설치 `pip install` 없음)
- 브라우저 제어: `chrome-devtools-mcp` 1.14.0 (별도 프로세스, stdio JSON-RPC)
- 라이선스: Apache-2.0 (`LICENSE`·`NOTICE`·`THIRD_PARTY.md`)

---

## 1. 한눈에 (실측 요약)

| 항목 | 값 | 근거 |
|---|---|---|
| 시나리오 | **대표 4종 + 세션 2종 + 재시도 1종 + 음성대조 6종 + 변형 1종** | `recipes/` |
| E2E 결과 | 대표 **4/4 성공**, 음성대조 **4/4 정상 분류** | `runs/e2e_20261201-121020/summary.md` |
| 시나리오 1회 소요(러너 기준) | **1,271 ~ 2,526ms** | 같은 실행 |
| 그중 서버 기동(고정비) | **약 1.0 ~ 1.3초** (initialize) — `--reuse-server` 로 두 번째부터 0ms | `result.json` → `mcp.server_startup` |
| 로그인 세션 주입 | **5/5** (미주입 차단 · 쿠키 주입 성공 · 만료 거부 · 프로필 시드 · 프로필 재사용) | `docs/실측리포트_2026-12-01.md` 3절 |
| 프로세스 재사용 절감 | 시나리오 1건당 약 **1.0초** (cold 3건 10.1s → warm 7.1s) | 같은 문서 4절 |
| 재시도·복구 | 재시도 없음 → `timeout`, `--retry 2` → **2번째 시도에서 성공** | 같은 문서 5절 |
| 명령 전체 wall time | 2.56 ~ 3.89초 (Python 기동 포함) | `summary.json` |
| MCP 호출 | 시나리오당 9 ~ 22회 | `summary.json` |
| 증빙 스크린샷 | 7장 / 328,965B (SHA-256 기록) | `runs/e2e_…/evidence/` |
| 단위 테스트 | **85 passed** (`pytest`) | `python3 -m pytest tests -q` |
| 구조 변경 대조 | 역할+이름 지목 **2/2**, 위치 지목 **0/2** | `runs/mutation_20261201-121050/summary.md` |
| 실측 장비 | Linux 2 vCPU (Xeon 8488C) · GPU 없음 · chrome-headless-shell 159 · viewport 1280×720 | — |

> 위 숫자는 2026-12-01 이 장비에서 **실제로 돌린 1회 값**입니다. 네트워크·장비·페이지 상태에 따라 달라집니다.
> 원본: `runs/e2e_*/summary.json`, `runs/bench_*/summary.json`, `runs/mutation_*/summary.json`

---

## 2. 왜 이렇게 만들었나 (실측으로 확인한 3가지)

### ① 요소 지목은 '위치'가 아니라 '역할+이름'으로

같은 페이지를 두 레이아웃(`std`: 조회→초기화 순서·폼이 표 위 / `alt`: 순서 반전·표가 폼 위)으로 제공하고,
같은 목표를 두 전략으로 지목해 비교했습니다.

| 전략 | std | alt | 통과 |
|---|---|---|---|
| `button "조회"` (역할+이름) | ✅ 1행 | ✅ 1행 | **2/2** |
| `button index=1` (위치) | ❌ `초기화`를 눌러 12행 | ❌ `삭제`를 눌러 **가드가 차단** | **0/2** |

위치로 지목한 경우 `alt` 레이아웃에서는 **삭제 버튼**을 눌렀습니다(가드가 막아 사고는 없음).
증빙: `runs/mutation_20261201-121050/`, `runs/e2e_20261201-121020/neg_index_button/evidence/01_wrong_button.png`

### ② 표는 접근성 트리가 아니라 DOM에서 긁는다

`take_snapshot`(접근성 트리)에는 `table`/`row`/`cell` 역할이 나오지 않고 셀 텍스트가 평탄하게 나열됐습니다
(데모 `/admin/orders`, `/report` 모두). 그래서 **누르고 입력하는 요소는 트리에서**, **표 데이터는
`evaluate_script`로 DOM에서** 꺼냅니다. 실제로 `/report` 두 표에서 각 5행(헤더 포함)이 정확히 나왔습니다.

### ③ 대기는 '짧게'가 아니라 '페이지에 맞게'

결과 요소가 2.5초 뒤에 나오는 페이지에서 대기를 700ms 로 주면 `timeout`, 8000ms 로 주면 성공했습니다.
같은 시나리오·같은 코드입니다(`neg_slow_timeout` → `variant_slow_timeout_recovered`).
**대기 실패는 코드 버그가 아니라 설정 문제**라는 것을 리포트가 구분해 보여줍니다.

### ④ 세션은 '주입'하고, 실패는 '복구'한다

로그인해야 열리는 관리자 페이지를 대상으로 세 가지 주입 경로를 실측했습니다.

| 경로 | 지정 | HttpOnly 쿠키 | 실측 결과 |
|---|---|---|---|
| 쿠키 JSON | `--session-file` | ❌ | 세션 쿠키 주입 → 조회·추출·판정 **성공**(2,487ms) |
| storage_state | `--session-file` (Playwright 형식) | ❌ | localStorage 까지 주입 |
| Chrome 프로필 | `--session-profile` | ✅ | 로그인 1회 후 **새 프로세스가 자격증명 없이 성공**(2,484ms) |

- 세션 없이 열면 `login_required` 로 **멈춥니다**(683ms). 위조·만료 토큰도 주입은 되지만 서버가 거부해 같은 분류입니다.
- 비밀값은 시나리오·코드에 넣지 않습니다. 계정은 `WEBOPS_VARS`(환경변수 JSON), 세션은 파일·프로필 경로로만 받고, 결과 JSON·리포트에는 쿠키 **이름과 개수만** 남깁니다. 저장소 안 경로의 세션 파일은 거부합니다(`session_in_repo`).
- 일시 오류(503 등)는 `--retry` 로 복구합니다. 재시도 전에 페이지를 새 탭으로 갈아타 이전 상태를 버리고, 세션 정의가 있으면 `login_required` 도 재주입 후 한 번 더 시도합니다. `assertion_failed`·`element_not_found`·`policy_blocked` 는 다시 돌려도 같으므로 즉시 멈춥니다.

---

## 3. 설치

```bash
# 1) MCP 서버 (이 저장소 폴더에서)
npm i chrome-devtools-mcp@1.14.0

# 2) 브라우저: 시스템 Chrome 이 있으면 자동 탐색. 없으면 Playwright 캐시를 쓴다.
#    리눅스 컨테이너에서 전체 Chromium 이 안 뜨면 chrome-headless-shell + LD_LIBRARY_PATH 로 우회.

# 3) 환경 점검
python3 -m webops doctor
```

`doctor` 출력 예(이 장비, 2026-12-03 실측):

```
aiget-webops 0.2.0 · linux 3.12.16
  OK  node             /workspace/.tools/node/bin/node
  OK  mcp_server       /workspace/.../chrome-devtools-mcp.js
  OK  chrome           /workspace/.cache/.../chrome-headless-shell
  OK  ld_library_path  /workspace/.tools/deblibs/libs
  OK  mcp_handshake    chrome_devtools 1.14.0 · 도구 33개 · initialize 1.611s · protocol 2025-06-18
  OK  tool_caps        capabilities.tools 광고 = tools/list 33개
  OK  tool_names       도구 33개 · 규격 위반 0 · 중복 0
  OK  tool_schema      inputSchema 33개 · required 정합
  OK  tool_desc        설명 33개 · 12자 이상
  OK  tool_call        list_pages 562ms · 0.0KB · isError=false
  OK  stdout_clean     비-JSON 줄 0 — stdout 이 JSON-RPC 전용
```

경로 우선순위: **명령행 인자 > 환경변수(`WEBOPS_NODE`·`WEBOPS_SERVER`·`WEBOPS_CHROME`·`WEBOPS_LD_LIBRARY_PATH`) > `webops.config.json` > 자동 탐색**.

`doctor` 는 경로 4개만 보지 않고, 서버를 실제로 띄워 **핸드셰이크·capabilities·도구 이름/스키마/설명·
도구 호출 1회·stdout 청결**까지 판정합니다(0.2.0). FAIL 이 하나라도 있으면 종료 코드 1입니다.

### 3-1. 클라이언트 설정 예시 (MCP 호스트에 직접 붙일 때)

이 러너는 CLI 지만, 브라우저 엔진(`chrome-devtools-mcp`)은 표준 stdio MCP 서버입니다. 같은 옵션으로
Claude Desktop·Cursor 같은 호스트의 `mcpServers` 에 넣어 그대로 확인할 수 있습니다. 아래 `command`·`args` 는
`webops/mcp_client.py` 의 `argv()` 가 실제로 만드는 값과 같습니다.

```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "/workspace/.tools/node/bin/node",
      "args": [
        "/workspace/scratch/cdmcp/node_modules/chrome-devtools-mcp/out/Default/gen/src/bin/chrome-devtools-mcp.js",
        "--headless",
        "--isolated",
        "--executablePath=/workspace/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell",
        "--chromeArg=--no-sandbox",
        "--chromeArg=--disable-gpu",
        "--chromeArg=--disable-dev-shm-usage",
        "--viewport=1280x720",
        "--no-usage-statistics",
        "--no-performance-crux"
      ],
      "env": {"LD_LIBRARY_PATH": "/workspace/.tools/deblibs/libs"}
    }
  }
}
```

다른 장비(Chrome 이 설치된 PC·Mac)에서는 `"command": "npx"`, `"args": ["-y", "chrome-devtools-mcp@1.14.0", "--headless", "--isolated", "--no-usage-statistics", "--no-performance-crux"]` 로 줄이고 `--executablePath`·`env` 를 뺍니다.

## 4. 실행

```bash
# 데모 사이트를 띄우고(별도 터미널)
python3 demosite/serve.py --port 8811

# 시나리오 1개
python3 -m webops run recipes/admin_order_lookup.json \
    --base-url http://127.0.0.1:8811 --out runs/order

# 폴더 전체
python3 -m webops run-all recipes/negative --base-url http://127.0.0.1:8811 --out runs/neg

# 변수 덮어쓰기(고객사 값 주입)
python3 -m webops run recipes/admin_order_lookup.json --base-url https://admin.customer.example \
    --var order_id=20261201 --var status=결제완료

# 로그인 세션 — 프로필 방식(권장, HttpOnly 쿠키 포함)
python3 -m webops run recipes/session_login.json --base-url http://127.0.0.1:8811 \
    --session-profile /secure/chrome-profile --out runs/session_seed
python3 -m webops run recipes/session_admin_lookup.json --base-url http://127.0.0.1:8811 \
    --session-profile /secure/chrome-profile --session-verify --out runs/session_run

# 로그인 세션 — 쿠키/storage_state 파일 방식
python3 -m webops session --session-file /secure/state.json      # 점검(값 미출력)
python3 -m webops run recipes/session_admin_lookup.json --base-url http://127.0.0.1:8811 \
    --session-file /secure/state.json --out runs/session_cookie

# 일시 오류 재시도 + 프로세스 재사용
python3 -m webops run recipes/flaky_settle_retry.json --base-url http://127.0.0.1:8811 \
    --retry 2 --retry-backoff-ms 500 --out runs/retry
python3 -m webops run-all recipes --base-url http://127.0.0.1:8811 --reuse-server --out runs/batch

# 서버가 stdout 에 배너를 섞는 것을 확인했고 굳이 계속 돌려야 할 때(기본은 중단)
python3 -m webops run recipes/admin_order_lookup.json --base-url http://127.0.0.1:8811 \
    --out runs/tolerant --tolerate-stdout-noise
```

종료 코드: `0` 성공 · `1` doctor FAIL · `2` 단계 실패 · `3` 세션 준비 실패 · `4` stdout 오염으로 기동 중단.
`4` 일 때도 `result.json` 은 남기고(`mcp.stdout_pollution` 에 줄 수·첫 줄), 서버 로그를 stderr 로 옮기는 것이 맞는 수리입니다.

콘솔 출력은 단계별로 남습니다(실제 출력):

```
[성공] admin_order_lookup · 2280ms · 단계 13 · MCP 18회 → runs/e2e_.../admin_order_lookup
    1 goto             303ms  ok      http://127.0.0.1:8845/admin/orders?layout=std · 주문 관리 · aiget 데모
    3 fill             257ms  ok      입력 완료 (textbox "주문번호" ← 20261130)
    5 click            459ms  ok      클릭 완료 (button "조회")
    9 extract_table    129ms  ok      1행 추출 (#orders)
```

## 5. 시나리오(JSON) 레퍼런스

```json
{
  "id": "admin_order_lookup",
  "title": "관리자 주문 조회 → CSV",
  "allow_hosts": ["127.0.0.1", "localhost"],
  "vars": {"order_id": "20261130", "status": "배송중"},
  "steps": [
    {"action": "goto", "url": "{base}/admin/orders"},
    {"action": "wait_text", "text": ["주문 관리"], "timeout_ms": 8000},
    {"action": "fill", "target": {"role": "textbox", "name": "주문번호"}, "value": "{order_id}"},
    {"action": "click", "target": {"role": "button", "name": "조회", "exact": true}},
    {"action": "extract_table", "selector": "#orders", "name": "orders"},
    {"action": "assert", "kind": "rows_eq", "name": "orders", "value": 1},
    {"action": "screenshot", "label": "final", "full_page": true}
  ]
}
```

| action | 인자 | 하는 일 |
|---|---|---|
| `goto` | `url`, `timeout_ms` | 이동 + 정책 검사 + 로그인 벽 감지 |
| `wait_text` | `text[]`, `timeout_ms`, `visible` | 문구가 DOM에 나타날 때까지 대기(`wait_for`) |
| `fill` | `target`, `value` | 입력·select 선택 |
| `click` | `target`, `confirmed` | 클릭(가드 통과 필요) |
| `press` | `keys` | 키 입력(`Enter`, `Control+A` …) |
| `extract_table` | `selector`, `name`, `header_row`, `fallback_selectors[]` | 표 → CSV(BOM)/JSON |
| `text` | `selector`, `name` | 요소 텍스트 저장 |
| `capture_link` | `scope`, `match`, `name` | 조건에 맞는 링크 href 저장(상대경로 자동 절대화) |
| `assert` | `kind`, `name`/`table`+`field`, `value` | 판정 6종: `rows_eq`·`rows_gte`·`text_contains`·`text_equals`·`url_contains`·`field_all_eq`/`field_any_eq`/`field_count_eq` |
| `http_check` | `url`, `expect`, `timeout_s` | 브라우저 밖에서 직접 요청해 상태코드 확인 |
| `screenshot` | `label`, `full_page` | 증빙 PNG + SHA-256 |
| `sleep` | `ms` | 대기 |

`target` 형식: `{"role": "button", "name": "조회", "exact": true, "index": 0}`.
`name` 은 기본이 **부분 일치**, `exact: true` 면 완전 일치, `regex: true` 면 정규식.
`index` 는 같은 조건의 N번째(여러 개일 때만).

## 6. 산출물

실행 폴더 하나에 아래가 남습니다.

```
runs/<이름>/
  result.json   단계별 ms · MCP 호출 수 · 추출 결과 · 판정 · 실패 분류 · 환경
  report.md     사람이 읽는 실측 리포트(요약표 → 추출 미리보기 → 판정 → 증빙 → 실패 → 환경)
  orders.csv    표 데이터(UTF-8 BOM — Excel 한글 깨짐 방지)
  orders.json   {count, rows:[{헤더:값}], raw:[[...]]}
  evidence/
    01_after_search.png   02_final.png   (파일별 SHA-256 을 result.json 에 기록)
```

`report.md` 예: `runs/e2e_20261201-121020/admin_order_lookup/report.md`

## 7. 안전장치 (납품 기본값)

| 장치 | 기본값 | 왜 |
|---|---|---|
| 호스트 허용목록 `allow_hosts` | 시나리오 필수 | 목록에 없는 호스트로 이동·리다이렉트되면 즉시 중단(`policy_blocked`) |
| 서버측 URL 패턴 | base URL 호스트만 `--allowedUrlPattern` | 페이지 스크립트의 요청까지 브라우저가 차단(리다이렉트 우회 방지) |
| 파괴적 동작 | **차단** | `삭제·결제·송금·발주·전송·탈퇴·해지…` 이름이 든 요소 클릭은 `confirmed:true` + `--allow-destructive` 둘 다 있을 때만 |
| 격리 프로필 | `--isolated` | 고객 소유 프로필을 건드리지 않고, 종료 시 흔적 삭제 |
| 텔레메트리 | `--no-usage-statistics` `--no-performance-crux` | 외부 전송 차단 |
| 증빙 무결성 | SHA-256 | "그때 그 화면"이었다는 것을 파일 해시로 남김 |

## 8. 실패는 7종 대분류로 분류된다 (실제 로그 3건)

| 코드 | 뜻 | 실제 발생 기록 |
|---|---|---|
| `element_not_found` | 구조 변경·라벨 불일치 | 공개 테스트 페이지에서 라벨이 `Customer name:`(콜론 포함)이라 `exact` 지목 실패 → 부분 일치로 교체 후 성공 |
| `timeout` | 대기 부족·느린 로딩 | `wait_for: Error: Timed out after waiting 700ms. Text matching is case-sensitive…` |
| `login_required` | 세션 없음 | `goto` 직후 `http://…/login?next=/admin/protected` 로 튕김을 감지 |
| `assertion_failed` | 값 불일치 | 위치 지목 대조군에서 12행이 나와 `rows_eq 1` 불만족(증빙 스크린샷 남음) |
| `policy_blocked` | 정책 차단 | `[destructive_action_blocked] '삭제' 가 포함된 요소는 기본 차단이다` |
| `http_error` / `tool_error` | HTTP·도구 오류 | 4xx/5xx, 브라우저 오류 |
| `session_*` | 세션 준비·주입 실패 | `session_in_repo`(저장소 안 파일 거부) · `session_injection_failed`(쿠키가 자리잡지 않음) |
| `stdout_pollution` | 서버가 stdout 에 JSON-RPC 아닌 줄을 씀 | 기동 직후 `banner` 1줄만 섞여도 핸드셰이크 전에 중단(종료 코드 4). `--tolerate-stdout-noise` 로 통과시키면 결과에 줄 수가 남는다 |

이 분류가 **유지보수 계약의 근거**입니다. "안 됩니다"가 아니라 "구조 변경인지, 세션인지, 대기인지"를 바로 말할 수 있습니다.

## 9. 한계 (되는 것과 안 되는 것)

- **HttpOnly 세션 쿠키는 쿠키 파일로 넣을 수 없습니다.** 페이지 JS(`document.cookie`)로는 HttpOnly 속성 쿠키를 설정할 수 없기 때문입니다. 그래서 쿠키 파일 방식은 넣지 못한 쿠키를 `skipped: http_only` 로 남기고, 세션의 핵심이 HttpOnly 라면 **프로필 방식**(`--session-profile`)을 씁니다. 프로필은 로그인 1회가 선행되어야 하고, 세션이 만료되면 다시 로그인해야 합니다.
- **캡차·2차 인증·봇 차단**은 대상이 아닙니다. 자동화를 금지하는 사이트 약관은 고객이 확인해야 합니다.
- **SPA 전환 애니메이션**에서 클릭 직후 요소가 사라지면 `element_not_found` 가 날 수 있습니다. 이 분류는 "다시 돌려도 같은 결과"라 기본적으로 재시도하지 않습니다(구조·라벨을 고쳐야 합니다).
- 헤드리스 렌더링은 실제 화면과 미세하게 다를 수 있습니다(폰트·스크롤).
- 접근성 이름이 없는 버튼(아이콘만)은 지목할 수 없습니다 → 고객 페이지에 `aria-label` 을 붙이는 것이 가장 싼 해결책입니다.
- 시나리오 1회마다 서버 기동 **약 1초**의 고정비가 있습니다. `run-all --reuse-server` 로 프로세스 1개를 재사용하면 두 번째 시나리오부터 0ms 가 됩니다(실측: 시나리오 1건당 약 1.0초).

## 10. 납품·유지보수에 어떻게 쓰나

| 항목 | 제안 (근거) |
|---|---|
| 초기 납품 | 시나리오 3종 + 실패 로그 문서 + 증빙 = 반나절~1일 (이 MVP 제작·실측이 1일) |
| 유지보수 월 15만 | ① 구조 변경 시 시나리오만 고치면 됨(코드 수정 없음) ② 실패 7분류로 원인 통보 ③ 월 1회 리허설 실행 리포트 |
| 추가 시나리오 | 1건당 반나절. `recipes/*.json` 1개 + 검증 1회 |
| 고객 인수인계물 | 이 README · `docs/납품_운영안내.md` · 실행 리포트 샘플 · 화면 증빙 |

## 11. 폴더 구조

```
aiget-webops-mcp/
├── webops/            러너 본체 (mcp_client · snapshot · extract · guard · session · retry · runner · report · cli · config · doctor_checks)
├── recipes/           시나리오 JSON (대표 4, 세션 2, 재시도 1, negative/ 6)
├── demosite/          검증용 로컬 관리자 페이지 모형 (표준 라이브러리, 함정 9종 내장)
├── scripts/           e2e_run.py · bench_reuse.py · mutation_test.py · make_report.py · dev_server_and_run.sh
├── tests/             pytest 85건 (파서·가드·추출·러너·세션·재시도·재사용·doctor 판정·stdout 오염)
├── runs/              실행 산출물 (result.json · report.md · evidence/)
├── docs/              실측 리포트 · 납품 운영 안내
├── LICENSE · NOTICE · THIRD_PARTY.md
```

## 12. 재현

```bash
python3 -m pytest tests -q            # 85 passed
python3 scripts/e2e_run.py --tag e2e  # 대표 4 + 음성대조 4 + 변형 1 실측
python3 scripts/mutation_test.py      # 역할+이름 vs 위치 대조
```

## 13. 다음 단계 (미구현, 우선순위)

1. ~~세션 주입~~ → **완료**(쿠키·storage_state·프로필, `webops/session.py`)
2. ~~재시도·복구~~ → **완료**(지수 백오프·페이지 초기화·세션 재주입, `webops/retry.py`)
3. ~~일괄 모드~~ → **완료**(`run-all --reuse-server`)
4. **알림 연동**: `result.json` 을 Slack/메일로 — 실패 시에만.
5. **크몽/포트폴리오 문안**: 이 리포트의 실측치(2/2 vs 0/2, 세션 5/5, 고정비 1.0초)만 인용.
