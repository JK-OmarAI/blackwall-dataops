# Implementation trace

[diagram.json](diagram.json) defines the dark workflow, architecture and social view. The mobile arrangement reads the same nodes vertically. Editable SVG and high-resolution PNG are included. Numeric references resolve from the repository root.

1. [Boundary](../../guard.py) authenticates browser access. [Ingest](../../main.py) bounds a batch. [The separate polling job](../../schedule_reports.py) instead verifies a sealed local manifest under filesystem access controls.
2. [Clean](../../pipeline.py) checks headers, type, dates, precision and row identity. Inconsistent order IDs are excluded together. A malformed batch aborts.
3. [Refresh and reconcile](../../store.py) compare SQL counts and cents against Python, then commit rows and the [Excel report](../../workbook.py) together. Identical current manifests reuse the report.
4. [Dashboard](../../web/app.js) filters SQL aggregates. [The optional Windows script](../../scripts/native_excel.py) adds and refreshes real Power Query and PivotTable objects in a separate local workbook.

5. Optional offline analysis follows the Excel export. [Build](../../scripts/build_powerbi.py) validates Ledger before writing the import partition. [Desktop](../../powerbi/DataOps.pbip) refreshes this synthetic snapshot. The local [saved report](../../powerbi/BLACKWALL-DataOps.pbix) includes its own data.

6. [Live relay](../../live.py) reads committed rows after stage 3 and writes [PostgreSQL](../../scripts/reporting.sql) in a separate transaction. Reconciliation failure rolls back. [DirectQuery](../../powerbi/live/DataOps.SemanticModel/model.bim) reads only the ledger. The PBIX snapshot remains independent.

[Relay view](relay.svg) extends the offline export workflow. store.refresh commits the verified workbook and ledger together. live._publish serializes PostgreSQL writers and verifies exact rows. monitor.record writes a local atomic receipt after commit or on error. main.relay reads the receipt and latest run. web/app.js displays the state. The Desktop model reads reporting.ledger independently of this browser.

## Narrow screens

The README selects a vertical diagram up to 950 CSS pixels. The editable SVGs below follow the same service boundaries. Render each at 3× with a browser using the SVG viewBox. Keep the desktop version above that breakpoint.

[relay](relay-mobile.svg)
