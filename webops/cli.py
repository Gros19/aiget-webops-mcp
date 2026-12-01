# -*- coding: utf-8 -*-
"""명령행 인터페이스.

  python3 -m webops doctor
  python3 -m webops recipes
  python3 -m webops session  --session-file /secure/cookies.json      # 세션 파일 점검(값 미출력)
  python3 -m webops run recipes/admin_order_lookup.json --base-url http://127.0.0.1:8811
  python3 -m webops run recipes/session_admin_lookup.json --base-url ... \\
        --session-profile /secure/chrome-profile --retry 2
  python3 -m webops run-all recipes --base-url ... --out runs/batch --reuse-server

세션 비밀값은 인자·환경변수로만 받고 시나리오 파일에는 넣지 않는다.
시나리오 변수도 `WEBOPS_VARS`(JSON)로 환경변수에서 넣을 수 있다(프로세스 인자에 남기지 않기).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from . import __version__, config, report, session as session_mod
from .mcp_client import MCPClient
from .retry import RetryPolicy
from .runner import Runner

ROOT = Path(__file__).resolve().parent.parent


def _allow_patterns(recipe: dict, base_url: str) -> list[str]:
    allow = recipe.get("server_allow_patterns")
    if allow is not None:
        return list(allow)
    host = (urlparse(base_url).hostname or "").lower()
    if not host:
        return []
    scheme = urlparse(base_url).scheme or "http"
    return [f"{scheme}://{host}:*/*"]


def _client(env: dict, recipe: dict, base_url: str, *, headed: bool = False,
            session=None, allow_patterns: list[str] | None = None) -> MCPClient:
    profile_dir = session.profile_dir if (session is not None and session.mode == "profile") else None
    isolated = bool(recipe.get("isolated", True))
    if profile_dir:
        isolated = False          # 프로필을 고정해야 세션이 남는다
    return MCPClient(
        node=env["node"],
        server=env["server"],
        chrome=env["chrome"],
        workspace=str(ROOT),
        allow_patterns=allow_patterns if allow_patterns is not None else _allow_patterns(recipe, base_url),
        block_patterns=recipe.get("server_block_patterns") or [],
        headless=not headed,
        isolated=isolated,
        viewport=recipe.get("viewport", "1280x720"),
        ld_library_path=env.get("ld_library_path"),
        profile_dir=profile_dir,
    )


def resolve_session(args):
    spec = session_mod.resolve(
        file=getattr(args, "session_file", None),
        profile=getattr(args, "session_profile", None),
        cookies=getattr(args, "session_cookie", None),
        allow_in_repo=bool(getattr(args, "allow_session_in_repo", False)),
    )
    if spec is not None and getattr(args, "session_verify", False):
        spec.verify = True
    return spec


def _retry_policy(args) -> RetryPolicy:
    return RetryPolicy(
        max_attempts=max(1, int(getattr(args, "retry", 1) or 1)),
        backoff_ms=int(getattr(args, "retry_backoff_ms", 500) or 500),
        max_backoff_ms=int(getattr(args, "retry_max_backoff_ms", 4000) or 4000),
    )


def cmd_doctor(args) -> int:
    env = config.resolve(vars(args))
    rep = config.doctor_report(env)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["ok"] else 1
    print(f"aiget-webops {__version__} · {rep['platform']}")
    for c in rep["checks"]:
        print(f"  {'OK ' if c['ok'] else 'X  '} {c['check']:<16} {c['detail']}")
    if not rep["ok"]:
        print("\n해결: `npm i chrome-devtools-mcp@1.14.0` 후 --server 로 경로를 넘기거나,"
              "\n      node/chrome 경로를 webops.config.json 또는 환경변수로 지정하세요.")
        return 1
    # 서버를 실제로 띄워 도구 수까지 확인
    recipe = {"viewport": "1280x720"}
    c = _client(env, recipe, args.probe_url or "http://127.0.0.1:1/")
    try:
        c.start()
        print(f"  OK  mcp_server       {c.server_info.get('name')} {c.server_info.get('version')} "
              f"· 도구 {len(c.tools)}개 · initialize {c.startup.get('init_s')}s")
    finally:
        c.close()
    return 0


def cmd_recipes(args) -> int:
    base = ROOT / "recipes"
    rows = []
    for p in sorted(base.rglob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        rows.append((str(p.relative_to(ROOT)), d.get("title", ""), len(d.get("steps") or []),
                     bool(d.get("negative")), bool(d.get("requires_session"))))
    if args.json:
        print(json.dumps([{"file": r[0], "title": r[1], "steps": r[2], "negative": r[3],
                           "requires_session": r[4]} for r in rows],
                         ensure_ascii=False, indent=2))
        return 0
    for f, t, n, neg, sess in rows:
        mark = "[음성대조] " if neg else ("[세션] " if sess else "")
        print(f"{mark}{f:<52} {t} ({n}단계)")
    return 0


def cmd_session(args) -> int:
    """세션 파일·프로필 점검. 값은 절대 출력하지 않는다."""
    try:
        spec = resolve_session(args)
    except session_mod.SessionError as e:
        print(json.dumps({"ok": False, "code": e.code, "message": str(e)}, ensure_ascii=False, indent=2))
        return 2
    if spec is None:
        print(json.dumps({"ok": False, "message": "세션 지정이 없다(--session-file / --session-profile / --session-cookie)"},
                         ensure_ascii=False, indent=2))
        return 1
    d = spec.describe()
    d["ok"] = True
    print(json.dumps(d, ensure_ascii=False, indent=2))
    return 0


def _load_recipe(path: Path) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    d.setdefault("id", path.stem)
    return d


def _vars_from(args) -> dict:
    out: dict = {}
    raw = os.environ.get("WEBOPS_VARS")
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                out.update({str(k): str(v) for k, v in parsed.items()})
        except json.JSONDecodeError:
            print("WEBOPS_VARS 가 JSON 이 아니다 — 무시한다", file=sys.stderr)
    for kv in getattr(args, "var", None) or []:
        if "=" in kv:
            k, v = kv.split("=", 1)
            out[k] = v
    return out


def _run_one(recipe_path: Path, args, out_dir: Path, *, client: MCPClient | None = None,
             session=None, allow_patterns: list[str] | None = None) -> tuple[int, dict]:
    recipe = _load_recipe(recipe_path)
    env = config.resolve(vars(args))
    out_dir.mkdir(parents=True, exist_ok=True)
    own_client = client is None
    if own_client:
        client = _client(env, recipe, args.base_url, headed=args.headed, session=session)
    try:
        if own_client:
            client.start()
        runner = Runner(
            client, recipe,
            base_url=args.base_url, out_dir=out_dir,
            vars_override=_vars_from(args),
            allow_destructive=args.allow_destructive,
            stop_on_failure=not args.keep_going,
            session=session,
            retry=_retry_policy(args),
        )
        runner.result.recipe_file = str(recipe_path)
        res = runner.run()
    finally:
        if own_client:
            client.close()
    payload = res.to_dict()
    payload["mcp"]["protocol"] = client.protocol
    payload["env"]["node"] = env.get("node")
    payload["env"]["chrome"] = env.get("chrome")
    (out_dir / "result.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    (out_dir / "report.md").write_text(report.render(res, recipe), encoding="utf-8")
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        mark = "성공" if res.status == "ok" else "실패"
        tries = f" · 시도 {len(res.attempts)}회" if len(res.attempts) > 1 else ""
        print(f"[{mark}] {res.recipe_id} · {res.total_ms}ms · 단계 {len(res.steps)} · "
              f"MCP {res.mcp.get('calls', 0)}회{tries} → {out_dir}")
        if res.session:
            s = res.session
            print(f"   세션 {s.get('mode')} ({s.get('source')}) · 쿠키 {s.get('cookie_count', 0)}개 · "
                  f"검증 {len(s.get('verified') or [])}개 · HttpOnly {s.get('http_only_count', 0)}개"
                  + (f" · 경고: {'; '.join(s.get('warnings') or [])}" if s.get("warnings") else ""))
        for s in res.steps:
            print(f"   {s.idx:>2} {s.action:<14} {s.ms:>5}ms  {s.status:<7} {s.detail[:90]}")
        for f in res.failures:
            print(f"   ! {f.get('code')}: {str(f.get('message'))[:160]}")
    return (0 if res.status == "ok" else 2), payload


def cmd_run(args) -> int:
    out = Path(args.out) if args.out else ROOT / "runs" / Path(args.recipe).stem
    try:
        session = resolve_session(args)
    except session_mod.SessionError as e:
        print(f"세션 준비 실패 [{e.code}] {e}", file=sys.stderr)
        return 3
    code, _ = _run_one(Path(args.recipe), args, Path(out), session=session)
    return code


def cmd_run_all(args) -> int:
    folder = Path(args.folder)
    files = sorted(folder.glob("*.json"))
    if not files:
        print(f"시나리오가 없다: {folder}", file=sys.stderr)
        return 1
    try:
        session = resolve_session(args)
    except session_mod.SessionError as e:
        print(f"세션 준비 실패 [{e.code}] {e}", file=sys.stderr)
        return 3

    env = config.resolve(vars(args))
    client = None
    patterns = None
    if args.reuse_server:
        # 프로세스 1개로 폴더 전체를 돈다. 서버의 URL 허용목록은 시나리오들의 합집합이어야 한다.
        patterns = []
        for f in files:
            for p in _allow_patterns(_load_recipe(f), args.base_url):
                if p not in patterns:
                    patterns.append(p)
        client = _client(env, {"viewport": "1280x720"}, args.base_url, headed=args.headed,
                         session=session, allow_patterns=patterns)
        client.start()

    summary = []
    worst = 0
    try:
        for f in files:
            out = Path(args.out) / f.stem if args.out else ROOT / "runs" / "batch" / f.stem
            code, payload = _run_one(f, args, Path(out), client=client, session=session,
                                     allow_patterns=patterns)
            worst = max(worst, code)
            summary.append({"recipe": payload["recipe"], "status": payload["status"],
                            "total_ms": payload["total_ms"],
                            "steps": len(payload["steps"]),
                            "mcp_calls": payload["mcp"].get("calls", 0),
                            "attempts": len(payload.get("attempts") or []),
                            "startup_charged": bool((payload["mcp"].get("server_startup") or {}).get("charged")),
                            "session_mode": (payload.get("session") or {}).get("mode"),
                            "failures": [x.get("code") for x in payload["failures"]],
                            "out": str(out)})
            if client is not None:
                client.reset_page(payload["env"].get("page_id"))
    finally:
        if client is not None:
            client.close()
    table = {"runs": summary,
             "ok_count": sum(1 for s in summary if s["status"] == "ok"),
             "total": len(summary),
             "reuse_server": bool(args.reuse_server),
             "server_runs_served": getattr(client, "runs_served", 0) if client is not None else None,
             "allow_patterns": patterns}
    if args.out:
        Path(args.out).mkdir(parents=True, exist_ok=True)
        (Path(args.out) / "summary.json").write_text(
            json.dumps(table, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(table, ensure_ascii=False, indent=2))
    return worst


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="webops", description="MCP 기반 웹 자동화 러너 (aiget)")
    p.add_argument("--version", action="version", version=f"aiget-webops {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--node")
    common.add_argument("--server")
    common.add_argument("--chrome")
    common.add_argument("--ld-library-path", dest="ld_library_path")

    session_args = argparse.ArgumentParser(add_help=False)
    session_args.add_argument("--session-file", dest="session_file",
                              help="쿠키 또는 Playwright storage_state JSON 경로(저장소 밖)")
    session_args.add_argument("--session-profile", dest="session_profile",
                              help="Chrome 프로필 디렉터리 경로(브라우저가 쿠키를 보관)")
    session_args.add_argument("--session-cookie", dest="session_cookie", action="append",
                              help="name=value 형식 즉시 지정(반복 가능). 환경변수 WEBOPS_SESSION_COOKIES 도 가능")
    session_args.add_argument("--allow-session-in-repo", dest="allow_session_in_repo",
                              action="store_true", help="저장소 안 경로의 세션 파일도 허용(권장하지 않음)")
    session_args.add_argument("--session-verify", dest="session_verify", action="store_true",
                              help="주입 뒤 브라우저가 들고 있는 쿠키 '이름'을 읽어 결과에 기록(값 제외)")

    d = sub.add_parser("doctor", help="실행 환경 점검", parents=[common])
    d.add_argument("--json", action="store_true")
    d.add_argument("--probe-url", default=None)
    d.set_defaults(func=cmd_doctor)

    r = sub.add_parser("recipes", help="시나리오 목록", parents=[common])
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_recipes)

    s = sub.add_parser("session", help="세션 파일·프로필 점검(값 미출력)", parents=[session_args])
    s.set_defaults(func=cmd_session)

    for name, func, helptext in (("run", cmd_run, "시나리오 1개 실행"),
                                 ("run-all", cmd_run_all, "폴더의 시나리오 전체 실행")):
        sp = sub.add_parser(name, help=helptext, parents=[common, session_args])
        if name == "run":
            sp.add_argument("recipe")
        else:
            sp.add_argument("folder")
        sp.add_argument("--base-url", required=True)
        sp.add_argument("--out")
        sp.add_argument("--var", action="append", help="변수 덮어쓰기 k=v (환경변수 WEBOPS_VARS 로도 가능)")
        sp.add_argument("--allow-destructive", action="store_true")
        sp.add_argument("--keep-going", action="store_true", help="실패해도 다음 단계 계속")
        sp.add_argument("--headed", action="store_true", help="브라우저 창을 띄운다(디버깅)")
        sp.add_argument("--retry", type=int, default=1, help="최대 시도 횟수(기본 1 = 재시도 없음)")
        sp.add_argument("--retry-backoff-ms", dest="retry_backoff_ms", type=int, default=500)
        sp.add_argument("--retry-max-backoff-ms", dest="retry_max_backoff_ms", type=int, default=4000)
        sp.add_argument("--json", action="store_true")
        if name == "run-all":
            sp.add_argument("--reuse-server", dest="reuse_server", action="store_true",
                            help="MCP 서버 프로세스 1개를 재사용(시나리오당 기동 고정비 제거)")
        sp.set_defaults(func=func)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "reuse_server", None) and not hasattr(args, "recipe"):
        setattr(args, "recipe", None)
    try:
        return args.func(args)
    except session_mod.SessionError as e:
        print(f"세션 오류 [{e.code}] {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
