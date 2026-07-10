---
name: target-learn
description: 弱點參數化培訓框架的操作入口。四模式：setup（弱點建模嚮導）、bank（題庫管線：匯入、生題、補償版校準、池帳）、loop（日常迭代圈：A/B 診斷、靶向訓練、圈末結算）、dashboard（進度儀表板）。正式回測見 /target-review。觸發詞：考照培訓、弱點建模、題庫、生題、刷題、練一圈、儀表板、進度。
---

# target-learn

依第一個參數路由：`setup`｜`bank`｜`loop`｜`dashboard`。
新的「考試×弱點」一律先跑 setup。正式回測是獨立 skill：`/target-review`
（測量與訓練分離，FRAMEWORK 原則 5）。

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

## setup 模式（弱點建模嚮導）

產出 `runtime/<ns>/model.json`＋`model.md`（弱點模型卡）並初始化資產檔。
**訪談原則：一次一問、多選優先、挑戰而非照單全收**——嚮導的價值在於
把使用者模糊的弱點感受逼成可證偽的假說。

### S1 收三元組（FRAMEWORK §2 輸入契約）

逐項訪談，每項確認後才進下一項：

1. **目標考試**——考試名稱、題型（單選/多選/情境題）、及格線。
2. **弱點假說**——要求一句話：「知識之外，什麼在漏我的分」。
   若使用者講不清，用對照法逼近：「翻譯/重述後你會多對幾成？」
3. **補償器**——一個中和弱點但不改知識要求的轉換。逐條挑戰四資格條件，
   每條要使用者認可一句檢核說明（寫入 conditions.*.note）：
   - 等知識性：補償前後答對所需知識相同？
   - 可機械施加：任何一題都能穩定套用？
   - 可分級撤除：說得出 3→2→1 三級長什麼樣？
   - **與分層正交**：S2 建完分層後回頭檢查——補償器是否代勞了某層的訓練標的？
     （反例：ISO 27001 的「標注條文錨點」代勞 L2 定位能力，見 FRAMEWORK 附錄 B）

### S2 建弱點分層（FRAMEWORK §5）

- 3–5 層，每層要寫清「漏分機制」＋「訓練方式」；最後一層必須是整合層。
- 品質自查：機制互斥（訓練法相同就合併）、可歸因（拿到一筆錯誤能斷層）。
- 先給使用者一版草稿（參考 FRAMEWORK 附錄 A/B 的形狀），再逐層修訂。
- 建完回頭補 S1 的正交檢查。

### S3 收統計紀律參數（不填不開跑，FRAMEWORK §8）

給建議值但**逐項要使用者確認**：min_retest_n（建議 40）、
error_band_pp（±2.5）、delta_zero_pp（<2）、knowledge_floor_pct（20）。

### S4 落地

1. 組 model.json（結構見 `docs/samples/model-sample.json`）。
2. `python3 scripts/model.py check --file <model.json>` → 修到通過。
3. `python3 scripts/model.py init --ns runtime/<ns> --file <model.json>`
   ——建卡＋六個空資產檔；命名空間建議 `runtime/<考試簡稱>x<弱點簡稱>/`。
4. 依 init 的出口提示走：bank 盤點題源 → 圈 0。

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

1. 讀 `runtime/<ns>/model.json` 的補償器定義（setup 模式產出；
   尚未 setup 時先跑 setup 模式）。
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

## loop 模式（日常迭代圈）

一圈 = 診斷 → 歸因 → 靶向訓練 → 練後回測 → 圈末結算。時鐘是圈數不是日曆；
圈速由使用者決定（10 題也是一圈）。前置：`runtime/<ns>/model.json` 必須存在
（否則先跑 setup）。

### L0 定靶

`python3 scripts/ledger.py status --ns <ns> --json`：

- `last_loop` 為空 → 本圈是**圈 0**（見下）。
- 有 `stop_loss` → 先跟使用者議定該層的新練法（更新 model.json 的
  layer.training），本圈仍打該層以驗證新練法。
- 否則靶向 `open_errors_by_layer`＋closed-set 未內化量最高的層；
  向使用者提案並確認本圈靶層與題量。

### L1 spawn examiner

用 Agent 工具 spawn `examiner`，brief 含：倉庫根、ns、圈數、用途、
取樣規格（diagnosis 通常混層、posttest 指定靶層）、model.json 的補償器定義
與分層定義（歸因要用）。**導演全程不執行 bank.py sample、不讀池檔**——
這是答案隔離的邊界。

### L2 A/B 逐題（診斷段）

每題節奏：出 A（原文）→ 使用者作答＋信心度（高/中/低）→ 出 B（補償版）
→ 問是否改答案 → 下一題。全部答完才把作答 JSON 交給 examiner 判定。
**examiner 回傳判定前，導演不評論任何一題的對錯。**

### L3 靶向訓練（教練段）

拿 examiner 的判定與 evidence 做回饋教學，按靶層的 training 方式練：
把錯誤中新出現的封閉集合元素記下（句式、術語、干擾模式⋯）。
低信心答對的題也要講（僥倖風險，FRAMEWORK §6）。

### L4 練後回測

請 examiner 出同靶層**新題**（posttest），跑一輪 A-only（不揭示補償版，
省題），判定後得 post_error_rate。

### L5 圈末結算（每圈必留痕——未完成不得宣告圈結束）

依 examiner 判定逐項落帳，全部走 CLI：

1. 弱點錯 → `ledger.py log --kind error`（layer_main／layers_sub）。
2. 知識錯 → `ledger.py log --kind gap`。
3. comp_suspect → `bank.py flag --id <qid> --note "A對B改錯"`。
4. 圈級對比 → `ledger.py log --kind loop`（pre/post 錯誤率與 n）。
5. 封閉集合 → `ledger.py closed-set add/touch/pass/fail`
   （本圈練過 touch；表現達標 pass；已內化元素答錯 fail 回退）。
6. 污染 → 診斷段揭示過補償版的題：
   `bank.py pollute --ids <...> --context loop-<n>`。
7. 收尾報告：本圈 Δ、內化成績變化、下圈建議靶層；
   若知識錯誤率 > model 門檻，提醒弱點稅暫停採信（FRAMEWORK §2）。

### 圈 0（基線與假說檢定，FRAMEWORK §6）

只診斷不訓練：混層取樣（量 ≥ model 的 min_retest_n 之半，題源不足時據實報告）、
跑完整 A/B、落帳 error/gap＋`ledger.py log --kind tax`（retest=R0 基線）。
檢定兩件事並明確報告使用者：
- **假說**：補償後分數顯著高於原始分？不顯著＝弱點假說存疑，回 setup 修。
- **知識底盤**：知識錯誤率 ≤ 門檻？超標＝先跑知識軌，弱點稅暫停採信。

## dashboard 模式（進度儀表板）

1. `python3 scripts/dashboard.py build --ns <ns>` → 產出
   `runtime/<ns>/dashboard.html`（單檔、可 file:// 直開）。
2. 用 SendUserFile（display: render）把 HTML 送給使用者。
3. 口頭補一句重點：判定分支、弱點稅趨勢、止損旗標（若有）。
   唯讀快照——資產有新落帳就重跑 build。
