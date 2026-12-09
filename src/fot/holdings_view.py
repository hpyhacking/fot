import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from .table import (
    account_cells,
    render_table,
    report_information,
    result_table,
    split_account,
)


@dataclass(frozen=True)
class HoldingRow:
    path: str
    quantity: str
    unit: str
    close: str
    price_date: str
    native: str
    currency: str
    fx_rate: str
    fx_date: str
    value: str


def render_holdings(
    rows: list[HoldingRow], base: str, cutoff: date, total: str, details: bool
) -> str:
    summary = []
    observations = []
    for row in rows:
        path = split_account(row.path)
        native = f"{row.native} {row.currency}" if row.native != "-" else "MISSING"
        summary.append((*path, row.unit, row.quantity, native, row.value))
        if details:
            observations.append(
                (
                    *path,
                    row.unit,
                    row.close,
                    row.currency,
                    row.price_date,
                    row.fx_rate,
                    row.fx_date,
                )
            )

    def section(
        title: str,
        headers: Sequence[str],
        body: Sequence[Sequence[str]],
        numeric: tuple[int, ...],
        footer: bool = False,
    ) -> str:
        if not sys.stdout.isatty():
            lines = [title, "\t".join(headers), *("\t".join(row) for row in body)]
            if footer:
                lines.append(f"Total ({base})\t{total}")
            return "\n".join(lines)

        from rich.table import Table
        from rich.text import Text

        console, grid = result_table()
        grid.add_column("ACCOUNT", justify="right", overflow="fold")
        accounts = account_cells([(row[0], row[1]) for row in body], console.width)
        if "QUANTITY" in headers:
            quantity_index = headers.index("QUANTITY")
            parts = [row[quantity_index].partition(".") for row in body]
            whole_width = max((len(whole) for whole, _, _ in parts), default=0)
            decimal_width = max(
                (len(dot + digits) for _, dot, digits in parts), default=0
            )
            quantity_width = whole_width + bool(decimal_width) + decimal_width
        for index, label in enumerate(headers[2:], start=2):
            grid.add_column(
                label,
                justify="right" if label == "UNIT" or index in numeric else "left",
                min_width=quantity_width
                if label == "QUANTITY"
                else max((len(row[index].split()[0]) for row in body), default=1)
                if index in numeric
                else None,
                overflow="fold",
            )
        for row_number, values in enumerate(body):
            cells = [Text(value) for value in values[2:]]
            if "QUANTITY" in headers and decimal_width:
                whole, dot, digits = parts[row_number]
                quantity = Table.grid(padding=(0, 1))
                quantity.add_column(width=whole_width, justify="right")
                quantity.add_column(width=decimal_width)
                quantity.add_row(whole, dot + digits)
                cells[quantity_index - 2] = quantity
            grid.add_row(accounts[row_number], *cells)
        if footer:
            grid.add_section()
            grid.add_row(
                f"Total ({base})", *([""] * (len(headers) - 3)), total, style="bold"
            )
        return render_table(console, grid, title)

    account_headers = ["TOP-LEVEL ACCOUNT", "ACCOUNT", "UNIT"]
    info = report_information(
        "Holdings by Account",
        [["Valuation Date", cutoff.isoformat()], ["Report Currency", base]],
    )
    report = (
        info
        + "\n\n"
        + section(
            "Holdings",
            [*account_headers, "QUANTITY", "NATIVE VALUE", f"VALUE ({base})"],
            summary,
            (3, 4, 5),
            footer=True,
        )
    )
    if details:
        report += "\n\n" + section(
            "Valuation details",
            [*account_headers, "CLOSE", "CURRENCY", "PRICE DATE", "FX RATE", "FX DATE"],
            observations,
            (3, 6),
        )
    return report
