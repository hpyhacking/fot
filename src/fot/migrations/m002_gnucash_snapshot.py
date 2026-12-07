from sqlite_utils import Database


def create_snapshot_tables(db: Database) -> None:
    db.execute("""
        CREATE TABLE gnucash_commodities (
            guid TEXT PRIMARY KEY,
            namespace TEXT NOT NULL,
            mnemonic TEXT NOT NULL,
            fullname TEXT,
            fraction INTEGER NOT NULL CHECK (fraction > 0)
        ) STRICT
    """)
    db.execute("""
        CREATE TABLE gnucash_accounts (
            guid TEXT PRIMARY KEY,
            parent_guid TEXT REFERENCES gnucash_accounts(guid) DEFERRABLE INITIALLY DEFERRED,
            name TEXT NOT NULL,
            account_type TEXT NOT NULL,
            commodity_guid TEXT REFERENCES gnucash_commodities(guid)
        ) STRICT
    """)
    db.execute("""
        CREATE TABLE gnucash_transactions (
            guid TEXT PRIMARY KEY,
            post_date TEXT NOT NULL,
            currency_guid TEXT NOT NULL REFERENCES gnucash_commodities(guid),
            description TEXT
        ) STRICT
    """)
    db.execute("""
        CREATE TABLE gnucash_splits (
            guid TEXT PRIMARY KEY,
            tx_guid TEXT NOT NULL REFERENCES gnucash_transactions(guid),
            account_guid TEXT NOT NULL REFERENCES gnucash_accounts(guid),
            value_num INTEGER NOT NULL,
            value_denom INTEGER NOT NULL CHECK (value_denom != 0),
            quantity_num INTEGER NOT NULL,
            quantity_denom INTEGER NOT NULL CHECK (quantity_denom != 0)
        ) STRICT
    """)
    db.execute("""
        CREATE TABLE fot_sync_logs (
            id INTEGER PRIMARY KEY,
            started_at TEXT NOT NULL,
            finished_at TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('success', 'failed')),
            error_message TEXT,
            CHECK ((status = 'failed') = (error_message IS NOT NULL))
        ) STRICT
    """)
    db.execute("""
        CREATE TABLE fot_sync_log_tables (
            sync_id INTEGER NOT NULL REFERENCES fot_sync_logs(id),
            table_name TEXT NOT NULL,
            row_count INTEGER NOT NULL CHECK (row_count >= 0),
            PRIMARY KEY (sync_id, table_name)
        ) STRICT
    """)
