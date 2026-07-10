---
name: target-learn
description: 弱點參數化培訓框架的操作入口。本期僅 bank 模式（題庫管線）可用：匯入正規化、答案再驗證、可溯源生題、補償版生成與校準、池帳運維。觸發詞：題庫、匯入題目、生題、bank。
---

# target-learn

依第一個參數路由：`bank`（本期）｜`setup`／`loop`／`dashboard`（未實作，
規格見 docs/skill-architecture.md）。

## 資料位置

- **倉庫根**：`REPO=/Users/yaxin/Projects/SKILLs/target-learn`——
  本文件所有相對路徑（`scripts/`、`runtime/`、`docs/`、FRAMEWORK.md）都以它為基準；
  **所有 CLI 命令一律 `cd "$REPO"` 後執行**（skill 可能從任何 cwd 被呼叫）。
- 憲法：`$REPO/FRAMEWORK.md`；題庫規格：`$REPO/docs/question-bank-pipeline.md`。
- 狀態資產寫在 `$REPO/runtime/<ns>/`（自產資產可提交；imported.jsonl 受 gitignore）。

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
3. 校準（FRAMEWORK §2 補償器校準）：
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
