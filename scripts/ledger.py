#!/usr/bin/env python3
"""target-learn 資產帳本 — 迭代圈的機械性落帳。

四種紀錄（log）、內化狀態機（closed-set）、下一圈決策聚合（status）。
資產檔命名 = setup 契約（scripts/model.py ASSET_FILES）。
每圈必留痕（FRAMEWORK 原則 8）：圈末結算走本 CLI，不徒手改 JSONL。
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

# kind -> (檔名, 必填欄位)
LOG_KINDS = {
    "error": ("errors.jsonl", ["loop", "qid", "layer"]),
    "gap": ("knowledge-gaps.jsonl", ["loop", "qid", "topic"]),
    "loop": ("loop-ledger.jsonl",
             ["loop", "target_layer", "pre_error_rate", "post_error_rate",
              "n_pre", "n_post"]),
    "tax": ("tax-curve.jsonl", ["retest", "loop", "raw_score", "comp_score", "n"]),
}
STATES = ["未觸及", "訓練中", "短期通過", "已內化"]
CLOSED_SET = "closed-set.jsonl"


def _read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def _append_jsonl(path, rec):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _write_jsonl(path, rows):
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8")


def cmd_log(args):
    fname, required = LOG_KINDS[args.kind]
    rec = json.loads(Path(args.file).read_text(encoding="utf-8"))
    missing = [k for k in required if k not in rec]
    if missing:
        print(f"{args.kind} 紀錄缺欄位：" + ", ".join(missing), file=sys.stderr)
        return 1
    if args.kind == "loop":
        rec["delta_pp"] = round(rec["pre_error_rate"] - rec["post_error_rate"], 2)
    if args.kind == "tax":
        rec["tax_pp"] = round(rec["comp_score"] - rec["raw_score"], 2)
    rec["at"] = date.today().isoformat()
    _append_jsonl(Path(args.ns) / fname, rec)
    print(f"已落帳 {args.kind} → {fname}")
    return 0


def cmd_closed_set(args):
    path = Path(args.ns) / CLOSED_SET
    rows = _read_jsonl(path)
    index = {r["id"]: r for r in rows}

    if args.action == "add":
        if not args.layer or not args.label:
            print("add 需要 --layer 與 --label", file=sys.stderr)
            return 1
        if args.id in index:
            print(f"{args.id} 已存在，跳過")
            return 0
        rows.append({"id": args.id, "layer": args.layer, "label": args.label,
                     "state": "未觸及", "last_loop": None, "passed_loop": None})
        _write_jsonl(path, rows)
        print(f"已加入封閉集合：{args.id}（未觸及）")
        return 0

    if args.id not in index:
        print(f"未知元素 {args.id}", file=sys.stderr)
        return 1
    el = index[args.id]
    if args.loop is None:
        print(f"{args.action} 需要 --loop", file=sys.stderr)
        return 1

    if args.action == "touch":
        el["state"] = "訓練中"
    elif args.action == "fail":
        el["state"] = "訓練中"  # 任何狀態回退（遺忘偵測，FRAMEWORK §8）
        el["passed_loop"] = None
    elif args.action == "pass":
        if el["state"] == "短期通過":
            gap = args.loop - (el["passed_loop"] if el["passed_loop"] is not None
                               else args.loop)
            if gap < args.min_gap:
                print(f"{args.id}: 間隔不足（{gap} < {args.min_gap} 圈），"
                      f"尚不得標記已內化", file=sys.stderr)
                return 1
            el["state"] = "已內化"
        elif el["state"] == "已內化":
            pass  # 已是終態（間隔重測再通過），僅更新 last_loop
        else:
            el["state"] = "短期通過"
            el["passed_loop"] = args.loop
    el["last_loop"] = args.loop
    _write_jsonl(path, rows)
    print(f"{args.id} → {el['state']}")
    return 0


def cmd_status(args):
    ns = Path(args.ns)
    cs = _read_jsonl(ns / CLOSED_SET)
    errors = _read_jsonl(ns / "errors.jsonl")
    ledger = _read_jsonl(ns / "loop-ledger.jsonl")
    taxes = _read_jsonl(ns / "tax-curve.jsonl")
    gaps = _read_jsonl(ns / "knowledge-gaps.jsonl")

    by_state = {s: 0 for s in STATES}
    by_layer = {}
    for r in cs:
        by_state[r["state"]] = by_state.get(r["state"], 0) + 1
        L = by_layer.setdefault(r["layer"], {s: 0 for s in STATES})
        L[r["state"]] += 1
    internalized = by_state.get("已內化", 0)

    open_errors = {}
    for e in errors:
        open_errors[e["layer"]] = open_errors.get(e["layer"], 0) + 1

    status = {
        "last_loop": max((r["loop"] for r in ledger), default=None),
        "closed_set": {
            "total": len(cs),
            "by_state": by_state,
            "by_layer": by_layer,
            "internalization_score": (round(internalized / len(cs), 3)
                                      if cs else None),
        },
        "open_errors_by_layer": open_errors,
        "knowledge_gap_count": len(gaps),
        "last_tax": taxes[-1] if taxes else None,
    }

    # 練法止損（FRAMEWORK §8）：最近兩筆同靶向層且 Δ 皆低於門檻
    model_f = ns / "model.json"
    if len(ledger) >= 2 and model_f.exists():
        thr = json.loads(model_f.read_text(encoding="utf-8"))["stats"]["delta_zero_pp"]
        a, b = ledger[-2], ledger[-1]
        if (a["target_layer"] == b["target_layer"]
                and a["delta_pp"] < thr and b["delta_pp"] < thr):
            status["stop_loss"] = {
                "layer": b["target_layer"],
                "message": (f"連續兩圈 Δ<{thr}pp：判定訓練方式無效，"
                            f"回 model 換 {b['target_layer']} 的練法，勿加量硬刷"),
            }

    if args.json:
        print(json.dumps(status, ensure_ascii=False, indent=1))
    else:
        for k, v in status.items():
            print(f"{k}: {v}")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="ledger.py", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    lg = sub.add_parser("log", help="落帳（error/gap/loop/tax）")
    lg.add_argument("--ns", required=True)
    lg.add_argument("--kind", required=True, choices=sorted(LOG_KINDS))
    lg.add_argument("--file", required=True)
    lg.set_defaults(fn=cmd_log)

    cs = sub.add_parser("closed-set", help="內化狀態機（可回退、間隔晉升）")
    cs.add_argument("--ns", required=True)
    cs.add_argument("action", choices=["add", "touch", "pass", "fail"])
    cs.add_argument("--id", required=True)
    cs.add_argument("--layer")
    cs.add_argument("--label")
    cs.add_argument("--loop", type=int)
    cs.add_argument("--min-gap", type=int, default=2, dest="min_gap")
    cs.set_defaults(fn=cmd_closed_set)

    st = sub.add_parser("status", help="下一圈決策聚合＋練法止損偵測")
    st.add_argument("--ns", required=True)
    st.add_argument("--json", action="store_true")
    st.set_defaults(fn=cmd_status)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
