import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from .gnucash import configured_book
from .migrations import APPLICATION_ID
from .workspace import DATABASE_NAME

COLUMNS = {
    "commodities": "guid, namespace, mnemonic, fullname, cusip, fraction, quote_flag, quote_source, quote_tz",
    "accounts": "guid, name, account_type, commodity_guid, commodity_scu, non_std_scu, parent_guid, code, description, hidden, placeholder",
    "transactions": "guid, currency_guid, num, post_date, enter_date, description",
    "splits": "guid, tx_guid, account_guid, memo, action, reconcile_state, reconcile_date, value_num, value_denom, quantity_num, quantity_denom, lot_guid",
    "slots": "id, obj_guid, name, slot_type, int64_val, string_val, double_val, timespec_val, guid_val, numeric_val_num, numeric_val_denom, gdate_val",
}


def read_snapshot(book: Path) -> dict[str, list[tuple]]:
    with book.open("rb") as stream:
        if stream.read(16) != b"SQLite format 3\0":
            raise ValueError("Expected a GnuCash SQLite book.")
    with closing(sqlite3.connect(f"{book.as_uri()}?mode=ro", uri=True)) as source:
        source.execute("BEGIN")
        roots = source.execute(
            "SELECT a.guid FROM books b JOIN accounts a ON a.guid = b.root_account_guid "
            "WHERE a.account_type = 'ROOT'"
        ).fetchall()
        if len(roots) != 1:
            raise ValueError("Expected one GnuCash book with a root account.")
        data = {}
        for table, columns in COLUMNS.items():
            actual = {row[1] for row in source.execute(f"PRAGMA table_info({table})")}
            if actual != set(columns.split(", ")):
                raise ValueError(f"Unsupported GnuCash columns in {table}.")
            data[table] = source.execute(f"SELECT {columns} FROM {table}").fetchall()
        return data


def sync(directory: Path) -> dict[str, int]:
    path = (directory / DATABASE_NAME).resolve()
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=rw", uri=True)) as db:
        if db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
            raise ValueError("Expected a FOT database.")
        if not db.execute(
            "SELECT 1 FROM _sqlite_migrations WHERE migration_set = 'fot' AND name = '004_gnucash_slots'"
        ).fetchone():
            raise ValueError("Run fot migrate before syncing.")
        db.execute("PRAGMA foreign_keys = ON")
        started = datetime.now(UTC).isoformat()
        try:
            with db:
                # Serialize syncs before taking the source snapshot.
                db.execute("BEGIN IMMEDIATE")
                book = configured_book(directory)
                if book is None:
                    raise ValueError("Set gnucash.book in config.toml.")
                if book.samefile(path):
                    raise ValueError(
                        "The source book and FOT database must be different files."
                    )
                data = read_snapshot(book)
                for table in reversed(COLUMNS):
                    db.execute(f"DELETE FROM gnucash_{table}")
                counts = {}
                for table, columns in COLUMNS.items():
                    target = f"gnucash_{table}"
                    params = ", ".join("?" for _ in columns.split(","))
                    db.executemany(
                        f"INSERT INTO {target} ({columns}) VALUES ({params})",
                        data[table],
                    )
                    counts[target] = len(data[table])
                run = db.execute(
                    "INSERT INTO fot_sync_logs(started_at, finished_at, status) VALUES (?, ?, 'success')",
                    (started, datetime.now(UTC).isoformat()),
                )
                db.executemany(
                    "INSERT INTO fot_sync_log_tables(sync_id, table_name, row_count) VALUES (?, ?, ?)",
                    [(run.lastrowid, name, count) for name, count in counts.items()],
                )
        except (ValueError, OSError, sqlite3.Error) as exc:
            with db:
                db.execute(
                    "INSERT INTO fot_sync_logs(started_at, finished_at, status, error_message) "
                    "VALUES (?, ?, 'failed', ?)",
                    (
                        started,
                        datetime.now(UTC).isoformat(),
                        type(exc).__name__ + " during snapshot import",
                    ),
                )
            raise
    return counts
