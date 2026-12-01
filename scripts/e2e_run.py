#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E2E 실측: 데모 사이트를 띄우고 대표·세션·재시도·음성대조 시나리오를 실제로 돌린다.

측정하는 것(전부 실측, 추정 없음)
  · CLI 전체 wall time (프로세스 기동 포함) · 러너가 잰 total_ms
  · 단계별 ms · MCP 호출 수 · 추출 행 수 · 증빙 이미지 크기
  · 세션: 주입한 쿠키 이름/검증 수/HttpOnly 건너뜀, 미주입·만료 시 분류
  · 재시도: 시도 횟수와 복구 여부
  · 실패 분류 코드와 메시지

세션 비밀값은 이 스크립트가 실행 중에만 만든다.
  · 데모 계정 비밀번호: 매 실행 난수(코드에 없음) → 데모 서버에만 전달
  · 세션 쿠키 파일·프로필: 저장소 밖 임시 디렉터리 → 실행 끝에 삭제
  · 시나리오 변수는 WEBOPS_VARS(환경변수)로 넘겨 프로세스 인자에 남기지 않는다

    python3 scripts/e2e_run.py [--tag e2e]
"""
import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "demosite"))

import serve  # noqa: E402

#: (id, 시나리오 파일, 묶음, 대상 base URL 또는 None, 공개 사이트 여부)
BASE_CASES = [
    {"id": "admin_order_lookup", "recipe": "recipes/admin_order_lookup.json", "group": "대표"},
    {"id": "post_publish_verify", "recipe": "recipes/post_publish_verify.json", "group": "대표"},
    {"id": "table_to_json", "recipe": "recipes/table_to_json.json", "group": "대표"},
    {"id": "public_page_check", "recipe": "recipes/public_page_check.json", "group": "대표",
     "base": "https://httpbin.org", "public": True},
    {"id": "neg_index_button", "recipe": "recipes/negative/neg_index_button.json", "group": "음성대조"},
    {"id": "neg_login_wall", "recipe": "recipes/negative/neg_login_wall.json", "group": "음성대조"},
    {"id": "neg_slow_timeout", "recipe": "recipes/negative/neg_slow_timeout.json", "group": "음성대조"},
    {"id": "neg_destructive_click", "recipe": "recipes/negative/neg_destructive_click.json",
     "group": "음성대조"},
]

#: 세션·재시도 사례는 실행 중에 만든 세션/변수에 의존하므로 아래에서 따로 조립한다.
SESSION_CASES = [
    {"id": "session_none", "recipe": "recipes/negative/neg_session_missing.json",
     "group": "세션", "session": None, "expect": "login_required",
     "expect_status": "failed",
     "note": "세션 미주입 → 보호 페이지는 login_required 로 차단"},
    {"id": "session_cookie_inject", "recipe": "recipes/session_admin_lookup.json",
     "group": "세션", "session": "valid", "expect_status": "ok",
     "note": "쿠키 파일 주입(비-HttpOnly 세션 쿠키) → 조회·추출·판정까지 성공"},
    {"id": "session_expired", "recipe": "recipes/negative/neg_session_expired.json",
     "group": "세션", "session": "expired", "expect": "login_required",
     "expect_status": "failed",
     "note": "위조·만료 토큰: 주입은 되지만 서버가 거부 → login_required"},
    {"id": "session_profile_seed", "recipe": "recipes/session_login.json",
     "group": "세션", "session": "profile", "expect_status": "ok",
     "note": "프로필에 로그인 1회(계정은 환경변수로만) — HttpOnly 쿠키까지 프로필에 저장"},
    {"id": "session_profile_reuse", "recipe": "recipes/session_admin_lookup.json",
     "group": "세션", "session": "profile", "verify": True, "expect_status": "ok",
     "note": "새 프로세스가 프로필만으로 로그인 없이 시작(자격증명 미전달)"},
    {"id": "flaky_no_retry", "recipe": "recipes/flaky_settle_retry.json",
     "group": "재시도", "vars": {"flaky_key": "no-retry"}, "expect": "timeout",
     "expect_status": "failed",
     "note": "503 첫 응답 — 재시도 없음 → timeout"},
    {"id": "flaky_retry", "recipe": "recipes/flaky_settle_retry.json",
     "group": "재시도", "vars": {"flaky_key": "retry"}, "retry": 2,
     "expect_status": "ok",
     "note": "같은 페이지에서 --retry 2 → 두 번째 시도에서 복구"},
]

#: 음성대조를 '고치면 통과한다'는 것을 같은 실행 안에서 보여주기 위한 변형
VARIANTS = [
    {"id": "variant_slow_timeout_recovered",
     "from": "recipes/negative/neg_slow_timeout.json",
     "patch": [("wait_text", "timeout_ms", 8000)],
     "note": "같은 지연 페이지에서 대기만 8000ms 로 늘린 경우"},
]


def apply_variant(spec: dict, out: Path) -> Path:
    d = json.loads((ROOT / spec["from"]).read_text(encoding="utf-8"))
    d["id"] = spec["id"]
    d["title"] = f"{d.get('title', '')} (변형)"
    for action, field, value in spec["patch"]:
        for st in d["steps"]:
            if st.get("action") == action:
                st[field] = value
    path = out / "recipes" / f"{spec['id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# ------------------------------------------------------------------ 세션 준비
def login_and_capture(base: str, user: str, password: str) -> list[dict]:
    """데모 서버에 실제 로그인 요청을 보내 Set-Cookie 를 받아 쿠키 목록으로 만든다.

    브라우저 없이 HTTP 만 쓰므로 '로그인 자체'와 '세션 주입'을 분리해 볼 수 있다.
    값은 반환값에만 있고 콘솔·결과 JSON 에는 쓰지 않는다.
    """
    body = json.dumps({"user": user, "password": password}).encode("utf-8")
    req = urllib.request.Request(base + "/api/session", data=body, method="POST",
                                headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = resp.headers.get_all("Set-Cookie") or []
    out = []
    for line in raw:
        parts = [p.strip() for p in line.split(";")]
        if "=" not in parts[0]:
            continue
        name, value = parts[0].split("=", 1)
        attrs = {}
        flags = set()
        for p in parts[1:]:
            if "=" in p:
                k, v = p.split("=", 1)
                attrs[k.strip().lower()] = v.strip()
            else:
                flags.add(p.lower())
        expires = None
        if "max-age" in attrs:
            try:
                expires = int(time.time()) + int(attrs["max-age"])
            except ValueError:
                expires = None
        out.append({
            "name": name, "value": value,
            "domain": "127.0.0.1", "path": attrs.get("path", "/"),
            "expires": expires,
            "httpOnly": "httponly" in flags,
            "secure": "secure" in flags,
            "sameSite": attrs.get("samesite", "Lax"),
        })
    return out


def write_session_file(path: Path, cookies: list[dict]) -> Path:
    path.write_text(json.dumps({"cookies": cookies}, ensure_ascii=False), encoding="utf-8")
    path.chmod(0o600)
    return path


# --------------------------------------------------------------------- 실행
def run_cli(recipe: str, base: str, out: Path, *, session=None, verify: bool = False,
            retry: int = 1, backoff_ms: int = 400, vars_env: dict | None = None) -> dict:
    cmd = [sys.executable, "-m", "webops", "run", recipe, "--base-url", base, "--out", str(out)]
    if session is not None:
        if session["mode"] == "profile":
            cmd += ["--session-profile", session["profile_dir"]]
        else:
            cmd += ["--session-file", session["file"]]
    if verify:
        cmd.append("--session-verify")
    if retry > 1:
        cmd += ["--retry", str(retry), "--retry-backoff-ms", str(backoff_ms)]
    env = dict(os.environ)
    if vars_env:
        env["WEBOPS_VARS"] = json.dumps(vars_env, ensure_ascii=False)

    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=240, env=env)
    wall = round(time.perf_counter() - t0, 3)
    res_path = out / "result.json"
    if not res_path.exists():
        return {"recipe": Path(recipe).stem, "recipe_file": recipe, "base_url": base,
                "exit_code": proc.returncode, "wall_s": wall, "status": "no_result",
                "runner_ms": 0, "steps": 0, "mcp_calls": 0, "failures": ["no_result"],
                "tables": {}, "evidence": 0, "evidence_bytes": 0, "http": None,
                "attempts": [], "session": {}, "recovered": False,
                "stdout_tail": (proc.stderr or proc.stdout or "")[-300:]}
    res = json.loads(res_path.read_text(encoding="utf-8"))
    return {
        "recipe": res["recipe"], "title": res.get("title", ""), "recipe_file": recipe,
        "base_url": base, "exit_code": proc.returncode, "wall_s": wall,
        "runner_ms": res["total_ms"], "status": res["status"], "steps": len(res["steps"]),
        "mcp_calls": res["mcp"]["calls"],
        "failures": [f["code"] for f in res["failures"]],
        "tables": {k: v["count"] for k, v in res["tables"].items()},
        "evidence": len(res["evidence"]), "evidence_bytes": sum(e["bytes"] for e in res["evidence"]),
        "http": (res["texts"] or {}).get("http"),
        "attempts": res.get("attempts") or [], "recovered": bool(res.get("recovered")),
        "session": res.get("session") or {},
        "startup": (res["mcp"].get("server_startup") or {}),
        "out": str(out.relative_to(ROOT)) if str(out).startswith(str(ROOT)) else str(out),
        "stdout_tail": proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="e2e")
    ap.add_argument("--port", type=int, default=0)
    a = ap.parse_args()

    user = "aiget-demo"
    password = secrets.token_urlsafe(12)          # 코드·시나리오에 남지 않는다
    serve.set_credentials(user, password)

    srv, base = serve.serve_in_thread(port=a.port)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    outroot = ROOT / "runs" / f"{a.tag}_{stamp}"
    outroot.mkdir(parents=True, exist_ok=True)
    session_dir = Path(tempfile.mkdtemp(prefix="webops-e2e-session-"))
    profile_dir = Path(tempfile.mkdtemp(prefix="webops-e2e-profile-"))
    print(f"데모 사이트 {base} · 결과 {outroot.relative_to(ROOT)}")
    print(f"세션 파일 {session_dir} · 프로필 {profile_dir} (저장소 밖, 실행 후 삭제)")

    cookies = login_and_capture(base, user, password)
    valid_file = write_session_file(session_dir / "state.json", cookies)
    expired = [dict(c) for c in cookies if c["name"] == serve.SESSION_COOKIE]
    for c in expired:
        c["value"] = "expired-or-forged-token"
    expired_file = write_session_file(session_dir / "expired.json", expired)
    print(f"세션 쿠키 {len(cookies)}개 확보(HttpOnly {sum(1 for c in cookies if c['httpOnly'])}개) "
          f"→ 파일 2종 작성")

    sessions = {
        "valid": {"mode": "file", "file": str(valid_file)},
        "expired": {"mode": "file", "file": str(expired_file)},
        "profile": {"mode": "profile", "profile_dir": str(profile_dir)},
    }

    rows = []
    try:
        for case in BASE_CASES:
            out = outroot / case["id"]
            r = run_cli(case["recipe"], case.get("base") or base, out)
            r.update({"case": case["id"], "group": case["group"],
                      "public_site": bool(case.get("public"))})
            rows.append(r)
            print(f"{'OK  ' if r['status'] == 'ok' else 'FAIL'} {r['case']:<26} "
                  f"wall {r['wall_s']:>5.2f}s · runner {r['runner_ms']:>5}ms · "
                  f"MCP {r['mcp_calls']:>2} · 증빙 {r['evidence']}장"
                  + (f" · {','.join(r['failures'])}" if r["failures"] else ""))

        for spec in VARIANTS:
            path = apply_variant(spec, outroot)
            out = outroot / spec["id"]
            r = run_cli(str(path), base, out)
            r.update({"case": spec["id"], "group": "변형", "variant_of": spec["from"],
                      "note": spec["note"]})
            rows.append(r)
            print(f"{'OK  ' if r['status'] == 'ok' else 'FAIL'} {r['case']:<26} "
                  f"wall {r['wall_s']:>5.2f}s · runner {r['runner_ms']:>5}ms ({spec['note']})")

        for case in SESSION_CASES:
            out = outroot / case["id"]
            session = sessions.get(case.get("session")) if case.get("session") else None
            vars_env = dict(case.get("vars") or {})
            if case["id"] == "session_profile_seed":
                vars_env.update({"user": user, "pass": password})
            r = run_cli(case["recipe"], base, out, session=session,
                        verify=bool(case.get("verify")),
                        retry=int(case.get("retry", 1)), vars_env=vars_env)
            r.update({"case": case["id"], "group": case["group"],
                      "expect_status": case.get("expect_status"),
                      "expect_failure": case.get("expect"),
                      "note": case.get("note")})
            r["classified_ok"] = (
                r["status"] == case.get("expect_status")
                and (case.get("expect") is None or r["failures"][:1] == [case["expect"]])
            )
            rows.append(r)
            print(f"{'OK  ' if r['status'] == 'ok' else 'FAIL'} {r['case']:<26} "
                  f"wall {r['wall_s']:>5.2f}s · runner {r['runner_ms']:>5}ms · "
                  f"시도 {len(r['attempts'])} · {','.join(r['failures']) or '-'} "
                  f"· 판정 {'일치' if r['classified_ok'] else '불일치'}")
    finally:
        srv.shutdown()
        shutil.rmtree(session_dir, ignore_errors=True)
        shutil.rmtree(profile_dir, ignore_errors=True)

    positive = [r for r in rows if r["group"] == "대표"]
    negative = [r for r in rows if r["group"] == "음성대조"]
    session_rows = [r for r in rows if r["group"] == "세션"]
    retry_rows = [r for r in rows if r["group"] == "재시도"]
    summary = {
        "base_url": base,
        "run_dir": str(outroot.relative_to(ROOT)),
        "measured_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "session_setup": {
            "cookies_captured": len(cookies),
            "http_only": sum(1 for c in cookies if c["httpOnly"]),
            "cookie_names": [c["name"] for c in cookies],
            "session_file": "저장소 밖 임시 파일(실행 후 삭제)",
            "profile_dir": "저장소 밖 임시 프로필(실행 후 삭제)",
        },
        "totals": {
            "runs": len(rows),
            "positive_ok": sum(1 for r in positive if r["status"] == "ok"),
            "positive_total": len(positive),
            "negative_classified": sum(1 for r in negative if r["status"] == "failed"),
            "negative_total": len(negative),
            "session_ok": sum(1 for r in session_rows if r["classified_ok"]),
            "session_total": len(session_rows),
            "retry_ok": sum(1 for r in retry_rows if r["classified_ok"]),
            "retry_total": len(retry_rows),
            "runner_ms_sum": sum(r["runner_ms"] for r in rows),
            "mcp_calls_sum": sum(r["mcp_calls"] for r in rows),
            "evidence_images": sum(r["evidence"] for r in rows),
            "evidence_bytes": sum(r["evidence_bytes"] for r in rows),
        },
        "runs": rows,
    }
    (outroot / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                          encoding="utf-8")

    md = ["# E2E 실측 요약", "",
          f"- 실행: {summary['measured_at']}", f"- 대상: {base}",
          f"- 대표 **{summary['totals']['positive_ok']}/{summary['totals']['positive_total']}**"
          f" · 음성대조 **{summary['totals']['negative_classified']}/{summary['totals']['negative_total']}**"
          f" · 세션 **{summary['totals']['session_ok']}/{summary['totals']['session_total']}**"
          f" · 재시도 **{summary['totals']['retry_ok']}/{summary['totals']['retry_total']}**",
          f"- 러너 소요 합계 **{summary['totals']['runner_ms_sum']:,}ms** · MCP **{summary['totals']['mcp_calls_sum']}회**"
          f" · 증빙 **{summary['totals']['evidence_images']}장 / {summary['totals']['evidence_bytes']:,}B**", "",
          "| 사례 | 묶음 | 결과 | wall(s) | runner(ms) | 단계 | MCP | 시도 | 실패 분류 | 판정 |",
          "|---|---|---|---:|---:|---:|---:|---:|---|---|"]
    for r in rows:
        md.append(f"| `{r['case']}` | {r['group']} | {'✅' if r['status'] == 'ok' else '❌'} | "
                  f"{r['wall_s']} | {r['runner_ms']:,} | {r['steps']} | {r['mcp_calls']} | "
                  f"{len(r.get('attempts') or [])} | {', '.join(r['failures']) or '-'} | "
                  f"{'일치' if r.get('classified_ok', True) else '불일치'} |")
    (outroot / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"summary": str((outroot / 'summary.json').relative_to(ROOT)),
                      "totals": summary["totals"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
