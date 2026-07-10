#!/usr/bin/env python3
"""target-learn 儀表板生成器 — 唯讀消費狀態資產，產出單檔 HTML。

依賴方向鐵律（FRAMEWORK §4）：本工具只讀資產，永不回寫。
資料嵌入模板（scripts/dashboard_template.html 的 __DATA__），可 file:// 直開。
"""
import argparse
import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATES = ["未觸及", "訓練中", "短期通過", "已內化"]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def collect(ns):
    ns = Path(ns)
    model = json.loads((ns / "model.json").read_text(encoding="utf-8"))
    taxes = _read_jsonl(ns / "tax-curve.jsonl")
    ledger = _read_jsonl(ns / "loop-ledger.jsonl")
    cs = _read_jsonl(ns / "closed-set.jsonl")
    errors = _read_jsonl(ns / "errors.jsonl")
    gaps = _read_jsonl(ns / "knowledge-gaps.jsonl")

    review = _load("review")
    try:
        v = review.verdict(ns)
        verdict_error = None
    except (ValueError, FileNotFoundError) as e:
        v = None
        verdict_error = str(e)

    bank = _load("bank")
    pool = bank.load_pool(ns)
    eligible = sum(1 for q in pool if bank.review_eligible(q))
    per = model["stats"]["min_retest_n"]

    by_state = {s: 0 for s in STATES}
    for r in cs:
        by_state[r["state"]] = by_state.get(r["state"], 0) + 1
    open_errors = {}
    for e in errors:
        open_errors[e["layer"]] = open_errors.get(e["layer"], 0) + 1

    stop_loss = None
    thr = model["stats"]["delta_zero_pp"]
    if len(ledger) >= 2:
        a, b = ledger[-2], ledger[-1]
        if (a["target_layer"] == b["target_layer"]
                and a["delta_pp"] < thr and b["delta_pp"] < thr):
            stop_loss = {"layer": b["target_layer"],
                         "message": f"連續兩圈 Δ<{thr}pp——換練法，勿加量硬刷"}

    return {
        "exam": model["exam"],
        "weakness": model["weakness"],
        "generated_at": date.today().isoformat(),
        "stats_params": model["stats"],
        "layers": [{"id": l["id"], "name": l["name"]} for l in model["layers"]],
        "verdict": v,
        "verdict_error": verdict_error,
        "tax_curve": taxes,
        "loops": ledger,
        "closed_set": {
            "total": len(cs),
            "by_state": by_state,
            "score": (round(by_state["已內化"] / len(cs), 3) if cs else None),
        },
        "open_errors_by_layer": open_errors,
        "knowledge_gap_count": len(gaps),
        "pool": {"total": len(pool), "review_eligible": eligible,
                 "per_retest": per, "remaining_retests": eligible // per},
        "stop_loss": stop_loss,
    }


def cmd_build(args):
    data = collect(args.ns)
    template = (HERE / "dashboard_template.html").read_text(encoding="utf-8")
    html = template.replace("__DATA__", json.dumps(data, ensure_ascii=False))
    out = Path(args.ns) / "dashboard.html"
    out.write_text(html, encoding="utf-8")
    print(f"已產出 {out}（唯讀快照，重跑即更新）")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="dashboard.py", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="聚合資產並產出 dashboard.html")
    b.add_argument("--ns", required=True)
    b.set_defaults(fn=cmd_build)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
