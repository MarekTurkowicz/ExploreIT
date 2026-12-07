from pathlib import Path

import pytest

from exploreit.csvfile import decimal, write_rows


@pytest.mark.parametrize(
    ("value", "places", "text"),
    [(1.0, 4, "1"), (0.0, 4, "0"), (12, 4, "12"), (1 / 3, 4, "0,3333"), (1325.4321, 2, "1325,43")],
)
def test_decimal_uses_a_comma(value: float, places: int, text: str) -> None:
    assert decimal(value, places) == text


def test_rows_are_separated_by_semicolons_with_bom(tmp_path: Path) -> None:
    path = tmp_path / "out" / "table.csv"

    write_rows(path, [["słowo", "waga"], ["kot", decimal(0.5)]])

    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    assert path.read_text(encoding="utf-8-sig").splitlines() == ["słowo;waga", "kot;0,5000"]
