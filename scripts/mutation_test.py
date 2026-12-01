#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""구조 변경 대조 실험: '역할+이름' 지목 vs '위치(인덱스)' 지목.

같은 페이지(/admin/orders)를 두 레이아웃으로 제공한다.
  · std : 조회 → 초기화 순서, 폼이 표 위
  · alt : 초기화 → 조회 순서, 표가 폼 위(래퍼 div 추가)

전략 A(이름) : button "조회" 를 이름으로 지목
전략 B(위치) : button 중 index 1 을 지목

기대: A 는 두 레이아웃 모두 통과, B 는 한쪽에서 다른 버튼(초기화)을 눌러 실패.
결과는 runs/mutation_<stamp>/summary.json · summary.md 에 남긴다.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "demosite"))

import serve  # noqa: E402

BASE_RECIPE = ROOT / "recipes" / "admin_order_lookup.json"


def index_variant(dst: Path) -> Path:
    """admin_order_lookup 을 'index 1 버튼' 지목으로 바꾼 사본 생성."""
    d = json.loads(BASE_RECIPE.read_text(encoding="utf-8"))
    d["id"] = "admin_order_lookup_index"
    d["title"] = "관리자 주문 조회 (위치 지목 대조군)"
    for s in d["steps"]:
        if s.get("action") == "click" and (s.get("target") or {}).get("name") == "조회":
            s["target"] = {"role": "button", "index": 1}
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    return dst


def run(recipe: Path, layout: str, base: str, out: Path) -> dict:
    t0 = time.perf_counter()
    subprocess.run([sys.executable, "-m", "webops", "run", str(recipe), "--base-url", base,
                    "--out", str(out), "--var", f"layout={layout}"],
                   cwd=ROOT, capture_output=True, text=True, timeout=180)
    wall = round(time.perf_counter() - t0, 3)
    res = json.loads((out / "result.json").read_text(encoding="utf-8"))
    rows = res["tables"].get("orders", {}).get("rows") or []
    summary_text = res["texts"].get("summary")
    clicked = [s.get("target", "") for s in res["steps"] if s["action"] == "click"]
    return {"strategy": "name" if recipe.name == "admin_order_lookup.json" else "index",
            "layout": layout, "status": res["status"], "runner_ms": res["total_ms"],
            "wall_s": wall, "data_rows": max(len(rows) - 1, 0) if rows else None,
            "summary_text": summary_text, "clicked": clicked,
            "failures": [f["code"] for f in res["failures"]],
            "out": str(out.relative_to(ROOT))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0)
    a = ap.parse_args()
    srv, base = serve.serve_in_thread(port=a.port)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    outroot = ROOT / "runs" / f"mutation_{stamp}"
    outroot.mkdir(parents=True, exist_ok=True)
    idx_recipe = index_variant(outroot / "recipe_index_variant.json")
    print(f"데모 사이트 {base} · 결과 {outroot.relative_to(ROOT)}")
    runs = []
    try:
        for layout in ("std", "alt"):
            runs.append(run(BASE_RECIPE, layout, base, outroot / f"name_{layout}"))
            runs.append(run(idx_recipe, layout, base, outroot / f"index_{layout}"))
    finally:
        srv.shutdown()

    by = {(r["strategy"], r["layout"]): r for r in runs}
    tally = {}
    for strat in ("name", "index"):
        tally[strat] = sum(1 for lay in ("std", "alt") if by[(strat, lay)]["status"] == "ok")
    summary = {"base_url": base, "measured_at": time.strftime("%Y-%m-%d %H:%M:%S"),
               "run_dir": str(outroot.relative_to(ROOT)),
               "tally": {f"{k}_pass_of_2": v for k, v in tally.items()}, "runs": runs}
    (outroot / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                          encoding="utf-8")
    md = ["# 구조 변경 대조 실험 (역할+이름 vs 위치)", "",
          f"- 실행: {summary['measured_at']}", f"- 대상: {base}/admin/orders (layout=std|alt)", "",
          "| 전략 | 레이아웃 | 결과 | 누른 요소 | 나온 행 수 | 요약 문구 | 실패 |",
          "|---|---|---|---|---:|---|---|"]
    for r in runs:
        md.append(f"| {r['strategy']} | {r['layout']} | {'✅' if r['status']=='ok' else '❌'} | "
                  f"{'; '.join(r['clicked'])} | {r['data_rows']} | {r['summary_text']} | "
                  f"{', '.join(r['failures']) or '-'} |")
    md += ["", f"- 역할+이름 지목: **{tally['name']}/2 통과**",
           f"- 위치(인덱스) 지목: **{tally['index']}/2 통과**"]
    (outroot / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"summary": str((outroot / 'summary.json').relative_to(ROOT)),
                      "tally": summary["tally"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
