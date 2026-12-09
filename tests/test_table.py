import sys

from rich.cells import cell_len

from fot.table import table


def test_terminal_alignment_and_narrow_layout(monkeypatch):
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("COLUMNS", "100")
    headers = ["Account", "Value (CAD)"]
    rows = [["投资", "0.01"], ["Cash", "123456789.00"]]
    total = ("Total (CAD)", "123456789.01")
    report = table(headers, rows, numeric=(1,), total=total)
    assert "──" in report and "ACCOUNT" in report and "VALUE (CAD)" in report
    assert "投资" in report and "123456789.01" in report
    monkeypatch.setenv("COLUMNS", "20")
    report = table(headers, rows, numeric=(1,), total=total)
    assert "──" in report and "│" not in report and "╭" not in report
    assert "投资" in report


def test_holdings_terminal_paths_and_details(monkeypatch):
    from datetime import date

    from fot.holdings_view import HoldingRow, render_holdings

    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("COLUMNS", "80")
    monkeypatch.setenv("NO_COLOR", "1")
    rows = [
        HoldingRow(
            "投资:Broker:BTC",
            "0.01234567",
            "BTC",
            "90000",
            "2026-12-04",
            "1111.11",
            "USD",
            "1.32",
            "2026-12-04",
            "1466.67",
        ),
        HoldingRow("Cash", "10", "CAD", "-", "-", "10.00", "CAD", "1", "-", "10.00"),
    ]
    report = render_holdings(rows, "CAD", date(2026, 12, 7), "1476.67", False)
    assert "──" in report and "投资" in report and "Broker:BTC" in report
    assert "—" in report and "0 .01234567" in report and "1476.67" in report
    btc = next(line for line in report.splitlines() if "Broker:BTC" in line)
    cash = next(line for line in report.splitlines() if "Cash" in line)
    assert cell_len(btc.split("0 .01234567")[0]) == cell_len(cash.split("10")[0]) + 1
    assert "Valuation details" not in report
    detailed = render_holdings(rows, "CAD", date(2026, 12, 7), "1476.67", True)
    assert "HOLDINGS BY ACCOUNT" in detailed
    assert detailed.count("ACCOUNT") == 3
    assert "TOP-LEVEL ACCOUNT" not in detailed
    assert "UNIT" in report and "QUANTITY" in report
    assert "Valuation details" in detailed and "2026-12-04" in detailed


def test_section_title_spans_table_and_aligns_with_first_column():
    from rich.console import Console

    from fot.table import render_table, result_table

    for width in (24, 80):
        _, grid = result_table()
        grid.add_column("FIELD")
        grid.add_column("VALUE")
        grid.add_row("Report Name", "Financial Asset Summary")
        rendered = render_table(
            Console(width=width, force_terminal=False), grid, "Report Information"
        )
        lines = rendered.splitlines()
        assert lines[0].strip() == lines[2].strip() == lines[-1].strip()
        assert lines[1].index("Report Information") == lines[3].index("FIELD")
        assert all(cell_len(line) <= width for line in lines)


def test_report_information_has_two_title_rows_and_no_column_headings(monkeypatch):
    from fot.table import report_information

    for terminal in (True, False):
        monkeypatch.setattr(sys.stdout, "isatty", lambda terminal=terminal: terminal)
        monkeypatch.setenv("NO_COLOR", "1")
        result = report_information(
            "Account Balances", [["Valuation Date", "2026-12-09"]]
        )
        if terminal:
            lines = result.splitlines()
            assert lines[1].strip() == "ACCOUNT BALANCES"
            assert set(lines[2].strip()) == {"─"}
            assert lines[3].strip() == "Report Information"
        content = [line.strip() for line in result.splitlines() if line.strip(" ─")]
        assert content[:2] == ["ACCOUNT BALANCES", "Report Information"]
        assert content[2].startswith("Report Name") and content[3].startswith(
            "Valuation Date"
        )
