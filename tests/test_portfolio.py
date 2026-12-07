import sqlite3
from contextlib import closing

from fot.cli import main


def test_native_balances_and_scope(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init", "family"]) == 0
    monkeypatch.chdir(tmp_path / "family")
    command = ["portfolio", "balance", "--date", "2024-02-29"]
    assert main(command) == 1
    assert "sync" in capsys.readouterr().err
    with closing(sqlite3.connect("database.sqlite3")) as db:
        db.executescript("""
            INSERT INTO fot_sync_logs VALUES (1,'start','end','success',NULL);
            INSERT INTO gnucash_commodities(guid,namespace,mnemonic,fraction) VALUES
              ('cad','CURRENCY','CAD',100), ('ry','TSX','RY',1000);
            INSERT INTO gnucash_accounts(guid,parent_guid,name,account_type,commodity_guid) VALUES
              ('root',NULL,'Root Account','ROOT',NULL),
              ('a','root','Assets','ASSET','cad'), ('b','a','RBC','BANK','cad'),
              ('c','b','Stock','STOCK','ry'), ('l','root','Card','CREDIT','cad'),
              ('e','root','Salary','INCOME','cad');
            INSERT INTO gnucash_transactions(guid,currency_guid,post_date) VALUES
              ('now','cad','20240229235959'), ('later','cad','2024-03-01 00:00:00');
            INSERT INTO gnucash_splits(guid,tx_guid,account_guid,value_num,value_denom,quantity_num,quantity_denom) VALUES
              ('1','now','a',1,1,1,1), ('2','now','b',1,1,9007199254740993,100),
              ('3','now','c',1,1,1,3), ('4','later','b',1,1,90,1),
              ('5','now','e',1,1,2,1), ('6','now','l',1,1,-10,1);
        """)
    assert main(command) == 0
    output = capsys.readouterr().out
    assert "Assets\tCAD\t90071992547410.93" in output
    assert "Liabilities\tCAD\t-10" in output
    assert "Salary" not in output
    assert main(command + ["--account", "Assets:RBC"]) == 0
    output = capsys.readouterr().out
    assert "Assets:RBC:Stock\tSTOCK\tTSX:RY\t1/3" in output
    assert "Assets\tCAD\t90071992547409.93" in output
    assert "Liabilities" not in output
    assert main(command + ["--account", "Assets:R"]) == 1
