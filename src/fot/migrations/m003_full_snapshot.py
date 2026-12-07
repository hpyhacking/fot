from sqlite_utils import Database


def expand_snapshot(db: Database) -> None:
    # Old snapshots have no values for these fields until the next book sync.
    additions = {
        "commodities": (
            "cusip TEXT",
            "quote_flag INTEGER",
            "quote_source TEXT",
            "quote_tz TEXT",
        ),
        "accounts": (
            "commodity_scu INTEGER",
            "non_std_scu INTEGER",
            "code TEXT",
            "description TEXT",
            "hidden INTEGER",
            "placeholder INTEGER",
        ),
        "transactions": ("num TEXT", "enter_date TEXT"),
        "splits": (
            "memo TEXT",
            "action TEXT",
            "reconcile_state TEXT",
            "reconcile_date TEXT",
            "lot_guid TEXT",
        ),
    }
    for table, columns in additions.items():
        for definition in columns:
            db.execute(f"ALTER TABLE gnucash_{table} ADD COLUMN {definition}")

    # Source timestamps can be NULL. Preserve the old dates until refreshed.
    db.execute(
        "ALTER TABLE gnucash_transactions RENAME COLUMN post_date TO old_post_date"
    )
    db.execute("ALTER TABLE gnucash_transactions ADD COLUMN post_date TEXT")
    db.execute("UPDATE gnucash_transactions SET post_date = old_post_date")
    db.execute("ALTER TABLE gnucash_transactions DROP COLUMN old_post_date")
    db.execute(
        "CREATE INDEX gnucash_tx_post_date_index ON gnucash_transactions(post_date)"
    )
    db.execute("CREATE INDEX gnucash_splits_tx_guid_index ON gnucash_splits(tx_guid)")
    db.execute(
        "CREATE INDEX gnucash_splits_account_guid_index ON gnucash_splits(account_guid)"
    )
