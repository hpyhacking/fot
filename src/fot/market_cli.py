import argparse
import sys
from datetime import date
from fractions import Fraction
from pathlib import Path

from . import classification_cli, market
from .holdings_view import HoldingRow, render_holdings
from .portfolio import format_quantity
from .providers import PROVIDERS
from .table import table
from .valuation import currency_places, reporting_currency, valuations


def day(text: str) -> date:
    result = date.fromisoformat(text)
    if result.isoformat() != text:
        raise argparse.ArgumentTypeError("Expected YYYY-MM-DD.")
    return result


def register(commands) -> None:
    instrument = commands.add_parser(
        "instrument", help="Configure instrument mappings."
    )
    actions = instrument.add_subparsers(dest="action", required=True)
    classification_cli.register(actions, ("asset-class", "instrument-type"), day)
    account = commands.add_parser("account", help="Manage account classifications.")
    account_actions = account.add_subparsers(dest="action", required=True)
    classification_cli.register(
        account_actions,
        ("asset-class", "instrument-type", "purpose", "liquidity-type"),
        day,
    )
    account_actions.add_parser("list", help="List synced account paths.")
    actions.add_parser("pending", help="List securities missing a provider mapping.")
    actions.add_parser("list", help="List configured and pending instruments.")
    config = actions.add_parser(
        "config", help="Map a GnuCash listing or GUID to a provider symbol."
    )
    config.add_argument("selector")
    config.add_argument("--source", required=True, choices=PROVIDERS)
    config.add_argument("--symbol", required=True)
    config.add_argument(
        "--currency", required=True, help="Provider quote currency, e.g. CAD."
    )
    config.add_argument(
        "--watch", action="store_true", help="Track an instrument before purchase."
    )
    config.add_argument(
        "--auto-update", action=argparse.BooleanOptionalAction, default=True
    )

    group = commands.add_parser("market", help="Fetch and query daily observations.")
    actions = group.add_subparsers(dest="action", required=True)
    fx = actions.add_parser(
        "fx-config", help="Track a daily rate in quote currency per unit of base."
    )
    fx.add_argument("selector", metavar="BASE/QUOTE")
    fx.add_argument("--source", choices=PROVIDERS, default="valet")
    fx.add_argument(
        "--auto-update", action=argparse.BooleanOptionalAction, default=True
    )
    actions.add_parser("status", help="Show local observation history.")
    update = actions.add_parser("update", help="Fetch new prices and FX rates.")
    update.add_argument("selector", nargs="?")
    backfill = actions.add_parser(
        "backfill", help="Fetch an inclusive date range for one mapping."
    )
    backfill.add_argument("selector")
    backfill.add_argument("--from", dest="start", type=day, required=True)
    backfill.add_argument("--to", dest="end", type=day, default=date.today())
    price = actions.add_parser("price", help="Query a saved security price or FX rate.")
    price.add_argument(
        "selector",
        nargs="?",
        help="Show one mapping (default: all configured mappings).",
    )
    price.add_argument("--date", type=day, default=date.today())


def pending_mappings(db) -> str:
    rows = [[label, guid, name or ""] for guid, label, name in market.pending(db)]
    return table(["Pending security", "GUID", "Name"], rows)


def run(args, directory: Path) -> int:
    write = args.action in {"config", "fx-config", "update", "backfill"}
    with market.connection(directory, write=write) as db:
        if args.action in {"config", "fx-config"}:
            fx = args.action == "fx-config"
            with db:
                db.execute("BEGIN IMMEDIATE")
                ident = market.configure(
                    db,
                    args.selector,
                    args.source,
                    getattr(args, "symbol", ""),
                    getattr(args, "currency", ""),
                    args.auto_update,
                    fx=fx,
                    watch=getattr(args, "watch", False),
                )
            print(f"Configured {args.selector} (ID {ident}) with {args.source}.")
        elif args.action in {"list", "status"}:
            configured = []
            for row in market.settings(db):
                storage, _ = market.storage(row)
                first, last = db.execute(
                    f"SELECT MIN(observed_on), MAX(observed_on) FROM {storage} WHERE instrument_id=?",
                    (row["instrument_id"],),
                ).fetchone()
                state = (
                    "archived"
                    if not row["active"]
                    else "on"
                    if row["auto_update"]
                    else "off"
                )
                configured.append(
                    [
                        str(row["instrument_id"]),
                        row["label"],
                        row["source"],
                        row["symbol"],
                        row["currency"],
                        state,
                        first or "-",
                        last or "-",
                    ]
                )
            print(
                table(
                    [
                        "ID",
                        "Instrument",
                        "Provider",
                        "Symbol",
                        "Currency",
                        "Updates",
                        "First",
                        "Last",
                    ],
                    configured,
                    numeric=(0,),
                )
            )
            if sys.stdout.isatty():
                print()
            print(pending_mappings(db))
        elif args.action == "pending":
            print(pending_mappings(db))
        elif args.action == "price":
            db.execute("BEGIN")
            rows = (
                market.settings(db)
                if args.selector is None
                else [market.resolve(db, args.selector)]
            )
            if not rows:
                print("No configured instruments or FX pairs.")
                return 0
            prices = []
            for row in rows:
                record = market.lookup(db, row, args.date)
                if record is None:
                    if args.selector is not None:
                        raise ValueError(
                            f"No observation for {args.selector} on or before {args.date}."
                        )
                    record = (
                        "-",
                        "MISSING",
                        row["currency"],
                        row["source"],
                        row["symbol"],
                    )
                prices.append([row["label"], *record])
            print(
                table(
                    [
                        "Instrument",
                        "Date",
                        "Price or rate",
                        "Currency",
                        "Provider",
                        "Symbol",
                    ],
                    prices,
                    numeric=(2,),
                )
            )
        else:
            if args.selector:
                targets = [market.resolve(db, args.selector)]
            else:
                targets = [
                    r for r in market.settings(db) if r["active"] and r["auto_update"]
                ]
            if not targets:
                print("No active mappings enabled for updates.")
            updated = []
            failed = False
            for row in targets:
                try:
                    count = market.refresh(
                        db,
                        row,
                        getattr(args, "end", date.today()),
                        getattr(args, "start", None),
                        directory=directory,
                    )
                    if sys.stdout.isatty():
                        updated.append([row["label"], str(count)])
                    else:
                        print(f"{row['label']}: {count} observations")
                except (OSError, ValueError) as exc:
                    failed = True
                    print(f"fot: {row['label']}: {exc}", file=sys.stderr)
            if updated:
                print(table(["Instrument", "Observations"], updated, numeric=(1,)))
            return int(failed)
    return 0


def holdings(
    directory: Path, cutoff: date, account: str | None, *, details: bool = False
) -> str:
    base = reporting_currency(directory)
    rows = []
    with market.connection(directory) as db:
        db.execute("BEGIN")
        places = currency_places(db)
        total = Fraction(0)
        missing = 0
        grouping = "," if sys.stdout.isatty() else ""
        base_format = f"{grouping}.{places.get(base, 2)}f"
        for item in valuations(db, cutoff, base, account):
            holding = item.balance
            currency = item.currency or "-"
            close = (
                item.price["value"]
                if item.price
                else ("MISSING" if item.native is None else "-")
            )
            native = (
                "-"
                if item.native is None
                else format(item.native, f"{grouping}.{places.get(currency, 2)}f")
            )
            if item.converted is None:
                missing += 1
                value = "MISSING"
            else:
                total += item.converted
                value = format(item.converted, base_format)
            rate = "-"
            if item.native is not None:
                rate = (
                    item.fx["value"]
                    if item.fx
                    else ("MISSING" if item.missing_fx else "1")
                )
            rows.append(
                HoldingRow(
                    holding.path,
                    format_quantity(holding.quantity),
                    holding.unit,
                    close,
                    item.price["observed_on"] if item.price else "-",
                    native,
                    currency,
                    rate,
                    item.fx["observed_on"]
                    if item.fx and item.native is not None
                    else "-",
                    value,
                )
            )
    result = (
        f"INCOMPLETE (missing valuations: {missing})"
        if missing
        else format(total, base_format)
    )
    return render_holdings(rows, base, cutoff, result, details)
