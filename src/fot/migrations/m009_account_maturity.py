from sqlite_utils import Database


def enable_account_maturity(db: Database) -> None:
    db.execute("ALTER TABLE classifications RENAME TO classifications_v8")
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
                    AND ((account_guid = '' AND commodity_guid != '')
                         OR (account_guid != '' AND commodity_guid = '')))
                OR (dimension = 'liquidity-type' AND account_guid != '' AND commodity_guid = ''
                    AND (value IS NULL OR value IN
                        ('immediate','marketable','redeemable','locked','illiquid','unknown')))
                OR (dimension = 'maturity-date' AND account_guid != '' AND commodity_guid = ''
                    AND (value IS NULL OR (length(value) = 10 AND date(value, '+0 days') IS value)))
                OR (dimension = 'purpose' AND account_guid != '')
            )
        ) STRICT
    """)
    db.execute("""
        INSERT INTO classifications (dimension, account_guid, commodity_guid, effective_on, value)
        SELECT dimension, account_guid, commodity_guid, effective_on, value FROM classifications_v8
    """)
    db.execute("DROP TABLE classifications_v8")
