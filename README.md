# aiget-webops-mcp — a scenario-driven web operations runner on Chrome DevTools MCP

[![tests](https://github.com/Gros19/aiget-webops-mcp/actions/workflows/tests.yml/badge.svg)](https://github.com/Gros19/aiget-webops-mcp/actions/workflows/tests.yml)
Apache-2.0 · Python standard library only · `pytest` 85 passed

> 한국어 문서 (full measurement log): [README.ko.md](README.ko.md)

It runs the work people still do by hand on admin screens — **open → look up → copy the table → publish → check the links** — from a single scenario file, and leaves **a result, evidence, and a failure classification** behind.

The browser engine is Chrome DevTools team's official MCP server [`chrome-devtools-mcp`](https://github.com/ChromeDevTools/chrome-devtools-mcp) (Apache-2.0). This repository adds only the **operations layer** on top of it: targeting, assertions, evidence, guards, and reporting.

- Code dependencies: **Python standard library only** (no `pip install`)
- Browser control: `chrome-devtools-mcp` 1.14.0 (separate process, stdio JSON-RPC)
- License: Apache-2.0 (`LICENSE`, `NOTICE`, `THIRD_PARTY.md`)

---

## 1. At a glance (measured)

| Item | Value | Source |
|---|---|---|
| Scenarios | 4 representative + 2 session + 1 retry + 6 negative controls + 1 variant | `recipes/` |
| E2E result | representative **4/4 passed**, negative controls **4/4 correctly classified** | `runs/e2e_20261201-121020/summary.md` |
| Time per scenario (runner) | **1,271 – 2,526 ms** | same run |
| Of which server start (fixed cost) | **~1.0 – 1.3 s** (`initialize`); **0 ms** from the second scenario with `--reuse-server` | `result.json` → `mcp.server_startup` |
| Login session injection | **5/5** (blocked without one · cookie injected · expired rejected · profile seeded · profile reused) | `docs/실측리포트_2026-12-01.md`, section 3 |
| Process reuse saving | ~**1.0 s** per scenario (cold 3 runs 10.1 s → warm 7.1 s) | same document, section 4 |
| Retry / recovery | no retry → `timeout`; `--retry 2` → **succeeds on the second attempt** | same document, section 5 |
| Full command wall time | 2.56 – 3.89 s (including Python start) | `summary.json` |
| MCP calls | 9 – 22 per scenario | `summary.json` |
| Evidence screenshots | 7 files / 328,965 B (SHA-256 recorded) | `runs/e2e_…/evidence/` |
| Unit tests | **85 passed** (`pytest`) | `python3 -m pytest tests -q` |
| Layout mutation contrast | role+name targeting **2/2**; position targeting **0/2** | `runs/mutation_20261201-121050/summary.md` |
| Test host | Linux 2 vCPU (Xeon 8488C) · no GPU · chrome-headless-shell 159 · viewport 1280×720 | — |

> Every number above is a **single real run on 2026-12-01** on that host. Results vary with network, machine, and page state. Raw files: `runs/e2e_*/summary.json`, `runs/bench_*/summary.json`, `runs/mutation_*/summary.json`.

---

## 2. Why it is built this way (four things the measurements settled)

### 1. Target elements by role and name, not by position

The same page was served in two layouts (`std`: lookup → reset, form above table; `alt`: order reversed, table above form), and the same goal was expressed with two targeting strategies.

| Strategy | std | alt | Passed |
|---|---|---|---|
| `button "조회"` (role + name) | ✅ 1 row | ✅ 1 row | **2/2** |
| `button index=1` (position) | ❌ pressed `초기화`, 12 rows | ❌ pressed `삭제`, **blocked by the guard** | **0/2** |

Positional targeting pressed the **delete** button in the `alt` layout (the guard prevented the action, not the click). Evidence: `runs/mutation_20261201-121050/`, `runs/e2e_20261201-121020/neg_index_button/evidence/01_wrong_button.png`.

### 2. Read tables from the DOM, not from the accessibility tree

The snapshot (`take_snapshot`) exposed no `table`/`row`/`cell` roles — cell text came out flattened (both `/admin/orders` and `/report` in the demo). So elements that are clicked or typed into are targeted through the tree, while **table data is read from the DOM via `evaluate_script`**. In practice both tables on `/report` returned exactly 5 rows each (header included).

### 3. Wait for the page, not "a short time"

On a page whose result element appears after 2.5 s, a 700 ms wait produced `timeout` and an 8,000 ms wait succeeded — same scenario, same code (`neg_slow_timeout` → `variant_slow_timeout_recovered`). The report separates that from a code bug: **a wait failure here is a configuration problem.**

### 4. Sessions are injected; failures are recovered

Three injection paths were measured against an admin page that only opens after login.

| Path | Option | HttpOnly cookies | Measured result |
|---|---|---|---|
| Cookie JSON | `--session-file` | ❌ | session cookie injected → lookup, extraction, assertion **succeeded** (2,487 ms) |
| storage_state | `--session-file` (Playwright format) | ❌ | localStorage injected too |
| Chrome profile | `--session-profile` | ✅ | after one manual login, **a new process succeeded without credentials** (2,484 ms) |

- Without a session it stops with `login_required` (683 ms). Forged or expired tokens are injected but the server rejects them, which is the same classification.
- Secrets never enter scenarios or code. Accounts come only from `WEBOPS_VARS` (JSON in an environment variable); sessions only from a file or profile path. Result JSON and reports keep **only cookie names and counts**. A session file inside the repository is refused (`session_in_repo`).
- Transient errors (503 and the like) recover with `--retry`. Before retrying it swaps to a new tab to drop the old state, and re-injects the session definition if one is set. `assertion_failed`, `element_not_found`, and `policy_blocked` stop immediately because retrying gives the same answer.

---

## 3. Install

```bash
# 1) MCP server (from this repository folder)
npm i chrome-devtools-mcp@1.14.0

# 2) Browser: a system Chrome is discovered automatically. Otherwise the Playwright cache is used.
#    If full Chromium will not start in a Linux container, fall back to chrome-headless-shell + LD_LIBRARY_PATH.

# 3) Environment check
python3 -m webops doctor
```

Example `doctor` output (this host, 2026-12-03):

```
aiget-webops 0.2.0 · linux 3.12.16
  OK  node             /workspace/.tools/node/bin/node
  OK  mcp_server       /workspace/.../chrome-devtools-mcp.js
  OK  chrome           /workspace/.cache/.../chrome-headless-shell
  OK  ld_library_path  /workspace/.tools/deblibs/libs
  OK  mcp_handshake    chrome_devtools 1.14.0 · 33 tools · initialize 1.611s · protocol 2025-06-18
  OK  tool_caps        capabilities.tools matches tools/list (33)
  OK  tool_names       33 tools · 0 spec violations · 0 duplicates
  OK  tool_schema      33 inputSchemas · required fields consistent
  OK  tool_desc        33 descriptions · 12+ characters
  OK  tool_call        list_pages 562ms · 0.0KB · isError=false
  OK  stdout_clean     0 non-JSON lines — stdout is JSON-RPC only
```

Path priority: **command line > environment (`WEBOPS_NODE`, `WEBOPS_SERVER`, `WEBOPS_CHROME`, `WEBOPS_LD_LIBRARY_PATH`) > `webops.config.json` > auto-discovery**.

`doctor` does not just check four paths: it starts the server and judges the handshake, capabilities, tool names/schemas/descriptions, one real tool call, and stdout cleanliness (0.2.0). Any FAIL exits with code 1.

### 3-1. Attaching the browser engine to your own MCP host

The runner is a CLI, but the browser engine (`chrome-devtools-mcp`) is a standard stdio MCP server, so the same options can be placed in `mcpServers` of a host such as Claude Desktop or Cursor. The `command`/`args` below are exactly what `webops/mcp_client.py`'s `argv()` builds.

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

On a machine with Chrome installed (PC, Mac), shorten it to `"command": "npx"`, `"args": ["-y", "chrome-devtools-mcp@1.14.0", "--headless", "--isolated", "--no-usage-statistics", "--no-performance-crux"]` and drop `--executablePath` and `env`.

## 4. Running

```bash
# Start the demo site (separate terminal)
python3 demosite/serve.py --port 8811

# One scenario
python3 -m webops run recipes/admin_order_lookup.json \
    --base-url http://127.0.0.1:8811 --out runs/order

# A whole folder
python3 -m webops run-all recipes/negative --base-url http://127.0.0.1:8811 --out runs/neg

# Override variables (environment-specific values)
python3 -m webops run recipes/admin_order_lookup.json --base-url https://admin.customer.example \
    --var order_id=20261201 --var status=결제완료

# Login session — profile path (recommended; covers HttpOnly cookies)
python3 -m webops run recipes/session_login.json --base-url http://127.0.0.1:8811 \
    --session-profile /secure/chrome-profile --out runs/session_seed
python3 -m webops run recipes/session_admin_lookup.json --base-url http://127.0.0.1:8811 \
    --session-profile /secure/chrome-profile --session-verify --out runs/session_run

# Login session — cookie / storage_state file
python3 -m webops session --session-file /secure/state.json      # inspect (values are not printed)
python3 -m webops run recipes/session_admin_lookup.json --base-url http://127.0.0.1:8811 \
    --session-file /secure/state.json --out runs/session_cookie

# Retry transient errors + reuse the process
python3 -m webops run recipes/flaky_settle_retry.json --base-url http://127.0.0.1:8811 \
    --retry 2 --retry-backoff-ms 500 --out runs/retry
python3 -m webops run-all recipes --base-url http://127.0.0.1:8811 --reuse-server --out runs/batch

# When a server mixes a banner into stdout and you still must run (default is to stop)
python3 -m webops run recipes/admin_order_lookup.json --base-url http://127.0.0.1:8811 \
    --out runs/tolerant --tolerate-stdout-noise
```

Exit codes: `0` success · `1` doctor FAIL · `2` step failure · `3` session setup failure · `4` aborted due to stdout pollution. With `4` the runner still writes `result.json` (`mcp.stdout_pollution` with the line count and first line); the correct repair is to move the server's logs to stderr.

Console output is per step (real output):

```
[OK] admin_order_lookup · 2280ms · 13 steps · 18 MCP calls → runs/e2e_.../admin_order_lookup
    1 goto             303ms  ok      http://127.0.0.1:8845/admin/orders?layout=std · 주문 관리 · aiget 데모
    3 fill             257ms  ok      filled (textbox "주문번호" ← 20261130)
    5 click            459ms  ok      clicked (button "조회")
    9 extract_table    129ms  ok      1 row extracted (#orders)
```

## 5. Scenario (JSON) reference

```json
{
  "id": "admin_order_lookup",
  "title": "Admin order lookup → CSV",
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

| action | arguments | what it does |
|---|---|---|
| `goto` | `url`, `timeout_ms` | navigate + policy check + login-wall detection |
| `wait_text` | `text[]`, `timeout_ms`, `visible` | wait until the text appears in the DOM (`wait_for`) |
| `fill` | `target`, `value` | type into a field or select an option |
| `click` | `target`, `confirmed` | click (must pass the guard) |
| `press` | `keys` | key input (`Enter`, `Control+A`, …) |
| `extract_table` | `selector`, `name`, `header_row`, `fallback_selectors[]` | table → CSV (BOM) / JSON |
| `text` | `selector`, `name` | store element text |
| `capture_link` | `scope`, `match`, `name` | store a matching link's href (relative paths absolutized) |
| `assert` | `kind`, `name`/`table`+`field`, `value` | six assertion kinds: `rows_eq`, `rows_gte`, `text_contains`, `text_equals`, `url_contains`, `field_all_eq`/`field_any_eq`/`field_count_eq` |
| `http_check` | `url`, `expect`, `timeout_s` | request directly outside the browser and check the status code |
| `screenshot` | `label`, `full_page` | evidence PNG + SHA-256 |
| `sleep` | `ms` | wait |

`target` format: `{"role": "button", "name": "조회", "exact": true, "index": 0}`. `name` is a **substring match** by default, exact with `exact: true`, a regular expression with `regex: true`; `index` picks the Nth match (only when there are several).

## 6. Output

One run folder holds:

```
runs/<name>/
  result.json   per-step ms · MCP call count · extracted data · assertions · failure class · environment
  report.md     human-readable run report (summary table → extraction preview → assertions → evidence → failures → environment)
  orders.csv    table data (UTF-8 BOM — avoids broken Hangul in Excel)
  orders.json   {count, rows:[{header:value}], raw:[[...]]}
  evidence/
    01_after_search.png   02_final.png   (each file's SHA-256 is recorded in result.json)
```

Example: `runs/e2e_20261201-121020/admin_order_lookup/report.md`

## 7. Safety defaults

| Control | Default | Why |
|---|---|---|
| Host allowlist `allow_hosts` | required in every scenario | navigation or redirect to a host outside the list stops at once (`policy_blocked`) |
| Server-side URL pattern | base-URL host only (`--allowedUrlPattern`) | blocks page-script requests too (prevents redirect bypass) |
| Destructive actions | **blocked** | any element whose name contains delete / pay / transfer / order / send / withdraw / cancel needs both `confirmed:true` and `--allow-destructive` |
| Isolated profile | `--isolated` | never touches the customer's own profile; traces removed on exit |
| Telemetry | `--no-usage-statistics`, `--no-performance-crux` | no external transmission |
| Evidence integrity | SHA-256 | proves "this was the screen at that moment" by file hash |

## 8. Failures are classified into seven families (three real log lines)

| Code | Meaning | Real occurrence |
|---|---|---|
| `element_not_found` | structure change or label mismatch | on a public test page the label was `Customer name:` (with colon), so exact targeting failed → switched to substring match and succeeded |
| `timeout` | insufficient wait or slow load | `wait_for: Error: Timed out after waiting 700ms. Text matching is case-sensitive…` |
| `login_required` | no session | detected the bounce to `http://…/login?next=/admin/protected` right after `goto` |
| `assertion_failed` | value mismatch | positional-target control produced 12 rows, `rows_eq 1` unmet (evidence screenshot kept) |
| `policy_blocked` | blocked by policy | `[destructive_action_blocked] elements containing '삭제' are blocked by default` |
| `http_error` / `tool_error` | HTTP or tool error | 4xx/5xx, browser errors |
| `session_*` | session setup or injection failure | `session_in_repo` (file inside the repository refused) · `session_injection_failed` (cookie did not take) |
| `stdout_pollution` | the server wrote non-JSON-RPC lines to stdout | a single banner line before the handshake aborts startup (exit 4); with `--tolerate-stdout-noise` the line count is recorded in the result |

That taxonomy is what makes a maintenance answer possible: instead of "it doesn't work", the report says whether it was a structure change, a session, or a wait.

## 9. Limitations (what it does not do)

- **HttpOnly session cookies cannot be supplied through a cookie file**, because page JavaScript (`document.cookie`) cannot set HttpOnly cookies. The cookie path records such cookies as `skipped: http_only`; when the session depends on HttpOnly, use the **profile** path (`--session-profile`) — it needs one manual login first and must be refreshed when the session expires.
- **Captchas, second-factor prompts, and bot blocking are out of scope.** Whether a site's terms allow automation is the operator's call.
- **SPA transition animations** can make an element vanish right after a click and produce `element_not_found`. That class means "the same result on a rerun", so it is not retried by default — the structure or label has to change.
- Headless rendering can differ slightly from a real screen (fonts, scrolling).
- Buttons with no accessible name (icon only) cannot be targeted; adding `aria-label` on the target page is the cheapest fix.
- Each scenario pays a **fixed ~1 s** server start. `run-all --reuse-server` reuses one process, making it 0 ms from the second scenario (measured: about 1.0 s saved per scenario).

## 10. How it is used in operation and maintenance

| Item | What it looks like in practice (basis) |
|---|---|
| Initial setup | 3 scenarios + failure-log document + evidence ≈ half a day to a day (building and measuring this MVP took one day) |
| Ongoing operation | structure changes are fixed in the scenario, not the code; the seven-class failure report names the cause; one rehearsal report per month |
| Adding a scenario | about half a day: one `recipes/*.json` plus one verification run |
| Operator documentation | this README, `docs/운영안내.md`, a sample run report, screen evidence |

## 11. Layout

```
aiget-webops-mcp/
├── webops/            runner core (mcp_client · snapshot · extract · guard · session · retry · runner · report · cli · config · doctor_checks)
├── recipes/           scenario JSON (4 representative, 2 session, 1 retry, negative/ 6)
├── demosite/          local admin-page model for verification (standard library, 9 built-in traps)
├── scripts/           e2e_run.py · bench_reuse.py · mutation_test.py · make_report.py · dev_server_and_run.sh
├── tests/             85 pytest cases (parser, guard, extraction, runner, session, retry, reuse, doctor verdicts, stdout pollution)
├── runs/              run artifacts (result.json · report.md · evidence/)
├── docs/              measurement report · operations guide
├── LICENSE · NOTICE · THIRD_PARTY.md
```

## 12. Reproduce

```bash
python3 -m pytest tests -q            # 85 passed
python3 scripts/e2e_run.py --tag e2e  # 4 representative + 4 negative controls + 1 variant
python3 scripts/mutation_test.py      # role+name vs position contrast
```

## 13. Next steps (not implemented, in priority order)

1. ~~Session injection~~ → **done** (cookie, storage_state, profile — `webops/session.py`)
2. ~~Retry and recovery~~ → **done** (exponential backoff, page reset, session re-injection — `webops/retry.py`)
3. ~~Batch mode~~ → **done** (`run-all --reuse-server`)
4. **Notifications**: send `result.json` to Slack or email — only on failure.
5. **Product write-up**: cite only the measured figures in this report (2/2 vs 0/2, 5/5 sessions, 1.0 s fixed cost).
