#!/usr/bin/env python3
"""target-learn 題庫工具鏈 — 機械性操作 CLI。

池檔：<ns>/bank/imported.jsonl（gitignore）與 generated.jsonl（可提交）。
canonical 格式見 docs/question-bank-pipeline.md §2。
"""
import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from datetime import date
from pathlib import Path

TIERS = {"official", "verified", "unverified"}
SOURCE_TYPES = {"imported", "generated"}
DIFFICULTIES = {"easy", "medium", "hard"}
REQUIRED = ["id", "source", "stem", "options", "claimed_answer",
            "validity_tier", "layer_tags", "difficulty", "polluted", "used_in"]
POOL_FILES = {"imported": "imported.jsonl", "generated": "generated.jsonl"}


def validate_question(q):
    errs = []
    for k in REQUIRED:
        if k not in q:
            errs.append(f"缺少欄位 {k}")
    if errs:
        return errs
    src = q["source"]
    if not isinstance(src, dict) or src.get("type") not in SOURCE_TYPES:
        errs.append("source.type 必須是 imported 或 generated")
    if not str(src.get("origin", "")).strip():
        errs.append("source.origin 不得為空")
    if not isinstance(q["options"], dict) or len(q["options"]) < 2:
        errs.append("options 至少需要 2 個選項")
    elif q["claimed_answer"] not in q["options"]:
        errs.append("claimed_answer 不在 options 內")
    if q["validity_tier"] not in TIERS:
        errs.append("validity_tier 必須是 official/verified/unverified")
    if src.get("type") == "generated":
        if not str(q.get("evidence", "")).strip():
            errs.append("生成題 evidence 必填（可溯源生題，spec §4）")
        if q["validity_tier"] == "official":
            errs.append("生成題不得標 official")
    if not isinstance(q["layer_tags"], list) or not q["layer_tags"]:
        errs.append("layer_tags 必須是非空列表")
    if q["difficulty"] not in DIFFICULTIES:
        errs.append("difficulty 必須是 easy/medium/hard")
    if not isinstance(q["polluted"], bool):
        errs.append("polluted 必須是布林值")
    if not isinstance(q["used_in"], list):
        errs.append("used_in 必須是列表")
    return errs


def _bank_dir(ns):
    d = Path(ns) / "bank"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_pool(ns):
    qs = []
    for fname in POOL_FILES.values():
        f = _bank_dir(ns) / fname
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    qs.append(json.loads(line))
    return qs


def save_pool(ns, questions):
    buckets = {"imported": [], "generated": []}
    for q in questions:
        buckets[q["source"]["type"]].append(q)
    for stype, fname in POOL_FILES.items():
        lines = [json.dumps(q, ensure_ascii=False) for q in buckets[stype]]
        (_bank_dir(ns) / fname).write_text(
            "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def _read_questions_file(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data if isinstance(data, list) else [data]


def cmd_validate(args):
    qs = _read_questions_file(args.file)
    bad = 0
    for i, q in enumerate(qs):
        errs = validate_question(_assign_id(dict(q)))  # 預檢與 add 同步：缺 id 視為將自動指派
        if errs:
            bad += 1
            print(f"[{i}] {q.get('id', '(no id)')}: " + "; ".join(errs))
    print(f"共 {len(qs)} 題，{bad} 題不合法")
    return 1 if bad else 0


def _stem_key(stem):
    return " ".join(str(stem).split()).lower()


def _assign_id(q):
    if not q.get("id"):
        h = hashlib.sha256(_stem_key(q["stem"]).encode()).hexdigest()[:8]
        q["id"] = f"q-{h}"
    return q


def cmd_add(args):
    incoming = _read_questions_file(args.file)
    pool = load_pool(args.ns)
    seen = {_stem_key(q["stem"]) for q in pool}
    added, skipped, bad = 0, 0, 0
    for q in incoming:
        _assign_id(q)
        errs = validate_question(q)
        if errs:
            bad += 1
            print(f"{q['id']}: " + "; ".join(errs))
            continue
        if _stem_key(q["stem"]) in seen:
            skipped += 1
            continue
        seen.add(_stem_key(q["stem"]))
        pool.append(q)
        added += 1
    if not bad:
        save_pool(args.ns, pool)
    print(f"新增 {added}、重複跳過 {skipped}、不合法 {bad}"
          + ("（含不合法題，整批未入池）" if bad else ""))
    return 1 if bad else 0


def review_eligible(q):
    return q["validity_tier"] in ("official", "verified") and not q["polluted"]


def cmd_sample(args):
    pool = load_pool(args.ns)
    if args.purpose == "review":
        cand = [q for q in pool if review_eligible(q)]
    else:
        cand = [q for q in pool if q["validity_tier"] == "unverified" or q["polluted"]]
    if args.layer:
        cand = [q for q in cand if args.layer in q["layer_tags"]]
    rng = random.Random(args.seed)
    if len(cand) < args.count:
        if args.purpose == "review":
            print(f"回測池不足：需 {args.count}、僅 {len(cand)} 題合格"
                  f"（統計紀律，先跑匯入/生題管線）", file=sys.stderr)
            return 1
        print(f"練習池僅 {len(cand)} 題，全數給出", file=sys.stderr)
        picked = cand
    else:
        picked = rng.sample(cand, args.count)
    print(json.dumps(picked, ensure_ascii=False, indent=1))
    return 0


def _mutate(ns, ids, fn):
    """對指定 id 套用 fn；任何 id 不存在或 fn 失敗即整批不寫、exit 1。"""
    pool = load_pool(ns)
    index = {q["id"]: q for q in pool}
    missing = [i for i in ids if i not in index]
    if missing:
        print("未知 id：" + ", ".join(missing), file=sys.stderr)
        return 1
    for i in ids:
        code = fn(index[i])
        if code:
            return code
    save_pool(ns, pool)
    return 0


def cmd_pollute(args):
    def fn(q):
        q["polluted"] = True
        if args.context not in q["used_in"]:
            q["used_in"].append(args.context)
        return 0
    return _mutate(args.ns, [i.strip() for i in args.ids.split(",") if i.strip()], fn)


def cmd_flag(args):
    def fn(q):
        q["validity_tier"] = "unverified"
        q.setdefault("flags", []).append(
            {"note": args.note, "at": date.today().isoformat()})
        return 0
    return _mutate(args.ns, [args.id], fn)


def cmd_promote(args):
    def fn(q):
        if not str(q.get("evidence", "")).strip():
            print(f"{q['id']}: evidence 為空，不得晉升（先補 evidence）", file=sys.stderr)
            return 1
        q["validity_tier"] = "verified"
        q["verification"] = {"by": args.by, "at": date.today().isoformat()}
        return 0
    return _mutate(args.ns, [args.id], fn)


def cmd_set_comp(args):
    comp = json.loads(Path(args.file).read_text(encoding="utf-8"))
    cal = comp.get("calibration", {})
    if not str(comp.get("stem", "")).strip() or \
       cal.get("leak_check") != "pass" or cal.get("equivalence_check") != "pass":
        print("補償版需含 stem 且 leak_check/equivalence_check 皆為 pass（補償器校準）",
              file=sys.stderr)
        return 1

    def fn(q):
        q["compensated_version"] = comp
        return 0
    return _mutate(args.ns, [args.id], fn)


def cmd_stats(args):
    pool = load_pool(args.ns)
    eligible = sum(1 for q in pool if review_eligible(q))
    stats = {
        "total": len(pool),
        "by_tier": dict(Counter(q["validity_tier"] for q in pool)),
        "by_layer": dict(Counter(t for q in pool for t in q["layer_tags"])),
        "polluted": sum(1 for q in pool if q["polluted"]),
        "review_eligible": eligible,
    }
    if args.per_retest:
        remaining = eligible // args.per_retest
        stats["remaining_retests"] = remaining
        if remaining <= 1:
            stats["warning"] = (f"耗竭預警：回測池僅足 {remaining} 次正式回測，"
                                f"排下一次回測前先跑匯入/生題管線")
    if args.json:
        print(json.dumps(stats, ensure_ascii=False, indent=1))
    else:
        for k, v in stats.items():
            print(f"{k}: {v}")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="bank.py", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="檢核題目檔是否符合 canonical 格式")
    v.add_argument("--ns", required=True)
    v.add_argument("--file", required=True)
    v.set_defaults(fn=cmd_validate)

    a = sub.add_parser("add", help="題目入池（指派 id、去重、按來源路由）")
    a.add_argument("--ns", required=True)
    a.add_argument("--file", required=True)
    a.set_defaults(fn=cmd_add)

    s = sub.add_parser("sample", help="取樣（review=未污染且 official/verified）")
    s.add_argument("--ns", required=True)
    s.add_argument("--purpose", required=True, choices=["review", "practice"])
    s.add_argument("--count", required=True, type=int)
    s.add_argument("--layer")
    s.add_argument("--seed", type=int)
    s.set_defaults(fn=cmd_sample)

    po = sub.add_parser("pollute", help="污染標記（揭示過補償版即退出回測池）")
    po.add_argument("--ns", required=True)
    po.add_argument("--ids", required=True)
    po.add_argument("--context", required=True)
    po.set_defaults(fn=cmd_pollute)

    fl = sub.add_parser("flag", help="瑕疵回收：降級 unverified 並記錄送仲裁原因")
    fl.add_argument("--ns", required=True)
    fl.add_argument("--id", required=True)
    fl.add_argument("--note", required=True)
    fl.set_defaults(fn=cmd_flag)

    pr = sub.add_parser("promote", help="晉升 verified（需 evidence）")
    pr.add_argument("--ns", required=True)
    pr.add_argument("--id", required=True)
    pr.add_argument("--by", required=True)
    pr.set_defaults(fn=cmd_promote)

    sc = sub.add_parser("set-comp", help="寫入補償版（校準雙 pass 才收）")
    sc.add_argument("--ns", required=True)
    sc.add_argument("--id", required=True)
    sc.add_argument("--file", required=True)
    sc.set_defaults(fn=cmd_set_comp)

    st = sub.add_parser("stats", help="池帳統計與耗竭預測")
    st.add_argument("--ns", required=True)
    st.add_argument("--per-retest", type=int, dest="per_retest")
    st.add_argument("--json", action="store_true")
    st.set_defaults(fn=cmd_stats)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
