---
name: target-review
description: target-learn 的正式回測（checkpoint）。雙讀協議測量弱點稅、出口四分支判定「可不可以去考」。只做測量不做訓練。觸發詞：正式回測、checkpoint、回測、可以去考了嗎、弱點稅測量。
---

# 正式回測（雙讀協議）

**本 skill 只做測量，不做任何訓練**——測量與訓練分離（FRAMEWORK 原則 5）
是它獨立成 skill 的理由。訓練歸 `/target-learn loop`。

## 資料位置

- 倉庫根：`REPO=/Users/yaxin/Projects/SKILLs/target-learn`；
  所有命令 `cd "$REPO"` 執行。命名空間 `--ns runtime/<考試>×<弱點>/`。

## R1 前置檢查（不足即中止）

1. 讀 `runtime/<ns>/model.json` 取 `stats.min_retest_n` 與補償器定義。
2. `python3 scripts/bank.py stats --ns <ns> --per-retest <min_retest_n> --json`：
   `review_eligible < min_retest_n` → **中止**，導向 `/target-learn bank` 補題
   （耗竭預警的執行面）。回測不打折——題數不足的回測產出的是噪音。

## R2 裸答段（A 卷）

spawn `examiner`（用途 review、purpose=review 取樣、count=min_retest_n、混層）。
全卷逐題：出原文題 → 收作答＋信心度。**全卷作答鎖定前，零揭示**：
不給補償版、不評對錯、不做教學——這是與 loop 診斷段的關鍵差異
（弱點稅的原始分必須無污染）。

## R3 補償段（B 卷）

鎖定後逐題揭示補償版、允許改答案。全部完成把作答 JSON 交 examiner 判定。

## R4 計分與落帳（每圈必留痕）

由 examiner 判定計算：raw_score（A 卷答對率×100）、comp_score（B 後答對率×100）。

1. `python3 scripts/ledger.py log --ns <ns> --kind tax --file <rec.json>`
   （retest 編號 = 上次 R 序號 +1；圈數 = 當前 last_loop）。
2. 弱點錯/知識錯照 loop 結算方式落帳（`--kind error` / `--kind gap`）。
3. comp_suspect → `bank.py flag`。
4. **全卷污染**：`python3 scripts/bank.py pollute --ids <全部 qid> --context R<n>`。
5. 已內化的封閉集合元素在本卷答錯 → `ledger.py closed-set fail`（遺忘偵測）。

## R5 出口判定與報告

1. `python3 scripts/review.py verdict --ns <ns> --json`
   （model.json 無 exam_meta.pass_line 時問使用者並用 --pass-line）。
2. 向使用者報告，按序：
   - **判定分支**（graduate／ready／knowledge_shift／training）與建議。
   - 弱點稅 vs 上次回測（收斂中？）。
   - **分層錯誤分佈遷移**：本卷 vs 上次回測的各層錯誤佔比
     （總分沒動但漏分層在遷移也是進步，FRAMEWORK §8）。
   - 知識底盤：本卷知識錯誤率 vs 門檻，超標則聲明弱點稅暫停採信。
   - 回測池餘量與下次回測的可行性。
3. 判定為 training 且連續多次不收斂 → 建議回 `/target-learn setup`
   重審弱點假說與補償器（假說可證偽，FRAMEWORK 原則 7）。
