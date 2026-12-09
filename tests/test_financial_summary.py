from datetime import date, datetime
from fractions import Fraction

import pytest

from fot import classification, market
from fot.cli import main
from fot.financial_summary import Amount, rounded_groups
from fot.trading_calendar import stale_price
from fot.workspace import initialize


@pytest.fixture
def family_book(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = initialize("family")
    monkeypatch.chdir(directory)
    config = directory / "config.toml"
    config.write_text(
        config.read_text().replace(
            'base_currency = "CAD"',
            'base_currency = "USD"\nexclude_accounts = ["Personal"]',
        )
    )
    with market.connection(directory, write=True) as db, db:
        db.executescript("""
            INSERT INTO fot_sync_logs VALUES
                (1,'start','2025-04-20T01:02:03.456789+00:00','success',NULL),
                (2,'start','later failure','failed','failed');
            INSERT INTO gnucash_commodities(guid,namespace,mnemonic,fraction) VALUES
                ('usd','CURRENCY','USD',100),('cad','CURRENCY','CAD',100),('etf','TSX','REIT',100);
            INSERT INTO gnucash_accounts(guid,parent_guid,name,commodity_guid,account_type) VALUES
                ('a',NULL,'Savings','usd','BANK'),('g','a','Certificate','cad','ASSET'),
                ('s','a','Units','etf','STOCK'),('l',NULL,'Visa','usd','CREDIT'),
                ('p',NULL,'Personal','cad','ASSET'),('h','p','House','cad','ASSET');
            INSERT INTO gnucash_transactions(guid,post_date,currency_guid) VALUES ('t','2025-04-17','usd');
            INSERT INTO gnucash_splits(guid,tx_guid,account_guid,quantity_num,quantity_denom,value_num,value_denom)
                VALUES ('1','t','a',10,1,10,1),('2','t','g',100,1,75,1),('3','t','s',2,1,3,1),
                       ('4','t','l',-50,1,-50,1),('5','t','h',100000,1,100000,1);
        """)
        price = market.configure(db, "etf", "eodhd", "REIT.TO", "CAD", True)
        fx = market.configure(db, "CAD/USD", "eodhd", "", "USD", True, fx=True)
        db.execute(
            "INSERT INTO market_prices(instrument_id, observed_on, close, currency, source, symbol, fetched_at) VALUES (?, '2025-04-17', '10','CAD','eodhd','REIT.TO','now')",
            (price,),
        )
        db.execute(
            "INSERT INTO fx_rates(instrument_id, observed_on, rate, currency, source, symbol, fetched_at) VALUES (?, '2025-04-17', '0.75','USD','eodhd','CADUSD.FOREX','now')",
            (fx,),
        )
        day = date(2025, 1, 1)
        classification.account_classes(db, "a", None, day, {"purpose": "investment"})
        classification.account_classes(
            db,
            "g",
            None,
            day,
            {
                "instrument-type": "gic",
                "asset-class": "fixed_income",
                "purpose": "pending_investment",
            },
        )
        classification.instrument_classes(
            db, "etf", day, {"instrument-type": "etf", "asset-class": "real_estate"}
        )

    return directory


def test_financial_summary(family_book, capsys):
    directory = family_book

    def report(day):
        assert main(["reports", "financial-asset-summary", "--date", day]) == 0
        return capsys.readouterr().out

    empty = report("2025-04-16")
    assert "Invested Ratio\tN/A" in empty and "Pending Ratio\tN/A" in empty
    page = report("2025-04-20")
    for line in (
        "Status\tComplete",
        "Last Synced At\t"
        + datetime.fromisoformat("2025-04-20T01:02:03+00:00")
        .astimezone()
        .isoformat(sep=" ", timespec="seconds"),
        "Base Currency\tUSD",
        "Total Financial Assets\t100.00",
        "Total Liabilities\t50.00",
        "Net Financial Assets\t50.00",
        "Investment\t25.00\t25.00%",
        "Pending Investment\t75.00\t75.00%",
        "Unallocated\t0.00\t0.00%",
        "Fixed Income\t75.00\t75.00%",
        "Real Estate\t15.00\t15.00%",
        "Unclassified\t10.00\t10.00%",
        "Investable Assets (USD)\t100.00",
        "Pending Ratio\t75.00%",
        "Invested Ratio\t25.00%",
        "Stale Prices\t0",
        "Unclassified Assets\t1",
        "Unallocated Assets\t0",
    ):
        assert line in page.splitlines()
    assert "Data Quality Sources" not in empty
    assert (
        "Savings" not in page.split("Data Quality Sources")[0] and "House" not in page
    )
    assert (
        "Unclassified Assets\tSavings\tUSD\tAsset Class: not set, Instrument Type: not set"
        in page
    )
    stale = report("2025-04-21")
    assert "Stale Prices\t1" in stale
    assert (
        "Stale Prices\tSavings:Units\tTSX:REIT\teodhd REIT.TO, last close 2025-04-17"
        in stale
    )

    with market.connection(directory, write=True) as db, db:
        db.execute("UPDATE market_prices SET observed_on='2025-05-01'")
        db.execute("UPDATE fx_rates SET observed_on='2025-05-01'")
        classification.account_classes(
            db, "a", None, date(2025, 4, 20), {"purpose": "unallocated"}
        )
    page = report("2025-04-20")
    for line in (
        "Status\tIncomplete",
        "Total Financial Assets\tINCOMPLETE",
        "Net Financial Assets\tINCOMPLETE",
        "Total Liabilities\t50.00",
        "Missing Prices\t1",
        "Missing Prices\tSavings:Units\tTSX:REIT\tNo price through 2025-04-20",
        "Missing FX Rates\tSavings:Certificate\tCAD\tNo CAD/USD rate through 2025-04-20",
        "Unallocated Assets\tSavings\tUSD\tInvestment Purpose: unallocated",
        "Missing FX Rates\t2",
        "Unallocated Assets\t2",
        "Invested Ratio\tN/A",
        "Fixed Income\tINCOMPLETE\tN/A",
    ):
        assert line in page.splitlines()


def test_rounding_and_market_sessions():
    groups = {name: Amount(Fraction("1.005")) for name in ("investment", "reserve")}
    amounts = rounded_groups(groups, 2)
    assert sum(amounts.values()) == Fraction("2.01")
    assert not stale_price("2026-12-24", date(2026, 12, 28), "XEQT.TO", "etf")
    assert stale_price("2026-12-24", date(2026, 12, 25), "BTC-USD.CC", "crypto")


def test_allocation_scopes_and_cross_tab(family_book, capsys):
    def report(*options, cutoff="2025-04-20"):
        assert main(["reports", "asset-allocation", "--date", cutoff, *options]) == 0
        return capsys.readouterr().out.split("\n\n")

    with market.connection(family_book, write=True) as db, db:
        classification.account_classes(
            db, "a", None, date(2025, 4, 20), {"purpose": "reserve"}
        )
        classification.account_classes(
            db, "s", None, date(2025, 4, 20), {"purpose": "investment"}
        )
        db.execute("UPDATE gnucash_splits SET quantity_num=1000 WHERE guid='1'")
    info, all_assets, matrix = report()
    assert "Report Name\tAsset Allocation Report" in info.splitlines()
    assert "Report Currency\tUSD" in info and "Allocation Scope\tAll Assets" in info
    assert "Total\t1,090.00\t100.00%" in all_assets
    assert "Fixed Income\t75.00\t6.88%" in all_assets
    assert "Unclassified\t1,000.00\t0.00\t0.00\t0.00\t1,000.00" in matrix
    assert "Total\t1,000.00\t75.00\t15.00\t0.00\t1,090.00" in matrix
    _, investable, cross = report("--scope", "investable")
    assert matrix == cross and "Total\t90.00\t100.00%" in investable
    assert "Fixed Income\t75.00\t83.33%" in investable
    _, invested, cross = report("--scope", "invested")
    assert matrix == cross and "Real Estate\t15.00\t100.00%" in invested
    assert "Total\t0.00\tN/A" in report(cutoff="2025-04-16")[1]

    with market.connection(family_book, write=True) as db, db:
        db.execute("DELETE FROM market_prices")
        classification.account_classes(
            db, "s", None, date(2025, 4, 20), {"purpose": "unallocated"}
        )
    info, investable, matrix = report("--scope", "investable")
    assert "Status\tIncomplete" in info and "Total\t75.00\t100.00%" in investable
    assert "Real Estate\t0.00\t0.00\t0.00\tINCOMPLETE\tINCOMPLETE" in matrix
    assert "Total\tINCOMPLETE\tN/A" in report()[1]


def test_consolidated_holdings(family_book, capsys):
    with market.connection(family_book, write=True) as db, db:
        db.executescript("""
            UPDATE gnucash_commodities SET fullname='Property ETF' WHERE guid='etf';
            INSERT INTO gnucash_accounts(guid,name,account_type,commodity_guid) VALUES
                ('s2','Second broker','STOCK','etf'),('g2','Second contract','ASSET','cad'),
                ('cash2','Second bank','BANK','usd');
            INSERT INTO gnucash_splits(guid,tx_guid,account_guid,quantity_num,quantity_denom,value_num,value_denom)
                VALUES ('6','t','s2',1,2,1,1),('7','t','g2',80,1,1,1),('8','t','cash2',1000,1,1,1);
        """)
        classification.account_classes(
            db,
            "g2",
            None,
            date(2025, 1, 1),
            {"instrument-type": "gic", "asset-class": "fixed_income"},
        )

    def report(*args):
        assert (
            main(["reports", "consolidated-holdings", "--date", "2025-04-20", *args])
            == 0
        )
        return capsys.readouterr().out

    page = report("--details")
    assert "Report Name\tConsolidated Holdings Report" in page
    assert "Property ETF\tREIT\tETF\tCAD\t2.5\t10\t18.75" in page
    assert "Property ETF\tetf\tSecond broker\t0.5\t3.75" in page
    assert "Property ETF\tetf\tSavings:Units\t2\t15.00" in page
    assert "Savings:Certificate\tCAD\tGIC\tCAD\t100\t—\t75.00" in page
    assert "Second contract\tCAD\tGIC\tCAD\t80\t—\t60.00" in page
    assert "USD\tUSD\tUnclassified\tUSD\t1010\t—\t1,010.00" in page
    assert "Total\t1,163.75\t100.00%" in page
    assert "Visa" not in page and "House" not in page
    assert "Total\t25.00\t100.00%" in report("--scope", "invested")
    assert "Total\t100.00\t100.00%" in report("--scope", "investable")
    with market.connection(family_book, write=True) as db, db:
        db.execute("DELETE FROM market_prices")
    page = report()
    assert "Status\tIncomplete" in page and "Total\tINCOMPLETE\tN/A" in page
    assert "Property ETF\tREIT\tETF\tCAD\t2.5\tMISSING\tINCOMPLETE\tN/A" in page


def test_investment_purpose_report(family_book, capsys):
    with market.connection(family_book, write=True) as db, db:
        db.executescript("""
            INSERT INTO gnucash_accounts(guid,name,account_type,commodity_guid) VALUES
                ('b2','Second broker','STOCK','etf'),('b3','Third broker','STOCK','etf');
            INSERT INTO gnucash_splits(guid,tx_guid,account_guid,quantity_num,quantity_denom,value_num,value_denom)
                VALUES ('6','t','b2',2,1,1,1),('7','t','b3',4,1,1,1);
        """)
        classification.account_classes(
            db, "b2", None, date(2025, 4, 20), {"purpose": "investment"}
        )

    def report(*options):
        assert (
            main(["reports", "investment-purpose", "--date", "2025-04-20", *options])
            == 0
        )
        return capsys.readouterr().out.split("\n\n")

    sections = report("--details")
    assert "Report Name\tInvestment Purpose Report" in sections[0]
    assert "Report Currency\tUSD" in sections[0]
    assert "Investment\t40.00\t27.59%" in sections[1]
    assert "Total\t145.00\t100.00%" in sections[1]

    def section(title):
        return next(s for s in sections if s.splitlines()[0] == title)

    invested = section("Holdings by Purpose — Investment")
    assert "REIT\tREIT\tReal Estate\tETF\t30.00\t75.00%" in invested
    assert invested.index("REIT\t") < invested.index("USD\tUSD")
    assert "Subtotal\t\t\t\t40.00\t100.00%" in invested
    assert "REIT\tREIT\tReal Estate\tETF\t30.00\t100.00%" in section(
        "Holdings by Purpose — Unallocated"
    )
    detail = section("Investment — Account Details")
    assert (
        "Savings:Units" in detail
        and "Second broker" in detail
        and "Third broker" not in detail
    )
    assert section("Holdings by Purpose — Spending Reserve").endswith("0.00\tN/A")

    with market.connection(family_book, write=True) as db, db:
        db.execute("DELETE FROM market_prices")
    sections = report()
    assert "Status\tIncomplete" in sections[0]
    assert "Investment\tINCOMPLETE\tN/A" in sections[1]
    assert "Pending Investment\t75.00\tN/A" in sections[1]
    assert section("Holdings by Purpose — Pending Investment").endswith(
        "75.00\t100.00%"
    )


def test_liquidity_report(family_book, capsys):
    day = date(2025, 4, 20)
    with market.connection(family_book, write=True) as db, db:
        classification.account_classes(
            db,
            "a",
            None,
            day,
            {"liquidity-type": "immediate", "purpose": "pending_investment"},
        )
        classification.account_classes(
            db,
            "g",
            None,
            day,
            {"liquidity-type": "locked", "maturity-date": "2025-04-19"},
        )
        classification.account_classes(
            db,
            "s",
            None,
            day,
            {
                "liquidity-type": "marketable",
                "instrument-type": "bond",
                "maturity-date": "2027-01-01",
            },
        )
        for guid, liquidity, purpose, maturity in (
            ("b2", "marketable", "pending_investment", "2027-01-01"),
            ("b3", "marketable", "pending_investment", "2028-01-01"),
            ("b4", "marketable", "investment", "2027-01-01"),
            ("b5", "redeemable", "pending_investment", "2027-01-01"),
            ("b6", "illiquid", "pending_investment", "2027-01-01"),
            ("b7", None, "pending_investment", "2027-01-01"),
        ):
            db.execute(
                "INSERT INTO gnucash_accounts(guid,name,account_type,commodity_guid) VALUES (?,?,'STOCK','etf')",
                (guid, guid),
            )
            db.execute(
                "INSERT INTO gnucash_splits(guid,tx_guid,account_guid,quantity_num,quantity_denom,value_num,value_denom) VALUES (?,'t',?,2,1,1,1)",
                (guid, guid),
            )
            changes = {
                "instrument-type": "bond",
                "purpose": purpose,
                "maturity-date": maturity,
            }
            if liquidity:
                changes["liquidity-type"] = liquidity
            classification.account_classes(db, guid, None, day, changes)

    def report(cutoff):
        assert (
            main(["reports", "liquidity-profile", "--date", cutoff, "--details"]) == 0
        )
        return capsys.readouterr().out

    page = report(day.isoformat())
    for row in (
        "Status\tComplete",
        "Report Currency\tUSD",
        "Total\t190.00\t100.00%",
        "Marketable\t60.00\t31.58%",
        "Marketable\t0.00\t45.00\t15.00\t0.00\t60.00",
        "Total Pending Investment\t175.00",
        "Potential Deployable Capital\t70.00",
        "Unknown Liquidity\t15.00",
        "Locked Capital\t75.00",
        "Illiquid Capital\t15.00",
        "REIT\tREIT\tReal Estate\tBond\tPending Investment\t30.00\t50.00%\t2027-01-01",
        "REIT\tREIT\tReal Estate\tBond\tPending Investment\t15.00\t25.00%\t2028-01-01",
        "REIT\tREIT\tReal Estate\tBond\tInvestment\t15.00\t25.00%\t2027-01-01",
    ):
        assert row in page.splitlines()
    assert (
        "Visa" not in page
        and "House" not in page
        and "Marketable — Account Details" in page
    )
    assert "Unknown\t190.00\t100.00%" in report("2025-04-19")
    assert "Total\t0.00\tN/A" in report("2025-04-16")
    with market.connection(family_book, write=True) as db, db:
        db.execute("DELETE FROM market_prices")
    page = report(day.isoformat())
    assert (
        "Status\tIncomplete" in page
        and "Potential Deployable Capital\tINCOMPLETE" in page
    )
    assert "Immediate\t10.00\tN/A" in page and "Marketable\tINCOMPLETE\tN/A" in page


def test_locked_holdings_maturity_order(family_book, capsys):
    day = date(2025, 4, 20)
    with market.connection(family_book, write=True) as db, db:
        for account, changes in [
            ("s", {"instrument-type": "bond", "maturity-date": "2026-01-01"}),
            ("g", {"maturity-date": "2027-01-01"}),
            ("a", {}),
        ]:
            classification.account_classes(
                db, account, None, day, {"liquidity-type": "locked", **changes}
            )
    assert main(["reports", "liquidity-profile", "--date", day.isoformat()]) == 0
    section = capsys.readouterr().out.split("Holdings by Liquidity — Locked\n")[1]
    dates = [row.split("\t")[-1] for row in section.splitlines()[1:4]]
    assert dates == ["2026-01-01", "2027-01-01", "—"]
