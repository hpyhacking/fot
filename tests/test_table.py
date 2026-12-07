import sys

from fot.table import table


def test_terminal_alignment_and_narrow_layout(monkeypatch):
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("COLUMNS", "100")
    headers = ["Account", "Value (CAD)"]
    rows = [["投资", "0.01"], ["Cash", "123456789.00"]]
    total = ("Total (CAD)", "123456789.01")
    report = table(headers, rows, numeric=(1,), total=total)
    header, _, investment, cash, _, footer = report.splitlines()
    assert header.endswith("Value (CAD)")
    assert len(investment) + 2 == len(cash) == len(footer)
    assert footer.endswith(total[1])

    monkeypatch.setenv("COLUMNS", "20")
    report = table(headers, rows, numeric=(1,), total=total)
    assert "Account: 投资\nValue (CAD): 0.01" in report
    assert report.endswith("Total (CAD)  123456789.01")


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
    assert "│" in report and "投资" in report and "Broker:BTC" in report
    assert "—" in report and "0 .01234567" in report and "1476.67" in report
    quantities = [
        line.split("│")[3]
        for line in report.splitlines()
        if "Broker:BTC" in line or "Cash" in line
    ]
    assert len(quantities) == 2
    assert quantities[0].index("0") == quantities[1].index("10") + 1
    assert quantities[1].rstrip().endswith("10")
    assert "Valuation details" not in report
    detailed = render_holdings(rows, "CAD", date(2026, 12, 7), "1476.67", True)
    assert detailed.count("ACCOUNT") == 2
    assert "TOP-LEVEL ACCOUNT" not in detailed
    assert "UNIT" in report and "QUANTITY" in report
    assert "Valuation details" in detailed and "2026-12-04" in detailed
