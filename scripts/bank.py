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
        errs = validate_question(q)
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
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
