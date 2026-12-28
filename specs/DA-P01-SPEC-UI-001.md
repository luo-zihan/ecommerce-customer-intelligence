# DA-P01-SPEC-UI-001｜Data Analytics Studio V0.1

| 項目 | 內容 |
|---|---|
| 版本 | V1.0 |
| 狀態 | APPROVED FOR IMPLEMENTATION — LIMITED SCOPE（GD-1217-45） |
| 核准來源 | 候選 V1.0-DRAFT SHA-256 `CD47744034AD04B4AEFB037928B6DACE7228F0C79EA2669EAEE0263F32C958E9`；UD-01～UD-07 全數核准；限定補充見 §11 |
| 工作包 | DAY01-WP09-UI G0（2026-12-17），GD-1217-44 |
| 讀取對象（唯讀） | P0 正式輸出 `data/analytics/20261217T155241860977-p13340-4f606883/`；結案報告 SHA-256 `74E73C3A84FF95ECD75D00C73A30CDB5F8B849276ACAAC18DC0873A86DE210B8`；結案清冊 SHA-256 `BE5F8E8A4D837BAB297982527E4AED6DEEEE97525B7099ED858BDC4AD092DFA5` |

## 1. 產品目標

本機資料分析工作站。Olist P0 是第一個「專案分析」；架構需容許日後加入其他資料集，但 V0.1 只交付 Olist 五頁。UI 只**呈現**已驗收結果，不重新計算正式 KPI。

## 2. 範圍

| 版本 | 功能 | 狀態 |
|---|---|---|
| V0.1（必要） | A 營運總覽、B 月度趨勢、C 商品類別、D 顧客州、E 配送與滿意度 | 本輪交付 |
| V0.2（有餘力） | CSV／Excel 匯入、預覽、欄位型態、筆數欄數、缺失值、重複列、數值描述統計、基礎自訂圖表 | 時間允許才做；未完成者在 UI 標「未提供」 |
| 預留（不實作） | SQLite、MySQL 來源；Text-to-SQL；AI 報告 | 只在 §4 文件記載擴充點，不建空殼模組 |

### 2.1 各頁內容（全部讀 P0 CSV）

| 頁 | 來源檔 | 呈現 |
|---|---|---|
| A 總覽 | `kpi_overall.csv`、`kpi_delivery_review.csv`（total 列） | KPI-01、03、04、05、06 卡片；KPI-02 狀態分布；KPI-10～13 total；REF-01 對帳表 |
| B 月度 | `kpi_monthly.csv`、`kpi_delivery_review.csv`（month 列） | KPI-07 訂單／GMV／件數／客單價折線；BOUNDARY、PARTIAL、IN_TRANSIT_RISK 月份以標記區分；ALL 與 DELIVERED 分開顯示 |
| C 類別 | `kpi_category.csv` | GMV、件數、GMV 占比排名；`orders_containing` 與類別 `score_mean` 單獨顯示；未分類與 TRANSLATION_MISSING 標示 |
| D 州 | `kpi_state.csv` | 州別 GMV、訂單、件數、客單價、顧客數；配送與評分指標；`(unknown)` 桶保留 |
| E 配送滿意度 | `kpi_delivery_review.csv` | KPI-10 平均／P50／P90；KPI-11 準時率；KPI-12、13 月度；KPI-14 準時 vs 延遲對比 |

### 2.2 呈現規則（全部引自 Analytics V1.0，不新增口徑）

1. 數值**全部**由 CSV 讀出，程式不得含任何 KPI 數字常值。
2. 只有 class A（加總型）可在 UI 做小計；N 類（`orders_containing`、`customers`）、R 類（比率、平均）、S 類（P50／P90）**一律不加總、不平均**。總計一律取 CSV 的 `total` 列。
3. `ZERO_DEN` 或空值顯示 `N/A`，不畫成 0。
4. `LOW_N`、`BOUNDARY`、`PARTIAL`、`IN_TRANSIT_RISK`、`NUM_ROUNDED` 旗標在表格與圖表提示中可見。
5. 金額顯示 2 位小數，**不加貨幣符號**，標註「幣別未確認」（D32）；GMV 標註「商品交易額，不是營收」（P-14）。
6. 每頁頁尾揭露：資料期間、核心期 2017-01～2018-08、期末在途偏誤（§17／FR-06）、KPI-14 只描述相關不代表因果、資料授權 CC BY-NC-SA 4.0 不得對外發布（D34）。
7. 不顯示任何識別碼或逐列資料（CSV 本身已是彙總）。

## 3. 資料來源與完整性

- **唯讀**：以 `open(..., "rb")` 讀 CSV；不寫入 `data/analytics/` 任何位置。
- **啟動時驗證**：7 份 CSV 的 SHA-256 必須與 P0 PASS evidence `evidence/runs/analytics_20261217T155241860977-p13340-4f606883.json` 記錄相符；不符則該專案顯示「資料完整性驗證失敗」並不呈現任何數值。
- **來源切換**：側欄明確顯示目前來源（「Olist P0 正式輸出（已驗收）」或「匯入資料（未驗收）」），兩者使用不同頁面群組，匯入資料永遠不會進入 Olist 頁面。

## 4. 模組架構（新目錄 `studio/`，不動既有程式）

| 模組 | 職責 |
|---|---|
| `studio/app.py` | Streamlit 入口、側欄導覽、來源切換 |
| `studio/sources.py` | P0 run 目錄讀取與 SHA 驗證；V0.2 上傳檔讀取（記憶體內） |
| `studio/olist_p0.py` | 由 CSV 列篩出各頁需要的表；呈現規則 §2.2 |
| `studio/generic.py` | （V0.2）通用剖析：型態、缺失、重複、描述統計 |
| `studio/viz.py` | Plotly 圖表 helper；N/A 與旗標處理 |
| `tests/test_studio_*.py` | 開發者測試 |

擴充點（只寫文件，不建檔）：新資料來源加入 `sources.py` 的讀取函式；新專案分析新增一個與 `olist_p0.py` 平行的模組；SQLite／MySQL／Text-to-SQL／AI 報告均須另立規格。

## 5. 安全限制

- 只綁定 `127.0.0.1`；關閉 Streamlit 使用統計回傳（`--browser.gatherUsageStats false`）；`--server.headless true`。
- 不呼叫任何外部服務或 CDN；不送出資料到模型。
- V0.2 上傳：只存在記憶體，不寫入磁碟；檔案大小上限（建議 50 MB）；CSV 一律先以文字讀入；Excel 以 openpyxl `read_only=True, data_only=True` 讀取，不執行公式或巨集；不提供下載或匯出（避免 CSV 公式注入）。
- 不安裝套件、不 commit、不對外發布。

## 6. 驗收條件

| AC | 條件 |
|---|---|
| UI-AC01 | 以 §7 指令啟動，`http://127.0.0.1:<port>` 回應 200，五頁皆可切換且無例外 |
| UI-AC02 | 每頁顯示的每個數值，與 P0 CSV 對應儲存格相同（依 P-10 顯示精度）；由 Codex 以獨立程式比對 |
| UI-AC03 | 原始碼不含 KPI 數字常值（Codex 以掃描與「改動合成 CSV 後 UI 隨之改變」驗證） |
| UI-AC04 | N、R、S 類沒有被加總或平均；總計來自 `total` 列 |
| UI-AC05 | ZERO_DEN／空值顯示 N/A；旗標可見；幣別、期間、限制揭露存在 |
| UI-AC06 | SHA 不符時拒絕呈現（以合成竄改副本驗證） |
| UI-AC07 | 執行前後 P0 結案清冊 58 檔一致；Raw、Staging、P0 輸出、Git HEAD／index 不變 |
| UI-AC08 | 無對外網路連線；只綁定 127.0.0.1；使用統計已關閉 |
| UI-AC09 | （V0.2）合成 CSV／Excel 的筆數、欄數、缺失、重複、描述統計與獨立計算一致；匯入資料不出現在 Olist 頁；未寫入磁碟；公式不執行 |
| UI-AC10 | 未完成功能在 UI 明確標示，不呈現假資料 |

## 7. 執行環境與啟動（待核准 UD-01）

```
python -m streamlit run studio\app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
```

## 8. 時間與停止條件

依 WP 時程：70 分鐘停止新增功能；時間不足時放棄 V0.2，優先保證 V0.1 可操作且數值正確。任何 P0 資產雜湊改變即停止並回報。

## 9. 待核准決策

| ID | 事項 | 推薦 |
|---|---|---|
| UD-01 | 執行環境：專案規定的 miniconda 只有標準函式庫（無 Streamlit）；本機既有 Anaconda base（Python 3.13.9）已有 streamlit 1.51.0、pandas 2.3.3、numpy 2.3.5、plotly 6.3.0、matplotlib 3.10.6、openpyxl 3.1.5 | 核准 UI **限定**使用 Anaconda base 唯讀執行（不安裝、不修改該環境）；分析與驗收程式仍用 miniconda。備援：miniconda 標準函式庫 `http.server` 產生靜態 HTML＋內嵌 SVG |
| UD-02 | 程式位置 | 新目錄 `studio/` 與 `tests/test_studio_*.py`；不改既有檔案 |
| UD-03 | 治理例外 | CLAUDE.md「stdlib only」不適用於 `studio/`，僅限本規格；寫入 CLAUDE.md 的修改需另行核准，本輪不改治理文件 |
| UD-04 | 資料完整性 | 啟動時比對 P0 evidence 的 7 份 SHA |
| UD-05 | 圖表函式庫 | Plotly（Streamlit 內建本機 JS，不走 CDN） |
| UD-06 | V0.2 上傳限制 | 記憶體內、50 MB、無匯出、Excel data_only |
| UD-07 | 規格存放 | 核准後寫入 `specs/DA-P01-SPEC-UI-001.md` 並登錄 `specs/README.md` |

## 10. 版本紀錄

| 版本 | 日期 | 說明 |
|---|---|---|
| V1.0-DRAFT | 2026-12-17 | 首版候選（WP09-UI G0） |
| V1.0 | 2026-12-17 | 凍結（WP09-UI G1，GD-1217-45）；追加 §11 限定補充，§1～§9 正文未改 |

## 11. GD-1217-45 核准紀錄與限定補充

UD-01～UD-07 全數核准。以下為本輪裁示追加的限定補充；與 §1～§9 衝突時以本節為準。

1. **執行環境（UD-01）：** `studio/` 及 `tests/test_studio_*.py` 限定使用 `python`（Python 3.13.9）與既有 Streamlit 1.51.0、pandas 2.3.3、NumPy 2.3.5、Plotly 6.3.0、Matplotlib 3.10.6、openpyxl 3.1.5、Streamlit AppTest。不得安裝、升級或移除套件。P0 分析與非回歸測試仍用 miniconda。此例外僅限本規格。
2. **可信基準（補充 §3）：** 啟動時依序驗證：(a) 結案清冊 `reports/DA-P01-ANALYTICS-P0-CLOSURE-BASELINE/MANIFEST.sha256` 的 SHA-256 等於 `BE5F8E8A4D837BAB297982527E4AED6DEEEE97525B7099ED858BDC4AD092DFA5`；(b) 7 份 CSV 與 P0 evidence 的 SHA 等於清冊記錄；(c) evidence `status = PASS`，且其 `outputs` 記錄的 SHA 等於 CSV 實際 SHA。任一不符即停止呈現正式 KPI，顯示失敗項目與原因（不顯示數值）。
3. **篩選與總計（補充 §2.2）：** 篩選後只可對 class A 子集合做小計並標明「篩選子集合小計」；N、R、S 類在篩選後不提供總計（顯示 N/A）；類別或州的平均值不得再平均成總體值，總體值一律取 CSV `total` 列。
4. **因果揭露：** 配送與評分的關聯（KPI-14 等）一律標示「只描述相關，不代表因果」。
5. **V0.2（補充 §2、§5）：** 依序實作 CSV 匯入 → 預覽 → 筆數欄數 → 型態與缺值 → 完整列重複 → 數值描述統計 → Excel 匯入與工作表選擇 → 基礎自訂圖表。Excel 只讀公式快取值，不執行公式、不推算未快取的公式結果（無快取值顯示為缺值）。上傳上限 50 MB，並設解析資源上限（列數、欄數、工作表數）。只在記憶體處理，不寫入磁碟，不提供下載或匯出，不套用 Olist KPI。
6. **連接埠：** 預設 8501；被占用時改用其他本機連接埠，不終止無關程序。
7. **時間：** 沿用今日 90 分鐘預算；優先 V0.1；保留最後 20 分鐘給 Codex IQA-UI-01、使用者實機操作與結案；時間不足即停止 V0.2。
8. **驗收：** 開發者驗證以 Streamlit AppTest 與必要單元測試為限；獨立驗收為 Codex IQA-UI-01。
