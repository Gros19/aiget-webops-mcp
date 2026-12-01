# -*- coding: utf-8 -*-
"""실행 환경(노드·MCP 서버·Chrome) 경로 해석.

우선순위: 명령행 인자 > 환경변수 > webops.config.json > 자동 탐색
환경변수: WEBOPS_NODE, WEBOPS_SERVER, WEBOPS_CHROME, WEBOPS_LD_LIBRARY_PATH
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "webops.config.json"

SERVER_REL = Path(
    "node_modules/chrome-devtools-mcp/out/Default/gen/src/bin/chrome-devtools-mcp.js"
)

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]


def _file_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def _first_existing(paths: list[str | None]) -> str | None:
    for p in paths:
        if p and Path(p).exists():
            return str(p)
    return None


def resolve(cli: dict | None = None) -> dict:
    """해석된 실행 환경 dict 반환. 못 찾으면 값이 None."""
    cli = cli or {}
    cfg = _file_config()

    node = (cli.get("node") or os.environ.get("WEBOPS_NODE") or cfg.get("node")
            or shutil.which("node")
            or _first_existing([str(ROOT / ".tools/node/bin/node"),
                                str(ROOT.parent.parent / ".tools/node/bin/node")]))

    server = cli.get("server") or os.environ.get("WEBOPS_SERVER") or cfg.get("server")
    if not server:
        server = _first_existing([
            str(ROOT / SERVER_REL),
            str(ROOT.parent / SERVER_REL),
            str(ROOT.parent.parent / "scratch/cdmcp" / SERVER_REL),
        ])

    chrome = (cli.get("chrome") or os.environ.get("WEBOPS_CHROME") or cfg.get("chrome")
              or _first_existing(CHROME_CANDIDATES))
    if not chrome:
        # Playwright 캐시의 chrome-headless-shell (리스 컨테이너에서 전체 Chromium 이 안 뜨는 경우 대안)
        base = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", Path.home() / ".cache/ms-playwright"))
        cands = sorted(base.glob("chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"))
        if cands:
            chrome = str(cands[-1])

    ld = (cli.get("ld_library_path") or os.environ.get("WEBOPS_LD_LIBRARY_PATH")
          or cfg.get("ld_library_path"))
    if not ld and sys.platform.startswith("linux"):
        cand = _first_existing([str(ROOT / ".tools/deblibs/libs"),
                                str(ROOT.parent.parent / ".tools/deblibs/libs")])
        ld = cand

    return {
        "node": node,
        "server": server,
        "chrome": chrome,
        "ld_library_path": ld,
        "config_file": str(CONFIG_FILE) if CONFIG_FILE.exists() else None,
        "platform": f"{sys.platform} {sys.version.split()[0]}",
    }


def doctor_report(env: dict) -> dict:
    """환경 점검 결과(서버 기동 없이 확인 가능한 것)."""
    checks = []

    def add(name, ok, detail):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    add("node", bool(env.get("node")), env.get("node") or "찾지 못함")
    add("mcp_server", bool(env.get("server") and Path(env["server"]).exists()),
        env.get("server") or "찾지 못함")
    add("chrome", bool(env.get("chrome") and Path(env["chrome"]).exists()),
        env.get("chrome") or "찾지 못함(전체 Chromium 또는 chrome-headless-shell 필요)")
    add("ld_library_path", True, env.get("ld_library_path") or "(불필요 또는 미설정)")
    return {"platform": env.get("platform"), "checks": checks,
            "ok": all(c["ok"] for c in checks if c["check"] != "ld_library_path")}
