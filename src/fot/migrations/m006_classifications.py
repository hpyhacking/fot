from sqlite_utils import Database


def create_classifications(db: Database) -> None:
    # Snapshot replacement must never delete local classification history.
    db.execute("""
        CREATE TABLE classifications (
            dimension TEXT NOT NULL,
            account_guid TEXT NOT NULL,
            commodity_guid TEXT NOT NULL,
            effective_on TEXT NOT NULL,
            value TEXT CHECK(value IS NULL OR length(trim(value)) > 0),
            PRIMARY KEY (dimension, account_guid, commodity_guid, effective_on),
            CHECK (
                (dimension IN ('asset-class', 'instrument-type')
                    AND account_guid = '' AND commodity_guid != '')
                OR (dimension = 'purpose' AND account_guid != '')
            )
        ) STRICT
    """)
