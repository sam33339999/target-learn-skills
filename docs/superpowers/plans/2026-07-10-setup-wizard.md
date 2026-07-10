# Setup 建模嚮導 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 實作 setup 模式——輸入三元組檢核、弱點分層建模、統計紀律參數收集，產出弱點模型卡並初始化命名空間資產檔。

**Architecture:** 機械部分為 `scripts/model.py`（`check`＝模型卡合格性檢核、`init`＝命名空間初始化：寫 model.json＋渲染 model.md＋建六個空資產檔）；互動部分為 SKILL.md 的 setup 節（訪談協議，產出 model.json 後呼叫 CLI）。「不填不開跑」由 `init` 強制執行。

**Tech Stack:** Python 3 stdlib、unittest、Markdown。

## Global Constraints

- 零第三方依賴；測試 `python3 -m unittest`；跑測試不得用管線遮蔽退出碼。
- 模型卡結構（machine 真理源 `model.json`）：
  `exam`、`weakness`（非空字串）；
  `compensator.name`＋`compensator.conditions` 四鍵
  `equal_knowledge`/`mechanical`/`fadeable`/`orthogonal`，各為 `{passed: true, note: 非空}`；
  `layers` 3–5 個，各 `{id, name, mechanism, training, integration}`，id 唯一，
  恰一個 `integration: true` 且必須是最後一層（FRAMEWORK §5）；
  `stats` 四鍵 `min_retest_n`/`error_band_pp`/`delta_zero_pp`/`knowledge_floor_pct` 皆為正數。
- 空資產檔清單（後續 loop/review/dashboard 依賴此命名）：
  `errors.jsonl`、`mapping.jsonl`、`closed-set.jsonl`、`loop-ledger.jsonl`、
  `tax-curve.jsonl`、`knowledge-gaps.jsonl`。
- `init` 拒絕：模型卡不合格（不填不開跑）、`model.json` 已存在的命名空間。

---

### Task 1: check_model 檢核與 check 子命令

**Files:**
- Create: `scripts/model.py`
- Create: `tests/test_model.py`

**Interfaces:**
- Produces: `check_model(m: dict) -> list[str]`；
  CLI `python3 scripts/model.py check --file model.json`（0/1）。
- Test helper: `make_model(**over)` 合法模型模板，後續沿用。

- [x] **Step 1: 失敗測試**（tests/test_model.py，含 make_model、通過案例、
  統計參數缺失、orthogonal 未過、整合層不在最後、層數不足等案例——完整碼見實作紀錄）
- [x] **Step 2: 跑測試確認失敗**
- [x] **Step 3: 實作 check_model＋cmd_check＋parser**
- [x] **Step 4: 全綠**
- [x] **Step 5: Commit** `feat(setup): 模型卡檢核——資格條件/分層品質/統計紀律`

### Task 2: init 子命令（命名空間初始化）

**Interfaces:**
- Produces: `render_md(m) -> str`；CLI `model.py init --ns <dir> --file model.json`：
  檢核→寫 model.json＋model.md→touch 六個空資產檔→出口提示（bank 盤點＋圈 0）。

- [x] **Step 1: 失敗測試**（init 建齊檔案、拒絕二次初始化、拒絕不合格模型卡）
- [x] **Step 2: 確認失敗** → **Step 3: 實作** → **Step 4: 全綠**
- [x] **Step 5: Commit** `feat(setup): init——模型卡落地與資產檔初始化`

### Task 3: SKILL.md setup 節＋文件同步

**Files:**
- Modify: `skills/target-learn/SKILL.md`（新增 setup 節；B3 改讀 model.json；
  frontmatter description 更新；未實作清單改為 loop/dashboard）
- Modify: `README.md`（「開始之前」改為先跑 setup；未做清單移除 setup）
- Create: `docs/samples/model-sample.json`（附錄 A 實例：CCA × 英文載體，四層）

- [x] **Step 1: 撰寫** → **Step 2: 人工核對 CLI 引用真實存在** → **Step 3: Commit**

### Task 4: 端到端煙霧測試

- [x] `check` sample 通過 → `init --ns runtime/demo --file docs/samples/model-sample.json`
  → 確認 model.md 渲染正確、六個資產檔存在、二次 init 被拒 → 提交 demo 產物。
