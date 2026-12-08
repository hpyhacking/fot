import sqlite3
from contextlib import closing
from pathlib import Path

from sqlite_utils import Database

from .migrations import APPLICATION_ID, migrations

DATABASE_NAME = "database.sqlite3"


def _apply(path: Path, *, new: bool) -> None:
    mode = "rwc" if new else "rw"
    with closing(sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True)) as conn:
        db = Database(conn, execute_plugins=False)
        # Serialize the history check and writes across concurrent CLI processes.
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN IMMEDIATE")
        if (
            not new
            and conn.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID
        ):
            raise ValueError("Expected a FOT database.")
        migrations.apply(db)
        conn.commit()


def initialize(name: str) -> Path:
    if not name or name in {".", ".."} or Path(name).name != name:
        raise ValueError("Expected a single directory name.")
    directory = Path.cwd() / name
    directory.mkdir()
    config = directory / "config.toml"
    database = directory / DATABASE_NAME
    try:
        config.touch(mode=0o600, exist_ok=False)
        config.write_text(
            '[reporting]\nbase_currency = "CAD"\n\n[gnucash]\nbook = "book.gnucash"\n'
            '\n[backup]\ndirectory = "."\n'
            '\n[providers.eodhd]\napi_token = ""\n',
            encoding="utf-8",
        )
        _apply(database, new=True)
    except Exception:
        database.unlink(missing_ok=True)
        config.unlink(missing_ok=True)
        directory.rmdir()
        raise
    return directory


def migrate(directory: Path) -> Path:
    database = directory.absolute() / DATABASE_NAME
    if not database.is_file():
        raise ValueError(f"No {DATABASE_NAME} in {database.parent}.")
    _apply(database, new=False)
    return database
