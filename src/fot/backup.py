import sqlite3
import tomllib
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from .gnucash import configured_book
from .migrations import APPLICATION_ID
from .workspace import DATABASE_NAME


@contextmanager
def sqlite_snapshot(original: Path, copy: Path) -> Iterator[sqlite3.Connection]:
    copy.touch(mode=0o600, exist_ok=False)
    with (
        closing(
            sqlite3.connect(f"{original.resolve().as_uri()}?mode=ro", uri=True)
        ) as source,
        closing(sqlite3.connect(copy)) as target,
    ):
        source.backup(target)
        target.execute("PRAGMA journal_mode=DELETE").fetchone()
        if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("The backup failed the SQLite integrity check.")
        yield target


def backup_workspace(directory: Path, output_dir: Path | None = None) -> Path:
    directory = directory.resolve()
    config = directory / "config.toml"
    contents = config.read_bytes()
    book = configured_book(directory)
    if book is None:
        raise ValueError("Set gnucash.book in config.toml before backing up.")
    if output_dir is None:
        settings = tomllib.loads(contents.decode("utf-8")).get("backup", {})
        location = (
            settings.get("directory", ".") if isinstance(settings, dict) else None
        )
        if not isinstance(location, str) or not location.strip():
            raise ValueError(
                "Expected a directory path for backup.directory in config.toml."
            )
        output_dir = Path(location)
    root = (directory / output_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".backup-", dir=root) as staging:
        stage = Path(staging)
        database_copy = stage / DATABASE_NAME
        if book.samefile(directory / DATABASE_NAME):
            raise ValueError(
                "The GnuCash book and FOT database must be different files."
            )
        with sqlite_snapshot(directory / DATABASE_NAME, database_copy) as target:
            if target.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
                raise ValueError("Expected a FOT database.")
        book_copy = stage / "book.snapshot"
        with sqlite_snapshot(book, book_copy) as target:
            if not target.execute(
                "SELECT 1 FROM books b JOIN accounts a ON a.guid=b.root_account_guid "
                "WHERE a.account_type='ROOT' LIMIT 1"
            ).fetchone():
                raise ValueError("Expected a GnuCash book with a root account.")
        if config.read_bytes() != contents:
            raise ValueError("config.toml changed during backup. Retry the backup.")
        book_member = (
            book.relative_to(directory)
            if book.is_relative_to(directory)
            else Path("gnucash") / book.name
        )
        archive = stage / "backup.zip"
        archive.touch(mode=0o600, exist_ok=False)
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as zipped:
            zipped.writestr(config.name, contents)
            zipped.write(database_copy, DATABASE_NAME)
            zipped.write(book_copy, book_member)
        with ZipFile(archive) as zipped:
            if zipped.testzip() is not None:
                raise ValueError("The ZIP backup failed its integrity check.")
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        destination = root / f"fot-{stamp}-{stage.name.removeprefix('.backup-')}.zip"
        if destination.exists():
            raise FileExistsError(f"Backup already exists: {destination}")
        archive.rename(destination)
    return destination
