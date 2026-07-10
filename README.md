# Target-Learn

弱點參數化的考照培訓工具：你知識夠、輸在某個弱點（英文、術語、認知體系⋯），
它用「補償器 A/B 對照＋誤差驅動迭代」把**弱點稅**（補償後得分 − 原始得分）壓到零。

**全部模組已完成，可以開始用。**

- 理論：[FRAMEWORK.md](FRAMEWORK.md)（憲法；先讀 §1–§3 就夠上手）
- 規格：[docs/question-bank-pipeline.md](docs/question-bank-pipeline.md)（題庫）、
  [docs/skill-architecture.md](docs/skill-architecture.md)（架構）

---

## 完整旅程一張圖

```
① /target-learn setup      建弱點模型卡（每個「考試×弱點」一次）
        ↓
② /target-learn bank       備題：匯入或生題，驗證到可信
        ↓
③ /target-review           圈 0 基線回測：測出你的弱點稅起點、驗證弱點假說
        ↓
④ /target-learn loop       日常主迴圈：診斷→靶向訓練→落帳（一天一圈或隨你）
        ↺  （每 N 圈插一次 ⑤，平時想看進度隨時跑 ⑥）
⑤ /target-review           checkpoint 回測：弱點稅重算＋「可不可以去考」判定
⑥ /target-learn dashboard  儀表板：判定、弱點稅曲線、內化現況、止損旗標
```

出口：⑤ 判定出 **ready（可應考）** 或 **graduate（畢業）** → 去考。

---

## ① setup：建弱點模型卡

```
/target-learn setup
```

嚮導訪談你三件事並逐條挑戰：**目標考試**（含及格線）、**弱點假說**
（一句話：知識之外什麼在漏分）、**補償器**（例：翻譯——需通過四資格條件）。
再共建 3–5 層弱點分層、確認統計參數。產出 `runtime/<ns>/model.md`（模型卡）
並初始化資產檔。範例卡：`docs/samples/model-sample.json`。

## ② bank：備題（兩種情況）

```
/target-learn bank
```

**有題庫**（抓得到模擬題）：丟素材（PDF／貼文／截圖都行）→ 轉格式入池 →
「看不到答案」的乾淨 subagent 盲解再驗證 → 一致就晉升、**不一致列仲裁清單
給你裁決**（網路題庫答案常錯）。抓來的題只留本地、不進 git。

**沒題庫**：你提供**教材**（考綱、官方文件——幾乎所有認證都有）→
生題且每題必附「能客觀推出答案的原文引文」→ 盲解＋引文檢查雙關卡過了
才進回測池。獨家優勢：可下「20 題專打 L3 近義干擾項」的靶向批次。

**可混用**：真題省著做回測、生成題敞開做練習——分池設計的本意。

## ③⑤ review：正式回測（圈 0 基線＋之後的 checkpoint）

```
/target-review
```

只測量、不訓練。流程：前置檢查（題數不足直接中止，回測不打折）→
**裸答全卷**（鎖定前零揭示、零教學）→ 逐題揭示補償版可改答案 → 計分落帳
→ 出口判定。第一次跑就是圈 0：建立弱點稅基線＋驗證弱點假說
（補償後分數拉不開＝假說錯了，回 setup 修）。

**出口判定四分支**（每次回測都告訴你）：

| 判定 | 意義 | 該做什麼 |
|---|---|---|
| `graduate` | 裸答過門檻＋弱點稅歸零 | 去考 |
| `ready` | 裸答過門檻（及格線＋邊際） | **預設建議：去考**；弱點資產留給下張證照 |
| `knowledge_shift` | 稅歸零但分數不夠 | 瓶頸在知識，切知識軌補內容 |
| `training` | 都未達 | 繼續 loop；多次不收斂→回 setup 重審假說 |

注意：回測用過的題**永久污染**（退出回測池），這是刻意設計——
所以看到耗竭預警就先回 bank 補題。

## ④ loop：日常主迴圈

```
/target-learn loop
```

題庫備妥後你每天用的就是這個。一圈的體感：

1. 它讀資產帳提案本圈靶層（錯誤庫說了算），你確認題量——10 題也是一圈。
2. **考官（examiner）出題**：你先答原文題＋報信心度，再看補償版、可改答案。
   出題判卷的是「教練看不到答案」的獨立 agent——教練不會不小心洩題。
3. 交卷後考官判定（四分支：通過／弱點錯／知識錯／補償器失真），
   教練再用判定與文件依據帶你靶向訓練。
4. 練後同層新題小測，量出本圈 Δ（練前−練後錯誤率）。
5. 圈末自動落帳：錯誤庫、封閉集合內化狀態、圈級對比、污染標記。
   **連續兩圈 Δ≈0 觸發練法止損**——逼你換練法，不是加量硬刷。

## ⑥ dashboard：看進度

```
/target-learn dashboard
```

產出單檔 `runtime/<ns>/dashboard.html`（瀏覽器直開）：出口判定章、
弱點稅曲線（帶誤差帶）、圈級 Δ 序列（按靶層著色）、內化現況、
開放錯誤分佈、回測池餘量與耗竭預警、止損橫幅。唯讀快照，隨時重跑。

---

## 指令速查（手動操作用；日常走 skill 即可）

所有命令在倉庫根執行、都帶 `--ns runtime/<考試>×<弱點>`：

| 工具 | 子命令 | 用途 |
|---|---|---|
| `scripts/model.py` | check / init | 模型卡檢核；命名空間初始化（不填不開跑） |
| `scripts/bank.py` | validate / add / sample / promote / flag / pollute / set-comp / stats | 題目池全部操作與耗竭預測 |
| `scripts/ledger.py` | log / closed-set / status | 落帳（error/gap/loop/tax）；內化狀態機；下圈決策聚合 |
| `scripts/review.py` | verdict | 出口四分支判定 |
| `scripts/dashboard.py` | build | 產出儀表板 HTML |

測試：`python3 -m unittest discover -s tests`（51 個，全綠才算數）。

## 資料放哪

```
runtime/<考試>×<弱點>/
├── model.json / model.md        ← 弱點模型卡（setup 產出）
├── bank/imported.jsonl          ← 匯入題（gitignore，版權紀律）
├── bank/generated.jsonl         ← 生成題（可提交）
├── errors.jsonl  knowledge-gaps.jsonl   ← 錯誤庫／知識缺口庫
├── closed-set.jsonl             ← 封閉集合＋內化狀態機
├── loop-ledger.jsonl  tax-curve.jsonl   ← 圈級對比帳／弱點稅曲線
└── dashboard.html               ← 儀表板快照
```

自產資產可提交（每圈必留痕）；匯入題永遠只在本地。

## 常見問題

- **「我可以直接開始刷題嗎？」** 不行，先 setup——沒有模型卡（含統計參數），
  loop 和 review 都會拒跑。這是刻意的：不填不開跑。
- **「回測池的題怎麼越用越少？」** 刻意設計。用過即污染才能保證弱點稅是
  真的。看到耗竭預警回 bank 補題。
- **「內化成績怎麼會下降？」** 兩個誠實的原因：發現新元素（分母變大）或
  間隔重測失敗（遺忘回退）。下降是資訊，不是壞掉。
- **「連續兩圈沒進步怎麼辦？」** 系統會自己亮止損旗標：判定是練法無效
  而不是練得不夠，逼你換練法。
