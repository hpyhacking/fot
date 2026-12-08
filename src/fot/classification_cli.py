import argparse
from datetime import date
from pathlib import Path

from . import classification, market
from .table import table


def label(text: str) -> str:
    if not text.strip():
        raise argparse.ArgumentTypeError("Expected a nonempty classification value.")
    return text.strip()


def register(actions, dimensions, date_parser) -> None:
    parser = actions.add_parser(
        "classify", help="Set or inspect effective classifications."
    )
    parser.add_argument(
        "selector", help="Commodity symbol, full account path, or GnuCash GUID."
    )
    parser.add_argument(
        "--date",
        type=date_parser,
        default=date.today(),
        help="Effective or lookup date (default: today).",
    )
    for dimension in dimensions:
        dest = dimension.replace("-", "_")
        group = parser.add_mutually_exclusive_group()
        group.add_argument(
            f"--{dimension}",
            type=label,
            default=argparse.SUPPRESS,
            help=", ".join(classification.FIXED_OPTIONS[dimension])
            if dimension in classification.FIXED_OPTIONS
            else None,
        )
        group.add_argument(
            f"--clear-{dimension}",
            dest=dest,
            action="store_const",
            const=None,
            default=argparse.SUPPRESS,
        )
    if "purpose" in dimensions:
        parser.add_argument(
            "--instrument", help="Scope the purpose to this account and commodity."
        )


def run(args, directory: Path) -> int:
    changes = {
        dim: getattr(args, dim.replace("-", "_"))
        for dim in classification.FIXED_OPTIONS
        if hasattr(args, dim.replace("-", "_"))
    }
    with market.connection(directory, write=bool(changes)) as db, db:
        db.execute("BEGIN IMMEDIATE" if changes else "BEGIN")
        if not db.execute(
            "SELECT 1 FROM sqlite_schema WHERE name='classifications'"
        ).fetchone():
            raise ValueError("Run fot migrate before using classifications.")
        if args.command == "instrument":
            headers = ["Instrument", "Asset class", "Instrument type"]
            rows = classification.instrument_classes(
                db, args.selector, args.date, changes
            )
        else:
            if (
                any(dim in changes for dim in ("asset-class", "instrument-type"))
                and not db.execute(
                    "SELECT 1 FROM _sqlite_migrations WHERE migration_set='fot' AND name='007_account_overrides'"
                ).fetchone()
            ):
                raise ValueError("Run fot migrate before setting account overrides.")
            if (
                "liquidity-type" in changes
                and not db.execute(
                    "SELECT 1 FROM _sqlite_migrations WHERE migration_set='fot' AND name='008_account_liquidity'"
                ).fetchone()
            ):
                raise ValueError("Run fot migrate before setting liquidity type.")
            headers = [
                "Account",
                "Instrument",
                "Purpose",
                "Source",
                "Asset class",
                "Instrument type",
                "Liquidity type",
            ]
            rows = classification.account_classes(
                db, args.selector, args.instrument, args.date, changes
            )
    print(table(headers, rows))
    return 0
