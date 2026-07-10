# 題庫工具鏈（scripts/ ＋ bank 模式）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 實作題目池的機械性操作 CLI（validate/add/sample/pollute/flag/promote/set-comp/stats）與主 skill 的 bank 模式操作規程。

**Architecture:** 單一 Python stdlib CLI `scripts/bank.py` 操作 `runtime/<ns>/bank/` 下的兩個 JSONL 池檔（imported.jsonl 受 gitignore 保護、generated.jsonl 可提交）；LLM 環節（正規化、再驗證、生題、補償校準）寫成 `skills/target-learn/SKILL.md` 的 bank 模式規程，呼叫 CLI 完成機械步驟。

**Tech Stack:** Python 3（僅 stdlib：argparse/json/hashlib/random/datetime/pathlib）、unittest、Markdown skill 文件。

## Global Constraints

- 零第三方依賴：只用 Python stdlib；測試用 `python3 -m unittest`。
- 資料格式 ＝ `docs/question-bank-pipeline.md` §2 canonical 格式，欄位名逐字一致。
- validity_tier ∈ {official, verified, unverified}；source.type ∈ {imported, generated}。
- 生成題（source.type=generated）不得為 official，且 evidence 必填非空。
- 回測取樣資格 ＝ tier ∈ {official, verified} 且 polluted=false（spec §1、§5）。
- 練習取樣資格 ＝ tier=unverified 或 polluted=true。
- 匯入池檔 `runtime/**/bank/imported.jsonl` 必須被 .gitignore 排除（版權紀律，spec §3）。
- 所有 CLI 子命令接受 `--ns <dir>`（指向 `runtime/<考試×弱點>/`）。

---

### Task 1: canonical 格式驗證與 CLI 骨架

**Files:**
- Create: `scripts/bank.py`
- Create: `tests/test_bank.py`
- Create: `.gitignore`

**Interfaces:**
- Produces: `validate_question(q: dict) -> list[str]`（錯誤訊息列表，空＝合法）；
  `load_pool(ns: Path) -> list[dict]`；`save_pool(ns: Path, questions: list[dict]) -> None`
  （按 source.type 分寫 imported.jsonl／generated.jsonl）；
  CLI `python3 scripts/bank.py validate --ns <dir> --file <json>`（回傳碼 0/1）。
- Test helper: `tests/test_bank.py` 的 `make_q(**over) -> dict`（合法題模板＋覆寫）與
  `load_bank()`（importlib 載入 scripts/bank.py），後續 Task 沿用。

- [x] **Step 1: 寫失敗測試**

```python
# tests/test_bank.py
import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def load_bank():
    spec = importlib.util.spec_from_file_location("bank", ROOT / "scripts" / "bank.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def make_q(**over):
    q = {
        "id": "q-demo0001",
        "source": {"type": "generated", "origin": "batch-1", "license_note": ""},
        "stem": "Which option BEST describes prompt caching?",
        "options": {"A": "a", "B": "b", "C": "c", "D": "d"},
        "claimed_answer": "B",
        "evidence": "docs: prompt caching reduces cost for repeated prefixes.",
        "validity_tier": "unverified",
        "layer_tags": ["L1"],
        "difficulty": "medium",
        "compensated_version": None,
        "polluted": False,
        "used_in": [],
    }
    q.update(over)
    return q

class TestValidate(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()

    def test_valid_question_passes(self):
        self.assertEqual(self.bank.validate_question(make_q()), [])

    def test_missing_field_fails(self):
        q = make_q(); del q["stem"]
        self.assertTrue(any("stem" in e for e in self.bank.validate_question(q)))

    def test_bad_tier_fails(self):
        errs = self.bank.validate_question(make_q(validity_tier="gold"))
        self.assertTrue(any("validity_tier" in e for e in errs))

    def test_answer_not_in_options_fails(self):
        errs = self.bank.validate_question(make_q(claimed_answer="E"))
        self.assertTrue(any("claimed_answer" in e for e in errs))

    def test_generated_requires_evidence(self):
        errs = self.bank.validate_question(make_q(evidence=""))
        self.assertTrue(any("evidence" in e for e in errs))

    def test_generated_cannot_be_official(self):
        errs = self.bank.validate_question(make_q(validity_tier="official"))
        self.assertTrue(any("official" in e for e in errs))

class TestPoolIO(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_routes_by_source_type(self):
        qs = [make_q(id="q-gen1"),
              make_q(id="q-imp1", source={"type": "imported", "origin": "web", "license_note": "local-only"},
                     evidence="")]
        self.bank.save_pool(self.ns, qs)
        gen = (self.ns / "bank" / "generated.jsonl").read_text()
        imp = (self.ns / "bank" / "imported.jsonl").read_text()
        self.assertIn("q-gen1", gen)
        self.assertIn("q-imp1", imp)
        self.assertEqual(len(self.bank.load_pool(self.ns)), 2)

if __name__ == "__main__":
    unittest.main()
```

- [x] **Step 2: 跑測試確認失敗**

Run: `cd /Users/yaxin/Projects/SKILLs/target-learn && python3 -m unittest tests.test_bank -v`
Expected: FAIL/ERROR（scripts/bank.py 不存在）

- [x] **Step 3: 最小實作**

```python
#!/usr/bin/env python3
"""target-learn 題庫工具鏈 — 機械性操作 CLI。

池檔：<ns>/bank/imported.jsonl（gitignore）與 generated.jsonl（可提交）。
canonical 格式見 docs/question-bank-pipeline.md §2。
"""
import argparse
import json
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


def build_parser():
    p = argparse.ArgumentParser(prog="bank.py", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="檢核題目檔是否符合 canonical 格式")
    v.add_argument("--ns", required=True)
    v.add_argument("--file", required=True)
    v.set_defaults(fn=cmd_validate)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
```

`.gitignore`：

```gitignore
# 版權紀律（docs/skill-architecture.md §6）：匯入題只留本地
runtime/**/bank/imported.jsonl
__pycache__/
.playwright-mcp/
*.png
```

- [x] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_bank -v`
Expected: 全部 PASS（7 tests OK）

- [x] **Step 5: Commit**

```bash
git add scripts/bank.py tests/test_bank.py .gitignore
git commit -m "feat(bank): canonical 格式驗證、池檔讀寫與 CLI 骨架"
```

---

### Task 2: add 子命令（入池：指派 id、去重、路由）

**Files:**
- Modify: `scripts/bank.py`
- Modify: `tests/test_bank.py`

**Interfaces:**
- Consumes: Task 1 的 `validate_question`、`load_pool`、`save_pool`、`build_parser`。
- Produces: `cmd_add(args)`；CLI `bank.py add --ns <dir> --file <json>`。
  id 缺省時指派 `q-<stem sha256 前 8 碼>`；同 stem（正規化空白後）已在池中 → 跳過。

- [x] **Step 1: 寫失敗測試**（附加到 tests/test_bank.py）

```python
class TestAdd(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _add(self, qs):
        f = self.ns / "in.json"
        f.write_text(json.dumps(qs), encoding="utf-8")
        return self.bank.main(["add", "--ns", str(self.ns), "--file", str(f)])

    def test_add_assigns_id_and_persists(self):
        q = make_q(); del q["id"]
        self.assertEqual(self._add([q]), 0)
        pool = self.bank.load_pool(self.ns)
        self.assertEqual(len(pool), 1)
        self.assertTrue(pool[0]["id"].startswith("q-"))

    def test_add_skips_duplicate_stem(self):
        self.assertEqual(self._add([make_q()]), 0)
        self.assertEqual(self._add([make_q(id="q-other")]), 0)
        self.assertEqual(len(self.bank.load_pool(self.ns)), 1)

    def test_add_rejects_invalid(self):
        self.assertEqual(self._add([make_q(validity_tier="gold")]), 1)
        self.assertEqual(len(self.bank.load_pool(self.ns)), 0)
```

- [x] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_bank.TestAdd -v`
Expected: FAIL（add 子命令不存在 → argparse 報錯 SystemExit）

- [x] **Step 3: 實作**（加入 scripts/bank.py；並在 build_parser 註冊）

```python
import hashlib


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
```

build_parser 內加入：

```python
    a = sub.add_parser("add", help="題目入池（指派 id、去重、按來源路由）")
    a.add_argument("--ns", required=True)
    a.add_argument("--file", required=True)
    a.set_defaults(fn=cmd_add)
```

- [x] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_bank -v`
Expected: 全部 PASS（10 tests OK）

- [x] **Step 5: Commit**

```bash
git add scripts/bank.py tests/test_bank.py
git commit -m "feat(bank): add 子命令——入池、id 指派、stem 去重"
```

---

### Task 3: sample 子命令（回測／練習取樣）

**Files:**
- Modify: `scripts/bank.py`
- Modify: `tests/test_bank.py`

**Interfaces:**
- Consumes: `load_pool`。
- Produces: `review_eligible(q) -> bool`（tier ∈ {official,verified} 且未污染）；
  CLI `bank.py sample --ns <dir> --purpose review|practice --count N [--layer Lx] [--seed S]`，
  stdout 輸出 JSON array。review 數量不足 → exit 1（統計紀律）；practice 不足 → 全給＋stderr 警告。

- [x] **Step 1: 寫失敗測試**

```python
class TestSample(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)
        qs = [make_q(id=f"q-v{i}", validity_tier="verified", layer_tags=["L2"])
              for i in range(3)]
        qs += [make_q(id="q-pol", validity_tier="verified", polluted=True),
               make_q(id="q-unv", validity_tier="unverified", layer_tags=["L3"])]
        self.bank.save_pool(self.ns, qs)

    def tearDown(self):
        self.tmp.cleanup()

    def _sample(self, *extra):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.bank.main(["sample", "--ns", str(self.ns), *extra])
        return code, buf.getvalue()

    def test_review_excludes_polluted_and_unverified(self):
        code, out = self._sample("--purpose", "review", "--count", "3", "--seed", "1")
        ids = {q["id"] for q in json.loads(out)}
        self.assertEqual(code, 0)
        self.assertEqual(ids, {"q-v0", "q-v1", "q-v2"})

    def test_review_insufficient_fails(self):
        code, _ = self._sample("--purpose", "review", "--count", "4")
        self.assertEqual(code, 1)

    def test_practice_pool_and_layer_filter(self):
        code, out = self._sample("--purpose", "practice", "--count", "5", "--layer", "L3")
        self.assertEqual(code, 0)
        self.assertEqual([q["id"] for q in json.loads(out)], ["q-unv"])
```

- [x] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_bank.TestSample -v`
Expected: FAIL（sample 子命令不存在）

- [x] **Step 3: 實作**

```python
import random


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
```

build_parser 內加入：

```python
    s = sub.add_parser("sample", help="取樣（review=未污染且 official/verified）")
    s.add_argument("--ns", required=True)
    s.add_argument("--purpose", required=True, choices=["review", "practice"])
    s.add_argument("--count", required=True, type=int)
    s.add_argument("--layer")
    s.add_argument("--seed", type=int)
    s.set_defaults(fn=cmd_sample)
```

- [x] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_bank -v`
Expected: 全部 PASS（13 tests OK）

- [x] **Step 5: Commit**

```bash
git add scripts/bank.py tests/test_bank.py
git commit -m "feat(bank): sample 子命令——分池取樣與統計紀律護欄"
```

---

### Task 4: 狀態轉移子命令（pollute / flag / promote / set-comp）

**Files:**
- Modify: `scripts/bank.py`
- Modify: `tests/test_bank.py`

**Interfaces:**
- Consumes: `load_pool`、`save_pool`。
- Produces:
  - `bank.py pollute --ns <dir> --ids q-1,q-2 --context R4`：polluted=true、used_in 追加 context。
  - `bank.py flag --ns <dir> --id q-1 --note "..."`：降級 unverified、`flags` 追加 {note, at}。
  - `bank.py promote --ns <dir> --id q-1 --by "盲解＋引文檢查"`：
    unverified→verified；前提 evidence 非空，寫入 `verification={by, at}`。
  - `bank.py set-comp --ns <dir> --id q-1 --file comp.json`：
    comp.json 需含 stem 與 calibration.leak_check / calibration.equivalence_check 皆為 "pass"，
    否則 exit 1（補償器校準護欄）。
- 未知 id 一律 exit 1。

- [x] **Step 1: 寫失敗測試**

```python
class TestStateTransitions(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)
        self.bank.save_pool(self.ns, [
            make_q(id="q-a", validity_tier="verified"),
            make_q(id="q-b", validity_tier="unverified"),
            make_q(id="q-noev", validity_tier="unverified",
                   source={"type": "imported", "origin": "web", "license_note": ""},
                   evidence=""),
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def _get(self, qid):
        return {q["id"]: q for q in self.bank.load_pool(self.ns)}[qid]

    def test_pollute_marks_and_records_context(self):
        code = self.bank.main(["pollute", "--ns", str(self.ns),
                               "--ids", "q-a,q-b", "--context", "R4"])
        self.assertEqual(code, 0)
        self.assertTrue(self._get("q-a")["polluted"])
        self.assertIn("R4", self._get("q-b")["used_in"])

    def test_pollute_unknown_id_fails(self):
        code = self.bank.main(["pollute", "--ns", str(self.ns),
                               "--ids", "q-zzz", "--context", "R4"])
        self.assertEqual(code, 1)

    def test_flag_demotes_and_notes(self):
        self.bank.main(["flag", "--ns", str(self.ns), "--id", "q-a",
                        "--note", "答案存疑，送仲裁"])
        q = self._get("q-a")
        self.assertEqual(q["validity_tier"], "unverified")
        self.assertEqual(q["flags"][0]["note"], "答案存疑，送仲裁")

    def test_promote_requires_evidence(self):
        self.assertEqual(self.bank.main(
            ["promote", "--ns", str(self.ns), "--id", "q-noev", "--by", "盲解"]), 1)
        code = self.bank.main(
            ["promote", "--ns", str(self.ns), "--id", "q-b", "--by", "盲解＋引文檢查"])
        self.assertEqual(code, 0)
        q = self._get("q-b")
        self.assertEqual(q["validity_tier"], "verified")
        self.assertEqual(q["verification"]["by"], "盲解＋引文檢查")

    def test_set_comp_requires_calibration_pass(self):
        good = {"stem": "翻譯後題幹", "calibration":
                {"leak_check": "pass", "equivalence_check": "pass"}}
        bad = {"stem": "x", "calibration":
               {"leak_check": "fail", "equivalence_check": "pass"}}
        f = self.ns / "comp.json"
        f.write_text(json.dumps(bad), encoding="utf-8")
        self.assertEqual(self.bank.main(
            ["set-comp", "--ns", str(self.ns), "--id", "q-a", "--file", str(f)]), 1)
        f.write_text(json.dumps(good), encoding="utf-8")
        self.assertEqual(self.bank.main(
            ["set-comp", "--ns", str(self.ns), "--id", "q-a", "--file", str(f)]), 0)
        self.assertEqual(self._get("q-a")["compensated_version"]["stem"], "翻譯後題幹")
```

- [x] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_bank.TestStateTransitions -v`
Expected: FAIL（子命令不存在）

- [x] **Step 3: 實作**

```python
from datetime import date


def _mutate(ns, ids, fn):
    """對指定 id 套用 fn；任何 id 不存在即整批不寫、exit 1。"""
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
        print("補償版需含 stem 且 leak_check/equivalence_check 皆為 pass（§2 補償器校準）",
              file=sys.stderr)
        return 1
    def fn(q):
        q["compensated_version"] = comp
        return 0
    return _mutate(args.ns, [args.id], fn)
```

build_parser 內加入：

```python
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
```

- [x] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_bank -v`
Expected: 全部 PASS（18 tests OK）

- [x] **Step 5: Commit**

```bash
git add scripts/bank.py tests/test_bank.py
git commit -m "feat(bank): 狀態轉移——pollute/flag/promote/set-comp 與校準護欄"
```

---

### Task 5: stats 子命令（池帳與耗竭預測）

**Files:**
- Modify: `scripts/bank.py`
- Modify: `tests/test_bank.py`

**Interfaces:**
- Consumes: `load_pool`、`review_eligible`。
- Produces: CLI `bank.py stats --ns <dir> [--per-retest N] [--json]`。
  `--json` 輸出：`{"total", "by_tier", "by_layer", "polluted", "review_eligible",
  "remaining_retests"(有 --per-retest 時), "warning"(剩餘 ≤1 時)}`。
  dashboard 的 data.json 彙整之後直接消費這個輸出。

- [x] **Step 1: 寫失敗測試**

```python
class TestStats(unittest.TestCase):
    def setUp(self):
        self.bank = load_bank()
        self.tmp = tempfile.TemporaryDirectory()
        self.ns = Path(self.tmp.name)
        qs = [make_q(id=f"q-v{i}", validity_tier="verified") for i in range(5)]
        qs += [make_q(id="q-pol", validity_tier="verified", polluted=True),
               make_q(id="q-unv", validity_tier="unverified", layer_tags=["L3"])]
        self.bank.save_pool(self.ns, qs)

    def tearDown(self):
        self.tmp.cleanup()

    def test_stats_json(self):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.bank.main(["stats", "--ns", str(self.ns),
                                   "--per-retest", "4", "--json"])
        self.assertEqual(code, 0)
        s = json.loads(buf.getvalue())
        self.assertEqual(s["total"], 7)
        self.assertEqual(s["review_eligible"], 5)
        self.assertEqual(s["by_tier"]["verified"], 6)
        self.assertEqual(s["by_layer"]["L3"], 1)
        self.assertEqual(s["remaining_retests"], 1)
        self.assertIn("耗竭預警", s["warning"])
```

- [x] **Step 2: 跑測試確認失敗**

Run: `python3 -m unittest tests.test_bank.TestStats -v`
Expected: FAIL（stats 子命令不存在）

- [x] **Step 3: 實作**

```python
from collections import Counter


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
```

build_parser 內加入：

```python
    st = sub.add_parser("stats", help="池帳統計與耗竭預測")
    st.add_argument("--ns", required=True)
    st.add_argument("--per-retest", type=int, dest="per_retest")
    st.add_argument("--json", action="store_true")
    st.set_defaults(fn=cmd_stats)
```

- [x] **Step 4: 跑測試確認通過**

Run: `python3 -m unittest tests.test_bank -v`
Expected: 全部 PASS（19 tests OK）

- [x] **Step 5: Commit**

```bash
git add scripts/bank.py tests/test_bank.py
git commit -m "feat(bank): stats 子命令——池帳統計與耗竭預警"
```

---

### Task 6: SKILL.md bank 模式（LLM 環節操作規程）

**Files:**
- Create: `skills/target-learn/SKILL.md`

**Interfaces:**
- Consumes: Task 1–5 的全部 CLI 子命令（規程中逐字引用命令）。
- Produces: 可被 Claude Code 發現的 skill，本期只實作 bank 模式；
  setup/loop/dashboard 模式明確標註「未實作，見 docs/skill-architecture.md」。

- [x] **Step 1: 撰寫 SKILL.md**

```markdown
---
name: target-learn
description: 弱點參數化培訓框架的操作入口。本期僅 bank 模式（題庫管線）可用：匯入正規化、答案再驗證、可溯源生題、補償版生成與校準、池帳運維。觸發詞：題庫、匯入題目、生題、bank。
---

# target-learn

依第一個參數路由：`bank`（本期）｜`setup`／`loop`／`dashboard`（未實作，
規格見 docs/skill-architecture.md）。憲法：FRAMEWORK.md；題庫規格：
docs/question-bank-pipeline.md。

## 共同約定

- 命名空間：`--ns runtime/<考試>×<弱點>/`，所有命令都帶。
- 機械操作一律走 CLI（`python3 scripts/bank.py …`），不徒手改 JSONL。
- **乾淨上下文鐵律**：盲解、洩題檢查必須在看不到 claimed_answer／evidence 的
  fresh subagent 中執行。把題目 stem＋options 放進 subagent prompt，
  絕不附上答案欄位。

## bank 模式

### B1 匯入（有題可抓）

1. 收使用者素材（PDF／貼文／截圖），逐題轉 canonical JSON
   （欄位見 docs/question-bank-pipeline.md §2；source.type=imported、
   validity_tier=unverified、claimed_answer 照抄來源）。
2. `python3 scripts/bank.py validate --ns <ns> --file <批次.json>` → 修到 0 錯。
3. `python3 scripts/bank.py add --ns <ns> --file <批次.json>`。
4. 再驗證（逐題或抽批）：spawn 乾淨 subagent 盲解 →
   與 claimed_answer 比對：
   - 一致 → 請使用者確認後 `promote --id <id> --by "盲解一致"`。
   - 不一致 → 列入仲裁清單報給使用者，仲裁定案後補 evidence 再 promote，
     或 `flag --id <id> --note "仲裁：..."`。
5. 官方樣題例外：validity_tier 直接標 official（匯入時標，不經 promote）。

### B2 生成（無題可找）

1. 蒐集錨定素材：考綱／官方文件段落（請使用者提供或協助定位）。
2. 按「考綱目標 × 層級 × 難度」生題：每題必附 evidence
   （一段能客觀推出答案的原文引文＋出處）。source.type=generated、
   validity_tier=unverified。
3. `validate` → `add`。
4. 雙關卡驗證：
   - 乾淨 subagent 盲解 → 與答案比對。
   - 引文檢查：evidence 是否真的蘊含答案（可同 subagent 第二步）。
   - 兩關過 → `promote --id <id> --by "盲解＋引文檢查"`。
5. 風格校準：若池中有 official 題，抽 3–5 題對照題感
   （題幹長度、干擾項風格、情境化程度），偏離明顯時重生。

### B3 補償版生成與校準

1. 讀 `runtime/<ns>/model.md` 的補償器定義（setup 模式產出；
   尚無 model.md 時請使用者口頭提供補償器）。
2. 對目標題生成補償版 stem。
3. 校準（§2 補償器校準）：
   - 洩題檢查：spawn「無領域知識」乾淨 subagent 只作答補償版；
     能穩定答對＝過度補償 → 重寫。
   - 資訊等價檢查：比對補償版是否引入原題沒有的歧義／遺漏。
4. 兩項 pass 後寫入：
   `python3 scripts/bank.py set-comp --ns <ns> --id <id> --file <comp.json>`
   （comp.json：`{"stem": "...", "calibration": {"leak_check": "pass",
   "equivalence_check": "pass"}}`）。

### B4 池帳運維

- 帳況：`python3 scripts/bank.py stats --ns <ns> --per-retest <統計紀律最低題數>`
  ——出現耗竭預警時，主動告知使用者並建議先跑 B1／B2。
- 污染：正式回測揭示補償版後，由 review 流程呼叫
  `pollute --ids <...> --context R<n>`（本模式不主動污染）。
- 瑕疵回收：訓練中發現答案可疑 → `flag --id <id> --note "..."` 送仲裁。

## 開跑前可行性檢查（每次進 bank 模式先做）

`stats --per-retest N`：`review_eligible` 不足一次回測時，
以此為本次 bank 工作的最高優先目標。
```

- [x] **Step 2: 驗證**

Run: `python3 -m unittest tests.test_bank -v && python3 scripts/bank.py --help`
Expected: 測試全 PASS；help 列出 validate/add/sample/pollute/flag/promote/set-comp/stats 八個子命令。
人工核對 SKILL.md：B1–B4 中引用的每個 CLI 命令與旗標都真實存在。

- [x] **Step 3: Commit**

```bash
git add skills/target-learn/SKILL.md
git commit -m "feat(skill): target-learn bank 模式操作規程"
```

---

### Task 7: 端到端煙霧測試（demo 命名空間走一遍管線）

**Files:**
- Create: `runtime/demo/bank/`（由命令自然產生；imported.jsonl 受 gitignore）

**Interfaces:**
- Consumes: 全部子命令。

- [x] **Step 1: 走一遍匯入→晉升→取樣→污染→統計**

```bash
cd /Users/yaxin/Projects/SKILLs/target-learn
cat > /tmp/demo-batch.json <<'EOF'
[{"source":{"type":"generated","origin":"smoke-batch","license_note":""},
  "stem":"Which option BEST describes the purpose of prompt caching?",
  "options":{"A":"Faster GPU","B":"Reuse repeated prefix at lower cost","C":"Longer context","D":"Auto retry"},
  "claimed_answer":"B",
  "evidence":"官方文件：prompt caching 讓重複前綴以更低成本重用。",
  "validity_tier":"unverified","layer_tags":["L1"],"difficulty":"easy",
  "compensated_version":null,"polluted":false,"used_in":[]}]
EOF
python3 scripts/bank.py validate --ns runtime/demo --file /tmp/demo-batch.json
python3 scripts/bank.py add      --ns runtime/demo --file /tmp/demo-batch.json
QID=$(python3 -c "import json;print(json.loads(open('runtime/demo/bank/generated.jsonl').readline())['id'])")
python3 scripts/bank.py promote  --ns runtime/demo --id "$QID" --by "煙霧測試"
python3 scripts/bank.py sample   --ns runtime/demo --purpose review --count 1 --seed 7
python3 scripts/bank.py pollute  --ns runtime/demo --ids "$QID" --context R0
python3 scripts/bank.py stats    --ns runtime/demo --per-retest 1 --json
```

Expected: validate 0 錯；add 新增 1；promote OK；sample 輸出該題 JSON；
pollute 後 stats 顯示 `review_eligible: 0` 與耗竭預警。

- [x] **Step 2: 確認 gitignore 生效並提交 demo 自產資產**

Run: `git status --porcelain runtime/`
Expected: 只出現 `runtime/demo/bank/generated.jsonl`（imported.jsonl 若存在不得出現）。

```bash
git add runtime/demo/bank/generated.jsonl
git commit -m "test(bank): 端到端煙霧測試的 demo 命名空間"
```
