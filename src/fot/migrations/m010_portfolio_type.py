from sqlite_utils import Database


def rename_portfolio_type(db: Database) -> None:
    db.execute("""
        UPDATE classifications SET value='portfolio'
        WHERE dimension='instrument-type' AND value='managed_portfolio'
    """)
