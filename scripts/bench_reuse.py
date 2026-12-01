#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MCP 서버 프로세스 재사용 전/후 비교(실측).

같은 시나리오 3종을 두 방식으로 돌려 '시나리오당 고정비'를 잰다.
  A) cold        : 시나리오마다 새 프로세스 (spawn + initialize + tools/list 를 매번 지불)
  B) warm_mixed  : `run-all --reuse-server` — 프로세스 1개로 3종을 연속 실행
  C) warm_repeat : 같은 시나리오 3회를 프로세스 1개로 실행(정상상태 비용 확인)

  python3 scripts/bench_reuse.py [--rounds 2]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "demosite"))

import serve  # noqa: E402

MIXED = ["admin_order_lookup", "table_to_json", "post_publish_verify"]
REPEAT = "admin_order_lookup"


def _folder(tmp: Path, recipes: list[str]) -> Path:
    d = tmp / ("f_" + "_".join(Path(r).stem for r in recipes) + f"_{time.time_ns()}")
    d.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(recipes):
        src = ROOT / "recipes" / f"{r}.json"
        if len(set(recipes)) != len(recipes):
            dst = d / f"{Path(r).stem}_{i + 1}.json"     # 중복 실행용 이름
        else:
            dst = d / src.name
        dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return d


def _result(out: Path) -> dict:
    p = out / "result.json"
    if not p.exists():
        return {}
    r = json.loads(p.read_text(encoding="utf-8"))
    st = r["mcp"].get("server_startup") or {}
    fixed_ms = 0
    if st.get("charged"):
        fixed_ms = round((st.get("spawn_s", 0) + st.get("init_s", 0) + st.get("tools_list_s", 0)) * 1000)
    return {"recipe": r["recipe"], "status": r["status"], "total_ms": r["total_ms"],
            "mcp_calls": r["mcp"]["calls"], "startup": st, "fixed_ms": fixed_ms}


def run_cold(recipes: list[str], base: str, outroot: Path) -> dict:
    t0 = time.perf_counter()
    rows = []
    for r in recipes:
        out = outroot / f"cold_{r}_{time.time_ns()}"
        subprocess.run([sys.executable, "-m", "webops", "run", f"recipes/{r}.json",
                        "--base-url", base, "--out", str(out)],
                       cwd=ROOT, capture_output=True, text=True, timeout=240)
        rows.append(_result(out))
    wall = round(time.perf_counter() - t0, 3)
    return {"arm": "cold", "wall_s": wall, "runs": rows}


def run_warm(recipes: list[str], base: str, outroot: Path, tmp: Path, label: str) -> dict:
    folder = _folder(tmp, recipes)
    out = outroot / f"{label}_{time.time_ns()}"
    t0 = time.perf_counter()
    proc = subprocess.run([sys.executable, "-m", "webops", "run-all", str(folder),
                           "--base-url", base, "--reuse-server", "--out", str(out)],
                          cwd=ROOT, capture_output=True, text=True, timeout=300)
    wall = round(time.perf_counter() - t0, 3)
    rows = []
    for d in sorted(p for p in out.iterdir() if p.is_dir()):
        rows.append(_result(d))
    served = None
    try:
        served = json.loads((out / "summary.json").read_text(encoding="utf-8")).get("server_runs_served")
    except (OSError, json.JSONDecodeError):
        pass
    return {"arm": label, "wall_s": wall, "runs": rows, "server_runs_served": served,
            "exit_code": proc.returncode}


def summarize(arms: list[dict], mixed_ids: list[str]) -> dict:
    def fixed(arm):
        return [r.get("fixed_ms", 0) for r in arm["runs"]]

    cold = [a for a in arms if a["arm"] == "cold"]
    warm = [a for a in arms if a["arm"] == "warm_mixed"]
    rep = [a for a in arms if a["arm"] == "warm_repeat"]
    return {
        "mixed_recipes": mixed_ids,
        "cold": {"wall_s": [a["wall_s"] for a in cold],
                 "fixed_ms_per_run": [fixed(a) for a in cold],
                 "runner_ms": [[r["total_ms"] for r in a["runs"]] for a in cold]},
        "warm_mixed": {"wall_s": [a["wall_s"] for a in warm],
                       "fixed_ms_per_run": [fixed(a) for a in warm],
                       "runner_ms": [[r["total_ms"] for r in a["runs"]] for a in warm]},
        "warm_repeat": {"wall_s": [a["wall_s"] for a in rep],
                        "fixed_ms_per_run": [fixed(a) for a in rep],
                        "runner_ms": [[r["total_ms"] for r in a["runs"]] for a in rep]},
        "mean": {
            "cold_wall_s": round(sum(a["wall_s"] for a in cold) / max(len(cold), 1), 3),
            "warm_mixed_wall_s": round(sum(a["wall_s"] for a in warm) / max(len(warm), 1), 3),
            "cold_fixed_ms_mean": round(sum(sum(fixed(a)) for a in cold) / max(len(cold), 1)
                                        / max(len(mixed_ids), 1), 1),
            "warm_fixed_ms_total": round(sum(sum(fixed(a)) for a in warm) / max(len(warm), 1), 1),
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=2)
    a = ap.parse_args()

    srv, base = serve.serve_in_thread(port=0)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    outroot = ROOT / "runs" / f"bench_{stamp}"
    outroot.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="webops-bench-"))
    print(f"데모 사이트 {base} · 결과 {outroot.relative_to(ROOT)}")
    arms = []
    try:
        for i in range(a.rounds):
            c = run_cold(MIXED, base, outroot)
            w = run_warm(MIXED, base, outroot, tmp, "warm_mixed")
            r = run_warm([REPEAT] * 3, base, outroot, tmp, "warm_repeat")
            arms += [c, w, r]
            saved = round(c["wall_s"] - w["wall_s"], 3)
            print(f"round {i + 1}: cold {c['wall_s']:.2f}s · warm {w['wall_s']:.2f}s "
                  f"· 절감 {saved:.2f}s · repeat {r['wall_s']:.2f}s")
    finally:
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)

    summary = {
        "measured_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "base_url": base,
        "run_dir": str(outroot.relative_to(ROOT)),
        "rounds": a.rounds,
        "arms": arms,
    }
    summary.update(summarize(arms, MIXED))
    (outroot / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                          encoding="utf-8")

    m = summary["mean"]
    per_run = round((m["cold_wall_s"] - m["warm_mixed_wall_s"]) / max(len(MIXED), 1), 3)
    md = ["# 프로세스 재사용 실측", "",
          f"- 실행: {summary['measured_at']} · 반복 {a.rounds}회 평균",
          f"- 시나리오: {', '.join('`' + x + '`' for x in MIXED)} (3종)",
          f"- cold(매번 새 프로세스) 평균 wall **{m['cold_wall_s']}s** · "
          f"warm(프로세스 1개) 평균 wall **{m['warm_mixed_wall_s']}s**",
          f"- 3종 1회당 절감 **{round(m['cold_wall_s'] - m['warm_mixed_wall_s'], 3)}s** "
          f"(시나리오 1건당 약 **{per_run}s**)",
          f"- cold 의 시나리오당 고정비 mean **{m['cold_fixed_ms_mean']}ms**, "
          f"warm 에서 두 번째부터 0ms", "",
          "| 방식 | wall(s) | 시나리오별 total_ms | 시나리오별 고정비(ms) |", "|---|---:|---|---|"]
    for arm in arms:
        md.append(f"| {arm['arm']} | {arm['wall_s']} | "
                  f"{', '.join(str(r.get('total_ms')) for r in arm['runs'])} | "
                  f"{', '.join(str(r.get('fixed_ms')) for r in arm['runs'])} |")
    (outroot / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"run_dir": str(outroot.relative_to(ROOT)), "mean": m,
                      "saved_per_run_s": per_run}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
