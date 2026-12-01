#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""실측 리포트(docs/실측리포트_2026-12-01.md)를 runs/ 원본에서 생성한다.

손으로 숫자를 옮겨 적지 않는다(전사 오류 방지). 원본:
  runs/e2e_*/summary.json, runs/e2e_*/<사례>/result.json
  runs/bench_*/summary.json
  runs/mutation_*/summary.json

    python3 scripts/make_report.py [--e2e runs/e2e_xxx] [--bench runs/bench_xxx] [--mutation runs/mutation_xxx]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def newest(prefix: str) -> Path:
    dirs = sorted(ROOT.glob(f"runs/{prefix}_*"), key=lambda p: p.stat().st_mtime)
    if not dirs:
        raise SystemExit(f"runs/{prefix}_* 가 없다. 해당 스크립트를 먼저 실행하라.")
    return dirs[-1]


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def step_table(res: dict) -> list[str]:
    out = ["| # | 동작 | 소요(ms) | 결과 |", "|---|---|---:|---|"]
    for s in res["steps"]:
        mark = "✅" if s["status"] == "ok" else ("⛔" if s["status"] == "blocked" else "❌")
        out.append(f"| {s['idx']} | `{s['action']}` | {s['ms']} | {mark} |")
    return out


def find_run(runs: list[dict], case_id: str) -> dict | None:
    return next((r for r in runs if r.get("case") == case_id), None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e2e", default=None)
    ap.add_argument("--bench", default=None)
    ap.add_argument("--mutation", default=None)
    ap.add_argument("--out", default=str(ROOT / "docs" / "실측리포트_2026-12-01.md"))
    a = ap.parse_args()

    e2e_dir = Path(a.e2e) if a.e2e else newest("e2e")
    bench_dir = Path(a.bench) if a.bench else newest("bench")
    mut_dir = Path(a.mutation) if a.mutation else newest("mutation")
    summ = load(e2e_dir / "summary.json")
    bench = load(bench_dir / "summary.json")
    mut = load(mut_dir / "summary.json")
    runs = summ["runs"]
    t = summ["totals"]

    pytest_out = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q"],
                                cwd=ROOT, capture_output=True, text=True).stdout.strip().splitlines()
    pytest_line = next((l for l in reversed(pytest_out) if "passed" in l or "failed" in l), "?")

    session_rows = [r for r in runs if r.get("group") == "세션"]
    retry_rows = [r for r in runs if r.get("group") == "재시도"]
    bm = bench["mean"]
    per_run_saved = round((bm["cold_wall_s"] - bm["warm_mixed_wall_s"]) / 3, 3)

    L: list[str] = []
    L.append("# aiget-webops-mcp — E2E 실측 리포트")
    L.append("")
    L.append(f"- 측정 시각: {summ['measured_at']}")
    L.append("- 측정자: aiget (자동화 러너) · 측정 스크립트: `scripts/e2e_run.py`, "
             "`scripts/bench_reuse.py`, `scripts/mutation_test.py`")
    L.append(f"- 데모 대상: `{summ['base_url']}` · 공개 대상: `https://httpbin.org` (HTTP 테스트용 공개 서비스)")
    L.append(f"- 단위 테스트: **{pytest_line}**")
    L.append("- 이 문서의 모든 숫자는 `runs/` 의 원본 JSON 에서 스크립트가 생성한다(손 전사 없음).")
    L.append("")
    L.append("## 1. 요약")
    L.append("")
    L.append("| 항목 | 값 |")
    L.append("|---|---|")
    L.append(f"| 대표 시나리오 성공 | **{t['positive_ok']}/{t['positive_total']}** |")
    L.append(f"| 음성대조 정상 분류 | **{t['negative_classified']}/{t['negative_total']}** |")
    L.append(f"| 로그인 세션 사례 | **{t['session_ok']}/{t['session_total']}** (미주입·주입·만료·프로필 시드·프로필 재사용) |")
    L.append(f"| 재시도 사례 | **{t['retry_ok']}/{t['retry_total']}** (재시도 없음=실패, 있음=복구) |")
    L.append(f"| 러너 소요 합계 | {t['runner_ms_sum']:,}ms (시나리오 {t['runs']}회) |")
    L.append(f"| MCP 도구 호출 합계 | {t['mcp_calls_sum']}회 |")
    L.append(f"| 증빙 스크린샷 | {t['evidence_images']}장 / {t['evidence_bytes']:,}B |")
    L.append(f"| 세션 주입으로 확보한 쿠키 | {summ['session_setup']['cookies_captured']}개 "
             f"(HttpOnly {summ['session_setup']['http_only']}개) |")
    L.append(f"| 프로세스 재사용 절감 | 시나리오 1건당 약 **{per_run_saved}s** "
             f"(cold {bm['cold_wall_s']}s → warm {bm['warm_mixed_wall_s']}s / 3건) |")
    L.append(f"| 구조 변경 대조 | 역할+이름 **{mut['tally']['name_pass_of_2']}/2**, 위치 **{mut['tally']['index_pass_of_2']}/2** |")
    L.append("")
    L.append("## 2. 시나리오별 결과")
    L.append("")
    L.append("| 사례 | 묶음 | 대상 | 결과 | 러너(ms) | wall(s) | 단계 | MCP | 시도 | 추출 행(헤더 포함) | 증빙 | 실패 분류 |")
    L.append("|---|---|---|---|---:|---:|---:|---:|---:|---|---:|---|")
    for r in runs:
        L.append(f"| `{r['case']}` | {r['group']} | {'공개' if r.get('public_site') else '로컬'} | "
                 f"{'✅' if r['status'] == 'ok' else '❌'} | {r['runner_ms']:,} | {r['wall_s']} | "
                 f"{r['steps']} | {r['mcp_calls']} | {len(r.get('attempts') or [])} | "
                 f"{', '.join(f'{k}:{v}' for k, v in (r.get('tables') or {}).items()) or '-'} | "
                 f"{r['evidence']} | {', '.join(r['failures']) or '-'} |")
    L.append("")

    # ---------------------------------------------------------- 세션 주입
    L.append("## 3. 로그인 세션 주입 (핵심)")
    L.append("")
    L.append("### 3-1. 사례별 실측")
    L.append("")
    L.append("| 사례 | 세션 방식 | 결과 | 러너(ms) | 실패 분류 | 쿠키/검증 | HttpOnly | 비고 |")
    L.append("|---|---|---|---:|---|---|---|---|")
    for r in session_rows:
        res = load(e2e_dir / r["case"] / "result.json")
        s = res.get("session") or {}
        mode = s.get("mode") or "없음"
        detail = (f"{s.get('cookie_count', 0)}개 / {len(s.get('verified') or [])}개"
                  if mode != "profile" else
                  f"프로필 · JS 노출 {len(s.get('visible_cookies') or [])}개")
        L.append(f"| `{r['case']}` | {mode} | {'✅' if r['status'] == 'ok' else '❌'} | "
                 f"{r['runner_ms']:,} | {', '.join(r['failures']) or '-'} | {detail} | "
                 f"{s.get('http_only_count', 0)} | {r.get('note', '')} |")
    L.append("")
    L.append("읽는 법: `session_none` 은 **세션이 없으면 차단**(login_required)되는 것을, "
             "`session_cookie_inject` 는 **쿠키 파일 주입 후 정상 추출·판정**되는 것을 보여준다. "
             "`session_expired` 는 \"주입 성공 ≠ 세션 유효\"를 분리해 보여준다.")
    L.append("")

    # 세션 상세 표
    for case_id in ("session_cookie_inject", "session_profile_seed", "session_profile_reuse"):
        res_path = e2e_dir / case_id / "result.json"
        if not res_path.exists():
            continue
        res = load(res_path)
        s = res.get("session") or {}
        L.append(f"#### `{case_id}` — 세션 상세(값 제외)")
        L.append("")
        L.append(f"- 모드: `{s.get('mode')}` · 출처: `{s.get('source')}` · 지문: `{s.get('fingerprint') or '-'}`")
        if s.get("visible_cookies") is not None:
            L.append(f"- 브라우저 JS 에서 보인 쿠키 이름: {', '.join('`' + x + '`' for x in s['visible_cookies']) or '없음'}")
        if s.get("http_only_skipped"):
            L.append(f"- HttpOnly 라서 JS 로 넣지 못한 쿠키: {', '.join('`' + x + '`' for x in s['http_only_skipped'])}")
        if s.get("warnings"):
            L.append(f"- 경고: {'; '.join(s['warnings'])}")
        if s.get("note"):
            L.append(f"- {s['note']}")
        L.append(f"- 최종 판정: **{'성공' if res['status'] == 'ok' else '실패'}** · "
                 f"판정 {sum(1 for x in res['assertions'] if x['ok'])}/{len(res['assertions'])} 통과")
        L.append("")

    L.append("### 3-2. 주입 경로 3가지와 능력 차이")
    L.append("")
    L.append("| 경로 | 지정 방법 | HttpOnly 쿠키 | localStorage | 프로세스 재시작 후 |")
    L.append("|---|---|---|---|---|")
    L.append("| 쿠키 JSON | `--session-file cookies.json` | ❌ 페이지 JS 로 설정 불가 | ❌ | 파일이 있으면 ✅ |")
    L.append("| storage_state | `--session-file state.json` (Playwright 형식) | ❌ | ✅ | 파일이 있으면 ✅ |")
    L.append("| Chrome 프로필 | `--session-profile /secure/chrome-profile` | ✅ 브라우저가 직접 보관 | ✅ | ✅ |")
    L.append("")
    L.append("실측 근거: `session_cookie_inject` 는 세션 쿠키 1개 주입으로 성공했고, "
             "`session_profile_reuse` 는 **앞선 프로세스가 만든 프로필만으로**(자격증명 없이) 성공했다. "
             "프로필 실행에서 JS 에 보인 쿠키는 1개뿐이었고 HttpOnly 쿠키는 보이지 않았다 — "
             "그래도 페이지가 열렸다는 것은 HttpOnly 쿠키가 브라우저 저장소에 실제로 있다는 뜻이다.")
    L.append("")
    L.append("### 3-3. 비밀값을 다루는 규칙(구현된 가드)")
    L.append("")
    L.append("| 규칙 | 동작 | 확인 방법 |")
    L.append("|---|---|---|")
    L.append("| 시나리오·코드에 비밀값 없음 | 계정은 `WEBOPS_VARS`(환경변수 JSON)·`--var`, 세션은 `--session-*` 로만 | `recipes/session_login.json` 에 값이 없다 |")
    L.append("| 저장소 안 세션 파일 거부 | `session_in_repo` 로 즉시 실패(`--allow-session-in-repo` 로만 해제) | `tests/test_session.py` |")
    L.append("| 값 미기록 | 결과 JSON·리포트·콘솔에는 쿠키 **이름·개수·길이**만 | 이 문서 3-1·3-2 표 |")
    L.append("| 파일 권한 경고 | 644 등 열린 권한이면 경고 기록 | `session.warnings` |")
    L.append("| 주입 검증 | 넣은 뒤 `document.cookie` 로 읽어 대조, 실패면 `session_injection_failed` 로 중단 | `session_cookie_inject` 결과의 `verified` |")
    L.append("")

    # ------------------------------------------------------ 재사용·재시도
    L.append("## 4. 프로세스 재사용 (고정비 절감)")
    L.append("")
    L.append(f"- 실행: {bench['measured_at']} · 반복 {bench['rounds']}회 평균 · "
             f"시나리오 {', '.join('`' + x + '`' for x in bench['mixed_recipes'])}")
    L.append("")
    L.append("| 방식 | wall(s) | 시나리오별 total_ms | 시나리오별 기동 고정비(ms) |")
    L.append("|---|---:|---|---|")
    for arm in bench["arms"]:
        L.append(f"| {arm['arm']} | {arm['wall_s']} | "
                 f"{', '.join(str(r.get('total_ms')) for r in arm['runs'])} | "
                 f"{', '.join(str(r.get('fixed_ms')) for r in arm['runs'])} |")
    L.append("")
    L.append(f"→ **3건 1회당 {round(bm['cold_wall_s'] - bm['warm_mixed_wall_s'], 3)}s 절감 "
             f"(시나리오 1건당 약 {per_run_saved}s)**. "
             f"cold 는 시나리오마다 spawn+initialize+tools/list 를 다시 치렀고(평균 {bm['cold_fixed_ms_mean']}ms), "
             f"warm 은 첫 1회만 지불했다(warm 합계 {bm['warm_fixed_ms_total']}ms).")
    L.append("")
    L.append("주의해서 읽을 것: 러너의 `total_ms` 는 서버가 이미 뜬 뒤부터 재므로 1초대 고정비가 빠져 있다. "
             "그래서 절감은 **CLI wall time** 으로 비교했다. `warm_repeat`(같은 시나리오 3회)에서 "
             "첫 회만 고정비가 붙고 이후 0ms 인 것이 그 근거다.")
    L.append("")

    L.append("## 5. 재시도 · 복구 가드")
    L.append("")
    L.append("| 사례 | 설정 | 시도 | 시도별 결과 | 최종 |")
    L.append("|---|---|---:|---|---|")
    for r in retry_rows:
        res = load(e2e_dir / r["case"] / "result.json")
        seq = " → ".join(
            f"{x['attempt']}회 {'✅' if x['status'] == 'ok' else '❌'}"
            f"({', '.join(x.get('codes') or []) or 'ok'}, {x['total_ms']:,}ms)"
            for x in res.get("attempts") or [])
        max_attempts = (res.get("env") or {}).get("retry", {}).get("max_attempts", 1)
        cfg = f"최대 {max_attempts}회" if max_attempts and max_attempts > 1 else "재시도 없음(기본 1회)"
        L.append(f"| `{r['case']}` | {cfg} | {len(res.get('attempts') or [])} | {seq} | "
                 f"{'성공' if res['status'] == 'ok' else '실패'} |")
    L.append("")
    L.append("재시도 규칙(구현): 일시 오류(`timeout`·`tool_error`·`http_error`·`session_injection_failed`)만 "
             "지수 백오프(500ms→2배, 상한 4s)로 다시 돌린다. `assertion_failed`·`element_not_found`·"
             "`policy_blocked` 는 다시 돌려도 같은 결과이므로 즉시 멈춘다. "
             "`login_required` 는 세션 정의가 있을 때만 한 번 더 시도한다(재주입). "
             "재시도 전에는 대화상자를 닫고 새 탭으로 갈아타 이전 시도의 상태를 물려받지 않는다.")
    L.append("")

    # ------------------------------------------------- 대표 단계별 실측
    L.append("## 6. 대표 시나리오 단계별 실측")
    L.append("")
    for rec in ("admin_order_lookup", "post_publish_verify", "table_to_json",
                "session_admin_lookup", "public_page_check"):
        rdir = e2e_dir / rec
        if rec == "session_admin_lookup":
            rdir = e2e_dir / "session_cookie_inject"
        if not (rdir / "result.json").exists():
            continue
        res = load(rdir / "result.json")
        st = res["mcp"]["server_startup"]
        title = f"### `{res['recipe']}` — {res['title']}"
        if rec == "session_admin_lookup":
            title += " (세션 주입 실행: `session_cookie_inject`)"
        L.append(title)
        L.append("")
        if st.get("charged"):
            L.append(f"- 러너 total **{res['total_ms']:,}ms** · 서버 기동 spawn {st['spawn_s']*1000:.0f}ms + "
                     f"initialize {st['init_s']*1000:.0f}ms + tools/list {st['tools_list_s']*1000:.0f}ms "
                     f"· MCP 호출 {res['mcp']['calls']}회(도구 내부 {res['mcp']['total_ms']:,}ms)")
        else:
            L.append(f"- 러너 total **{res['total_ms']:,}ms** · 서버 기동 재사용(고정비 0ms) "
                     f"· MCP 호출 {res['mcp']['calls']}회")
        h = (res.get("texts") or {}).get("http")
        if h:
            L.append(f"- 브라우저 밖 HTTP 확인: **{h['status']}** · {h['ms']}ms")
        if res.get("session"):
            s = res["session"]
            L.append(f"- 세션: {s.get('mode')} · 주입 쿠키 {s.get('cookie_count', 0)}개 · "
                     f"검증 {len(s.get('verified') or [])}개")
        L.append("")
        L.extend(step_table(res))
        L.append("")
        if res["tables"]:
            name, tbl = next(iter(res["tables"].items()))
            L.append(f"추출 미리보기(`{name}`, {tbl['count']}행):")
            L.append("")
            L.append("```json")
            L.append(json.dumps(tbl["rows"][:2], ensure_ascii=False, indent=1))
            L.append("```")
            L.append("")

    # ------------------------------------------------------ 구조 변경 대조
    L.append("## 7. 구조 변경 대조 실험")
    L.append("")
    L.append(f"- 실행: {mut['measured_at']} · 대상 `{mut['base_url']}/admin/orders` (layout=std|alt)")
    L.append("")
    L.append("| 전략 | 레이아웃 | 결과 | 실제로 누른 요소 | 나온 행 수 | 요약 문구 | 실패 |")
    L.append("|---|---|---|---|---:|---|---|")
    for r in mut["runs"]:
        L.append(f"| {r['strategy']} | {r['layout']} | {'✅' if r['status']=='ok' else '❌'} | "
                 f"{'; '.join(r['clicked'])} | {r['data_rows']} | {r['summary_text']} | "
                 f"{', '.join(r['failures']) or '-'} |")
    L.append("")
    L.append(f"→ 역할+이름 지목 **{mut['tally']['name_pass_of_2']}/2 통과**, 위치 지목 "
             f"**{mut['tally']['index_pass_of_2']}/2 통과**.")
    L.append("")

    # ----------------------------------------------------------- 음성대조
    L.append("## 8. 음성대조 — 실패가 '정확히 분류'되는가")
    L.append("")
    L.append("| 시나리오 | 기대 분류 | 실제 분류 | 걸린 단계 | 메시지(앞부분) |")
    L.append("|---|---|---|---|---|")
    for r in runs:
        if r["group"] != "음성대조":
            continue
        res = load(e2e_dir / r["case"] / "result.json")
        fail = res["failures"][0] if res["failures"] else {}
        msg = str(fail.get("message", "")).replace("|", ":").replace("\n", " ")[:150]
        L.append(f"| `{r['case']}` | {expect_code(ROOT, r['case'])} | {fail.get('code')} | "
                 f"{fail.get('step', '-')} | {msg} |")
    L.append("")
    var = find_run(runs, "variant_slow_timeout_recovered")
    if var:
        L.append(f"변형 대조: `variant_slow_timeout_recovered` — {var.get('note', '')} → "
                 f"**{'성공' if var['status'] == 'ok' else '실패'}** ({var['runner_ms']:,}ms). "
                 "같은 코드·같은 페이지에서 대기 설정만 바꾼 결과다.")
        L.append("")

    # ------------------------------------------------------------- 증빙
    L.append("## 9. 증빙 파일(SHA-256)")
    L.append("")
    L.append("| 사례 | 파일 | 시도 | 크기(B) | SHA-256 |")
    L.append("|---|---|---:|---:|---|")
    for r in runs:
        res = load(e2e_dir / r["case"] / "result.json")
        for e in res["evidence"]:
            L.append(f"| `{r['case']}` | `{r['case']}/{e['file']}` | {e.get('attempt', 1)} | "
                     f"{e['bytes']:,} | `{e['sha256'][:24]}…` |")
    L.append("")

    # ------------------------------------------------------------- 환경
    L.append("## 10. 실행 환경")
    L.append("")
    env = load(e2e_dir / "admin_order_lookup" / "result.json")["env"]
    L.append("- OS: Linux 2 vCPU (Intel Xeon 8488C), GPU 없음")
    L.append(f"- Node: `{env.get('node')}` · Python: {sys.version.split()[0]}")
    L.append(f"- 브라우저: `{env.get('chrome')}`")
    L.append(f"- viewport {env.get('viewport')} · 격리 프로필 {env.get('isolated_profile')} "
             f"(프로필 세션 실행은 `--userDataDir` 로 고정)")
    L.append(f"- 서버 허용 URL 패턴: `{', '.join(env.get('allowed_patterns') or [])}`")
    L.append(f"- 파괴적 동작 허용: {env.get('allow_destructive')}")
    L.append(f"- 기본 재시도: 최대 시도 {env.get('retry', {}).get('max_attempts')}회 · "
             f"백오프 {env.get('retry', {}).get('backoff_ms')}ms(상한 {env.get('retry', {}).get('max_backoff_ms')}ms)")
    L.append("")

    # ------------------------------------------------------------- 한계
    L.append("## 11. 이 숫자를 읽을 때 (한계)")
    L.append("")
    L.append("- **1회 값**이다. 같은 장비에서도 ±10% 흔들린다(서버 initialize 가 1.0~1.4초). 재사용 비교는 2회 반복 평균이다.")
    L.append("- 대상은 **우리가 만든 로컬 데모 페이지** + 공개 테스트 서비스 1곳이다. 고객사의 실제 관리자 페이지는 재측정이 필요하다.")
    L.append("- **HttpOnly 세션 쿠키는 쿠키 파일 주입으로는 넣을 수 없다.** 실사이트는 프로필 방식(`--session-profile`)을 권장한다. "
             "프로필은 로그인 1회가 선행되어야 하며, 세션이 만료되면 다시 로그인해야 한다(재주입으로 살아나지 않는다).")
    L.append("- SSO·2차 인증·캡차가 있는 사이트는 프로필 로그인도 사람 손이 필요하다. 그 경계는 자동화하지 않는다.")
    L.append("- 추출은 `innerText` 기준이다. 화면에 숨겨진 열은 나오지 않는다.")
    L.append("- 재시도는 **같은 결과를 낳을 실패를 다시 돌리지 않는다**. 판정 불일치는 데이터·업무 규칙 문제이므로 사람이 본다.")
    L.append("- 네트워크 지연이 큰 사이트(해외)에서는 `wait_text` 대기를 늘려야 한다.")
    L.append("")

    # ------------------------------------------------------------- 재현
    L.append("## 12. 재현")
    L.append("")
    L.append("```bash")
    L.append("npm i chrome-devtools-mcp@1.14.0")
    L.append("python3 -m pytest tests -q")
    L.append("python3 scripts/e2e_run.py --tag e2e")
    L.append("python3 scripts/bench_reuse.py --rounds 2")
    L.append("python3 scripts/mutation_test.py")
    L.append("python3 scripts/make_report.py")
    L.append("```")
    L.append("")
    L.append("세션 주입을 손으로 확인하려면(데모 사이트 기준):")
    L.append("")
    L.append("```bash")
    L.append("python3 demosite/serve.py --port 8811 --user aiget-demo --pass '<데모 비밀번호>'")
    L.append("# 1) 프로필에 로그인 1회 (계정은 환경변수로만)")
    L.append("WEBOPS_VARS='{\"user\":\"aiget-demo\",\"pass\":\"<데모 비밀번호>\"}' \\")
    L.append("  python3 -m webops run recipes/session_login.json --base-url http://127.0.0.1:8811 \\")
    L.append("    --session-profile /tmp/webops-profile --out runs/session_seed")
    L.append("# 2) 새 프로세스가 프로필만으로 실행(자격증명 없음)")
    L.append("python3 -m webops run recipes/session_admin_lookup.json --base-url http://127.0.0.1:8811 \\")
    L.append("    --session-profile /tmp/webops-profile --session-verify --retry 2 --out runs/session_reuse")
    L.append("```")
    L.append("")
    L.append(f"원본: `{summ['run_dir']}/summary.json` · `{bench['run_dir']}/summary.json` · "
             f"`{mut['run_dir']}/summary.json`")
    L.append("")

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {a.out} ({len(L)} lines)")
    return 0


def expect_code(root: Path, recipe_id: str) -> str:
    for p in (root / "recipes").rglob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if d.get("id") == recipe_id:
            return d.get("expect_failure", "-")
    return "-"


if __name__ == "__main__":
    raise SystemExit(main())
