from datetime import date
from pathlib import Path

from .classification import ASSET_CLASSES, INVESTMENT_PURPOSES
from .consolidated import account_rows, consolidate
from .financial_summary import Amount, financial_snapshot, rounded_groups
from .table import table


def investment_purpose_report(directory: Path, cutoff: date, details: bool) -> str:
    snapshot = financial_snapshot(directory, cutoff)
    assets = snapshot.assets
    places = snapshot.places
    header = f"Market Value ({snapshot.base})"

    def money(value):
        return format(value, f",.{places}f")

    def weight(value, denominator: Amount):
        return (
            f"{100 * value / denominator.value:.2f}%"
            if denominator.complete and denominator.value
            else "N/A"
        )

    totals = (
        rounded_groups(snapshot.purposes, places)
        if assets.complete
        else {key: amount.value for key, amount in snapshot.purposes.items()}
    )
    summary = []
    sections = []
    for purpose, option in INVESTMENT_PURPOSES.items():
        subtotal = snapshot.purposes[purpose]
        displayed = money(totals[purpose]) if subtotal.complete else "INCOMPLETE"
        summary.append([option.label, displayed, weight(subtotal.value, assets)])
        classes = consolidate(p for p in snapshot.positions if p.purpose == purpose)
        # Keep class as part of the identity even when accounts override the
        # classification of a shared commodity.
        visible = {
            (cls, key): holding
            for cls, group in classes.items()
            for key, holding in group.items()
            if holding.quantity
        }
        amounts = (
            rounded_groups(
                {k: h.amount for k, h in visible.items()}, places, totals[purpose]
            )
            if subtotal.complete
            else {}
        )
        rows, accounts = [], []
        for identity, holding in sorted(
            visible.items(),
            key=lambda entry: (
                not entry[1].amount.complete,
                -entry[1].amount.value,
                entry[0],
            ),
        ):
            cls, key = identity
            name, symbol, types = holding.labels(key)
            shown = amounts.get(identity, holding.amount.value)
            rows.append(
                [
                    name,
                    symbol,
                    ASSET_CLASSES[cls].label,
                    types,
                    money(shown) if holding.amount.complete else "INCOMPLETE",
                    weight(holding.amount.value, subtotal),
                ]
            )
            if details:
                accounts.extend(account_rows(holding, name, key[1], shown, places))
        sections.append(
            table(
                [
                    "Name",
                    "Symbol",
                    "Asset Class",
                    "Instrument Type",
                    header,
                    "Weight (%)",
                ],
                rows,
                title=f"Holdings by Purpose — {option.label}",
                numeric=(4, 5),
                total=[
                    "Subtotal",
                    "",
                    "",
                    "",
                    displayed,
                    weight(subtotal.value, subtotal),
                ],
            )
        )
        if accounts:
            sections.append(
                table(
                    ["Name", "Holding ID", "Account", "Quantity", header],
                    accounts,
                    title=f"{option.label} — Account Details",
                    numeric=(3, 4),
                )
            )
    info = table(
        ["Field", "Value"],
        [
            ["Report Name", "Investment Purpose Report"],
            ["Valuation Date", cutoff.isoformat()],
            ["Report Currency", snapshot.base],
            ["Status", "Complete" if assets.complete else "Incomplete"],
        ],
        title="Report Information",
    )
    overview = table(
        ["Investment Purpose", header, "Weight (%)"],
        summary,
        title="Investment Purpose Summary",
        numeric=(1, 2),
        total=[
            "Total",
            money(assets.value) if assets.complete else "INCOMPLETE",
            weight(assets.value, assets),
        ],
    )
    return "\n\n".join([info, overview, *sections])
