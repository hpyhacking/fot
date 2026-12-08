import sqlite3
import sys
from contextlib import closing

import pytest

from fot.cli import main


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["init", "family"]) == 0
    monkeypatch.chdir(tmp_path / "family")
    with closing(sqlite3.connect("database.sqlite3")) as db, db:
        db.executescript("""
            INSERT INTO gnucash_commodities(guid,namespace,mnemonic,fraction) VALUES
                ('cad','CURRENCY','CAD',100), ('xeqt','TSX','XEQT',100);
            INSERT INTO gnucash_accounts(guid,parent_guid,name,account_type,commodity_guid) VALUES
                ('r',NULL,'Root','ROOT',NULL), ('a','r','Assets','ASSET','cad'),
                ('b','a','Broker','ASSET','cad'), ('s','b','Shares','STOCK','xeqt');
        """)


def test_instrument_classification_history(workspace, capsys):
    def classify(*args):
        assert main(["instrument", "classify", *args]) == 0
        return capsys.readouterr().out

    assert "cash" in classify("CURRENCY:CAD", "--asset-class", "cash")
    classify(
        "TSX:XEQT",
        "--date",
        "2024-01-01",
        "--asset-class",
        "equity",
        "--instrument-type",
        "etf",
    )
    classify("xeqt", "--date", "2024-05-01", "--clear-asset-class")
    assert "equity\tetf" in classify("xeqt", "--date", "2024-04-30")
    assert "Unclassified\tetf" in classify("xeqt", "--date", "2024-05-01")
    with closing(sqlite3.connect("database.sqlite3")) as db, db:
        db.execute("DELETE FROM gnucash_commodities WHERE guid='xeqt'")
        db.execute(
            "INSERT INTO gnucash_commodities(guid,namespace,mnemonic,fraction) VALUES ('xeqt','TSX','NEW',100)"
        )
    assert "equity\tetf" in classify("TSX:NEW", "--date", "2024-01-01")


def test_account_purpose_overrides(workspace, capsys):
    def classify(selector, *args):
        assert (
            main(["account", "classify", selector, "--date", "2024-02-01", *args]) == 0
        )
        return capsys.readouterr().out

    assert "CURRENCY:CAD\tUnclassified\tNot assigned" in classify("b")
    classify("Assets", "--purpose", "investment")
    assert "CURRENCY:CAD\tinvestment\tAssets" in classify("b")
    assert "investment\tAssets" in classify("Assets:Broker:Shares")
    classify("b", "--purpose", "pending_investment")
    assert "pending_investment\tAssets:Broker" in classify(
        "s", "--instrument", "TSX:XEQT"
    )
    assert "reserve\tHolding" in classify(
        "s", "--instrument", "xeqt", "--purpose", "reserve"
    )
    assert "pending_investment" in classify("s")
    assert "pending_investment" in classify(
        "s", "--instrument", "xeqt", "--clear-purpose"
    )
    assert "investment" in classify("b", "--clear-purpose")
    assert (
        main(
            ["account", "classify", "s", "--instrument", "cad", "--purpose", "reserve"]
        )
        == 1
    )
    assert main(["account", "classify", "s", "--purpose", "bad"]) == 1
    assert "unallocated" in classify("s", "--purpose", "unallocated")
    assert "investment" in classify("s", "--clear-purpose")
    with closing(sqlite3.connect("database.sqlite3")) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM classifications WHERE value='bad'"
        ).fetchone() == (0,)


def test_list_accounts(workspace, capsys, monkeypatch):
    capsys.readouterr()
    assert main(["account", "list"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Assets",
        "Assets:Broker",
        "Assets:Broker:Shares",
    ]
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("NO_COLOR", "1")
    assert main(["account", "list"]) == 0
    result = capsys.readouterr().out
    assert [
        line.strip("│ ").split() for line in result.splitlines() if line.startswith("│")
    ] == [
        ["ACCOUNT"],
        ["Assets", "—"],
        ["Assets", "Broker"],
        ["Assets", "Broker:Shares"],
    ]


def test_account_asset_overrides(workspace, capsys):
    def classify(group, selector, day, *flags):
        assert main([group, "classify", selector, "--date", day, *flags]) == 0
        return capsys.readouterr().out.splitlines()[-1].split("\t")

    start = "2024-01-01"
    change = "2024-02-01"
    classify(
        "instrument",
        "cad",
        start,
        "--asset-class",
        "cash",
        "--instrument-type",
        "cash",
    )
    row = classify(
        "account",
        "a",
        change,
        "--asset-class",
        "fixed_income",
        "--instrument-type",
        "gic",
        "--purpose",
        "reserve",
    )
    assert row == ["Assets", "CURRENCY:CAD", "reserve", "Assets", "fixed_income", "gic"]
    assert classify("account", "a", start)[-2:] == ["cash", "cash"]
    assert classify("account", "b", change)[2:] == [
        "reserve",
        "Assets",
        "cash",
        "cash",
    ]
    assert classify("instrument", "cad", change)[-2:] == ["cash", "cash"]
    assert classify("account", "a", "2024-03-01", "--clear-instrument-type")[-2:] == [
        "fixed_income",
        "cash",
    ]
    assert classify("account", "a", change)[-2:] == ["fixed_income", "gic"]


def test_web_classification_preview_and_save(workspace, capsys):
    from datetime import date
    from html.parser import HTMLParser
    from pathlib import Path

    from werkzeug.datastructures import MultiDict

    from fot.web_classify import create_app

    class Inputs(HTMLParser):
        def __init__(self, response):
            super().__init__()
            self.fields = MultiDict()
            self.feed(response.get_data(as_text=True))

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "input" and attrs.get("type") == "hidden":
                self.fields.add(attrs["name"], attrs["value"])

    app = create_app(Path.cwd(), date(2024, 1, 1))
    app.testing = True
    client = app.test_client()
    origin = "http://127.0.0.1:54321"
    url = origin + "/"
    assert (
        main(
            [
                "instrument",
                "classify",
                "cad",
                "--date",
                "2023-12-31",
                "--instrument-type",
                "cash",
            ]
        )
        == 0
    )
    assert b">Assets</a>" in client.get(url + "?group=instruments").data
    for group in ("accounts", "assets"):
        listing = client.get(url, query_string={"group": group})
        assert listing.status_code == 200
        assert b">Assets</a>" in listing.data and b"Instrument type" in listing.data
        if group == "accounts":
            assert (
                b'<small class="classification-source">CURRENCY:CAD</small>'
                in listing.data
            )
        assert b'<option value="real_estate">Real estate</option>' in listing.data
        assert b"Preview changes" in listing.data
        assert b'data-field="instrument-type" data-value="gic"' in listing.data
        assert b"A guaranteed investment certificate" in listing.data
        assert (
            b'data-field="purpose" data-value="pending_investment"' in listing.data
        ) == (group == "accounts")
        form = Inputs(listing).fields
        if group == "accounts":
            assert (
                b'<option value="pending_investment">Pending investment</option>'
                in listing.data
            )
            form.update({"mode-purpose": "set", "value-purpose": "pending_investment"})
        form.setlist("guid", ["a", "b"] if group == "accounts" else ["cad"])
        form.update(
            {
                "mode-instrument-type": "set",
                "value-instrument-type": "gic",
                "action": "preview",
            }
        )
        assert (
            client.post(
                url, data=form, headers={"Origin": "https://example.org"}
            ).status_code
            == 403
        )
        assert (
            client.post(url, data=form, headers={"Origin": "null"}).status_code == 403
        )
        bad_token = form.copy()
        bad_token["token"] = "expired"
        assert (
            client.post(url, data=bad_token, headers={"Origin": origin}).status_code
            == 403
        )
        assert listing.headers["Referrer-Policy"] == "same-origin"
        preview = client.post(url, data=form, headers={"Origin": origin})
        assert preview.status_code == 200 and b"After saving" in preview.data
        if group == "accounts":
            assert (
                b'<small class="classification-source">CURRENCY:CAD</small>'
                in preview.data
            )
            assert b"Set on this account" in preview.data
            assert b">Pending investment<" in preview.data
            assert b">pending_investment<" not in preview.data
        save = Inputs(preview).fields
        save["action"] = "save"
        with closing(sqlite3.connect("database.sqlite3")) as db:
            assert not db.execute(
                "SELECT 1 FROM classifications WHERE account_guid=? AND commodity_guid=? AND value='gic'",
                ("a", "") if group == "accounts" else ("", "cad"),
            ).fetchone()
        if group == "accounts":
            assert (
                main(
                    [
                        "account",
                        "classify",
                        "a",
                        "--date",
                        "2024-01-01",
                        "--instrument-type",
                        "bond",
                    ]
                )
                == 0
            )
            assert (
                client.post(url, data=save, headers={"Origin": origin}).status_code
                == 400
            )
            save = Inputs(client.post(url, data=form)).fields
            save["action"] = "save"
        result = client.post(url, data=save, headers={"Origin": origin})
        assert result.status_code == 303
        assert b"Saved changes" in client.get(result.location, base_url=url).data
    assert main(["account", "classify", "b", "--date", "2024-01-01"]) == 0
    output = capsys.readouterr().out
    assert "gic" in output and "pending_investment" in output
    saved_page = client.get(url, query_string={"group": "accounts", "scope": "all"})
    assert b"<td>Pending investment</td>" in saved_page.data
    assert (
        b'Pending investment<small class="classification-source">Assets:Broker</small>'
        in saved_page.data
    )
    assert client.get("http://example.org/").status_code == 400


def test_web_flat_account_sort_filter_and_placeholders(workspace):
    from datetime import date
    from pathlib import Path

    from fot.web_classify import create_app

    with closing(sqlite3.connect("database.sqlite3")) as db, db:
        db.executemany(
            "INSERT INTO gnucash_accounts(guid,parent_guid,name,code,account_type,commodity_guid) VALUES (?,?,?,?,?,'cad')",
            [
                ("x", "a", "Alpha", "10", "BANK"),
                ("y", "a", "Zulu", "2", "BANK"),
                ("i", "r", "Revenue", "", "INCOME"),
                ("e", "r", "Costs", "", "EXPENSE"),
                ("t", "r", "Trades", "", "TRADING"),
                ("eq", "r", "Owners", "", "EQUITY"),
                ("opening", "eq", "Opening balances", "", "BANK"),
                ("h", "i", "Nested", "", "BANK"),
            ],
        )
        db.execute("UPDATE gnucash_accounts SET placeholder=1 WHERE guid='a'")
        db.execute("UPDATE gnucash_accounts SET code='1' WHERE guid='s'")
    assert main(["instrument", "classify", "xeqt", "--asset-class", "equity"]) == 0
    client = create_app(Path.cwd(), date.today()).test_client()
    url = "http://127.0.0.1/?group=accounts"
    page = client.get(url).get_data(as_text=True)
    assert 'aria-label="Select Assets"' not in page
    assert page.index('value="s"') < page.index('value="y"')
    assert page.index('value="y"') < page.index('value="x"') < page.index('value="b"')
    assert 'name="other"' not in page
    legacy_page = client.get(url + "&other=1").get_data(as_text=True)
    for name in ("Revenue", "Costs", "Trades", "Nested", "Owners", "Opening balances"):
        assert name not in page
        assert name not in legacy_page
    filtered = client.get(url + "&q=Shares").get_data(as_text=True)
    assert 'aria-label="Select Assets:Broker"' not in filtered
    assert '<th scope="row">Assets:Broker:Shares</th>' in filtered


def test_explicit_unclassified_instrument_type(workspace, capsys):
    assert main(["instrument", "classify", "cad", "--instrument-type", "cash"]) == 0
    assert main(["account", "classify", "a", "--instrument-type", "unclassified"]) == 0
    assert capsys.readouterr().out.rstrip().endswith("\tunclassified")
    assert main(["account", "classify", "a", "--clear-instrument-type"]) == 0
    assert capsys.readouterr().out.rstrip().endswith("\tcash")
    assert main(["instrument", "classify", "cad", "--instrument-type", "currency"]) == 1


def test_asset_class_history_and_fixed_values(workspace, capsys):
    with closing(sqlite3.connect("database.sqlite3")) as db, db:
        db.execute(
            "INSERT INTO classifications VALUES ('asset-class','','xeqt','2024-01-01','multi-asset')"
        )
    assert main(["instrument", "classify", "xeqt", "--date", "2024-01-02"]) == 0
    assert "multi-asset" in capsys.readouterr().out
    assert main(["instrument", "classify", "xeqt", "--asset-class", "multi-asset"]) == 1
    assert main(["instrument", "classify", "xeqt", "--asset-class", "multi_asset"]) == 0
    assert main(["account", "classify", "s", "--asset-class", "unclassified"]) == 0
    assert capsys.readouterr().out.splitlines()[-1].split("\t")[-2] == "unclassified"
    assert main(["account", "classify", "s", "--clear-asset-class"]) == 0
    assert capsys.readouterr().out.splitlines()[-1].split("\t")[-2] == "multi_asset"


def test_browse_all_and_search_classifications(workspace):
    from datetime import date
    from pathlib import Path

    from fot.web_classify import create_app

    assert (
        main(
            [
                "instrument",
                "classify",
                "xeqt",
                "--asset-class",
                "multi_asset",
                "--instrument-type",
                "etf",
            ]
        )
        == 0
    )
    client = create_app(Path.cwd(), date.today()).test_client()
    url = "http://127.0.0.1/"
    listing = client.get(url).data
    assert b"Select TSX:XEQT" in listing and b"Select CURRENCY:CAD" in listing
    assert b'name="scope"' not in listing
    for query in ("MULTI-ASSET", "multi_asset", "EtF"):
        result = client.get(url, query_string={"q": query}).data
        assert b"Select TSX:XEQT" in result and b"Select CURRENCY:CAD" not in result
    accounts = client.get(url, query_string={"group": "accounts", "q": "etf"}).data
    assert b"Select Assets:Broker:Shares" in accounts
    assert b'Select Assets:Broker"' not in accounts
