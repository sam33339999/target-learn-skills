#!/usr/bin/env python3
"""target-learn 正式回測 — 出口條件判定（FRAMEWORK §12）。

cond1（應考門檻）= 最近回測 raw_score ≥ pass_line＋margin。
cond2（內化畢業）= 最近兩筆 tax_pp ≤ error_band_pp。
"""
import argparse
import json
import sys
from pathlib import Path

BRANCHES = {
    ("y", "y"): ("graduate", "畢業：兩條件皆成立，去考。"),
    ("y", "n"): ("ready", "可應考：拿證優先就直接去考（弱點資產留給下一張證照）；"
                          "追求完全內化才留下。預設建議：去考。"),
    ("n", "y"): ("knowledge_shift", "瓶頸已轉移到知識層：切換主軸到領域知識軌（FRAMEWORK §9）。"),
    ("n", "n"): ("training", "繼續訓練；若多圈後弱點稅不收斂，先確認知識底盤門檻，"
                             "再回 setup 檢查弱點假說與補償器（FRAMEWORK §12）。"),
}


def _read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def verdict(ns, pass_line=None, margin=None):
    """回傳判定 dict；缺前提時 raise ValueError。"""
    ns = Path(ns)
    model = json.loads((ns / "model.json").read_text(encoding="utf-8"))
    em = model.get("exam_meta") or {}
    if pass_line is None:
        pass_line = em.get("pass_line")
    if margin is None:
        margin = em.get("margin", 5)
    if pass_line is None:
        raise ValueError("缺及格線：model.json 無 exam_meta.pass_line，"
                         "請補 model 或用 --pass-line 指定")
    taxes = _read_jsonl(ns / "tax-curve.jsonl")
    if not taxes:
        raise ValueError("尚無正式回測紀錄（tax-curve.jsonl 為空），先跑一次回測")
    band = model["stats"]["error_band_pp"]
    last = taxes[-1]
    threshold = pass_line + margin
    cond1 = last["raw_score"] >= threshold
    cond2 = (len(taxes) >= 2
             and taxes[-1]["tax_pp"] <= band and taxes[-2]["tax_pp"] <= band)
    branch, rec = BRANCHES[("y" if cond1 else "n", "y" if cond2 else "n")]
    return {
        "retest": last.get("retest"),
        "raw_score": last["raw_score"],
        "threshold": threshold,
        "pass_line": pass_line,
        "margin": margin,
        "last_tax_pp": round(last["tax_pp"], 2),
        "error_band_pp": band,
        "cond1": cond1,
        "cond2": cond2,
        "branch": branch,
        "recommendation": rec,
    }


def cmd_verdict(args):
    try:
        v = verdict(args.ns, args.pass_line, args.margin)
    except (ValueError, FileNotFoundError) as e:
        print(str(e), file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(v, ensure_ascii=False, indent=1))
    else:
        print(f"[{v['branch']}] 裸答 {v['raw_score']}（門檻 {v['threshold']}）"
              f"｜弱點稅 {v['last_tax_pp']}pp（畢業判準 ≤{v['error_band_pp']}，需連續兩次）")
        print(v["recommendation"])
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="review.py", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verdict", help="出口條件四分支判定")
    v.add_argument("--ns", required=True)
    v.add_argument("--pass-line", type=float, dest="pass_line")
    v.add_argument("--margin", type=float)
    v.add_argument("--json", action="store_true")
    v.set_defaults(fn=cmd_verdict)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
