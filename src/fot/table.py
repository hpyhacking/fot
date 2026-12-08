import sys
from collections.abc import Sequence

from rich import box
from rich.cells import cell_len
from rich.console import Console
from rich.table import Table
from rich.text import Text


def result_table(title: str | None = None) -> tuple[Console, Table]:
    console = Console(highlight=False, markup=False)
    return console, Table(
        title=title,
        title_justify="left",
        box=box.HORIZONTALS,
        padding=(0, 1),
    )


def render_table(console: Console, grid: Table) -> str:
    with console.capture() as capture:
        console.print(grid)
    return capture.get().rstrip("\n")


def split_account(path: str) -> tuple[str, str]:
    top, _, remainder = path.partition(":")
    return top, remainder or "—"


def account_cells(paths: Sequence[tuple[str, str]], width: int) -> list[Table]:
    top_width = min(
        max((cell_len(top) for top, _ in paths), default=1), max(1, width // 4)
    )
    path_width = max((cell_len(path) for _, path in paths), default=1)
    cells = []
    for top, path in paths:
        cell = Table.grid(padding=(0, 1), expand=True)
        cell.add_column(width=top_width, justify="right", overflow="fold")
        cell.add_column(width=path_width, justify="right", overflow="fold")
        cell.add_row(Text(top), Text(path))
        cells.append(cell)
    return cells


def table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    title: str | None = None,
    account_paths: bool = False,
    numeric: tuple[int, ...] = (),
    total: Sequence[str] | None = None,
) -> str:
    if not sys.stdout.isatty():
        if account_paths:
            headers = ["TOP-LEVEL ACCOUNT", "ACCOUNT", *headers[1:]]
            rows = [[*split_account(row[0]), *row[1:]] for row in rows]
        lines = ["\t".join(row) for row in (headers, *rows)]
        if title:
            lines.insert(0, title)
        if total:
            lines.append("\t".join(total))
        return "\n".join(lines)

    console, grid = result_table(title)
    for index, label in enumerate(headers):
        grid.add_column(
            label.upper(),
            justify="right"
            if index in numeric or label.upper() in {"ACCOUNT", "UNIT"}
            else "left",
            overflow="fold",
        )
    accounts = (
        account_cells([split_account(row[0]) for row in rows], console.width)
        if account_paths
        else []
    )
    for index, row in enumerate(rows):
        cells = [Text(value) for value in row]
        if account_paths:
            grid.add_row(accounts[index], *cells[1:])
        else:
            grid.add_row(*cells)
    if total:
        grid.add_section()
        grid.add_row(
            *total[:-1], *([""] * (len(headers) - len(total))), total[-1], style="bold"
        )
    return render_table(console, grid)
