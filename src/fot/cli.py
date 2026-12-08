import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path


def choose_report(names: list[str]) -> str | None:
    from .table import table

    choices = {str(number): name for number, name in enumerate(names, start=1)}
    print(
        table(
            ["No.", "Report"],
            list(choices.items()),
            title="Available Reports",
            numeric=(0,),
        )
    )
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return None
    while True:
        try:
            choice = input("Report number (q to quit): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if choice.lower() == "q":
            return None
        if choice in choices:
            # Erase the viewport and saved lines, then return the cursor home.
            print("\x1b[2J\x1b[3J\x1b[H", end="", flush=True)
            return choices[choice]
        print(f"Enter a number from 1 to {len(names)}, or q.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fot")
    parser.add_argument("--debug", action="store_true", help="Show error tracebacks.")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Create a new FOT workspace.")
    init.add_argument("name", help="Name of the new directory.")
    commands.add_parser(
        "migrate", help="Upgrade database.sqlite3 in the current directory."
    )
    workspace_backup = commands.add_parser(
        "backup",
        help="Create a ZIP backup of the FOT database, configuration and GnuCash book.",
    )
    workspace_backup.add_argument(
        "--output-dir",
        type=Path,
        metavar="DIR",
        help="Override backup.directory in config.toml (default: current workspace).",
    )
    gnucash = commands.add_parser("gnucash", help="Work with GnuCash.")
    actions = gnucash.add_subparsers(dest="action", required=True)
    actions.add_parser("open", help="Open GnuCash with the configured book on macOS.")
    actions.add_parser("sync", help="Import the configured GnuCash book.")
    report_group = commands.add_parser("report", help="Portfolio reports.")
    reports = report_group.add_subparsers(dest="action")
    report = reports.add_parser("balance", help="Show native-unit account balances.")
    report.add_argument(
        "--date", metavar="YYYY-MM-DD", help="Inclusive posting date (default: today)."
    )
    report.add_argument(
        "--account", metavar="PATH", help="Include this account and its descendants."
    )
    from . import market_cli

    classify = commands.add_parser(
        "classify", help="Open the local classification editor in a browser."
    )
    classify.add_argument(
        "--date",
        type=market_cli.day,
        default=date.today(),
        help="Effective date (default: today).",
    )

    summary = reports.add_parser(
        "financial-asset-summary",
        help="Summarize household financial assets and liabilities.",
    )
    summary.add_argument("--date", type=market_cli.day, default=date.today())
    from .financial_summary import SCOPES

    allocation = reports.add_parser(
        "allocation", help="Show asset allocation by class and investment purpose."
    )
    allocation.add_argument("--scope", choices=SCOPES, default="all")
    allocation.add_argument("--date", type=market_cli.day, default=date.today())
    purpose = reports.add_parser(
        "investment-purpose",
        help="Show asset values and consolidated holdings by investment purpose.",
    )
    purpose.add_argument("--date", type=market_cli.day, default=date.today())
    purpose.add_argument(
        "--details",
        action="store_true",
        help="Show the accounts contributing to each holding.",
    )
    consolidated = reports.add_parser(
        "consolidated-holdings", help="Combine holdings by asset class and instrument."
    )
    consolidated.add_argument("--date", type=market_cli.day, default=date.today())
    consolidated.add_argument("--scope", choices=SCOPES, default="all")
    consolidated.add_argument(
        "--details",
        action="store_true",
        help="Show the accounts contributing to each holding.",
    )
    holdings = reports.add_parser(
        "holdings-by-accounts",
        help="Value holdings in the configured reporting currency.",
    )
    holdings.add_argument("--date", type=market_cli.day, default=date.today())
    holdings.add_argument("--account")
    holdings.add_argument(
        "--details",
        action="store_true",
        help="Show prices, FX rates and observation dates.",
    )
    liquidity = reports.add_parser(
        "liquidity", help="Show liquidity, pending deployable capital and holdings."
    )
    liquidity.add_argument("--date", type=market_cli.day, default=date.today())
    liquidity.add_argument(
        "--details", action="store_true", help="Show contributing accounts."
    )
    market_cli.register(commands)
    args = parser.parse_args(argv)

    if args.command == "report" and args.action is None:
        name = choose_report(list(reports.choices))
        if name is None:
            return 0
        args.action = name
        args = reports.choices[name].parse_args([], namespace=args)

    from .gnucash import open_gnucash
    from .workspace import initialize, migrate

    try:
        if args.command == "init":
            print(f"Initialized {initialize(args.name)}")
        elif args.command == "backup":
            from .backup import backup_workspace

            print(backup_workspace(Path.cwd(), args.output_dir))
        elif args.command == "classify":
            from .web_classify import run

            return run(Path.cwd(), args.date)
        elif args.command == "account" and args.action == "list":
            from .market import connection
            from .portfolio import account_hierarchy
            from .table import table

            with connection(Path.cwd()) as db:
                _, paths = account_hierarchy(db)
            names = [":".join(path) for path in sorted(paths.values()) if path]
            if sys.stdout.isatty():
                print(
                    table(["Account"], [[name] for name in names], account_paths=True)
                )
            else:
                for name in names:
                    print(name)
        elif args.command in {"instrument", "account"} and args.action == "classify":
            from .classification_cli import run

            return run(args, Path.cwd())
        elif args.command in {"market", "instrument"}:
            return market_cli.run(args, Path.cwd())
        elif args.command == "report" and args.action == "liquidity":
            from .liquidity_report import liquidity_report

            print(liquidity_report(Path.cwd(), args.date, args.details))
        elif args.command == "report" and args.action == "investment-purpose":
            from .purpose_report import investment_purpose_report

            print(investment_purpose_report(Path.cwd(), args.date, args.details))
        elif args.command == "report" and args.action == "consolidated-holdings":
            from .consolidated import consolidated_report

            print(consolidated_report(Path.cwd(), args.date, args.scope, args.details))
        elif args.command == "report" and args.action == "allocation":
            from .allocation import allocation_report

            print(allocation_report(Path.cwd(), args.date, args.scope))
        elif args.command == "report" and args.action == "financial-asset-summary":
            from .financial_summary import financial_summary

            print(financial_summary(Path.cwd(), args.date))
        elif args.command == "report" and args.action == "holdings-by-accounts":
            print(
                market_cli.holdings(
                    Path.cwd(), args.date, args.account, details=args.details
                )
            )
        elif args.command == "report":
            from .portfolio import balance, format_balances

            cutoff = (
                date.today() if args.date is None else date.fromisoformat(args.date)
            )
            if args.date is not None and cutoff.isoformat() != args.date:
                raise ValueError("Expected --date YYYY-MM-DD.")
            print(format_balances(balance(Path.cwd(), cutoff, args.account), cutoff))
        elif args.command == "gnucash" and args.action == "sync":
            from .sync import sync
            from .table import table

            counts = sync(Path.cwd())
            if sys.stdout.isatty():
                print(
                    table(
                        ["Table", "Rows"],
                        [[name, str(n)] for name, n in counts.items()],
                        numeric=(1,),
                    )
                )
            else:
                for name, count in counts.items():
                    print(f"{name}: {count}")
        elif args.command == "gnucash":
            book = open_gnucash(Path.cwd())
            print(
                f"Requested GnuCash book: {book}"
                if book
                else "Requested GnuCash without a configured book."
            )
        else:
            print(f"Database is up to date: {migrate(Path.cwd())}")
    except (OSError, ValueError, sqlite3.Error) as exc:
        if args.debug:
            raise
        print(f"fot: {exc}", file=sys.stderr)
        return 1
    return 0
