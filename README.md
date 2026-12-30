# BLACKWALL DataOps

[العربية](README.ar.md) · [Screen recording](docs/demo.mp4) · [Gallery](docs/gallery.md) · [Verification](docs/verification.md) · [CI](https://github.com/JK-OmarAI/blackwall-dataops/actions)

A repeatable reporting desk for operations teams. Combine CSV and Excel orders, inspect rejected rows and refresh a sales report with a traceable ledger. Python validates rows, SQLite aggregates integer cents and Excel checks the snapshot independently.

**Synthetic USD sales demo.** No customer data, hosted analytics or paid API. [Download a real Excel workbook with Power Query and PivotTable](docs/native-demo.xlsx).

<picture>
  <source media="(max-width: 950px)" srcset="docs/mobile.png">
  <img src="docs/desk.png" alt="DataOps · actual browser capture">
</picture>

## Run

From a fresh checkout with Python 3.11 and Docker Compose v2, run the first command once to create a private operator key.

```sh
python scripts/setup.py
docker compose up -d --build --wait
```

1. Open [localhost:8200](http://127.0.0.1:8200). Use `OPS_KEY` from the generated `.env` file. Keep it private.
2. **Import batch** and select [online.csv](examples/online.csv) and [stores.xlsx](examples/stores.xlsx) together. A batch represents the whole snapshot. New uploads do not append to prior sales.
3. Verify 72 accepted orders, 44,032.00 USD in sales and 16,560.68 USD in gross profit. Filter by region, channel or month. The chart shows the latest six available months within the selection. Open **Inspect exclusions** to see the source and row.
4. Download the full batch. Filter the `Sales` table in Excel to update visible totals on `Overview`. The region summary, chart and `Checks` cover the entire accepted batch. Resolve errors at source and regenerate. Prior snapshots remain available. Stop with `docker compose down` to retain the volume.

## File contract and calculations

One header row, one order per row, one worksheet per Excel input. UTF-8 CSV accepts comma, semicolon or tab delimiters. Row 1 is the header. Maximum 8 files, 3 MiB each, 8 MiB combined and 10,000 nonempty input rows. Formula cells and multi-sheet sources abort the batch.

| Field | Accepted values |
|---|---|
| Order or Order ID | Stable text identifier. Store leading zeros as text. Case and surrounding whitespace are normalized. |
| Date or Order date | Excel date, YYYY-MM-DD, YYYY/MM/DD or day-first DD/MM/YYYY. |
| Region or Area, Channel or Source | Latin business labels, normalized to title case. Blank values become Unknown and are counted. |
| Sales, Revenue or Amount | Nonnegative USD, up to two decimals. Accept 1234.56, 1234,56, 1,234.56 or 1.234,56. Ambiguous amounts are excluded. |
| Cost or COGS | Same precision and currency. Missing money is excluded rather than imputed. |

Sales and cost are sums across accepted unique orders. Gross profit = sales less cost. Margin = gross profit divided by sales, undefined at zero sales. No currency conversion, taxes, refunds or line-level consolidation. Multiple identical normalized IDs and values count once. Conflicting versions of one ID are all excluded. One invalid row does not discard other valid rows. No valid rows, a broken schema or a failed reconciliation prevents publication.

## Workflow

<picture>
  <source media="(max-width: 950px)" srcset="docs/visual-architecture/workflow-mobile.png">
  <img src="docs/visual-architecture/workflow-dark.png" alt="Workflow and failure paths">
</picture>

[Diagram JSON](docs/visual-architecture/diagram.json) · [Source trace](docs/visual-architecture/SOURCES.md) · [Workflow SVG](docs/visual-architecture/workflow-dark.svg)

## System architecture

<picture>
  <source media="(max-width: 950px)" srcset="docs/visual-architecture/architecture-mobile.png">
  <img src="docs/visual-architecture/architecture.png" alt="System architecture">
</picture>

[Architecture SVG](docs/visual-architecture/architecture.svg) · [Mobile layouts and portfolio](docs/gallery.md)

## Host tests and periodic delivery

Create and activate a Python 3.11 virtual environment. From repository root run

```sh
python -m pip install --only-binary=:all: -r requirements-test.txt
python -m pip check
ruff check .
ruff format --check .
node --check web/app.js
python -m pytest -q
```

For the local web desk export `OPS_KEY` to the shell and start `python -m uvicorn main:app --host 127.0.0.1 --port 8200 --no-access-log --ws none`. The host job and host API must use the same `DATA_DIR` for common history. A Compose volume is separate. Use a dedicated scheduled dataset and a single publisher.

Copy a complete set of files to a private `inbox` folder. Seal it **only after delivery finishes**. For a one-off refresh or a foreground recurring job, use

```sh
python schedule_reports.py seal
python schedule_reports.py once
python schedule_reports.py watch --seconds 86400
```

The watcher runs immediately and sleeps between cycles. Stop with Ctrl+C. Reseal after replacing files. Hash or membership changes without resealing prevent an incomplete refresh. The job writes `exports/latest.xlsx` by atomic replacement. Keep this destination reserved for generated files. A publication failure can leave a committed database snapshot and the previous output. Retry the same sealed batch to restore the export. No OS task is installed.

## Native Excel option

The portable API creates XLSX with formula caches, tables, checks and a chart. For a real PivotTable and Power Query on a Windows system with existing Microsoft Excel, run this separate step on a trusted, original DataOps download.

```powershell
python -m pip install -r requirements-native.txt
python scripts/native_excel.py sales-1.xlsx sales-native.xlsx
```

Use a new destination. The script creates a region pivot with a channel filter and an internal `Excel.CurrentWorkbook` query grouped by channel. It refreshes and compares results, changes the first amount by 10 USD in its private working copy, restores the value and reopens the saved file. Refresh All re-reads the embedded ledger. To change the input files, regenerate the workbook. Avoid redistributing local Excel metadata.

## Automatic local reporting

[Windows sign-in](docs/windows.md) · [Live project](powerbi/live/DataOps-Live.pbip) · [Setup and acceptance](docs/live.md). The free desktop path queries PostgreSQL. A separate relay publishes the latest committed DataOps run from SQLite without going through an Excel export. Keep the relay running and the live report page active. A 15-second page refresh was verified in Power BI Desktop with a synthetic increase of $1,000 and its reversal across 72 orders.

## Power BI Desktop snapshot

[Open the saved report](powerbi/BLACKWALL-DataOps.pbix) in Power BI Desktop for Windows. Download the file first. Sales, profit, margin and order count respond to month, channel and region selections. Click January and check for 12 orders and $5,842 in sales. Clear the selection to restore 72 orders.

To edit the [source project](powerbi/DataOps.pbip), clone the complete repository, open the PBIP file and choose **Refresh now**. [Build script](scripts/build_powerbi.py) reads only the bundled synthetic Ledger. Run `python scripts/build_powerbi.py` with Desktop closed, reopen the PBIP, refresh and save a new PBIX separately. The import contains a portable embedded copy. No workbook path, account, gateway or paid service is needed for local use. Refresh reloads the embedded snapshot. It does not watch Excel or the web application.

 [Security, API and verification](docs/verification.md) · [OFL fonts](web/fonts). BLACKWALL v1.1.0 · JK.

## Relay health

[Reporting architecture](docs/visual-architecture/relay.svg) · [Recovery tests](docs/live.md#relay-observability). Share the same DATA_DIR between the local API and one relay. The authenticated dashboard distinguishes verification time from publication time, shows pending batches, and warns about a missing, stale or unavailable connection. Excel remains available during a relay outage. This is a local monitor without external notifications.

<picture>
  <source media="(max-width: 950px)" srcset="docs/visual-architecture/relay-mobile.png">
  <img src="docs/visual-architecture/relay.png" alt="Reporting relay">
</picture>

[Container and Windows recovery results](docs/live.md#release-regression) include a synthetic 15-second watch test. A fresh Windows sign-in remains pending.
