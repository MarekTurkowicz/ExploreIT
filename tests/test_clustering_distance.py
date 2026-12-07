import numpy as np
import pytest
from scipy.spatial.distance import cdist

from exploreit.clustering.distance import (
    correlation_distances,
    cosine_distances,
    document_labels,
    manhattan_distances,
)


def test_distance_sums_absolute_differences() -> None:
    distances = manhattan_distances(np.array([[1.0, 0.0, 2.0], [0.0, 3.0, 2.0]]))

    assert distances.tolist() == [[0, 4], [4, 0]]


def test_distances_are_symmetric_with_zero_diagonal() -> None:
    values = np.random.default_rng(1).random((6, 4))

    distances = manhattan_distances(values)

    assert np.allclose(distances, distances.T)
    assert np.all(np.diag(distances) == 0)


def test_distances_match_scipy_cityblock() -> None:
    values = np.random.default_rng(2).random((8, 5))

    assert np.allclose(manhattan_distances(values), cdist(values, values, "cityblock"))


def test_no_documents_give_an_empty_matrix() -> None:
    assert manhattan_distances(np.zeros((0, 3))).shape == (0, 0)


def test_documents_get_short_labels() -> None:
    assert document_labels(2) == ["D1", "D2"]


def test_cosine_distances_match_scipy() -> None:
    values = np.random.default_rng(5).random((7, 4))

    assert np.allclose(cosine_distances(values), cdist(values, values, "cosine"))


def test_correlation_distances_match_scipy() -> None:
    values = np.random.default_rng(6).random((7, 4))

    assert np.allclose(correlation_distances(values), cdist(values, values, "correlation"))


def test_cosine_ignores_how_much_text_a_document_has() -> None:
    values = np.array([[1.0, 2.0, 0.0], [10.0, 20.0, 0.0], [0.0, 0.0, 1.0]])

    distances = cosine_distances(values)

    assert distances[0, 1] == pytest.approx(0)
    assert distances[0, 2] == pytest.approx(1)
    assert manhattan_distances(values)[0, 1] > manhattan_distances(values)[0, 2]


def test_row_of_zeros_is_far_from_every_other_row() -> None:
    distances = cosine_distances(np.array([[0.0, 0.0], [1.0, 2.0]]))

    assert distances.tolist() == [[0, 1], [1, 0]]
