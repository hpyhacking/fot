import shutil
import sys
from collections.abc import Sequence
from unicodedata import combining, east_asian_width


def _width(text: str) -> int:
    return sum(
        0 if combining(char) else 2 if east_asian_width(char) in {"F", "W"} else 1
        for char in text
    )


def table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    numeric: tuple[int, ...] = (),
    total: tuple[str, str] | None = None,
) -> str:
    if not sys.stdout.isatty():
        lines = ["\t".join(row) for row in (headers, *rows)]
        if total:
            lines.append("\t".join(total))
        return "\n".join(lines)

    display_rows = [
        [cell.replace("\t", " ").replace("\r", " ").replace("\n", " ") for cell in row]
        for row in rows
    ]
    widths = [
        max(map(_width, column)) for column in zip(headers, *display_rows, strict=True)
    ]
    if total:
        widths[0] = max(widths[0], _width(total[0]))
        widths[-1] = max(widths[-1], _width(total[1]))
    if (
        rows
        and sum(widths) + 2 * (len(headers) - 1) > shutil.get_terminal_size().columns
    ):
        blocks = [
            "\n".join(
                f"{label}: {value}" for label, value in zip(headers, row, strict=True)
            )
            for row in display_rows
        ]
        if total:
            blocks.append("  ".join(total))
        return "\n\n".join(blocks)

    def line(values: Sequence[str]) -> str:
        cells = []
        for index, value in enumerate(values):
            padding = " " * (widths[index] - _width(value))
            cells.append(padding + value if index in numeric else value + padding)
        return "  ".join(cells).rstrip()

    rule = "  ".join("-" * width for width in widths)
    lines = [line(headers), rule, *(line(row) for row in display_rows)]
    if total:
        lines.extend([rule, line([total[0], *([""] * (len(headers) - 2)), total[1]])])
    return "\n".join(lines)
