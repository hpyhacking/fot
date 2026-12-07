import sqlite3
from contextlib import closing

from fot.cli import main


def test_sync_snapshot(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["init", "family"]) == 0
    monkeypatch.chdir(tmp_path / "family")
    with (
        closing(sqlite3.connect("book.gnucash")) as book,
        closing(sqlite3.connect("database.sqlite3")) as db,
    ):
        book.executescript("""
            CREATE TABLE books(root_account_guid);
            CREATE TABLE commodities(guid, namespace, mnemonic, fullname, cusip, fraction, quote_flag, quote_source, quote_tz);
            CREATE TABLE accounts(guid, name, account_type, commodity_guid, commodity_scu, non_std_scu, parent_guid, code, description, hidden, placeholder);
            CREATE TABLE transactions(guid, currency_guid, num, post_date, enter_date, description);
            CREATE TABLE splits(guid, tx_guid, account_guid, memo, action, reconcile_state, reconcile_date, value_num, value_denom, quantity_num, quantity_denom, lot_guid);
            CREATE TABLE slots(id, obj_guid, name, slot_type, int64_val, string_val, double_val, timespec_val, guid_val, numeric_val_num, numeric_val_denom, gdate_val);
            INSERT INTO slots VALUES (10,'cash','notes',4,NULL,'账户备注',NULL,NULL,NULL,NULL,NULL,NULL),
                (21,'other-object','nested/value',3,NULL,NULL,NULL,NULL,NULL,9007199254740993,100,NULL);
            INSERT INTO books VALUES ('root');
            INSERT INTO commodities VALUES ('cad', 'CURRENCY', 'CAD', 'Canadian dollar', NULL, 100, 1, 'currency', NULL);
            INSERT INTO accounts VALUES ('cash', '现金', 'CASH', 'cad', 100, 0, 'root', '001', 'Cash account', 0, 0),
                ('root', 'Root', 'ROOT', NULL, 0, 0, NULL, NULL, NULL, NULL, 1), ('equity', 'Equity', 'EQUITY', 'cad', 100, 0, 'root', '', '', 0, 0);
            INSERT INTO transactions VALUES ('t', 'cad', '0003', '20240229105900', NULL, 'Opening balance');
            INSERT INTO splits VALUES ('s1','t','cash','memo','buy','y','2024-02-29 11:00:00',9007199254740993,100,9007199254740993,100,NULL),
                ('s2','t','equity','','','n',NULL,-9007199254740993,100,-9007199254740993,100,NULL);
        """)
        db.execute("CREATE TABLE local_settings(value)")
        db.execute("INSERT INTO local_settings VALUES ('keep')")
        db.commit()
        before = (tmp_path / "family/book.gnucash").read_bytes()
        assert main(["gnucash", "sync"]) == 0
        assert main(["gnucash", "sync"]) == 0
        assert (tmp_path / "family/book.gnucash").read_bytes() == before
        assert db.execute("SELECT post_date FROM gnucash_transactions").fetchone() == (
            "20240229105900",
        )
        assert db.execute(
            "SELECT quantity_num, quantity_denom FROM gnucash_splits WHERE guid='s1'"
        ).fetchone() == (9007199254740993, 100)
        for table in ("commodities", "accounts", "transactions", "splits"):
            columns = ", ".join(
                r[1] for r in book.execute(f"PRAGMA table_info({table})")
            )
            assert (
                db.execute(
                    f"SELECT {columns} FROM gnucash_{table} ORDER BY guid"
                ).fetchall()
                == book.execute(
                    f"SELECT {columns} FROM {table} ORDER BY guid"
                ).fetchall()
            )
        assert (
            db.execute("SELECT * FROM gnucash_slots ORDER BY id").fetchall()
            == book.execute("SELECT * FROM slots ORDER BY id").fetchall()
        )
        with book:
            book.execute("DELETE FROM slots")
            book.execute("UPDATE accounts SET parent_guid='missing' WHERE guid='cash'")
        assert main(["gnucash", "sync"]) == 1
        assert db.execute("SELECT count(*) FROM gnucash_slots").fetchone() == (2,)
        assert db.execute(
            "SELECT parent_guid FROM gnucash_accounts WHERE guid='cash'"
        ).fetchone() == ("root",)
        with book:
            book.execute(
                "UPDATE accounts SET parent_guid='root', name='Changed' WHERE guid='cash'"
            )
            book.execute("DELETE FROM splits")
            book.execute("DELETE FROM transactions")
        assert main(["gnucash", "sync"]) == 0
        assert db.execute(
            "SELECT name FROM gnucash_accounts WHERE guid='cash'"
        ).fetchone() == ("Changed",)
        assert db.execute("SELECT count(*) FROM gnucash_splits").fetchone() == (0,)
        assert db.execute(
            "SELECT status FROM fot_sync_logs ORDER BY id"
        ).fetchall() == [("success",), ("success",), ("failed",), ("success",)]
        assert db.execute(
            "SELECT row_count FROM fot_sync_log_tables WHERE table_name='gnucash_splits' ORDER BY sync_id"
        ).fetchall() == [(2,), (2,), (0,)]
        assert db.execute("SELECT count(*) FROM gnucash_slots").fetchone() == (0,)
        assert db.execute(
            "SELECT row_count FROM fot_sync_log_tables WHERE table_name='gnucash_slots' ORDER BY sync_id"
        ).fetchall() == [(2,), (2,), (0,)]
        assert db.execute("SELECT * FROM local_settings").fetchone() == ("keep",)
