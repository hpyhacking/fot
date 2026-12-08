from collections import defaultdict
from datetime import date
from pathlib import Path

from .classification import ASSET_CLASSES, INVESTMENT_PURPOSES, LIQUIDITY_TYPES
from .consolidated import Holding, account_rows, holding_key
from .financial_summary import Amount, financial_snapshot, rounded_groups
from .table import table

CAPITAL_LABELS = {
    "immediate": "Immediately Available",
    "marketable": "Marketable Capital",
    "redeemable": "Redeemable Capital",
    "locked": "Locked Capital",
    "illiquid": "Illiquid Capital",
    "unknown": "Unknown Liquidity",
}


def liquidity_report(directory: Path, cutoff: date, details: bool) -> str:
    snapshot = financial_snapshot(directory, cutoff)
    cells = {
        kind: {p: Amount() for p in INVESTMENT_PURPOSES} for kind in LIQUIDITY_TYPES
    }
    totals = {kind: Amount() for kind in cells}
    holdings = {kind: defaultdict(Holding) for kind in cells}
    for pos in snapshot.positions:
        value = pos.valuation.converted
        cells[pos.liquidity][pos.purpose].add(value)
        totals[pos.liquidity].add(value)
        key = (pos.asset_class, pos.purpose, pos.maturity or "", holding_key(pos))
        holdings[pos.liquidity][key].add(pos)

    def money(amount, shown=None):
        if not amount.complete:
            return "INCOMPLETE"
        value = amount.value if shown is None else shown
        return format(value, f",.{snapshot.places}f")

    def weight(amount, denominator):
        if not amount.complete or not denominator.complete or not denominator.value:
            return "N/A"
        return f"{100 * amount.value / denominator.value:.2f}%"

    # Reconcile every complete purpose column with its Financial Asset Summary amount.
    purposes = snapshot.purposes
    assets = snapshot.assets
    purpose_values = (
        rounded_groups(purposes, snapshot.places)
        if assets.complete
        else {p: round(a.value, snapshot.places) for p, a in purposes.items()}
    )
    shown = {kind: {} for kind in cells}
    for purpose, amount in purposes.items():
        column = {kind: row[purpose] for kind, row in cells.items()}
        values = (
            rounded_groups(column, snapshot.places, purpose_values[purpose])
            if amount.complete
            else {k: round(a.value, snapshot.places) for k, a in column.items()}
        )
        for kind, value in values.items():
            shown[kind][purpose] = value

    header = f"Market Value ({snapshot.base})"
    summary, matrix, sections = [], [], []
    for kind, option in LIQUIDITY_TYPES.items():
        subtotal = totals[kind]
        displayed = sum(shown[kind].values())
        subtotal_text = money(subtotal, displayed)
        summary.append([option.label, subtotal_text, weight(subtotal, assets)])
        matrix.append(
            [
                option.label,
                *(money(cells[kind][p], shown[kind][p]) for p in purposes),
                subtotal_text,
            ]
        )
        visible = {
            k: h
            for k, h in holdings[kind].items()
            if h.quantity or not h.amount.complete
        }
        if not visible:
            continue
        values = (
            rounded_groups(
                {k: h.amount for k, h in visible.items()}, snapshot.places, displayed
            )
            if subtotal.complete
            else {}
        )
        rows, accounts = [], []
        for key, holding in sorted(
            visible.items(),
            key=lambda pair: (
                not pair[1].amount.complete,
                -pair[1].amount.value,
                pair[0],
            ),
        ):
            cls, purpose, maturity, identity = key
            name, symbol, types = holding.labels(identity)
            value = values.get(key, holding.amount.value)
            rows.append(
                [
                    name,
                    symbol,
                    ASSET_CLASSES[cls].label,
                    types,
                    INVESTMENT_PURPOSES[purpose].label,
                    money(holding.amount, value),
                    weight(holding.amount, subtotal),
                    maturity or "—",
                ]
            )
            if details:
                for detail in account_rows(
                    holding, name, identity[1], value, snapshot.places
                ):
                    accounts.append(
                        [
                            *detail[:3],
                            INVESTMENT_PURPOSES[purpose].label,
                            maturity or "—",
                            *detail[3:],
                        ]
                    )
        sections.append(
            table(
                [
                    "Name",
                    "Symbol",
                    "Asset Class",
                    "Instrument Type",
                    "Investment Purpose",
                    header,
                    "Weight (%)",
                    "Maturity Date",
                ],
                rows,
                title=f"Holdings by Liquidity — {option.label}",
                numeric=(5, 6),
                total=[
                    "Subtotal",
                    "",
                    "",
                    "",
                    "",
                    subtotal_text,
                    weight(subtotal, subtotal),
                    "",
                ],
            )
        )
        if accounts:
            sections.append(
                table(
                    [
                        "Name",
                        "Holding ID",
                        "Account",
                        "Investment Purpose",
                        "Maturity Date",
                        "Quantity",
                        header,
                    ],
                    accounts,
                    title=f"{option.label} — Account Details",
                    numeric=(5, 6),
                )
            )

    pending = "pending_investment"
    capital = [
        ["Total Pending Investment", money(purposes[pending], purpose_values[pending])]
    ]
    for kind, label in CAPITAL_LABELS.items():
        capital.append([label, money(cells[kind][pending], shown[kind][pending])])
    eligible = ("immediate", "marketable", "redeemable")
    potential = Amount()
    for kind in eligible:
        cell = cells[kind][pending]
        potential.add(cell.value if cell.complete else None)
    upper_bound = money(potential, sum(shown[k][pending] for k in eligible))
    return "\n\n".join(
        [
            table(
                ["Field", "Value"],
                [
                    ["Report Name", "Liquidity Report"],
                    ["Valuation Date", cutoff.isoformat()],
                    ["Report Currency", snapshot.base],
                    ["Status", "Complete" if assets.complete else "Incomplete"],
                ],
                title="Report Information",
            ),
            table(
                ["Liquidity Type", header, "Weight (%)"],
                summary,
                title="Liquidity Summary",
                numeric=(1, 2),
                total=["Total", money(assets), weight(assets, assets)],
            ),
            table(
                [
                    "Liquidity Type",
                    "Reserve",
                    "Pending Investment",
                    "Investment",
                    "Unallocated",
                    "Total",
                ],
                matrix,
                title=f"Liquidity by Purpose ({snapshot.base})",
                numeric=(1, 2, 3, 4, 5),
                total=[
                    "Total",
                    *(money(a, purpose_values[p]) for p, a in purposes.items()),
                    money(assets),
                ],
            ),
            table(
                ["Metric", header],
                capital,
                title="Deployable Capital",
                numeric=(1,),
                total=["Potential Deployable Capital", upper_bound],
            ),
            "Potential Deployable Capital is an upper bound before settlement, redemption delays, account restrictions, taxes, fees and outstanding obligations.",
            *sections,
        ]
    )
