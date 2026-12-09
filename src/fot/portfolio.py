import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime
from fractions import Fraction
from pathlib import Path

from .migrations import APPLICATION_ID
from .table import report_information, table
from .workspace import DATABASE_NAME

ASSETS = {"ASSET", "BANK", "CASH", "STOCK", "MUTUAL", "RECEIVABLE", "CURRENCY"}
LIABILITIES = {"LIABILITY", "CREDIT", "PAYABLE"}


@dataclass(frozen=True)
class Balance:
    guid: str
    path: str
    kind: str
    unit: str
    commodity_guid: str
    quantity: Fraction
    placeholder: bool


def _posting_day(value: str | None) -> date:
    try:
        if value and len(value) == 14 and value.isdigit():
            return datetime.strptime(value, "%Y%m%d%H%M%S").date()
        return datetime.fromisoformat(value or "").date()
    except ValueError as exc:
        raise ValueError(
            "A selected transaction has a missing or invalid posting date."
        ) from exc


def balance(directory: Path, cutoff: date, account: str | None = None) -> list[Balance]:
    path = (directory / DATABASE_NAME).resolve()
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
            raise ValueError("Expected a FOT database.")
        return account_balances(db, cutoff, account)


def account_hierarchy(db: sqlite3.Connection) -> tuple[dict, dict]:
    accounts = {
        row[0]: row[1:]
        for row in db.execute("""
        SELECT a.guid, a.parent_guid, a.name, a.account_type, a.commodity_guid,
               c.namespace, c.mnemonic, a.placeholder
        FROM gnucash_accounts a LEFT JOIN gnucash_commodities c ON a.commodity_guid=c.guid
    """)
    }
    paths = {}
    for guid in accounts:
        parts = []
        seen = set()
        node = guid
        while node is not None:
            if node in seen or node not in accounts:
                raise ValueError("Invalid GnuCash account hierarchy.")
            seen.add(node)
            parent, name, kind, _, namespace, _, _ = accounts[node]
            if namespace == "template" or (kind == "ROOT" and name == "Template Root"):
                break
            if kind != "ROOT":
                parts.append(name)
            node = parent
        else:
            paths[guid] = tuple(reversed(parts))
    return accounts, paths


def account_balances(
    db: sqlite3.Connection, cutoff: date, account: str | None
) -> list[Balance]:
    if not db.execute(
        "SELECT 1 FROM fot_sync_logs WHERE status='success' LIMIT 1"
    ).fetchone():
        raise ValueError("Run fot gnucash sync before requesting balances.")
    accounts, paths = account_hierarchy(db)
    scope = None
    if account is not None:
        matches = [
            parts for parts in paths.values() if parts and ":".join(parts) == account
        ]
        if len(matches) != 1:
            raise ValueError(f"Unknown or ambiguous account path: {account}")
        scope = matches[0]
    selected = {
        guid
        for guid, parts in paths.items()
        if accounts[guid][2] in ASSETS | LIABILITIES
        and (scope is None or parts[: len(scope)] == scope)
    }
    amounts = defaultdict(Fraction)
    for guid, posted, num, denom in db.execute("""
        SELECT s.account_guid, t.post_date, s.quantity_num, s.quantity_denom
        FROM gnucash_splits s JOIN gnucash_transactions t ON t.guid=s.tx_guid
    """):
        if guid in selected and _posting_day(posted) <= cutoff:
            amounts[guid] += Fraction(num, denom)
    rows = []
    for guid in sorted(selected, key=paths.get):
        _, _, kind, commodity, namespace, mnemonic, placeholder = accounts[guid]
        if commodity is None:
            if guid in amounts:
                raise ValueError(f"Missing commodity for {':'.join(paths[guid])}.")
            continue
        unit = (
            mnemonic
            if namespace in {"CURRENCY", "ISO4217"}
            else f"{namespace}:{mnemonic}"
        )
        rows.append(
            Balance(
                guid,
                ":".join(paths[guid]),
                kind,
                unit,
                commodity,
                amounts[guid],
                bool(placeholder),
            )
        )
    return rows


def format_quantity(amount: Fraction) -> str:
    denominator = amount.denominator
    places = 0
    for factor in (2, 5):
        count = 0
        while denominator % factor == 0:
            count += 1
            denominator //= factor
        places = max(places, count)
    return format(amount, f".{places}f") if denominator == 1 else str(amount)


def format_balances(rows: list[Balance], cutoff: date) -> str:
    body = []
    totals = defaultdict(Fraction)
    for row in rows:
        if not row.placeholder or row.quantity:
            body.append([row.path, row.kind, row.unit, format_quantity(row.quantity)])
        group = "Assets" if row.kind in ASSETS else "Liabilities"
        totals[group, row.unit, row.commodity_guid] += row.quantity
    lines = [
        report_information(
            "Account Balances", [["Valuation Date", cutoff.isoformat()]]
        ),
        "",
        table(
            ["Account", "Type", "Unit", "Balance"],
            body,
            title="Balances",
            numeric=(3,),
            account_paths=True,
        ),
    ]
    if rows:
        subtotals = [
            [group, unit, format_quantity(amount)]
            for (group, unit, _), amount in sorted(totals.items())
        ]
        lines.extend(
            ["", table(["Subtotal", "Unit", "Balance"], subtotals, numeric=(2,))]
        )
    else:
        lines.append("No asset or liability accounts with a unit in this scope.")
    return "\n".join(lines)
