# Review＋Dashboard 收尾 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 完成最後兩塊：/target-review 獨立 skill（雙讀協議、出口四分支判定）與 dashboard 模式（真資產儀表板），並全面更新 README 為完整使用旅程。

**Architecture:** 機械部分：`scripts/review.py verdict`（讀 model.json＋tax-curve → 出口四分支）；`scripts/dashboard.py build`（聚合六資產檔＋題目池 → 嵌資料進 `scripts/dashboard_template.html` → 產出 `runtime/<ns>/dashboard.html`）。LLM 部分：`skills/target-review/SKILL.md`（R1 前置→R5 判定，不做訓練）、主 skill dashboard 節。

**Tech Stack:** Python 3 stdlib、unittest、HTML/SVG（沿用 mock 的 Claude 視覺語言與已驗證色盤）。

## Global Constraints

- 零依賴；不以管線遮蔽測試退出碼。
- model.json 新增選填 `exam_meta: {pass_line, margin}`（setup S1 產出；check_model
  僅在存在時驗證為正數）；verdict 的 `--pass-line/--margin` 可覆寫。
- 出口四分支（FRAMEWORK §12）：cond1 = 最近回測 raw_score ≥ pass_line＋margin；
  cond2 = 最近兩筆 tax_pp ≤ error_band_pp。both→graduate；cond1→ready（預設建議去考）；
  cond2→knowledge_shift；neither→training。
- dashboard 為唯讀消費者（§4 依賴方向）；資料嵌入 HTML（無 fetch，可 file:// 開）。
- /target-review 不做任何訓練；回測用題全卷污染 `--context R<n>`。

---

### Task 1: scripts/review.py verdict＋exam_meta
- [ ] tests/test_review.py：四分支各一案例＋無回測/無及格線報錯＋exam_meta 讀取
- [ ] 實作 verdict(ns, pass_line, margin) 與 CLI（--json）；model.py check 增
      exam_meta 選填驗證；model-sample.json 補 exam_meta
- [ ] 全綠 → Commit `feat(review): 出口四分支判定`

### Task 2: skills/target-review/SKILL.md＋註冊
- [ ] R1 前置（stats 檢查，不足導向 bank）→ R2 examiner 全卷裸答（鎖定前零揭示）
      → R3 逐題揭示補償版二答 → R4 計分落帳＋全卷污染＋內化回退
      → R5 verdict＋分佈遷移報告。symlink 註冊 → Commit `feat(review): skill 規程`

### Task 3: scripts/dashboard.py＋模板
- [ ] tests/test_dashboard.py：build 產出 html 含考試名/稅值/判定
- [ ] dashboard.py build --ns：importlib 載入 bank/review，聚合
      verdict/tax 曲線/Δ 序列/內化現況/開放錯誤/池帳 → 嵌入模板
- [ ] dashboard_template.html：判定列＋弱點稅曲線＋Δ 序列＋內化分佈＋效度 tiles
      （mock 的視覺語言與色盤，資料驅動）
- [ ] 全綠 → Commit `feat(dashboard): 真資產儀表板生成器`

### Task 4: 主 skill dashboard 節
- [ ] SKILL.md 增 dashboard 節（build→送檔）；frontmatter 更新 → Commit

### Task 5: README 全面更新
- [ ] 完整旅程：setup→bank→loop→review→dashboard；出口條件說明；
      指令速查表 → Commit `docs: README 完整使用旅程`

### Task 6: 端到端煙霧
- [ ] runtime/demo：verdict（用 --pass-line 70）＋ dashboard build →
      瀏覽器截圖目視 → 提交 demo 產物與計畫勾選
