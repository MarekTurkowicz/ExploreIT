"""ARFF files, the text format Weka reads: a header naming the columns, then the rows."""

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

STRING = "string"
NUMERIC = "numeric"

Attribute = tuple[str, str]
Value = str | float

_ESCAPES = {"\\": "\\\\", "'": "\\'", "\n": "\\n", "\r": "\\r", "\t": "\\t"}
_NEEDS_QUOTES = frozenset(" ,{}%'\"\\\n\r\t?")


def quote(value: str) -> str:
    """A value as Weka writes it: in single quotes when it holds spaces or special signs."""
    if value and not _NEEDS_QUOTES.intersection(value):
        return value
    return "'" + "".join(_ESCAPES.get(sign, sign) for sign in value) + "'"


def nominal(values: Iterable[str]) -> str:
    """Type of a nominal attribute, e.g. `{G1,G2}`: its values once each, in first-seen order.

    That order is the one Weka's StringToNominal filter gives.
    """
    return "{" + ",".join(quote(value) for value in dict.fromkeys(values)) + "}"


def arff_text(
    relation: str, attributes: Sequence[Attribute], rows: Iterable[Sequence[Value]]
) -> str:
    """The whole ARFF file: `@relation`, one `@attribute` per column and the `@data` rows."""
    lines = [f"@relation {quote(relation)}", ""]
    lines += [f"@attribute {quote(name)} {kind}" for name, kind in attributes]
    lines += ["", "@data"]
    for row in rows:
        if len(row) != len(attributes):
            raise ValueError(f"a row has {len(row)} values, expected {len(attributes)}")
        lines.append(",".join(_value(value) for value in row))
    return "\n".join(lines) + "\n"


def write_arff(
    path: Path, relation: str, attributes: Sequence[Attribute], rows: Iterable[Sequence[Value]]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(arff_text(relation, attributes, rows), encoding="utf-8")


def terms_rows(documents: Mapping[str, Sequence[str]]) -> list[list[Value]]:
    """Rows of the two-column database: a document's URL and its terms joined by spaces."""
    return [[url, " ".join(words)] for url, words in documents.items()]


TERMS_ATTRIBUTES: tuple[Attribute, ...] = (("url", STRING), ("terms", STRING))


def _value(value: Value) -> str:
    if isinstance(value, str):
        return quote(value)
    return f"{value:.10g}"
