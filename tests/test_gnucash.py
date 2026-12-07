from unittest.mock import patch

from fot.cli import main


def test_open_workspace_book(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["init", "family"]) == 0
    monkeypatch.chdir(tmp_path / "family")
    book = tmp_path / "family" / "book.gnucash"
    monkeypatch.setattr("fot.gnucash.sys.platform", "darwin")
    with patch("fot.gnucash.subprocess.run") as launch:
        launch.return_value.returncode = 0
        assert main(["gnucash", "open"]) == 1
        assert str(book) in capsys.readouterr().err
        launch.assert_not_called()
        book = tmp_path / "My books" / "家庭.gnucash"
        book.parent.mkdir()
        book.touch()
        config = tmp_path / "family" / "config.toml"
        config.write_text('[gnucash]\nbook = "../My books/家庭.gnucash"')
        assert main(["gnucash", "open"]) == 0
        launch.assert_called_once_with(
            ["/usr/bin/open", "-n", "-a", "GnuCash", "--args", str(book)], check=False
        )
        config.write_text('[reporting]\nbase_currency = "CAD"')
        assert main(["gnucash", "open"]) == 0
        launch.assert_called_with(["/usr/bin/open", "-a", "GnuCash"], check=False)
