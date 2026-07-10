# Loop 迭代引擎＋Examiner Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 實作日常迭代圈：資產帳本 CLI（ledger.py）、examiner agent（答案隔離）、SKILL.md loop 模式（圈 0／圈 N 協議與圈末結算）。

**Architecture:** 機械部分 `scripts/ledger.py`：`log`（error/gap/loop/tax 四種紀錄的驗證與落帳）、`closed-set`（內化狀態機，可回退、間隔晉升）、`status`（下一圈決策所需的聚合＋練法止損偵測）。examiner 為帶 Bash 的子 agent，自行取樣以保住答案隔離；導演（主線程）只在使用者交卷後收到判定與歸因。

**Tech Stack:** Python 3 stdlib、unittest、agent/skill Markdown。

## Global Constraints

- 零依賴；`python3 -m unittest`；不用管線遮蔽退出碼。
- 資產檔命名沿用 setup 契約：errors/mapping/closed-set/loop-ledger/tax-curve/knowledge-gaps 六個 jsonl。
- 內化狀態機（FRAMEWORK §8）：`未觸及→訓練中→短期通過→已內化`，任何一次
  fail 回退到訓練中；短期通過→已內化需間隔 `--min-gap`（預設 2）圈。
- 練法止損（FRAMEWORK §8）：loop-ledger 最近兩筆同靶向層且 Δ 皆 < model.json
  `stats.delta_zero_pp` → status 輸出 stop_loss 旗標。
- 答案隔離（skill-architecture §4）：examiner 自己跑 `bank.py sample`；
  交卷前不得向導演/使用者透露 claimed_answer/evidence。
- 每圈必留痕（FRAMEWORK 原則 8）：SKILL.md 圈末結算為必經清單，未落帳不得宣告圈完成。

---

### Task 1: ledger.py log（四種紀錄落帳）

**Files:** Create `scripts/ledger.py`、`tests/test_ledger.py`

**Interfaces:**
- `LOG_KINDS = {"error": ("errors.jsonl", [...]), "gap": ..., "loop": ..., "tax": ...}`
- `cmd_log`：`ledger.py log --ns <dir> --kind <k> --file rec.json`；
  必填欄位缺→exit 1；`loop` 記錄自動算 `delta_pp = pre - post`；
  `tax` 記錄自動算 `tax_pp = comp_score - raw_score`；蓋 `at` 日期戳。
- 欄位：error={loop,qid,layer[,sublayers,note]}；gap={loop,qid,topic[,note]}；
  loop={loop,target_layer,pre_error_rate,post_error_rate,n_pre,n_post[,note]}；
  tax={retest,loop,raw_score,comp_score,n}。

- [ ] 失敗測試 → 確認失敗 → 實作 → 全綠 → Commit `feat(loop): ledger log`

### Task 2: ledger.py closed-set（內化狀態機）

**Interfaces:**
- `ledger.py closed-set --ns <dir> add --id --layer --label`（已存在則跳過）
- `... touch --id --loop`：→訓練中；`... fail --id --loop`：任何狀態→訓練中
- `... pass --id --loop [--min-gap 2]`：訓練中→短期通過（記 passed_loop）；
  短期通過→已內化 需 `loop - passed_loop >= min_gap`，不足則不變更並 exit 1。
- 儲存：closed-set.jsonl 每元素一行，變更時整檔重寫。

- [ ] 失敗測試（含回退與間隔不足案例）→ 實作 → 全綠 → Commit `feat(loop): 內化狀態機`

### Task 3: ledger.py status（下一圈決策聚合）

**Interfaces:**
- `ledger.py status --ns <dir> [--json]` 輸出：
  `last_loop`、`closed_set`（by state / by layer、internalization_score）、
  `open_errors_by_layer`（errors.jsonl 主因計）、`last_tax`、
  `stop_loss`（偵測到時含 layer 與訊息）、`knowledge_gap_count`。

- [ ] 失敗測試（含止損偵測：兩筆同層低 Δ）→ 實作 → 全綠 → Commit `feat(loop): status 聚合與練法止損`

### Task 4: agents/examiner.md＋註冊

- frontmatter：name examiner、tools [Bash, Read]；鐵律：自行取樣、交卷前守密、
  判定四分支、結構化回傳；訊息協定：`[導演]` 標記。
- symlink 至 `~/.claude/agents/examiner.md`。
- [ ] 撰寫 → 註冊 → Commit `feat(loop): examiner agent`

### Task 5: SKILL.md loop 模式＋README 同步

- 圈 0（純診斷＋假說檢定＋知識底盤檢查）；圈 N（六步：定靶→examiner 取題→
  A/B 逐題→靶向訓練→練後回測→圈末結算清單）；examiner spawn 契約與訊息格式。
- README：未做清單移除 loop；補「日常一圈長什麼樣」節。
- [ ] 撰寫 → 核對 CLI 引用 → Commit `feat(skill): loop 模式`

### Task 6: 端到端煙霧（CLI 層模擬一圈）

- [ ] 在 runtime/demo 上：closed-set add→touch→pass；log error/loop/tax/gap；
  status 顯示聚合與（構造兩筆低 Δ 後的）stop_loss → 提交 demo 產物。
