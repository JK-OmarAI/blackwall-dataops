-- Apply to an isolated reporting database as the schema owner.
-- Pre-create ops_writer and ops_reader as separate, non-admin login roles.
BEGIN;
CREATE SCHEMA IF NOT EXISTS reporting;
REVOKE ALL ON SCHEMA reporting FROM PUBLIC;
GRANT USAGE ON SCHEMA reporting TO ops_writer, ops_reader;
CREATE TABLE IF NOT EXISTS reporting.ledger (
    "OrderID" text PRIMARY KEY,
    "Month" text NOT NULL,
    "Region" text NOT NULL,
    "Channel" text NOT NULL,
    "SalesUSD" numeric(18,2) NOT NULL,
    "CostUSD" numeric(18,2) NOT NULL
);
CREATE TABLE IF NOT EXISTS reporting.publication (
    slot integer PRIMARY KEY CHECK (slot=1),
    run_id bigint NOT NULL,
    digest text NOT NULL,
    published_at timestamptz NOT NULL DEFAULT now()
);
REVOKE ALL ON ALL TABLES IN SCHEMA reporting FROM PUBLIC;
GRANT SELECT ON reporting.ledger TO ops_reader;
GRANT SELECT, INSERT, DELETE ON reporting.ledger TO ops_writer;
GRANT SELECT, INSERT, UPDATE ON reporting.publication TO ops_writer;
COMMIT;
