from pathlib import Path

import pytest

from exploreit.clustering.arff import (
    NUMERIC,
    STRING,
    TERMS_ATTRIBUTES,
    arff_text,
    nominal,
    quote,
    terms_rows,
    write_arff,
)


@pytest.mark.parametrize(
    ("value", "quoted"),
    [
        ("plain", "plain"),
        ("two words", "'two words'"),
        ("https://example.com/a,b", "'https://example.com/a,b'"),
        ("it's", "'it\\'s'"),
        ("back\\slash", "'back\\\\slash'"),
        ("line\nbreak", "'line\\nbreak'"),
        ("", "''"),
    ],
)
def test_quote(value: str, quoted: str) -> None:
    assert quote(value) == quoted


def test_arff_text_has_header_and_rows() -> None:
    text = arff_text("pages", [("url", STRING), ("weight", NUMERIC)], [["a b", 0.5], ["c", 2.0]])

    assert text == (
        "@relation pages\n\n"
        "@attribute url string\n"
        "@attribute weight numeric\n\n"
        "@data\n"
        "'a b',0.5\n"
        "c,2\n"
    )


def test_row_with_wrong_number_of_values_is_rejected() -> None:
    with pytest.raises(ValueError):
        arff_text("pages", TERMS_ATTRIBUTES, [["only url"]])


def test_terms_database_keeps_repeated_terms(tmp_path: Path) -> None:
    path = tmp_path / "out" / "pages.arff"

    write_arff(path, "pages", TERMS_ATTRIBUTES, terms_rows({"https://a.pl/": ["kot", "kot"]}))

    assert path.read_text(encoding="utf-8").splitlines()[-1] == "https://a.pl/,'kot kot'"


def test_nominal_lists_values_once_in_first_seen_order() -> None:
    assert nominal(["G2", "G1", "G2", "two words"]) == "{G2,G1,'two words'}"
