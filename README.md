# 電商顧客情報與資料品質分析

將 Olist 電商訂單資料匯入原始 SQLite 層，檢查資料品質與多表關聯的膨脹風險，再輸出訂單、品類、配送與評論的彙總指標。此版本取自 `release/accepted` 分支。

## 先用合成資料體驗

基礎匯入與分析使用 Python 標準函式庫。Streamlit 已驗證的環境為 Python 3.13.9。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ui.txt
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m streamlit run studio\app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

在側邊欄切到「匯入資料」，選擇 `examples/synthetic_orders.csv`。此入口提供通用資料檢視。正式 Olist KPI 模式需要完整的原驗收結案清冊、輸出與證據。

## 重現 Olist 管線

由 [Olist 資料集來源](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) 取得授權資料。將相符的 `archive.zip`、解壓後的 9 個 `archive/*.csv` 和來源雜湊清冊 `evidence/csv_manifest.csv` 放在獨立的唯讀資料目錄。清冊欄位為 `FileName,CSV_SHA256`。ZIP 必須符合程式所固定的版本雜湊。

```powershell
$env:DA_P01_DATA_DIR = 'C:\path\to\olist-data'
python -B src\import_raw.py
python -B src\validate_raw.py
python -B -m src.analytics.run
```

分析管線會產生新的本機 Run。驗收基準與發佈限制見 [功能規格](docs/SPEC.md) 和 [資料治理](docs/DATA_GOVERNANCE.md)。
