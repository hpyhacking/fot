from datetime import date
from pathlib import Path

from .classification import ASSET_CLASSES
from .financial_summary import SCOPES, financial_snapshot, rounded_groups
from .table import table


def allocation_report(directory: Path, cutoff: date, scope: str) -> str:
    snapshot = financial_snapshot(directory, cutoff)
    label, _ = SCOPES[scope]
    cells = snapshot.displayed_cells()
    groups, total, values = snapshot.scoped_totals(scope)

    def money(value):
        return format(value, f",.{snapshot.places}f")

    def weight(value):
        if not total.complete or not total.value:
            return "N/A"
        return format(100 * value / total.value, ".2f") + "%"

    def show(amount, rounded):
        return money(rounded) if amount.complete else "INCOMPLETE"

    allocation = []
    cross = []
    for key, option in ASSET_CLASSES.items():
        group = groups[key]
        if group.value or not group.complete or key == "unclassified":
            value = values[key] if total.complete else group.value
            allocation.append([option.label, show(group, value), weight(group.value)])
        row = snapshot.cells[key]
        if key != "unclassified" and all(
            c.complete and not c.value for c in row.values()
        ):
            continue
        amounts = [
            show(cell, cells[key][p] if snapshot.assets.complete else cell.value)
            for p, cell in row.items()
        ]
        subtotal = snapshot.classes[key]
        value = sum(cells[key].values()) if snapshot.assets.complete else subtotal.value
        cross.append([option.label, *amounts, show(subtotal, value)])

    purpose_totals = rounded_groups(snapshot.purposes, snapshot.places)
    footer = ["Total"]
    for key, amount in snapshot.purposes.items():
        footer.append(
            show(
                amount,
                purpose_totals[key] if snapshot.assets.complete else amount.value,
            )
        )
    footer.append(show(snapshot.assets, snapshot.assets.value))
    return "\n\n".join(
        [
            table(
                ["Field", "Value"],
                [
                    ["Report Name", "Asset Allocation Report"],
                    ["Valuation Date", cutoff.isoformat()],
                    ["Report Currency", snapshot.base],
                    ["Allocation Scope", label],
                    [
                        "Status",
                        "Complete" if snapshot.assets.complete else "Incomplete",
                    ],
                ],
                title="Asset Allocation Report",
            ),
            table(
                ["Asset Class", f"Market Value ({snapshot.base})", "Weight (%)"],
                allocation,
                title=f"Asset Allocation — {label}",
                numeric=(1, 2),
                total=["Total", show(total, total.value), weight(total.value)],
            ),
            table(
                [
                    "Asset Class",
                    "Reserve",
                    "Pending Investment",
                    "Investment",
                    "Unallocated",
                    "Total",
                ],
                cross,
                title=f"Allocation by Purpose — All Assets ({snapshot.base})",
                numeric=(1, 2, 3, 4, 5),
                total=footer,
            ),
        ]
    )
