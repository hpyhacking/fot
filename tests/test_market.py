import io
import json
import sqlite3
from contextlib import closing
from urllib.parse import parse_qs, urlsplit

from fot.cli import main


def test_market_workflow(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init", "family"]) == 0
    monkeypatch.chdir(tmp_path / "family")
    path = tmp_path / "family/database.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            INSERT INTO gnucash_commodities(guid, namespace, mnemonic, fraction) VALUES
            ('ry','TSX','RY',100), ('cad','CURRENCY','CAD',100);
            INSERT INTO gnucash_accounts(guid,name,account_type,commodity_guid) VALUES
            ('acct','Shares','STOCK','ry');
            INSERT INTO gnucash_transactions(guid,currency_guid,post_date) VALUES ('t','cad','2024-01-01');
            INSERT INTO gnucash_splits(guid,tx_guid,account_guid,value_num,value_denom,quantity_num,quantity_denom)
            VALUES ('s','t','acct',5000,100,5,2);
            INSERT INTO fot_sync_logs VALUES(1,'start','end','success',NULL);
        """)

    def run(*args):
        assert main(list(args)) == 0
        return capsys.readouterr().out

    assert "TSX:RY" in run("instrument", "pending")
    assert "Configured" in run(
        "instrument",
        "config",
        "TSX:RY",
        "--source",
        "eodhd",
        "--symbol",
        "RY.TO",
        "--currency",
        "CAD",
    )
    pending = run("instrument", "pending")
    assert "TSX:RY" not in pending and "CURRENCY:CAD" not in pending
    assert "provider-mapping" not in pending
    run("market", "fx-config", "USD/CAD")
    monkeypatch.delenv("EODHD_API_TOKEN", raising=False)
    config_file = tmp_path / "family/config.toml"
    config_file.write_text(
        config_file.read_text().replace(
            'api_token = ""', 'api_token = "fixture-secret"'
        )
    )
    calls = []
    quotes = [
        {
            "date": "2024-01-02",
            "close": "10.0000000000000001",
            "adjusted_close": "9.99",
        },
        {"date": "2024-01-03", "close": "11.23"},
    ]

    def http(url, timeout):
        req = urlsplit(url)
        params = parse_qs(req.query)
        calls.append((req.path, params))
        if req.hostname == "eodhd.com":
            assert req.path.endswith("/RY.TO") and params["api_token"] == [
                "fixture-secret"
            ]
            obj = quotes
        else:
            assert req.path.endswith("/FXUSDCAD/json")
            obj = {"observations": [{"d": "2024-01-02", "FXUSDCAD": {"v": "1.3250"}}]}
        return io.BytesIO(json.dumps(obj).encode())

    monkeypatch.setattr("fot.providers.urlopen", http)
    first = run("market", "update")
    assert "TSX:RY\t2\t1\t0\t0" in first and "USD/CAD\t1\t1\t0\t0" in first
    latest = run("market", "price")
    assert "TSX:RY\t2024-01-03\t11.23" in latest
    assert "USD/CAD\t2024-01-02\t1.3250" in latest
    historical = run("market", "price", "--date", "2024-01-02")
    assert "TSX:RY\t-\tMISSING" in historical
    assert "USD/CAD\t2024-01-02\t1.3250" in historical
    with monkeypatch.context() as terminal:
        terminal.setattr("sys.stdout.isatty", lambda: True)
        terminal.setenv("COLUMNS", "140")
        terminal.setenv("NO_COLOR", "1")
        assert "1.3250" in run("market", "price")
    assert len(calls) == 2
    assert main(["market", "price", "TSX:RY", "--date", "2024-01-02"]) == 1
    quotes[1]["close"] = "11.2300"
    repeated = run("market", "update")
    assert "USD/CAD\t1\t0\t0\t1" in repeated
    assert "TSX:RY\t2\t0\t0\t1" in run("market", "update", "TSX:RY")
    assert calls[-1][1]["from"] == ["2024-01-03"]
    quotes[1].update(close="11.23", adjusted_close="11.20")
    assert "TSX:RY\t2\t1\t1\t0" in run(
        "market", "backfill", "TSX:RY", "--from", "2024-01-01", "--to", "2024-01-03"
    )
    assert "10.0000000000000001" in run(
        "market", "price", "TSX:RY", "--date", "2024-01-02"
    )
    assert "1.3250" in run("market", "price", "USD/CAD", "--date", "2024-01-03")
    assert "28.08 CAD\t28.08" in run(
        "reports", "holdings-by-account", "--date", "2024-01-06"
    )
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "INSERT INTO gnucash_commodities(guid,namespace,mnemonic,fraction) VALUES ('usd','CURRENCY','USD',100)"
        )
        db.execute(
            "INSERT INTO gnucash_accounts(guid,name,account_type,commodity_guid) VALUES ('cash','Cash','BANK','usd')"
        )
        db.execute(
            "INSERT INTO gnucash_splits(guid,tx_guid,account_guid,value_num,value_denom,quantity_num,quantity_denom) VALUES ('usd1','t','cash',10,1,10,1)"
        )

    def report(day, *args):
        return run("reports", "holdings-by-account", "--date", day, *args)

    assert "10.00 USD\t13.25" in report("2024-01-06")
    assert "USD\t-\t1.3250\t2024-01-02" in report("2024-01-06", "--details")
    assert "10.00 USD\tMISSING" in report("2024-01-01")
    assert report("2024-01-06").splitlines()[-1] == "Total (CAD)\t41.32"
    assert (
        report("2024-01-01").splitlines()[-1]
        == "Total (CAD)\tINCOMPLETE (missing valuations: 2)"
    )
    assert report("2023-12-31").splitlines()[-1] == "Total (CAD)\t0.00"
    assert (
        run(
            "reports",
            "holdings-by-account",
            "--account",
            "Cash",
            "--date",
            "2024-01-06",
        ).splitlines()[-1]
        == "Total (CAD)\t13.25"
    )
    config_file.write_text(
        config_file.read_text().replace(
            'base_currency = "CAD"', 'base_currency = "USD"'
        )
    )
    usd_report = report("2024-01-06")
    assert "VALUE (USD)" in usd_report and "10.00 USD\t10.00" in usd_report
    quotes.append({"date": "broken", "close": 0})
    assert main(["market", "update"]) == 1
    output = capsys.readouterr()
    assert "fixture-secret" not in output.err and "USD/CAD" in output.out
    with closing(sqlite3.connect(path)) as db, db:
        assert db.execute("select count(*) from market_prices").fetchone() == (2,)
        assert db.execute(
            "select adjusted_close from market_prices order by observed_on limit 1"
        ).fetchone() == ("9.99",)
        db.execute("delete from gnucash_commodities where guid='ry'")
    assert "archived" in run("instrument", "list")
    assert "11.23" in run("market", "price", "TSX:RY")
    calls.clear()
    run("market", "update")
    assert len(calls) == 1 and "FXUSDCAD" in calls[0][0]


def test_watch_mapping_and_token_error(tmp_path, monkeypatch, capsys):
    from urllib.error import HTTPError

    monkeypatch.chdir(tmp_path)
    assert main(["init", "new"]) == 0
    monkeypatch.chdir(tmp_path / "new")
    config = [
        "instrument",
        "config",
        "US:TEST",
        "--source",
        "eodhd",
        "--symbol",
        "TEST.US",
        "--currency",
        "USD",
    ]
    assert main([*config, "--watch", "--no-auto-update"]) == 0
    assert main(["market", "update"]) == 0
    with closing(sqlite3.connect("database.sqlite3")) as db, db:
        before = db.execute("select instrument_id from instrument_settings").fetchone()
        db.execute(
            "insert into gnucash_commodities(guid,namespace,mnemonic,fraction) values ('new','US','TEST',100)"
        )
    assert main(config) == 0
    with closing(sqlite3.connect("database.sqlite3")) as db:
        assert db.execute(
            "select instrument_id,commodity_guid from instrument_settings"
        ).fetchall() == [(*before, "new")]
    monkeypatch.setenv("EODHD_API_TOKEN", "must-remain-secret")

    def reject(url, timeout):
        raise HTTPError(url, 403, "denied", {}, None)

    monkeypatch.setattr("fot.providers.urlopen", reject)
    assert main(["market", "update"]) == 1
    output = capsys.readouterr()
    assert (
        "HTTP 403" in output.err and "must-remain-secret" not in output.out + output.err
    )


def test_upgrade_synced_workspace_to_market_schema(tmp_path, monkeypatch):
    from sqlite_utils import Migrations

    from fot import workspace
    from fot.migrations import (
        create_slots,
        create_snapshot_tables,
        expand_snapshot,
        initialize_database,
    )

    previous = Migrations("fot")
    for name, step in (
        ("001_initialize", initialize_database),
        ("002_gnucash_snapshot", create_snapshot_tables),
        ("003_full_snapshot", expand_snapshot),
        ("004_gnucash_slots", create_slots),
    ):
        previous(name=name)(step)
    monkeypatch.chdir(tmp_path)
    fresh = workspace.initialize("fresh")
    with monkeypatch.context() as old_version:
        old_version.setattr(workspace, "migrations", previous)
        existing = workspace.initialize("existing")
    db_path = existing / "database.sqlite3"
    with (
        closing(sqlite3.connect(db_path)) as old,
        closing(sqlite3.connect(fresh / "database.sqlite3")) as new,
    ):
        with old:
            old.execute(
                "INSERT INTO gnucash_slots(id,obj_guid,name,slot_type,string_val) VALUES(1,'test','notes',4,'keep')"
            )
        workspace.migrate(existing)
        workspace.migrate(existing)
        schema = "SELECT type,name,sql FROM sqlite_schema ORDER BY name"
        assert old.execute(schema).fetchall() == new.execute(schema).fetchall()
        assert old.execute("SELECT string_val FROM gnucash_slots").fetchone() == (
            "keep",
        )


def test_holdings_money_format_in_terminal_and_export(tmp_path, monkeypatch, capsys):
    import sys

    monkeypatch.chdir(tmp_path)
    assert main(["init", "family"]) == 0
    monkeypatch.chdir(tmp_path / "family")
    with closing(sqlite3.connect("database.sqlite3")) as db, db:
        db.executescript("""
            INSERT INTO fot_sync_logs VALUES(1,'start','end','success',NULL);
            INSERT INTO gnucash_commodities(guid,namespace,mnemonic,fraction)
            VALUES ('cad','CURRENCY','CAD',100);
            INSERT INTO gnucash_accounts(guid,name,account_type,commodity_guid)
            VALUES ('acct','Cash','BANK','cad');
            INSERT INTO gnucash_transactions(guid,currency_guid,post_date)
            VALUES ('t','cad','2024-01-01');
            INSERT INTO gnucash_splits(guid,tx_guid,account_guid,value_num,value_denom,quantity_num,quantity_denom)
            VALUES ('s','t','acct',-12345670,100,-12345670,100);
        """)
    command = ["reports", "holdings-by-account", "--date", "2024-01-01"]
    assert main(command) == 0
    assert "-123456.70 CAD" in capsys.readouterr().out
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("COLUMNS", "120")
    assert main(command) == 0
    assert capsys.readouterr().out.count("-123,456.70") == 3


def test_manual_account_value_uses_dated_account_quantity(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    assert main(["init", "family"]) == 0
    monkeypatch.chdir(tmp_path / "family")
    with closing(sqlite3.connect("database.sqlite3")) as db, db:
        db.executescript("""
            INSERT INTO gnucash_commodities(guid,namespace,mnemonic,fraction)
            VALUES ('f','FUND','TEST',100);
            INSERT INTO gnucash_accounts(guid,name,account_type,commodity_guid)
            VALUES ('a','Broker','MUTUAL','f'), ('b','Other','MUTUAL','f');
            INSERT INTO gnucash_transactions(guid,currency_guid,post_date)
            VALUES ('t','cad','2024-01-01'), ('later','cad','2024-01-03');
            INSERT INTO gnucash_splits(guid,tx_guid,account_guid,value_num,value_denom,quantity_num,quantity_denom)
            VALUES ('s','t','a',1,1,3,1), ('s2','later','a',1,1,2,1), ('s3','t','b',1,1,6,1);
            INSERT INTO fot_sync_logs VALUES(1,'start','end','success',NULL);
        """)
    by_account = [
        "market",
        "record",
        "--date",
        "2024-01-02",
        "--account",
        "Broker",
        "--total",
        "1",
    ]
    assert main(by_account) == 1
    assert "no provider mapping" in capsys.readouterr().err
    assert (
        main(
            [
                "instrument",
                "config",
                "FUND:TEST",
                "--source",
                "eodhd",
                "--symbol",
                "TEST.US",
                "--currency",
                "CAD",
            ]
        )
        == 0
    )
    assert main(by_account) == 1
    assert "provider 'eodhd'" in capsys.readouterr().err
    assert (
        main(
            [
                "instrument",
                "config",
                "FUND:TEST",
                "--source",
                "manual",
                "--currency",
                "CAD",
            ]
        )
        == 0
    )
    assert main(["market", "update"]) == 0
    assert "No active mappings" in capsys.readouterr().out
    record = ["market", "record", "FUND:TEST"]
    assert main([*record, "--date", "2024-01-01", "--price", "0.31"]) == 0
    assert (
        main([*record, "--date", "2024-01-02", "--account", "Broker", "--total", "1"])
        == 0
    )
    assert (
        main([*record, "--date", "2023-12-31", "--account", "Broker", "--total", "1"])
        == 1
    )
    assert main(by_account) == 0
    assert "FUND:TEST on 2024-01-02: 0.333333 CAD per unit" in capsys.readouterr().out
    assert main(["market", "price", "FUND:TEST", "--date", "2024-01-02"]) == 0
    assert "2024-01-02\t0.333333\tCAD" in capsys.readouterr().out
    assert main([*record, "--date", "2024-01-04", "--price", "11474.94020031"]) == 0
    with monkeypatch.context() as terminal:
        terminal.setattr("sys.stdout.isatty", lambda: True)
        terminal.setenv("COLUMNS", "140")
        for selector in ([], ["FUND:TEST"]):
            assert main(["market", "price", *selector]) == 0
            assert "11,474.94 " in capsys.readouterr().out
    assert main([*record, "--total", "1"]) == 1
    assert main(["market", "price", "FUND:TEST", "--date", "2024-01-01"]) == 0
    assert "2024-01-01\t0.31\tCAD\tmanual" in capsys.readouterr().out
    assert main(["reports", "holdings-by-account", "--date", "2024-01-02"]) == 0
    assert "Total (CAD)\t3.00" in capsys.readouterr().out
