from sqlite_utils import Database


def create_slots(db: Database) -> None:
    db.execute("""
        CREATE TABLE gnucash_slots (
            id INTEGER PRIMARY KEY,
            obj_guid TEXT NOT NULL,
            name TEXT NOT NULL,
            slot_type INTEGER NOT NULL,
            int64_val INTEGER,
            string_val TEXT,
            double_val REAL,
            timespec_val ANY,
            guid_val TEXT,
            numeric_val_num INTEGER,
            numeric_val_denom INTEGER,
            gdate_val ANY
        ) STRICT
    """)
    db.execute(
        "CREATE INDEX gnucash_slots_object_name ON gnucash_slots(obj_guid, name)"
    )
