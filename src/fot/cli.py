import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fot")
    parser.add_argument("--debug", action="store_true", help="Show error tracebacks.")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Create a new FOT workspace.")
    init.add_argument("name", help="Name of the new directory.")
    commands.add_parser(
        "migrate", help="Upgrade database.sqlite3 in the current directory."
    )
    gnucash = commands.add_parser("gnucash", help="Work with GnuCash.")
    actions = gnucash.add_subparsers(dest="action", required=True)
    actions.add_parser("open", help="Open GnuCash with the configured book on macOS.")
    actions.add_parser("sync", help="Import the configured GnuCash book.")
    portfolio = commands.add_parser("portfolio", help="Portfolio reports.")
    reports = portfolio.add_subparsers(dest="action", required=True)
    report = reports.add_parser("balance", help="Show native-unit account balances.")
    report.add_argument(
        "--date", metavar="YYYY-MM-DD", help="Inclusive posting date (default: today)."
    )
    report.add_argument(
        "--account", metavar="PATH", help="Include this account and its descendants."
    )
    from . import market_cli

    holdings = reports.add_parser(
        "holdings", help="Value holdings in the configured reporting currency."
    )
    holdings.add_argument("--date", type=market_cli.day, default=date.today())
    holdings.add_argument("--account")
    holdings.add_argument(
        "--details",
        action="store_true",
        help="Show prices, FX rates and observation dates.",
    )
    market_cli.register(commands)
    args = parser.parse_args(argv)

    from .gnucash import open_gnucash
    from .workspace import initialize, migrate

    try:
        if args.command == "init":
            print(f"Initialized {initialize(args.name)}")
        elif args.command in {"market", "instrument"}:
            return market_cli.run(args, Path.cwd())
        elif args.command == "portfolio" and args.action == "holdings":
            print(
                market_cli.holdings(
                    Path.cwd(), args.date, args.account, details=args.details
                )
            )
        elif args.command == "portfolio":
            from .portfolio import balance, format_balances

            cutoff = (
                date.today() if args.date is None else date.fromisoformat(args.date)
            )
            if args.date is not None and cutoff.isoformat() != args.date:
                raise ValueError("Expected --date YYYY-MM-DD.")
            print(format_balances(balance(Path.cwd(), cutoff, args.account), cutoff))
        elif args.command == "gnucash" and args.action == "sync":
            from .sync import sync

            for table, count in sync(Path.cwd()).items():
                print(f"{table}: {count}")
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
