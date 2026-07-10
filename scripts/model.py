#!/usr/bin/env python3
"""target-learn 弱點模型卡 — 檢核與命名空間初始化。

模型卡 = setup 模式的產出（結構見 docs/superpowers/plans/2026-07-10-setup-wizard.md
Global Constraints）。「不填不開跑」由 init 強制執行（FRAMEWORK §8 統計紀律）。
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

CONDITIONS = {
    "equal_knowledge": "等知識性",
    "mechanical": "可機械施加",
    "fadeable": "可分級撤除",
    "orthogonal": "與分層正交",
}
STATS_KEYS = ["min_retest_n", "error_band_pp", "delta_zero_pp", "knowledge_floor_pct"]
ASSET_FILES = ["errors.jsonl", "mapping.jsonl", "closed-set.jsonl",
               "loop-ledger.jsonl", "tax-curve.jsonl", "knowledge-gaps.jsonl"]


def check_model(m):
    errs = []
    for k in ("exam", "weakness"):
        if not str(m.get(k, "")).strip():
            errs.append(f"{k} 不得為空")
    comp = m.get("compensator") or {}
    if not str(comp.get("name", "")).strip():
        errs.append("compensator.name 不得為空")
    conds = comp.get("conditions") or {}
    for key, label in CONDITIONS.items():
        c = conds.get(key) or {}
        if c.get("passed") is not True:
            errs.append(f"補償器資格條件未通過：{label}（{key}）")
        elif not str(c.get("note", "")).strip():
            errs.append(f"資格條件 {label} 缺少檢核說明 note")
    layers = m.get("layers") or []
    if not 3 <= len(layers) <= 5:
        errs.append(f"層數需 3–5，目前 {len(layers)}")
    ids = [l.get("id") for l in layers]
    if len(set(ids)) != len(ids):
        errs.append("層 id 重複")
    for l in layers:
        for k in ("id", "name", "mechanism", "training"):
            if not str(l.get(k, "")).strip():
                errs.append(f"層 {l.get('id', '?')} 缺 {k}")
    integ = [l for l in layers if l.get("integration")]
    if layers and (len(integ) != 1 or not layers[-1].get("integration")):
        errs.append("必須恰有一個整合層且位於最後（FRAMEWORK §5 分層品質）")
    stats = m.get("stats") or {}
    for k in STATS_KEYS:
        v = stats.get(k)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
            errs.append(f"統計紀律參數 {k} 必填且需為正數（不填不開跑）")
    em = m.get("exam_meta")
    if em is not None:
        for k in ("pass_line", "margin"):
            v = em.get(k)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
                errs.append(f"exam_meta.{k} 需為正數（出口判定要用，FRAMEWORK §12）")
    return errs


def render_md(m):
    lines = [f"# 弱點模型卡：{m['exam']} × {m['weakness']}", "",
             f"- 建卡日期：{date.today().isoformat()}",
             f"- 補償器：{m['compensator']['name']}", "",
             "## 補償器資格條件", ""]
    for key, label in CONDITIONS.items():
        c = m["compensator"]["conditions"][key]
        lines.append(f"- ✅ {label}：{c['note']}")
    lines += ["", "## 弱點分層", "",
              "| 層 | 名稱 | 漏分機制 | 訓練方式 |", "|---|---|---|---|"]
    for l in m["layers"]:
        tag = "（整合層）" if l.get("integration") else ""
        lines.append(f"| {l['id']} | {l['name']}{tag} | {l['mechanism']} | {l['training']} |")
    s = m["stats"]
    lines += ["", "## 統計紀律參數", "",
              f"- 單次正式回測最低題數：{s['min_retest_n']}",
              f"- 誤差範圍：±{s['error_band_pp']}pp",
              f"- Δ≈0 判準：< {s['delta_zero_pp']}pp",
              f"- 知識底盤門檻：≤ {s['knowledge_floor_pct']}%", ""]
    return "\n".join(lines)


def cmd_check(args):
    m = json.loads(Path(args.file).read_text(encoding="utf-8"))
    errs = check_model(m)
    for e in errs:
        print(e)
    print("不通過" if errs else "通過")
    return 1 if errs else 0


def cmd_init(args):
    m = json.loads(Path(args.file).read_text(encoding="utf-8"))
    errs = check_model(m)
    if errs:
        for e in errs:
            print(e, file=sys.stderr)
        print("模型卡不合格，不開跑（FRAMEWORK §8）", file=sys.stderr)
        return 1
    ns = Path(args.ns)
    if (ns / "model.json").exists():
        print(f"{ns} 已初始化過（model.json 已存在）", file=sys.stderr)
        return 1
    ns.mkdir(parents=True, exist_ok=True)
    (ns / "model.json").write_text(
        json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    (ns / "model.md").write_text(render_md(m), encoding="utf-8")
    for f in ASSET_FILES:
        (ns / f).touch()
    print(f"已初始化 {ns}：model.json、model.md、{len(ASSET_FILES)} 個空資產檔")
    print(f"下一步：bank 模式盤點題源"
          f"（python3 scripts/bank.py stats --ns {ns} --per-retest "
          f"{m['stats']['min_retest_n']}），足量後跑圈 0。")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="model.py", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="檢核模型卡合格性")
    c.add_argument("--file", required=True)
    c.set_defaults(fn=cmd_check)
    i = sub.add_parser("init", help="初始化命名空間（不合格即拒絕）")
    i.add_argument("--ns", required=True)
    i.add_argument("--file", required=True)
    i.set_defaults(fn=cmd_init)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
