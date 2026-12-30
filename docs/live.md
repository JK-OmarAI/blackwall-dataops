# Local DirectQuery report

The local ETL owns SQLite and all validation. [live.py](../live.py) copies six fields from its latest successful run to an isolated PostgreSQL reporting table. Power BI queries that table directly. This is a current snapshot without historical playback. The existing PBIX stays portable.

## Setup on the same machine

1. Use a separate PostgreSQL 17 database named `dataops` listening only on `127.0.0.1:58216`. Create two non-admin login roles, `ops_writer` and `ops_reader`, with separate credentials and SCRAM authentication. Keep credentials out of this repository. Use an owner account to apply [reporting.sql](../scripts/reporting.sql). Do not grant schema ownership or membership in other roles to the reader.
2. Start from an initialized DataOps store with a successful import. Use `python -m pip install --only-binary=:all: -r requirements-live.txt`. Run the relay on the host with `DATA_DIR` pointing at the same data directory as **one** ingest process. Set `PGHOST=127.0.0.1`, `PGPORT=58216`, `PGDATABASE=dataops`, `PGUSER=ops_writer` and use a private PostgreSQL password file. Do not put credentials in command arguments or the model.
3. Run `python live.py once` and then `python live.py watch --seconds 15`. The second command retries transient failures and runs until stopped. Feed new data through the application or through the existing sealed-batch schedule. Editing an unsealed file cannot update the report.
4. Open [DataOps-Live.pbip](../powerbi/live/DataOps-Live.pbip) with both sibling directories in place. In Desktop choose **Database** authentication at database scope and supply **ops_reader**. Do not enter writer or admin credentials. Check that page refresh is enabled at 15 seconds on the active page. For a remote environment configure a secured connection and review permissions separately. For automatic local startup use the optional [Windows sign-in launcher](windows.md).

## Verification and limits

The relay holds a transaction lock, compares the last published run ID and digest, and reconciles cents and counts before committing. Readers see the last committed data during a failed publication. A failed connection can leave stale figures. Monitor the relay and check `reporting.publication` using an authorized operator account. An inconsistent database history stops publication. Use a separate database for a restored or replaced store.

On an isolated demo change the Retail order SO-3101 from 312 to 1,312 in a copy of the CSV, then import the entire batch. Confirm 72 orders and USD 45,032. Restore the original batch and confirm USD 44,032. In both cases wait for the report without clicking Refresh. Avoid changing SO-3100 in just one file because it also appears in the workbook.

The local PostgreSQL test reproduced both totals and a replay. It checked read-only access, rollback, retry and concurrent publishers. On 2026-12-29 the DirectQuery page in Power BI Desktop for Windows showed all three states below with no manual refresh. The test used a 3-second relay, a 15-second automatic page refresh and synthetic orders. The reporting table kept total cost at USD 27,471.32. Replaying the restored batch reused run 7.

| Observed state | Sales (USD) | Gross profit (USD) | Margin | Orders |
| --- | ---: | ---: | ---: | ---: |
| Initial | 44,032.00 | 16,560.68 | 37.61% | 72 |
| SO-3101 increased by USD 1,000 | 45,032.00 | 17,560.68 | 39.00% | 72 |
| Original batch restored | 44,032.00 | 16,560.68 | 37.61% | 72 |

The desktop report should remain open on the active page. The interval is a requested frequency. Delivery time varies. Stop the relay and open the original PBIX for offline use.

For an integration test, provision a **fresh empty** database named `dataops_relay_test` with the same schema and roles. Set PGDATABASE accordingly and run `python -m pytest -q` with the test requirements. The live test skips without this specific test database. CI provisions a disposable database.

## Relay observability

Use the same protected DATA_DIR for the API and the host relay. The API never needs PostgreSQL credentials. GET /api/relay requires the normal bearer key. A local relay-health.json receipt contains timestamps, state and run number only. Successful unchanged checks advance verification time without changing publication time. A dash means no recorded time yet. The active browser polls every 15 seconds. The freshness threshold of 60 seconds assumes the default 15-second relay interval. A stale or missing receipt cannot establish the age of upstream sales files. The dashboard tracks the latest batch even when an older report is selected.

Connection failures warn without erasing the previous success. A committed batch can outlive a failed receipt write. The next iteration verifies it again. Replay compares all six projected columns under the advisory lock, including dimensions. Drift blocks a healthy replay. Investigate it before re-publishing a trusted batch. No destructive automatic repair runs. Use one relay per data directory. The full comparison is bounded at 10,000 orders.

Windows candidate verification used a disposable PostgreSQL 17 cluster. Four concurrent publishers produced one publication and three unchanged checks. A changed region with identical monetary totals triggered an error. Stopping that test cluster preserved the previous SQLite workbook byte-for-byte. Restarting restored the previous 44,032 ledger before the next publish. The new and restored batches reconciled to 45,032 and 44,032 USD across SQLite, Excel and the PostgreSQL reader, with 72 orders. A second Windows process did not enter the locked relay loop. The existing startup shortcut and active process were checked without signing the user out. A fresh Windows logon was not tested.

Run the dedicated database pytest suite above for drift, authorization, concurrency and rollback. To reverse the candidate, use cb62cae and the same source and reporting schema. Ignore the extra receipt file. No change to the active shortcut, PBIX or Desktop model is required.

On December 30, 2026 a separate Windows Desktop observation used the existing unchanged sign-in relay and synthetic demo store. SQLite, the read-only PostgreSQL query and Excel matched at 07:32:11, 07:32:27 and 07:33:41 Cairo time. The open DirectQuery report showed USD 44,032 → 45,032 → 44,032 with 72 orders and gross profit USD 16,560.68 → 17,560.68 → 16,560.68 without manual refresh. These are source verification timestamps, not measured Desktop latency. Two synthetic batch revisions remain in the demo history. The new relay was tested separately, without deploying it.

Desktop was rechecked on Windows on 2026-12-30. In the existing synthetic demo, SQLite, Excel and the PostgreSQL reader agreed at 07:32:11, 07:32:27 and 07:33:41 Cairo time. Power BI Desktop independently displayed 44,032 → 45,032 → 44,032 USD with 72 orders, without a manual refresh. These times are reconciliation observations, not measured UI latencies. The original batch was restored through a new version. The installed relay handled this trial. The candidate relay was tested separately against a disposable PostgreSQL instance.

## Release regression

The container now includes monitor.py. The context regression checks application imports against both COPY and the build allow-list. On Windows, an open receipt can temporarily prevent replacement even after the database commits. A process-local lock serializes receipt writes, and only the file replacement retries on access denial, for at most five attempts with 150 ms total delay. Persistent denial surfaces an error and preserves the old receipt. The next cycle verifies the committed rows. Keep a single relay per data directory.

A fresh disposable PostgreSQL 17 trial verified 43 tests and the 15-second watch loop across three readings of USD 44,032, 45,032 and 44,032 with 72 orders. Workbook bytes stayed intact over a database outage. A fresh Windows logon is still unverified. Use the existing startup shortcut at the next safe sign-in, check one launcher and its interpreter, confirm current totals through the read-only connection, and inspect the active Desktop report. Do not start another relay or log out during a running automation.
