import sqlite3
import tomllib
from contextlib import closing

import pytest
from sqlite_utils import Migrations

from fot import workspace
from fot.cli import main
from fot.migrations import initialize_database


def test_workspace_lifecycle(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["init", "family"]) == 0
    directory = tmp_path / "family"
    config = directory / "config.toml"
    assert tomllib.loads(config.read_text())["reporting"]["base_currency"] == "CAD"
    config.write_text("# existing settings\n")
    assert main(["init", "family"]) == 1
    monkeypatch.chdir(directory)
    assert main(["migrate"]) == 0
    assert main(["migrate"]) == 0
    assert config.read_text() == "# existing settings\n"
    with closing(sqlite3.connect("database.sqlite3")) as conn:
        assert conn.execute("select count(*) from _sqlite_migrations").fetchone() == (
            10,
        )


def test_reject_invalid_targets(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in ("..", ".", "../outside", "nested/child", ""):
        assert main(["init", name]) == 1
    assert main(["migrate"]) == 1
    assert not list(tmp_path.iterdir())
    with closing(sqlite3.connect("database.sqlite3")) as conn:
        conn.execute("create table unrelated(id integer)")
    assert main(["migrate"]) == 1
    with closing(sqlite3.connect("database.sqlite3")) as conn:
        assert conn.execute("select name from sqlite_schema").fetchall() == [
            ("unrelated",)
        ]


def test_upgrade_retry(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = workspace.initialize("family")
    upgrades = Migrations("fot")
    upgrades(name="001_initialize")(initialize_database)
    fail = True

    @upgrades(name="002_example")
    def example(db):
        db.execute("create table example(id integer)")
        if fail:
            raise ValueError("interrupted")

    monkeypatch.setattr(workspace, "migrations", upgrades)
    with pytest.raises(ValueError, match="interrupted"):
        workspace.migrate(directory)
    with closing(sqlite3.connect(directory / "database.sqlite3")) as conn:
        assert not conn.execute(
            "select name from sqlite_schema where name='example'"
        ).fetchall()
    fail = False
    workspace.migrate(directory)
    workspace.migrate(directory)
    with closing(sqlite3.connect(directory / "database.sqlite3")) as conn:
        assert conn.execute("select count(*) from example").fetchone() == (0,)


def test_upgrade_from_initial_schema(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fresh = workspace.initialize("fresh")
    original = Migrations("fot")
    original(name="001_initialize")(initialize_database)
    with monkeypatch.context() as patch:
        patch.setattr(workspace, "migrations", original)
        old = workspace.initialize("old")
    workspace.migrate(old)
    query = "SELECT name, sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' ORDER BY name"
    with closing(sqlite3.connect(fresh / "database.sqlite3")) as new_conn:
        expected = new_conn.execute(query).fetchall()
    assert {"market_prices", "fx_rates", "instrument_settings", "classifications"} <= {
        name for name, _ in expected
    }
    with closing(sqlite3.connect(old / "database.sqlite3")) as conn:
        assert conn.execute(query).fetchall() == expected
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            "INSERT INTO fot_sync_logs VALUES (1, 'start', 'end', 'success', NULL)"
        )
        conn.execute("INSERT INTO fot_sync_log_tables VALUES (1, 'future_table', 0)")
        conn.commit()
        workspace.migrate(old)
        assert conn.execute("SELECT * FROM fot_sync_log_tables").fetchall() == [
            (1, "future_table", 0)
        ]
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO fot_sync_log_tables VALUES (2, 'future_table', 0)"
            )


def test_expand_existing_snapshot(tmp_path, monkeypatch):
    from fot.migrations.m002_gnucash_snapshot import create_snapshot_tables

    monkeypatch.chdir(tmp_path)
    previous = Migrations("fot")
    previous(name="001_initialize")(initialize_database)
    previous(name="002_gnucash_snapshot")(create_snapshot_tables)
    with monkeypatch.context() as patch:
        patch.setattr(workspace, "migrations", previous)
        existing = workspace.initialize("existing")
    with closing(sqlite3.connect(existing / "database.sqlite3")) as conn:
        conn.execute(
            "INSERT INTO gnucash_commodities VALUES ('cad','CURRENCY','CAD',NULL,100)"
        )
        conn.execute(
            "INSERT INTO gnucash_transactions VALUES ('t','2024-02-29','cad','Opening')"
        )
        conn.commit()
        workspace.migrate(existing)
        workspace.migrate(existing)
        assert conn.execute(
            "SELECT post_date, num, description FROM gnucash_transactions"
        ).fetchone() == ("2024-02-29", None, "Opening")
        conn.execute("UPDATE gnucash_transactions SET post_date=NULL")


def test_upgrade_preserves_classification_history(tmp_path):
    from sqlite_utils import Database

    from fot.migrations import migrations

    path = tmp_path / "database.sqlite3"
    with closing(sqlite3.connect(path)) as conn:
        migrations.apply(Database(conn), stop_before="007_account_overrides")
        history = [
            ("asset-class", "", "cad", "2024-01-01", "cash"),
            ("asset-class", "", "cad", "2024-02-01", None),
            ("purpose", "acct", "cad", "2024-01-01", "reserve"),
        ]
        conn.executemany("INSERT INTO classifications VALUES (?,?,?,?,?)", history)
        conn.commit()
        workspace.migrate(tmp_path)
        workspace.migrate(tmp_path)
        assert (
            conn.execute(
                "SELECT * FROM classifications ORDER BY dimension,effective_on"
            ).fetchall()
            == history
        )


@pytest.mark.parametrize("external", [False, True])
def test_workspace_backup(tmp_path, monkeypatch, capsys, external):
    from pathlib import Path
    from zipfile import ZIP_DEFLATED, ZipFile

    monkeypatch.chdir(tmp_path)
    directory = workspace.initialize("family")
    monkeypatch.chdir(directory)
    config = directory / "config.toml"
    book = tmp_path / "database.sqlite3" if external else directory / "book.gnucash"
    assert tomllib.loads(config.read_text())["backup"]["directory"] == "."
    if external:
        config.write_text(
            config.read_text()
            .replace("book.gnucash", str(book))
            .replace('directory = "."', 'directory = "archive copies"')
        )
    else:
        config.write_text(config.read_text().replace('[backup]\ndirectory = "."\n', ""))

    contents = config.read_bytes() + b"# preserve formatting\r\n"
    config.write_bytes(contents)
    member = "gnucash/database.sqlite3" if external else "book.gnucash"
    with (
        closing(sqlite3.connect(book)) as source,
        closing(sqlite3.connect("database.sqlite3")) as db,
    ):
        source.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE books(root_account_guid);
            CREATE TABLE accounts(guid, account_type);
            INSERT INTO books VALUES ('r');
            INSERT INTO accounts VALUES ('r','ROOT');
            CREATE TABLE extra(value);
            INSERT INTO extra VALUES (1);
        """)
        db.executescript(
            "PRAGMA journal_mode=WAL; CREATE TABLE ledger(value); INSERT INTO ledger VALUES (1);"
        )
        source.execute("INSERT INTO extra VALUES (2)")
        db.execute("INSERT INTO ledger VALUES (2)")
        assert main(["backup"]) == 0
        first = Path(capsys.readouterr().out.strip())
        db.commit()
        source.commit()
        assert main(["backup", "--output-dir", str(tmp_path / "external drive")]) == 0
        second = Path(capsys.readouterr().out.strip())
    assert first.parent == (directory / "archive copies" if external else directory)
    assert second.parent == tmp_path / "external drive"
    for archive, count in ((first, 1), (second, 2)):
        assert archive.suffix == ".zip"
        extracted = tmp_path / f"extracted-{count}"
        with ZipFile(archive) as zipped:
            assert sorted(zipped.namelist()) == sorted(
                ["config.toml", "database.sqlite3", member]
            )
            assert all(
                entry.compress_type == ZIP_DEFLATED for entry in zipped.infolist()
            )
            assert zipped.read("config.toml") == contents
            zipped.extractall(extracted)
        for filename, table in (("database.sqlite3", "ledger"), (member, "extra")):
            uri = (extracted / filename).as_uri() + "?mode=ro&immutable=1"
            with closing(sqlite3.connect(uri, uri=True)) as snapshot:
                assert snapshot.execute(f"SELECT COUNT(*) FROM {table}").fetchone() == (
                    count,
                )
    with closing(sqlite3.connect(book)) as source, source:
        source.execute("DELETE FROM books")
    assert main(["backup"]) == 1
    book.unlink()
    assert main(["backup"]) == 1
    assert list(first.parent.glob("*.zip")) == [first]
    assert not list(first.parent.glob(".backup-*"))


def test_rename_portfolio_type(tmp_path):
    from sqlite_utils import Database

    from fot.migrations import migrations

    with closing(sqlite3.connect(tmp_path / "database.sqlite3")) as conn:
        migrations.apply(Database(conn), stop_before="010_portfolio_type")
        conn.executescript("""
            INSERT INTO classifications VALUES
                ('instrument-type','','fund','2025-01-01','managed_portfolio'),
                ('instrument-type','a','','2025-02-01','managed_portfolio'),
                ('instrument-type','a','','2025-03-01',NULL),
                ('asset-class','','fund','2025-01-01','managed_portfolio');
        """)
        workspace.migrate(tmp_path)
        workspace.migrate(tmp_path)
        assert conn.execute(
            "SELECT value FROM classifications ORDER BY dimension,effective_on"
        ).fetchall() == [
            ("managed_portfolio",),
            ("portfolio",),
            ("portfolio",),
            (None,),
        ]
