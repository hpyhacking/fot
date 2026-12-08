from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from .classification import ASSET_CLASSES, INSTRUMENT_TYPES
from .financial_summary import (
    SCOPES,
    Amount,
    AssetPosition,
    financial_snapshot,
    rounded_groups,
)
from .portfolio import format_quantity
from .table import table


@dataclass
class Holding:
    positions: list[AssetPosition] = field(default_factory=list)
    quantity: Fraction = Fraction()
    amount: Amount = field(default_factory=Amount)

    def add(self, position: AssetPosition):
        self.positions.append(position)
        self.quantity += position.valuation.balance.quantity
        self.amount.add(position.valuation.converted)

    def labels(self, key):
        first = self.positions[0]
        contract = key[0] == "account"
        name = first.valuation.balance.path if contract else first.name
        types = sorted(
            {
                INSTRUMENT_TYPES.get(
                    p.instrument_type, INSTRUMENT_TYPES["unclassified"]
                ).label
                for p in self.positions
            }
        )
        return name, first.symbol, ", ".join(types)


def consolidate(positions):
    holdings = defaultdict(dict)
    for position in positions:
        balance = position.valuation.balance
        # A currency-denominated contract lacks a dedicated security GUID.
        contract = position.currency_unit and position.instrument_type in {
            "gic",
            "bond",
        }
        key = (
            ("account", balance.guid)
            if contract
            else ("commodity", balance.commodity_guid)
        )
        bucket = holdings[position.asset_class]
        if key not in bucket:
            bucket[key] = Holding()
        bucket[key].add(position)

    return holdings


def account_rows(holding, name, identifier, shown, places):
    parts = {
        p.valuation.balance.guid: Amount(p.valuation.converted)
        for p in holding.positions
        if p.valuation.converted is not None
    }
    distributed = (
        rounded_groups(parts, places, shown) if holding.amount.complete else {}
    )
    for p in holding.positions:
        valuation = p.valuation
        balance = valuation.balance
        value = distributed.get(balance.guid, valuation.converted)
        yield (
            [
                name,
                identifier,
                balance.path,
                format_quantity(balance.quantity),
                format(value, f",.{places}f") if value is not None else "INCOMPLETE",
            ]
        )


def consolidated_report(
    directory: Path, cutoff: date, scope: str, details: bool
) -> str:
    snapshot = financial_snapshot(directory, cutoff)
    label, purposes = SCOPES[scope]
    groups, total, subtotals = snapshot.scoped_totals(scope)
    holdings = consolidate(p for p in snapshot.positions if p.purpose in purposes)

    def money(value):
        return format(value, f",.{snapshot.places}f")

    def weight(value):
        return (
            f"{100 * value / total.value:.2f}%"
            if total.complete and total.value
            else "N/A"
        )

    sections = [
        table(
            ["Field", "Value"],
            [
                ["Report Name", "Consolidated Holdings Report"],
                ["Valuation Date", cutoff.isoformat()],
                ["Report Currency", snapshot.base],
                ["Holding Scope", label],
                ["Status", "Complete" if total.complete else "Incomplete"],
            ],
            title="Report Information",
        )
    ]
    value_header = f"Market Value ({snapshot.base})"
    for asset_class, option in ASSET_CLASSES.items():
        visible = {key: h for key, h in holdings[asset_class].items() if h.quantity}
        if not visible:
            continue
        group = groups[asset_class]
        target = subtotals[asset_class] if total.complete else group.value
        amounts = (
            rounded_groups(
                {k: h.amount for k, h in visible.items()}, snapshot.places, target
            )
            if group.complete
            else {}
        )
        rows, accounts = [], []
        for key in sorted(
            visible,
            key=lambda k: (not visible[k].amount.complete, -visible[k].amount.value, k),
        ):
            holding = visible[key]
            first = holding.positions[0]
            item = first.valuation
            name, symbol, types = holding.labels(key)
            shown = amounts.get(key, holding.amount.value)
            rows.append(
                [
                    name,
                    symbol,
                    types,
                    item.currency or "—",
                    format_quantity(holding.quantity),
                    format(Decimal(item.price["value"]), ",f")
                    if item.price
                    else ("—" if first.currency_unit else "MISSING"),
                    money(shown) if holding.amount.complete else "INCOMPLETE",
                    weight(holding.amount.value),
                    item.price["observed_on"] if item.price else "—",
                ]
            )
            if details:
                accounts.extend(
                    account_rows(holding, name, key[1], shown, snapshot.places)
                )
        sections.append(
            table(
                [
                    "Name",
                    "Symbol",
                    "Instrument Type",
                    "Currency",
                    "Quantity",
                    "Market Price",
                    value_header,
                    "Weight (%)",
                    "Price Date",
                ],
                rows,
                title=option.label,
                numeric=(4, 5, 6, 7),
                total=[
                    "Subtotal",
                    "",
                    "",
                    "",
                    "",
                    "",
                    money(target) if group.complete else "INCOMPLETE",
                    weight(group.value),
                    "",
                ],
            )
        )
        if details:
            sections.append(
                table(
                    ["Name", "Holding ID", "Account", "Quantity", value_header],
                    accounts,
                    title=f"{option.label} — Account Details",
                    numeric=(3, 4),
                )
            )
    sections.append(
        table(
            ["", value_header, "Weight (%)"],
            [],
            title="Consolidated Holdings",
            numeric=(1, 2),
            total=[
                "Total",
                money(total.value) if total.complete else "INCOMPLETE",
                weight(total.value),
            ],
        )
    )
    return "\n\n".join(sections)
