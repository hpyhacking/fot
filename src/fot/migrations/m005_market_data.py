from sqlite_utils import Database


def create_market_data(db: Database) -> None:
    # The local identity and observations must survive accounting snapshot replacement.
    db.execute("""
        CREATE TABLE instrument_settings (
            instrument_id INTEGER PRIMARY KEY, commodity_guid TEXT UNIQUE,
            selector TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('security','fx')),
            source TEXT NOT NULL, symbol TEXT NOT NULL, currency TEXT NOT NULL,
            auto_update INTEGER NOT NULL CHECK(auto_update IN (0,1))
        ) STRICT
    """)
    db.execute(
        "CREATE UNIQUE INDEX standalone_selector ON instrument_settings(selector) WHERE commodity_guid IS NULL"
    )
    for table, field in (("market_prices", "close"), ("fx_rates", "rate")):
        extra = "adjusted_close TEXT," if table == "market_prices" else ""
        db.execute(f"""
            CREATE TABLE {table} (
                instrument_id INTEGER NOT NULL REFERENCES instrument_settings,
                observed_on TEXT NOT NULL, {field} TEXT NOT NULL, {extra} currency TEXT NOT NULL,
                source TEXT NOT NULL, symbol TEXT NOT NULL, fetched_at TEXT NOT NULL,
                PRIMARY KEY(instrument_id, observed_on)
            ) STRICT
        """)
