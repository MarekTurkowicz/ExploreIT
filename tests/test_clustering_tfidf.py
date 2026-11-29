import math

import numpy as np
import pytest

from exploreit.clustering.tfidf import (
    kept_terms,
    matrix_attributes,
    matrix_rows,
    string_to_word_vector,
    word_counts,
)

DOCUMENTS = {"a": ["kot", "kot", "pies"], "b": ["ryba", "kot"], "c": ["ryba"]}


def test_word_counts_have_alphabetical_columns() -> None:
    matrix = word_counts(DOCUMENTS)

    assert matrix.urls == ("a", "b", "c")
    assert matrix.terms == ("kot", "pies", "ryba")
    assert matrix.values.tolist() == [[2, 1, 0], [1, 0, 1], [0, 0, 1]]


def test_tf_idf_follows_weka_formulas() -> None:
    values = string_to_word_vector(DOCUMENTS).values

    assert values[0, 0] == pytest.approx(math.log(1 + 2) * math.log(3 / 2))
    assert values[0, 1] == pytest.approx(math.log(1 + 1) * math.log(3 / 1))
    assert values[0, 2] == 0


def test_without_transforms_values_are_counts() -> None:
    matrix = string_to_word_vector(DOCUMENTS, tf_transform=False, idf_transform=False)

    assert np.array_equal(matrix.values, word_counts(DOCUMENTS).values)


def test_word_presence_ignores_repetitions() -> None:
    matrix = string_to_word_vector(
        DOCUMENTS, output_word_counts=False, tf_transform=False, idf_transform=False
    )

    assert matrix.values[0].tolist() == [1, 1, 0]


def test_term_in_every_document_weighs_nothing_with_idf() -> None:
    values = string_to_word_vector({"a": ["kot"], "b": ["kot", "pies"]}).values

    assert values[:, 0].tolist() == [0, 0]


def test_words_to_keep_keeps_the_most_used_and_ties() -> None:
    documents = {"a": ["kot", "kot", "kot", "pies", "pies", "ryba", "ryba", "mysz"]}

    assert kept_terms(documents, 1) == ["kot"]
    assert kept_terms(documents, 2) == ["kot", "pies", "ryba"]
    assert kept_terms(documents, None) == ["kot", "mysz", "pies", "ryba"]


def test_matrix_as_arff_columns_and_rows() -> None:
    matrix = word_counts({"a": ["kot"], "b": ["url"]})

    assert matrix_attributes(matrix) == [("url_", "string"), ("kot", "numeric"), ("url", "numeric")]
    assert matrix_rows(matrix) == [["a", 1.0, 0.0], ["b", 0.0, 1.0]]
