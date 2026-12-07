from sqlite_utils import Database

APPLICATION_ID = 0x464F5400  # "FOT" identifies the analytical database.


def initialize_database(db: Database) -> None:
    db.execute(f"PRAGMA application_id = {APPLICATION_ID}")
