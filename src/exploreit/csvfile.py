"""CSV files in the Polish format Excel expects: `;` between columns, a decimal comma."""

import csv
from collections.abc import Iterable, Sequence
from pathlib import Path

SEPARATOR = ";"


def decimal(value: float, places: int = 4) -> str:
    """A number with a decimal comma; whole numbers stay short (1, 0, 12)."""
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:.{places}f}".replace(".", ",")


def write_rows(path: Path, rows: Iterable[Sequence[object]], separator: str = SEPARATOR) -> None:
    """Save rows as CSV in UTF-8 with BOM, so Excel shows Polish letters correctly."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        csv.writer(file, delimiter=separator).writerows(rows)
