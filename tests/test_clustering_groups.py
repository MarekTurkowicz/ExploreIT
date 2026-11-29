import numpy as np

from exploreit.clustering.groups import (
    ThresholdTrial,
    greedy_groups,
    group_labels,
    grouped_attributes,
    grouped_rows,
    threshold_trials,
)
from exploreit.clustering.tfidf import TermMatrix


def test_row_with_most_ones_makes_the_first_group() -> None:
    similarity = np.array(
        [
            [1, 1, 0, 0, 0],
            [1, 1, 1, 1, 0],
            [0, 1, 1, 0, 0],
            [0, 1, 0, 1, 1],
            [0, 0, 0, 1, 1],
        ],
        dtype=float,
    )

    assert greedy_groups(similarity) == [(0, 1, 2, 3), (4,)]


def test_crossed_out_documents_do_not_count_again() -> None:
    similarity = np.array(
        [
            [1, 1, 1, 0, 0, 0],
            [1, 1, 1, 0, 0, 0],
            [1, 1, 1, 1, 1, 0],
            [0, 0, 1, 1, 1, 1],
            [0, 0, 1, 1, 1, 1],
            [0, 0, 0, 1, 1, 1],
        ],
        dtype=float,
    )

    assert greedy_groups(similarity) == [(0, 1, 2, 3, 4), (5,)]


def test_tie_goes_to_the_first_row() -> None:
    similarity = np.array([[1, 1, 0, 0], [1, 1, 0, 0], [0, 0, 1, 1], [0, 0, 1, 1]], dtype=float)

    assert greedy_groups(similarity) == [(0, 1), (2, 3)]


def test_every_document_lands_in_exactly_one_group() -> None:
    values = np.random.default_rng(3).random((12, 12))
    similarity = ((values + values.T) > 1).astype(float)
    np.fill_diagonal(similarity, 1)

    groups = greedy_groups(similarity)

    assert sorted(document for group in groups for document in group) == list(range(12))


def test_labels_name_groups_in_order() -> None:
    assert group_labels([(1, 2), (0,)], 3) == ["G2", "G1", "G1"]


def test_no_documents_give_no_groups() -> None:
    assert greedy_groups(np.zeros((0, 0))) == []


def test_threshold_trials_try_each_distance() -> None:
    distances = np.array([[0.0, 1.0, 5.0], [1.0, 0.0, 2.0], [5.0, 2.0, 0.0]])

    assert threshold_trials(distances) == [
        ThresholdTrial(threshold=1.0, smallest_set=1, groups=2, smallest_group=1),
        ThresholdTrial(threshold=2.0, smallest_set=2, groups=1, smallest_group=3),
        ThresholdTrial(threshold=5.0, smallest_set=3, groups=1, smallest_group=3),
    ]


def test_group_column_is_string_then_nominal() -> None:
    matrix = TermMatrix(("a", "b"), ("kot",), np.array([[1.0], [0.0]]))

    assert grouped_attributes(matrix, ["G2", "G1"], as_nominal=False)[-1] == ("cluster", "string")
    assert grouped_attributes(matrix, ["G2", "G1"], as_nominal=True)[-1] == ("cluster", "{G2,G1}")
    assert grouped_rows(matrix, ["G2", "G1"]) == [["a", 1.0, "G2"], ["b", 0.0, "G1"]]


def test_group_column_gets_another_name_when_a_term_is_cluster() -> None:
    matrix = TermMatrix(("a",), ("cluster",), np.array([[1.0]]))

    assert grouped_attributes(matrix, ["G1"], as_nominal=True)[-1][0] == "cluster_"
