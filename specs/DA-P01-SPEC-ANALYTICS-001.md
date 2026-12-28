# DA-P01-SPEC-ANALYTICS-001 — Raw 唯讀 SQL 商業分析層

| 項目 | 內容 |
|---|---|
| Spec ID | DA-P01-SPEC-ANALYTICS-001 |
| 版本 | V1.0 |
| 狀態 | **APPROVED FOR IMPLEMENTATION**（GATE-B 凍結，2026-12-17）。實作依工作包分階段授權：**目前只授權 P0（DAY01-WP06）**；P1、P2 須另有工作包授權 |
| 核准基準 | V1.0-RC2，SHA-256 `FF5C989D10379C0EFA784AC6DF78C26EFB6DDFC75E63BF642956C064A04061B0`（GATE-A REVIEW ACCEPTED — FREEZE CONDITIONS APPLY） |
| 前版 | V1.0-DRAFT `87460F6541A9E0C631E80FCDE1A52BA11FD8C7077EE580C5E3B2F33A09A5D038`；V1.0-RC1 `FB718B6259BD391AEF277A08EA917FE47204A2A02912A0101479A24D10FA20A6`（兩者都保留） |
| 需求核准 | 使用者 2026-12-17 正式核准（DAY01-WP06 §0、§2～§4），全部 **APPROVED**：<br>• D21–D34<br>• P-01–P-18（WP06 §3 正式文本）<br>• REV-01–REV-08<br>• 精度補充 1、2<br>• 工程總管 GATE-A 裁示 GD-1217-10～14、凍結修正 FR-01～06 |
| 依據 | DAY01-WP04；`reports/DA-P01-B02-04-IQA3.md`（Raw 限定驗收）；`docs/DATA_DICTIONARY.md`；`docs/DATA_QUALITY_REGISTER.md` |
| 唯一分析資料來源 | `data/raw/olist_raw.sqlite3`，SHA-256 `09E0DBFD6E7CB7B9C2C1923A4704295A787B3F3A7A4B81019D7E2CEB6A6BE032` |
| Staging 狀態依據 | `reports/DA-P01-G2-STG-REPAIR-IQA5.md`，SHA-256 `E0FBA4CB0C85180CED144342BCED7E19AAD11DDEB06DC40E997E2A2B728FE148`（BLOCKED — CANDIDATE ONLY） |
| 基準 | Git HEAD `8bccde866cbf7ca391a5987e3e0c740c2d3de683`＋現行未提交工作區 |
| 實作／驗收 | Claude Code（開發者證據）／Codex（以凍結版 SHA-256 獨立驗收） |
| 未取得的上游文件 | PRD、SRS、D01–D20：PENDING SOURCE VERIFICATION；本規格不引用其內容 |

標示規則：
- 〔D〕〔P-xx〕〔REV-xx〕〔精度補充〕都指已核准的需求來源。
- **資料事實（§3）是 profiling，不是需求，也不是驗收條件**；只有標為「基準」的數字可以作為驗收條件。

## 0. 版本修訂

| 版本 | 修訂 |
|---|---|
| RC1 | 依 REV-01～08 修訂 DRAFT：日曆日期驗證、付款意義、單一 M 切點、S 類統計量、累積回購率、EDA 範圍、CSV 契約、Staging 隔離 |
| RC2 | 依 WP06 正式核准文本修訂：<br>• P 項全部改為 APPROVED，P-18 定義為商品件數。<br>• KPI-06 改為「已送達訂單的全部明細列數」，與 price 有效性脫鉤。<br>• KPI-13 正式納入。<br>• P-04 加入截止日對事件的限制。<br>• P-06 加入有效下單日。<br>• P-12 區分「個別原因計數」與「不重複排除總數」。<br>• P-14 運費分開呈現。<br>• 精度補充：N/A 呈現、NUM_ROUNDED 僅供顯示。<br>• 新增維度查找鍵唯一性防護。<br>• 固定 CSV 的 measure 名稱與月份列生成規則。<br>• §15、§16 改為逐字差異 |
| V1.0 | 凍結。依 GATE-A 裁示修訂：<br>• GD-1217-10：CSV 與 AR-09 屬 P0。<br>• GD-1217-11：BA-07 正式洞察在 IQA-AN1 通過後執行。<br>• GD-1217-12：P-10 完整顯示精度。<br>• GD-1217-13：查找鍵停止、`(unknown)`、月份列、`TRANSLATION_MISSING`、EX-FREIGHT-FMT、EX-PAY-FMT。<br>• GD-1217-14：一次性專案外備份，屬執行授權，不改變規格內容。<br>• FR-01：AC-A05 以同一計量單位對帳。<br>• FR-02：AC-A04 與 AC-A08 的精度驗收一致；S 類空樣本。<br>• FR-03：KPI-10 與 KPI-11 的合格條件分開。<br>• FR-04：類別平均評分為 R 類，不可跨類別合成。<br>• FR-05：P1 輸出唯一鍵與複合鍵唯一性。<br>• FR-06：偏誤方向。<br>• 主管指令 §6：分階段授權寫入表頭、§1、§15 |

## 1. 範圍

**範圍內**
- 只對 Raw 做唯讀 SQL 查詢分析，涵蓋 BA-01～BA-07。
- 優先級：
  - **P0**：BA-01～04（KPI-01～14、REF-01）、BA-07 所需的 P0 指標、彙總 CSV（GD-1217-10、11）。
  - **P1**：BA-05（KPI-15、16）、Python EDA、BA-07 正式洞察備忘、DA／BA 雙版本報告。
  - **P2**：BA-06（KPI-17）。
- **分階段授權：** 本規格定義完整範圍，但實作依工作包分別授權。目前只授權 P0（DAY01-WP06）；P1、P2 須另有工作包授權，並在前一關卡通過後才能進行（§9.1）。

**範圍外**
- 分析程式依賴 Staging；R05；Staging 驗收版 commit。
- 寫入 Raw，或在 Raw 建立任何物件。
- 物化分析資料層、星型模型、通用 ETL 或品質閘門、擴充測試框架。
- Power BI 實作（D33）；AI 評論分類、評論文字分析、地理座標。
- 利潤、成本、退款、平台收入、歸因或因果推論。
- 商業用途；D34 審查前對外發布。
- 安裝套件；Git commit。

## 2. 需求核准對應

| 來源 | 內容摘要 | 落實條款 |
|---|---|---|
| D21 | Raw 唯讀 SQL 查詢層 | §1、GR-01、GR-02、§12 |
| D22 | 已送達訂單的商品交易額（price）；不是企業營收 | GR-05、KPI-04、P-14 |
| D23 | 全部訂單與已送達訂單分開 | GR-06、KPI-01～03 |
| D24 | 依下單時間；邊界月份標示並分開比較 | GR-04、GR-07、KPI-07、P-11 |
| D25 | 客單價 = 已送達 GMV ÷ 有有效商品明細的已送達訂單數 | KPI-05 |
| D26 | 以有效送達日期與預計日期，依日曆日比較 | KPI-10、11、P-06、P-07 |
| D27 | `customer_unique_id` | GR-02、KPI-09、15～17 |
| D28 | 每張訂單先算有效評分平均 | KPI-12～14、P-08 |
| D29 | 商品類別＋顧客州 | KPI-08、09、P-09、P-13 |
| D30 | 全期重購率＋固定觀察窗累積回購率 | KPI-15、16、P-01～04 |
| D31 | R、M、是否重購的簡化分群 | KPI-17、P-05 |
| D32 | 來源幣別未確認，不加貨幣符號 | GR-05、§8 |
| D33 | 彙總 CSV 先行，BI 另行授權 | §8、AR-09 |
| D34 | 完成授權與揭露審查後才發布 | AR-13、AC-A14 |
| P-01 | 30／60／90 日，以 90 日為主；不得解讀為持續活躍留存率 | KPI-16、AR-08 |
| P-02 | 顧客分析只用 DELIVERED；揭露期末選擇偏誤 | KPI-15～17、§17 |
| P-03 | 重購 = ≥2 個不同下單日；≥2 個 `order_id` 作敏感度對照；同日多單不認定為拆單 | KPI-15～17 |
| P-04 | c₁ 由資料計算，c₂ = 2018-07-31；觀察窗 (d0, d0+w]；事件受截止日限制；揭露右截斷 | KPI-16 |
| P-05 | REF_DATE、R、M、180 日假設、單一 M 切點、6 區隔 | KPI-17 |
| P-06 | 準時率的分子與分母定義 | KPI-11、14 |
| P-07 | 日曆有效性；排除並記錄；其他時序異常標記保留；不修剪 | GR-04、§5.2 |
| P-08 | 訂單平均分、等權重、`Fraction`、不做全域去重 | KPI-12～14 |
| P-09 | 未分類桶；無翻譯時保留原名並加 `translation_missing` 標記；納入對帳 | KPI-08 |
| P-10 | 整數分、Decimal、Fraction；金額 2 位 HALF_UP；比率 4 位；計算與顯示精度分開 | GR-05、§8.2 |
| P-11 | 月份標記；覆蓋率不代表完整；不得無條件比較 | GR-07、KPI-07 |
| P-12 | 排除帳；個別原因計數 ≠ 不重複排除總數 | GR-08、§8.3 |
| P-13 | 類別 GMV、件數可加總；類別訂單數不可加總；不計類別客單價 | KPI-08 |
| P-14 | GMV、運費、付款紀錄分開呈現；付款只用於 REF-01；不推定商業含義 | REF-01 |
| P-15 | EDA 只用標準函式庫，屬 P1 | AR-10、§8.5 |
| P-16 | 分母或 n < 30 加 `LOW_N`；不構成發布授權 | GR-08、AR-13 |
| P-17 | KPI-13 正式納入：訂單平均 ≤ 2，分母同 KPI-12 | KPI-13 |
| P-18 | KPI-06 = 已送達訂單的明細列數；不是不重複商品數；與 price 有效性分開定義 | KPI-06 |
| REV-01～08 | 見 §0 | 各條款 |
| 精度補充 1 | 零分母：CSV 留空並加 `ZERO_DEN`；報告與圖表顯示 N/A | GR-08、AR-08 |
| 精度補充 2 | `NUM_ROUNDED` 是顯示值；驗收使用精確值 | P-08、AC-A08 |

## 3. 資料事實（不是需求或驗收條件）

**基準**（可作驗收條件；來源 `reports/DA-P01-B02-04-IQA3.md:95,103-104`）
- 9 表、1,550,922 列；訂單 99,441 張；明細 112,650 列。
- Decimal 金額：全部明細 price 13,591,643.70、freight 2,251,909.54；payment 16,008,872.12。

**profiling**（WP05／WP05-R01 唯讀計數，只供參考）
- **已送達訂單：** 96,478 張，沒有明細的 0 張。
  - 送達日期空值 8 筆，送達早於承運 23 筆。
- **日期：** 7 個日期欄位的日曆無效值都是 0。
- **下單月份覆蓋：**
  - 2016-11 沒有訂單；2017-01 有 27 天有單。
  - 2017-02～2018-08 每天都有單。
  - 已送達訂單的最晚下單日為 2018-08-29。
- **明細：** price 格式錯誤 0。
  - 已送達明細 110,197 筆，其中缺類別 1,537 筆、類別沒有翻譯 22 筆。
  - 跨類別訂單 780 張。
- **評論：** 多評論訂單 547 張，其中分數不一致 202 張。
  - 沒有評論的已送達訂單 646 張，共用 `review_id` 789 個。
- **顧客：** 同日有多張已送達訂單的顧客 854 位。
- **查找鍵：** `product_id`、`customer_id`、翻譯原名都沒有重複鍵。

## 4. 通用規則（GR）

| ID | 規則 |
|---|---|
| GR-01 | **唯讀與 Staging 隔離。** 分析程式（`sql/analytics/`、`src/analytics/`、`tests/test_analytics_*.py`）只能用 `file:…?mode=ro&immutable=1`＋`PRAGMA query_only=ON` 開啟 Raw，執行前後的 SHA-256 都寫入 evidence 且必須相同。分析程式不得 import `src/staging`，也不得開啟或引用 `data/staging/` 的路徑。不得建立任何 Raw 物件（含 TEMP）。非回歸驗證依 §11。 |
| GR-02 | **粒度與 JOIN 防護。** `order_base` 每個 `order_id` 一列，列數必須等於 `raw_orders` 的列數，且 `order_id` 唯一，否則執行失敗。明細、付款、評論都先彙總到 `order_id`，再 LEFT JOIN。類別分析以明細為粒度，顧客分析以 `customer_unique_id` 為粒度。**查找鍵唯一性：** `raw_products.product_id`、`raw_customers.customer_id`、`raw_category_translation.product_category_name` 必須唯一，任一有重複就執行失敗，不得任選一筆（GD-1217-13）。禁止把明細表、付款表、評論表直接互相 JOIN；必須用集合式 SQL，禁用相關子查詢。 |
| GR-03 | **缺值。** `NULLIF(TRIM(x),'')` 與 `NULL` 都視為缺值。 |
| GR-04 | **日期有效性**〔REV-01、P-07〕。有效值要**同時**符合以下各項：(1) GLOB `[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]`；(2) `strftime('%Y-%m-%d %H:%M:%S', x) = x`；(3) `substr(x,12,2) <= '23'`；(4) `substr(x,1,4) >= '0001'`。**權威判定**是 Python `datetime.strptime(x, '%Y-%m-%d %H:%M:%S').strftime(同格式) == x`，SQL 判定必須與此一致；(3)、(4) 是因為 SQLite 3.53.4 實測接受 `24:xx:xx` 與年份 0000。日期取 `substr(x,1,10)`，月份取 `substr(x,1,7)`。日曆日差 = `julianday(日期B) − julianday(日期A)`。不做時區轉換。 |
| GR-05 | **金額**〔P-10、P-14、D32〕。price、freight_value、payment_value 都先驗證 `^[0-9]+(\.[0-9]{1,2})?$`，再以字串拆解轉成整數分，加總也以整數進行。禁止用 REAL 運算。除法用 `Decimal` 或 `Fraction`。輸出 2 位小數（ROUND_HALF_UP），不加貨幣符號，`unit` 填 `src_ccy`。商品交易額、運費、付款紀錄都**不是**企業營收、利潤、平台收入或成本。 |
| GR-06 | **狀態。** `ALL` = 全部狀態；`DELIVERED` = `order_status='delivered'`。每一列都標明 `scope`。 |
| GR-07 | **月份**〔P-11、GD-1217-13〕。月份範圍 = 所有有效下單日期的最小月到最大月（ALL）。範圍內**每個日曆月都要輸出**，ALL 與 DELIVERED 兩個 scope 都要。標記規則：<br>• **核心期**固定為 2017-01～2018-08。<br>• 期外月份標 `BOUNDARY`。<br>• 核心期內，有 ALL 訂單的日數少於當月日數者標 `PARTIAL`，其餘標 `FULL`。<br>• 該月 ALL 訂單數為 0 時，加標 `MISSING`。<br>• 核心期最後一月的 DELIVERED 列，加標 `IN_TRANSIT_RISK`。<br>覆蓋率不代表資料完整；報告不得把 BOUNDARY、MISSING、IN_TRANSIT_RISK 月份與 FULL 月份無條件比較。 |
| GR-08 | **分母、排除、零分母、小樣本**〔P-12、P-16、精度補充 1〕。<br>• R 類輸出 `numerator`、`denominator`；S 類輸出 `n`。<br>• 有排除規則的 KPI（§5.2）輸出 `excluded_n`，定義為「該列母體數 − 分母（或 n）」，也就是**不重複**排除數。<br>• `exclusion_ledger.csv` 在總計層級同時列出每個原因碼的**個別計數**，以及 `EXCL_DISTINCT` 的不重複總數；原因可以重疊，**個別計數不得加總當作排除數**。<br>• 零分母時，`value` 留空並加 `ZERO_DEN`；報告與圖表顯示 **N/A**，不得當成 0。S 類空樣本（n = 0）同樣 `value` 留空、`n` 為 0、加 `ZERO_DEN`（FR-02）。<br>• 分母或 n < 30 時加 `LOW_N`；這不構成對外發布授權。 |
| GR-09 | **指標類別**〔REV-04〕。**A**：子項加總 = 總計。**N**：總計獨立計算，不提供子項加總列。**R**：value = numerator ÷ denominator，不得平均子項比率。**S**：由完整的合格樣本以 nearest-rank 計算（升冪排序後第 ⌈p·n⌉ 個值，n ≥ 1），輸出 n；子群統計量不得合成總體。 |
| GR-10 | **輸出隱私。** 只輸出彙總值；不得有 `customer_id`、`customer_unique_id`、`order_id`、`review_id`、`product_id`、`seller_id`、評論文字或逐列資料。 |
| GR-11 | **決定性。** 輸入相同時，兩次執行產生的 CSV 位元組必須完全相同（§8.2）；Run ID 與時間戳只寫在 evidence。 |

## 5. KPI Registry

### 5.1 指標

| KPI | 優先 | 定義 | 值或分子 | 分母／樣本／母體 | Scope | 維度與檔案 | 類 | 來源 |
|---|---|---|---|---|---|---|---|---|
| KPI-01 | P0 | 全部訂單數 | 不重複 `order_id` | — | ALL | total（overall）；month（KPI-07）；state（KPI-09） | A | D23 |
| KPI-02 | P0 | 訂單狀態分布 | `orders`：各狀態訂單數（A）；`share`：占比（R） | KPI-01 | ALL | status（overall） | A／R | D23 |
| KPI-03 | P0 | 已送達訂單數 | 不重複 `order_id` | — | DELIVERED | 同 KPI-01 | A | D23 |
| KPI-04 | P0 | 已送達商品交易額 | Σ 有效 price（分） | — | DELIVERED | total、month、state、category | A | D22、P-14 |
| KPI-05 | P0 | 已送達客單價 | KPI-04 | 有 ≥1 筆有效 price 明細的已送達訂單數 | DELIVERED | total、month、state | R | D25 |
| KPI-06 | P0 | 已送達商品件數 | 已送達訂單的**全部明細列數**；不看 price 是否有效，也不是不重複 `product_id` 數 | — | DELIVERED | total、month、state、category | A | P-18 |
| KPI-07 | P0 | 月度趨勢 | measure：`orders`（ALL、DELIVERED）、`gmv`、`aov`、`items` | 同 KPI-01、03～06 | 兩種 | month（monthly） | 同各 KPI | D24、P-11 |
| KPI-08 | P0 | 類別表現 | `gmv`（A）、`items`（A）、`orders_containing`（N）、`gmv_share`（R，分母 KPI-04） | — | DELIVERED | category（category） | 見前 | D29、P-09、P-13 |
| KPI-09 | P0 | 州表現 | `orders`（ALL、DELIVERED；A）、`gmv`（A）、`items`（A）、`aov`（R）、`customers`（不重複 `customer_unique_id`；N） | 同各 KPI | 兩種 | state（state） | 見前 | D27、D29 |
| KPI-10 | P0 | 配送日數 | `days_mean`（R：Σ 日數 ÷ 合格數）、`days_p50`、`days_p90`（S） | 合格訂單：已送達，下單日、送達日都有效，且配送日數 ≥ 0；**不要求**預計送達日（FR-03） | DELIVERED | total、month（delivery_review）；state（state） | R／S | D26、REV-04、FR-03 |
| KPI-11 | P0 | 準時率 | `on_time_rate`：合格訂單中 date(送達) ≤ date(預計) 的數量 | 合格訂單：已送達，下單、送達、預計三個日期都有效，且配送日數 ≥ 0 | DELIVERED | 同 KPI-10 | R | P-06 |
| KPI-12 | P0 | 平均評分 | `score_mean`：Σ 訂單平均分（Fraction） | 有 ≥1 筆有效評分的已送達訂單 | DELIVERED | 同 KPI-10；category（category）：R 類，分母為含該類別的合格訂單，每張訂單在其包含的每個類別內權重 1，同一訂單可出現在多個類別；類別的分子、分母、平均值**不得**跨類別加總或平均，total 由全體合格訂單獨立計算（FR-04） | R | D28、P-08、FR-04 |
| KPI-13 | P0 | 低分訂單率 | `low_score_rate`：訂單平均分（精確值）≤ 2 的訂單數 | 同 KPI-12 | DELIVERED | 同 KPI-10 | R | P-17 |
| KPI-14 | P0 | 準時與延遲的評分對比 | 每組各有 `score_mean`、`low_score_rate` | 同時符合 KPI-11 合格與 KPI-12 合格的訂單；ON_TIME／LATE 由 KPI-11 判定 | DELIVERED | ontime_group（delivery_review） | R | D26、D28；只描述相關 |
| REF-01 | P0 | 對帳參考（**不是 KPI**） | `price`、`freight`、`price_plus_freight`、`payment`（Raw 付款紀錄 `payment_value` 加總）、`payment_minus_price_plus_freight` | — | DELIVERED | total（overall） | A | P-14 |
| KPI-15 | P1 | 全期重購率 | 重購顧客數；measure `repeat_rate_distinct_dates`（P-03 主口徑）與 `repeat_rate_distinct_orders`（敏感度對照）（FR-05） | 有 ≥1 張 DELIVERED 有效訂單的顧客 | DELIVERED | total、cohort_month | R | D30、P-02、P-03 |
| KPI-16 | P1 | 累積回購率（w = 30／60／90；c₁、c₂） | 在 (d0, d0+w] 內有另一張納入訂單的合格顧客；measure `repurchase_w{30,60,90}_{c1,c2}`，例如 `repurchase_w90_c1`，共 6 個（FR-05） | 符合 d0 + w ≤ c 的顧客 | DELIVERED | total、cohort_month × cutoff | R | D30、P-01、P-04 |
| KPI-17 | P2 | 簡化分群 | 6 個區隔各自的顧客數（A）、GMV（A）、占比（R） | 納入顧客 | DELIVERED | segment | 見前 | D31、P-05 |

**類別鍵（KPI-08）：**
- 有翻譯時，`dim_key` 用英文名。
- 有原名但沒有翻譯時，用原名並加 `TRANSLATION_MISSING`（實作 P-09 的 translation_missing 標記）。
- 缺類別時，用 `(uncategorized)`。
- KPI-08 的 `gmv` 與 `items` 加總，必須分別等於 KPI-04 與 KPI-06。

**州鍵：** 訂單經由 `customer_id` 對應到 `customer_state`。對不到顧客或州為缺值時，歸入 `(unknown)`（GD-1217-13），並納入加總（WP04 profiling 的孤立鍵為 0，僅供參考）。

### 5.2 排除與標記原因碼

| 碼 | 動作 | 粒度 | 條件 | 適用 |
|---|---|---|---|---|
| EX-PRICE-FMT | 排除 | item | price 格式無效（**不影響 KPI-06**） | 04、05、08 的 gmv |
| EX-FREIGHT-FMT | 排除 | item | freight 格式無效 | REF-01 |
| EX-PAY-FMT | 排除 | payment_row | payment_value 格式無效 | REF-01 |
| EX-NO-VALID-PRICE | 排除 | order | 已送達但沒有任何有效 price 明細 | 05 的分母 |
| EX-PURCHASE-DATE | 排除 | order | 下單日期無效（GR-04） | 依月份的列、10、11、14～17 |
| EX-DELIV-DATE | 排除 | order | 送達日期缺值或無效 | 10、11、14 |
| EX-EST-DATE | 排除 | order | 預計日期缺值或無效（**不適用 KPI-10**，FR-03） | 11、14 |
| EX-NEG-DAYS | 排除 | order | date(送達) < date(下單) | 10、11、14 |
| EX-REVIEW-SCORE | 排除 | review_row | 分數不屬於 {1,2,3,4,5} | 12～14 |
| EX-NO-REVIEW | 排除 | order | 沒有任何有效評分 | 12～14 |
| EX-CENSORED-w-c | 排除 | customer | d0 + w > c | 16（P1） |
| FL-DELIV-BEFORE-CARRIER | 標記 | order | 送達早於承運 | 10、11 |
| FL-REVIEW-BEFORE-PURCHASE | 標記 | review_row | 評論早於下單 | 12～14 |
| FL-UNCATEGORIZED | 歸桶 | item | 類別缺值 | 08 |
| FL-TRANSLATION-MISSING | 標記 | item | 有原名但沒有翻譯 | 08 |

`EXCL_DISTINCT` 是每個 KPI 的不重複排除數，以該 KPI 的母體粒度計算。

## 6. 細部口徑（全部 APPROVED，WP06 §3 正式文本）

| ID | 核准口徑 |
|---|---|
| P-01 | 30、60、90 日都輸出，以 90 日為主。觀察窗內至少回購一次，**不得**解讀為持續活躍留存率。 |
| P-02 | 首購、重購、累積回購率、分群都只用 DELIVERED 訂單，並揭露期末選擇偏誤（§17）。 |
| P-03 | 主口徑：同一 `customer_unique_id` 在 ≥2 個不同有效下單日期有 DELIVERED 訂單。敏感度對照：≥2 個不同 `order_id`。同日多單**不得**直接認定為拆單事實。 |
| P-04 | c₁ = DELIVERED 且下單日期有效的訂單中，最大的下單日期，由資料計算。c₂ = 2018-07-31。觀察窗為 (d0, d0+w]；只有 d0 + w ≤ c 的顧客才列入分母。在截止日 c 下，**只考慮下單日期 ≤ c 的訂單**，d0 與回購事件都一樣。右截斷（EX-CENSORED-w-c）與零分母都要揭露。 |
| P-05 | REF_DATE = c₁ + 1 日。R = REF_DATE − 最後納入下單日（日）。M = 納入 GMV（整數分）。重購依 P-03。R ≤ 180 日為近期，> 180 日為久未購買；**180 日是分析假設，不是經實證的最佳門檻**。M 切點 c_M = 依 M 升冪排序後第 ⌈2n/3⌉ 名的 M 值；M > c_M 為高 M，M = c_M 歸入其他 M；同金額的顧客不會被拆到不同等級。6 個區隔：重購-高M、重購-其他M、近期單購-高M、近期單購-其他M、久未單購-高M、久未單購-其他M。 |
| P-06 | 分母：已送達，下單日、送達日、預計日都有效，且配送日數非負的訂單。分子：分母中 date(送達) ≤ date(預計) 的訂單。只比日期，不比時間。 |
| P-07 | 依 GR-04 判定日曆有效性；缺值、無效日期、負配送天數都依 §5.2 排除並記錄。送達早於承運只標記；評論早於下單時，標記並保留有效分數。極端天數不修剪。 |
| P-08 | 訂單平均分 = 該單有效分數總和 ÷ 有效列數（`Fraction`），每張訂單權重 1。共用 `review_id` 時，依實際連結的訂單各自計算，不做全域去重。全程精確，只在輸出時進位。 |
| P-09 | 缺類別歸入 `(uncategorized)`；無翻譯時保留原名並加 `TRANSLATION_MISSING`。兩者都納入 GMV 與件數對帳。 |
| P-10 | 金額用整數分或 `Decimal`，平均分用 `Fraction`。顯示精度（GD-1217-12）：金額與客單價 2 位，比率 4 位，平均評分 4 位，平均配送日數 2 位，P50／P90 為 nearest-rank 整數日，評論分子為 6 位顯示值並加 `NUM_ROUNDED`；需要進位時一律 ROUND_HALF_UP。計算精度與顯示精度分開。 |
| P-11 | 依 GR-07。 |
| P-12 | 依 GR-08、§5.2、§8.3。 |
| P-13 | 類別 GMV 與件數為 A 類；`orders_containing` 為 N 類，不提供加總列，也不計算類別客單價。 |
| P-14 | GMV = 有效 price 加總。運費與 Raw 付款紀錄金額只在 REF-01 分開呈現。不推定分期利息、折扣、退款、平台收入、成本或利潤。GMV 不是企業營收。 |
| P-15 | EDA 只用標準函式庫（`csv`、`statistics`、`decimal`、`fractions`，以 SVG 繪圖），只讀取已驗收的 CSV；衍生指標依 §8.5；屬 P1。 |
| P-16 | 依 GR-08。 |
| P-17 | KPI-13：訂單平均分 ≤ 2，分母同 KPI-12。 |
| P-18 | KPI-06：已送達訂單的明細列數。不是不重複商品種類數或 `product_id` 數；與 GMV 的 price 有效性篩選分開定義。 |

## 7. 分析需求（AR）

| ID | 需求 | 優先 |
|---|---|---|
| AR-01 | 遵守 GR-01～GR-11 | P0 |
| AR-02 | BA-01：KPI-01～06、REF-01 | P0 |
| AR-03 | BA-02：KPI-07 | P0 |
| AR-04 | BA-03：KPI-08、KPI-09 | P0 |
| AR-05 | BA-04：KPI-10～14 | P0 |
| AR-06 | BA-05：KPI-15、KPI-16 | P1 |
| AR-07 | BA-06：KPI-17 | P2 |
| AR-08 | BA-07 洞察備忘：每項主張都附「KPI 或 EDA ID＋檔案＋鍵＋值」，並標為「觀察／推論／建議」。不得有因果、利潤、營收主張；零分母顯示 N/A；不得把 KPI-16 解讀為持續活躍留存。**所需 P0 指標先行完成；正式洞察備忘與報告在 IQA-AN1 通過後執行（GD-1217-11）** | P0 指標／P1 排程 |
| AR-09 | 彙總 CSV 依 §8 輸出（GD-1217-10） | P0 |
| AR-10 | Python EDA 依 P-15、§8.5 | P1 |
| AR-11 | DA 版與 BA 版雙報告，數字同源 | P1 |
| AR-12 | Evidence：唯一檔名 JSON，內含 Spec ID、版本、SHA、各 SQL 檔 SHA、Raw SHA（前、後）、Run ID、輸出檔 SHA 與列數、執行時間；使用 B02-04 已驗收的 `write_evidence`（只呼叫）；不覆寫既有 evidence 或既有執行目錄 | P0 |
| AR-13 | 發布閘門（D34）：完成 CC BY-NC-SA 4.0、非商業、相同授權、無 Raw 或逐列資料、無識別碼與評論文字、「來源幣別未確認」的審查，並取得主管與使用者核准 | P0 |
| AR-14 | 非回歸，依 §11 | P0 |

## 8. 輸出契約

### 8.1 位置與檔案

- **位置：** `data/analytics/<run_id>/`（git-ignored）；目錄已存在就執行失敗，不覆寫。
- **P0 檔案：**

| 檔案 | 內容 |
|---|---|
| `kpi_overall.csv` | KPI-01～06、REF-01（total、status） |
| `kpi_monthly.csv` | KPI-07 |
| `kpi_category.csv` | KPI-08，以及 KPI-12 的類別維度 |
| `kpi_state.csv` | KPI-09，以及 KPI-10～13 的州維度 |
| `kpi_delivery_review.csv` | KPI-10～13（total、month）、KPI-14 |
| `exclusion_ledger.csv` | 排除帳 |
| `data_dictionary.csv` | 欄位字典 |

- **P1／P2 檔案：** `kpi_retention.csv`、`kpi_segments.csv`。
- 未實作的 KPI 不輸出資料列。

### 8.2 格式

- **編碼與換行：** UTF-8 無 BOM。**每筆紀錄以 LF 結尾，包括最後一筆**；這是刻意偏離 RFC 4180 的 CRLF，其餘依 RFC 4180。
- **分隔與引號：** 以 `,` 分隔，第一列為標題。欄位**只有**在含 `,`、`"`、CR 或 LF 時才以 `"` 包住；內部 `"` 寫成 `""`。
- **數值：** 十進位字串，不用科學記號；空值為空字串；不加貨幣符號。
- **排序：** 依 (`kpi_id`, `scope`, `dim_name`, `dim_key`, `measure`) 的 UTF-8 位元組序升冪。
- **唯一鍵（FR-05）：** 每個 KPI 檔中，(`kpi_id`, `scope`, `dim_name`, `dim_key`, `measure`) 必須唯一；`exclusion_ledger.csv` 中，(`kpi_id`, `scope`, `reason_code`) 必須唯一。出現重複鍵就執行失敗。

### 8.3 欄位

**KPI 檔（共用）：**
`kpi_id,scope,dim_name,dim_key,measure,unit,class,value,numerator,denominator,n,excluded_n,flags`

| 欄 | 規則 |
|---|---|
| `dim_name` | `total`、`month`、`state`、`category`、`status`、`ontime_group`（P1、P2 另有 `cohort_month`、`segment`） |
| `dim_key` | total 為 `ALL`；month 為 `YYYY-MM`；ontime_group 為 `ON_TIME`／`LATE` |
| `unit` | `count`、`src_ccy`、`ratio`、`days`、`score` |
| `class` | `A`、`N`、`R`、`S` |
| 數值欄填法 | A、N 類只填 `value`。R 類填 `value`、`numerator`、`denominator`。S 類填 `value`、`n`。`excluded_n` 依 GR-08 |
| `numerator` 格式 | 計數型為整數；金額型為 2 位小數字串；KPI-12、14 的 `score_mean` 分子為 6 位顯示值，並加 `NUM_ROUNDED` |
| `flags` | 以 `\|` 連接並依字母序；可用值：`BOUNDARY`、`FULL`、`IN_TRANSIT_RISK`、`LOW_N`、`MISSING`、`NUM_ROUNDED`、`PARTIAL`、`TRANSLATION_MISSING`、`ZERO_DEN` |

**`exclusion_ledger.csv`：**
`kpi_id,scope,reason_code,action,grain,count`
- 每個 KPI 都輸出它適用的每個原因碼，0 也要輸出，再加一列 `EXCL_DISTINCT`；層級為總計。
- `grain` = `item`、`order`、`review_row`、`payment_row`、`customer`。

**`data_dictionary.csv`：**
`kpi_id,measure,unit,class,population,excluded_grain,definition_ref,spec_version`
- 每個 (`kpi_id`, `measure`) 一列。`population` 以文字描述母體；KPI-12 類別列須註明「含該類別的合格訂單；跨類別訂單在每個類別各計一次；不可跨類別加總或平均」（FR-04）。

### 8.4 Evidence

- 依 AR-12 寫入 `evidence/runs/analytics_<timestamp>-p<pid>-<rand>.json`。

### 8.5 EDA 衍生指標（P1）

- 以 `EDA-xx` 編號，在 EDA 報告中定義名稱、公式、輸入欄、精度。
- 輸出到 `data/analytics/<run_id>/eda/`，不寫回 KPI 檔，也不覆蓋 KPI 名稱或值。

## 9. 驗收

### 9.1 關卡

| 關卡 | 範圍 | 適用 AC |
|---|---|---|
| IQA-AN1 | P0：KPI-01～14、REF-01、CSV | A01～A08、A11、A14～A17、A19 |
| IQA-AN2 | P1：KPI-15、16、EDA、BA-07 洞察備忘、DA／BA 報告 | A09、A11～A18 |
| IQA-AN3 | P2：KPI-17 | A10、A11、A14～A17 |

- **判定規則：** 未實作或未執行的項目標 `NOT IMPLEMENTED`／`NOT VERIFIED`，**不得標 PASS**。
- **進度條件：** 前一關卡通過前，不開始下一關卡的實作。

### 9.2 AC

| ID | 條件 |
|---|---|
| AC-A01 | Raw 執行前後 SHA 相同；連線為 ro＋immutable＋query_only；分析程式不引用 Staging；Raw 的 `sqlite_master` 前後相同 |
| AC-A02 | `order_base` 列數 = `raw_orders` 列數，且 `order_id` 唯一；查找鍵唯一性（GR-02）有被檢查；含 JOIN 的彙總等於各表先獨立彙總的值；合成的重複查找鍵會讓執行失敗 |
| AC-A03 | 全部狀態明細 price 總額 = 基準 13,591,643.70；KPI-04、REF-01 以 `Decimal` 獨立重算，整數分完全相等 |
| AC-A04 | **R 類**：denominator 等於獨立重算值；numerator 為整數或金額時，等於獨立精確值；numerator 標 `NUM_ROUNDED` 時，等於獨立 `Fraction` 精確值依 P-10 進位後的 6 位顯示值（不要求顯示值等於精確有理數）。value 等於「獨立精確分子 ÷ 精確分母」依 P-10 進位的結果，不由進位後的分子計算（FR-02）。**S 類**：由獨立的合格樣本以 nearest-rank 重算，n 一致。**零分母或 S 類空樣本**：value 為空並有 `ZERO_DEN` |
| AC-A05 | （FR-01）分組對帳使用同一計量單位，依各 KPI 實際粒度計算，不重複計數：<br>• **訂單數**：month 訂單數加總＋下單日期無效的訂單數 = 對應 total 訂單數。<br>• **GMV**：month GMV 加總＋下單日期無效訂單所含的有效 price 金額 = total GMV。<br>• **件數**：month 件數加總＋下單日期無效訂單所含的明細列數 = total 件數。<br>排除的金額與件數都要實際計算，原始資料沒有日期異常時也不得寫死為 0；**不得把排除筆數加到金額上**。state（含 `(unknown)`）與 category（含 uncategorized）的 A 類加總 = total；KPI-08 加總等於 KPI-04、KPI-06。N 類與 R 類沒有加總列 |
| AC-A06 | 排除帳：個別原因計數與 `EXCL_DISTINCT` 都等於獨立計數；`excluded_n` 等於母體數 − 分母（或 n）。KPI-10 的合格條件不含預計日期，KPI-11、14 含預計日期（FR-03） |
| AC-A07 | KPI-02 的 orders 加總 = KPI-01；ALL 與 DELIVERED 不混用；KPI-06 等於已送達明細列數（不受 price 有效性影響） |
| AC-A08 | KPI-12～14（含 KPI-12 的類別列）以 `Fraction` 獨立精確重算；value 由未提前進位的精確值依 P-10 進位後比對；`NUM_ROUNDED` 的 numerator 依 AC-A04 比對 6 位顯示值，不作為唯一對帳來源（FR-02、FR-04） |
| AC-A09 | （P1）KPI-15、16：兩個截止日、(d0, d0+w] 邊界、截止日事件限制、P-03 主口徑與敏感度口徑、FR-05 的 measure 編碼與鍵唯一性；合成案例：剛好 w 日、w+1 日、同日、d0 + w = c、d0 + w = c + 1 |
| AC-A10 | （P2）c_M 與同值規則；區隔互斥且完整；決定性 |
| AC-A11 | 該關卡範圍內 CSV 的每個儲存格，都等於 Codex 以獨立 SQL 或 Python 建立的預期值；不得只重用開發者的程式 |
| AC-A12 | （P1）EDA 中的數值都可回溯到 CSV，且相等 |
| AC-A13 | （P1）洞察：ID、檔案、鍵、值都存在且相等；標記正確；N/A 正確；沒有因果、利潤、營收或持續留存主張 |
| AC-A14 | 輸出沒有識別碼、評論文字或逐列資料；位於 git-ignored 目錄；沒有對外發布 |
| AC-A15 | 非回歸，依 §11 |
| AC-A16 | Evidence 完整、唯一；沒有覆寫既有 evidence 或執行目錄；Spec SHA = 凍結版 |
| AC-A17 | 兩次執行的 CSV 位元組完全相同；格式符合 §8.2，包括唯一鍵 |
| AC-A18 | （P1）每個 EDA-xx 都有定義、能獨立重算，且不覆蓋 KPI |
| AC-A19 | SQL 的日期判定與 Python 權威判定一致；合成案例 `2017-02-30`、`2017-02-29`、`2017-04-31`、`24:00:00`、`23:60:00`、`0000-01-01`（以上無效）、`2016-02-29`（有效）都通過 |

## 10. 獨立驗收策略

- **基準：** 以凍結版 SHA 為準；不一致就停止。
- **預期值須自建：** 以 Codex 自己的 SQL 或 Python（`Decimal`、`Fraction`、`datetime`），從 Raw 建立預期值。
- **合成資料：** 只能放在隔離的暫存位置。
- **主要驗收面向：** 獨立重算、口徑、完整性、可重現性。
- **不要求：** 通用品質閘門、新的防禦機制、測試框架擴充。

## 11. Staging 凍結與非回歸權限

- **凍結：** Staging 維持 **BLOCKED — CANDIDATE ONLY**，不執行 R05，不建立 Staging 驗收版 commit。保留 IQA5 的 F01～F04、N01、所有既有資產與 R04 備份。
- **非回歸權限：** 只用於 AC-A15，不構成分析依賴。允許：
  1. 執行 `python -B -m unittest discover -s tests`（既有測試不修改；既有 Staging 測試依原設計使用隔離的合成資料）。
  2. 以位元組計算受保護檔案（含 `data/staging/olist_staging.sqlite3`）的 SHA-256，**不以 SQLite 開啟**。
- **不允許：** 執行 Staging 正式建置或驗證器，或產生 Staging evidence。

## 12. 實作限制（凍結後才適用）

- **新檔位置：**
  - `sql/analytics/*.sql`
  - `src/analytics/`
  - `tests/test_analytics_*.py`（沿用 `unittest`）
  - `reports/DA-P01-ANALYTICS-*.md`（已存在就不覆寫）
- **既有檔案：** 只能呼叫 B02-04 的公用函式，不得修改。
- **環境：** `python`、標準函式庫與 SQLite；不安裝套件。
- **效能：** 正式全量執行的**目標**是 5 分鐘內。超過時要附執行計畫分析，但不能單憑超時判定違反 GR-02。

## 13. RTM

| BA | AR | KPI | AC | Task | 產物 | 關卡 | 開發證據 | Codex |
|---|---|---|---|---|---|---|---|---|
| 共通 | AR-01、AR-12 | — | A01、A02、A16、A19 | AN-T01、AN-T03 | `order_base`、日期與金額片段、執行器、evidence | AN1 | PENDING | PENDING |
| BA-01 | AR-02 | 01～06、REF-01 | A02～A07、A11 | AN-T02～T05 | `kpi_overall.csv` | AN1 | PENDING | PENDING |
| BA-02 | AR-03 | 07 | A04～A06、A11 | AN-T02～T05 | `kpi_monthly.csv` | AN1 | PENDING | PENDING |
| BA-03 | AR-04 | 08、09 | A03～A06、A11 | AN-T02～T05 | `kpi_category.csv`、`kpi_state.csv` | AN1 | PENDING | PENDING |
| BA-04 | AR-05 | 10～14 | A04、A06、A08、A11、A19 | AN-T02～T05 | `kpi_delivery_review.csv`、`kpi_state.csv` | AN1 | PENDING | PENDING |
| CSV 契約 | AR-09 | — | A06、A11、A14、A17 | AN-T03 | CSV、`exclusion_ledger`、`data_dictionary` | AN1 | PENDING | PENDING |
| 共通 | AR-13、AR-14 | — | A14、A15 | AN-T05 | 雜湊清冊、測試紀錄 | AN1～AN3 | PENDING | PENDING |
| BA-05 | AR-06 | 15、16 | A09、A11 | AN-T06 | `kpi_retention.csv` | AN2 | PENDING | PENDING |
| EDA | AR-10 | EDA-xx | A12、A18 | AN-T07 | `eda/` | AN2 | PENDING | PENDING |
| BA-07 | AR-08、AR-11 | 引用 | A13 | AN-T08 | 洞察備忘、DA／BA 報告 | AN2 | PENDING | PENDING |
| BA-06 | AR-07 | 17 | A10、A11 | AN-T09 | `kpi_segments.csv` | AN3 | PENDING | PENDING |
| BA-08 | — | — | — | — | — | 另行授權 | NOT IN SCOPE | NOT IN SCOPE |

## 14. TASKS

| Task | 內容 | 追溯 | 工作包 |
|---|---|---|---|
| AN-T00 | 凍結：寫入 `specs/DA-P01-SPEC-ANALYTICS-001.md` V1.0；依 §15、§16 修改治理文件；完成凍結驗證 | — | WP06 GATE-B |
| AN-T01 | `order_base`；GR-02～05 的 SQL 片段；查找鍵唯一性檢查 | AR-01；A01、A02、A19 | WP06 |
| AN-T02 | P0 KPI 的 SQL：KPI-01～14、REF-01 | AR-02～05 | WP06 |
| AN-T03 | 唯讀執行器：雜湊、SQL、Fraction／Decimal、§8 的 CSV、evidence | AR-09、AR-12 | WP06 |
| AN-T04 | 以合成資料撰寫開發者測試 | A02～A08、A17、A19 | WP06 |
| AN-T05 | 正式唯讀執行、§11 非回歸、開發報告 | A01、A15、A16 | WP06 |
| — | Codex IQA-AN1 | §9.1 | WP07 |
| AN-T06 | KPI-15、16 | AR-06 | P1 |
| AN-T07 | EDA | AR-10 | P1 |
| AN-T08 | BA-07＋ DA／BA 報告 | AR-08、AR-11 | P1 排程 |
| — | Codex IQA-AN2 | §9.1 | P1 後 |
| AN-T09 | KPI-17 | AR-07 | P2 |
| — | Codex IQA-AN3 | §9.1 | P2 後 |
| AN-T10 | D34 發布審查（由主管與使用者執行） | AR-13 | 發布前 |

## 15. 治理變更（凍結時逐字套用）

`<SHA>` 代表凍結版 `specs/DA-P01-SPEC-ANALYTICS-001.md` 的 SHA-256。

**G1 `docs/PROJECT_SCOPE.md` 第 7 行**

舊：

```
| Current authorisation | G2-STG-01–09: local Staging specs, standardization, provenance, descriptive quality checks and aggregate evidence, independent acceptance pending |
```

新：

```
| Current authorisation | G2-STG-01–09: local Staging specs, standardization, provenance, descriptive quality checks and aggregate evidence; Staging frozen BLOCKED — CANDIDATE ONLY (IQA5). DA-P01-SPEC-ANALYTICS-001 V1.0 (SHA-256 `<SHA>`): read-only SQL analysis over the IQA3-accepted Raw layer — KPI Registry, BA-01..BA-07, cumulative repurchase, simplified R/M/repeat segmentation, aggregate CSV, stdlib EDA; implementation is staged by work package — currently P0 only (DAY01-WP06), P1/P2 need separate work-package authorisation; external publication only after D34 review |
```

**G2 `docs/PROJECT_SCOPE.md` 第 8 行**

舊：

```
| Not authorised | AI review classification / bad-review attribution, cleaning outside this batch, star schema, formal KPI Registry, RFM/cohorts, Power BI, full Excel delivery, Streamlit, DuckDB, Parquet, external APIs, cloud, GitHub remote, commercial features |
```

新：

```
| Not authorised | AI review classification / bad-review attribution, cleaning outside this batch, star schema, segmentation or cohort analysis beyond SPEC-ANALYTICS-001, Staging SQLite as an analysis dependency, R05 / Staging closure, Power BI (D33: separate authorisation), package installation, full Excel delivery, Streamlit, DuckDB, Parquet, external APIs, cloud, GitHub remote, commercial features |
```

**G3 `docs/DATA_GOVERNANCE.md` 第 21、22 行**

舊：

```
| Analytics | `data/analytics/` | ignored | modelled data (future stage) |
| Public outputs | TBD after review | review required | aggregates only |
```

新：

```
| Analytics | `data/analytics/` | ignored | aggregate query outputs from Raw per SPEC-ANALYTICS-001; no identifiers, review text or row-level data |
| Public outputs | after D34 licence & disclosure review (SPEC-ANALYTICS-001 AR-13) | review required | aggregates only |
```

**G4 `docs/REQUIREMENTS_TRACEABILITY.md`**：只改 CR02、CR03、CR06、CR08 的 Status 欄，其他欄不變。

| 列 | 舊 Status | 新 Status |
|---|---|---|
| CR02 | `PARTIAL (staging/analytics/public not built)` | `PARTIAL (staging frozen; analytics specified in SPEC-ANALYTICS-001, not built; public not built)` |
| CR03 | `PARTIAL (portfolio review process not defined)` | `PARTIAL (portfolio review defined in SPEC-ANALYTICS-001 AR-13; not executed)` |
| CR06 | `NOT STARTED (no KPI layer yet)` | `SPECIFIED (SPEC-ANALYTICS-001 KPI Registry; implementation not started)` |
| CR08 | `DOCUMENTED ONLY` | `DOCUMENTED (publication gate SPEC-ANALYTICS-001 AR-13; not executed)` |

**G5 `CLAUDE.md` 第 9 行**：在行尾追加（前面加一個空格）：

```
DA-P01-SPEC-ANALYTICS-001 authorizes read-only SQL analysis on Raw only, staged by work package (currently P0 only; P1/P2 need separate authorisation). Analysis code must not import src/staging or open data/staging; non-regression may run the existing unittest suite and hash protected files only (spec §11). Staging stays BLOCKED — CANDIDATE ONLY.
```

**G6 `CLAUDE.md` 第 10 行**

舊片段：

```
Current: `DA-P01-SPEC-STG-REPAIR-001` V1.0, SHA-256 `243DBF4A7F075923BF7B3BEA851150D8CBA359FD85AA3173995B6F0FBAA9BC02`.
```

新片段：

```
Current: `DA-P01-SPEC-STG-REPAIR-001` V1.0, SHA-256 `243DBF4A7F075923BF7B3BEA851150D8CBA359FD85AA3173995B6F0FBAA9BC02` (Staging, frozen); `DA-P01-SPEC-ANALYTICS-001` V1.0, SHA-256 `<SHA>` (analytics).
```

**G7 `AGENTS.md`**：在檔尾追加一個空行，再加入以下內容：

```
## SPEC-ANALYTICS-001 independent QA (IQA-AN1 / AN2 / AN3)

Accept only against `specs/DA-P01-SPEC-ANALYTICS-001.md` **V1.0**, SHA-256 `<SHA>` (recompute first; any other
hash = different spec, stop). Each gate verifies only the AC listed for it in spec §9.1; anything not implemented
is NOT IMPLEMENTED, never PASS. Build expected values with your own SQL or Python (Decimal, Fraction, datetime)
from `data/raw/olist_raw.sqlite3` opened read-only; do not reuse the developer's SQL or functions as the oracle.
Fill Codex columns only in your own report. Never write to Raw. Staging is out of scope: hash it and run the
existing unittest suite only (spec §11).
```

**G8 `specs/README.md`**：在表格現有列之後新增一列：

```
| DA-P01-SPEC-ANALYTICS-001 | V1.0 | APPROVED FOR IMPLEMENTATION (SHA-256 `<SHA>`) | [spec](DA-P01-SPEC-ANALYTICS-001.md) (TASKS §14, RTM §13) |
```

PRD、SRS、D01–D20 維持 PENDING SOURCE VERIFICATION，不做任何變更。

## 16. IQA5 缺陷登錄（`docs/IQA_REPAIR_REGISTER.md`，凍結時逐字套用，只追加）

**R1 第 84～87 行（STG-R03-IQA-F01、F02、F03、R04-OBS-01）的 Status 欄**

在現有的 `FIX IMPLEMENTED — QA PENDING` 後面追加：

| 列 | 追加文字 |
|---|---|
| 84 STG-R03-IQA-F01 | ` → **FAIL** (IQA5 §六; successor STG-R04-IQA-F01, F02, F04)` |
| 85 STG-R03-IQA-F02 | ` → **FAIL** (IQA5 §六; successor STG-R04-IQA-F02)` |
| 86 STG-R03-IQA-F03 | ` → **FAIL** (IQA5 §六; successor STG-R04-IQA-F03)` |
| 87 R04-OBS-01 | ` → **INDEPENDENTLY VERIFIED** — limited to the non-object detail path (IQA5 §七)` |

**R2 第 72、73 行（STG-R02-IQA-F01、F02）的 Status 欄**
- 在現有括號後面追加：` ; IQA5 §八: PARTIALLY VERIFIED unchanged`
- 不升級狀態。

**R3 檔尾追加以下一節（前面加一個空行）**

```
## STG-R04-IQA-F01 – F04 — IQA5 findings (G2-STG frozen)

Source: `reports/DA-P01-G2-STG-REPAIR-IQA5.md` §十三 (SHA-256 `E0FBA4CB0C85180CED144342BCED7E19AAD11DDEB06DC40E997E2A2B728FE148`). Overall: BLOCKED — CANDIDATE ONLY. Repair (R05) is not authorised; the G2-STG repair cycle is frozen.

| ID | Sev | Requirement | IQA5 case | Status | Repair direction (R05, not authorised) |
|---|---|---|---|---|---|
| STG-R04-IQA-F01 | HIGH | SR-006 | `F01-common-geo`, `F01-common-core` | OPEN — FROZEN | compare counts against independently derived expected workload, not internal arithmetic only |
| STG-R04-IQA-F02 | HIGH | SR-006 / SR-008 | `F02-contradictory-failure`, `F02-negative-total` | OPEN — FROZEN | reconcile structured failures with the check result; totals ≥ 0 and ≥ list length |
| STG-R04-IQA-F03 | MEDIUM | SR-008 | `F03-saturated-report` | OPEN — FROZEN | keep gate and cleanup entries before truncation |
| STG-R04-IQA-F04 | MEDIUM | SR-006 | `F01-clean-zero-expected-issues` | OPEN — FROZEN | distinguish "scanned, zero issues" from "not executed"; may need Spec V1.1 |

### Errata

| ID | Content | Handling |
|---|---|---|
| STG-R04-IQA-N01 (LOW, non-blocking) | `reports/DA-P01-G2-STG-REPAIR-R04.md` §12 subtotals: source files 15 (stated 14), historical evidence JSON 9 (stated 8); per-file inventory and the 82 / 7 result are correct (IQA5 §十三) | ERRATUM RECORDED; the historical R04 report is not modified |
```

**不套用的項目（列為治理待辦）：** 較早登錄列 STG-R-IQA-F01、F02 尚未同步 IQA3 的部分驗證結果（IQA5 §十一）。這屬於歷史狀態轉移，不在本次核准範圍內，也不得自行升級。

## 17. 已知限制與風險

- **選擇偏誤（P-02、REV-05、FR-06）**
  - 只計 DELIVERED 時，快照當時仍在途或處理中的訂單不會被計入，這可能影響 DELIVERED 訂單量、商品交易額與顧客重購率。
  - 未納入的有效交易可能讓期末的交易量（訂單數、GMV）被低估。
  - 比率（KPI-05、KPI-11～13、KPI-15、KPI-16）的偏誤方向取決於分子、分母與樣本組成，**不得宣稱重購率或任何比率必然偏低或偏高**。
  - c₂ 只能衡量 KPI-16 對截止日的敏感度，不能證明偏誤已消除；KPI-15 沒有截止日敏感度版本，結論須附這項揭露。
- **資料**
  - 幣別與時區未確認。
  - 重購樣本薄。
  - 同日多單的成因未知。
  - 評論可能早於下單、`review_id` 有共用。
  - 類別有缺值與未翻譯。
  - 沒有成本與退款資料。
  - 付款組成未驗證。
- **方法**
  - 開發者與驗收者用的是同一份口徑文字，口徑本身是否正確只能靠主管審核。
  - 180 日門檻是假設。
- **工具**
  - EDA 只能用標準函式庫。
  - BI 未授權。
- **授權**
  - CC BY-NC-SA 4.0；須完成 D34 審查。
- **治理**
  - IQA5 報告沒有聲明執行者；隔離只到工具與流程層級。
- **NOT VERIFIED**
  - 所有 KPI 結果尚未計算。
  - 執行時間尚未實測。

## 18. 版本紀錄

| 版本 | 日期 | 說明 |
|---|---|---|
| V1.0-DRAFT | 2026-12-17 | 首版草案（WP05），SHA `87460F65…D038` |
| V1.0-RC1 | 2026-12-17 | 依 REV-01～08 修訂（WP05-R01），SHA `FB718B62…20A6` |
| V1.0-RC2 | 2026-12-17 | 依 WP06 正式核准文本修訂（D、P、REV、精度補充全部 APPROVED）；送交最終凍結審查，SHA `FF5C989D…61B0` |
| V1.0 | 2026-12-17 | GATE-A REVIEW ACCEPTED；依 GD-1217-10～14、FR-01～06 及主管指令 §6（分階段授權）凍結為 APPROVED FOR IMPLEMENTATION。本檔的 SHA-256 記錄在治理文件中（§15 的 `<SHA>`），不寫入本檔，以避免自我引用 |
