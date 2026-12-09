import sys

from fot.cli import main


def test_report_menu_runs_selected_report(monkeypatch, capsys):
    events = []
    answers = iter(["0", "2"])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: next(answers))

    def allocation(directory, cutoff, scope):
        events.append(scope)
        return "Selected report"

    monkeypatch.setattr("fot.allocation.allocation_report", allocation)
    assert main(["reports"]) == 0
    output = capsys.readouterr().out
    assert "Available Reports" in output and "Enter a number" in output
    assert output.split("\x1b[2J\x1b[3J\x1b[H")[1:] == ["Selected report\n"]
    assert events == ["all"]


def test_redirected_report_menu(capsys):
    assert main(["reports"]) == 0
    output = capsys.readouterr().out
    assert output.splitlines()[2:] == [
        "1\tR0\tfinancial-asset-summary",
        "2\tR0\tasset-allocation",
        "3\tR0\tconsolidated-holdings",
        "4\tR0\tinvestment-purpose",
        "5\tR0\tliquidity-profile",
        "6\tR1\taccount-balances",
        "7\tR1\tholdings-by-account",
    ]
    assert "\x1b" not in output
