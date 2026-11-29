import numpy as np
import pytest

from exploreit.clustering.similarity import (
    similar_set_sizes,
    similarity_matrix,
    smallest_threshold,
)

DISTANCES = np.array(
    [
        [0.0, 1.0, 2.0, 9.0],
        [1.0, 0.0, 3.0, 8.0],
        [2.0, 3.0, 0.0, 4.0],
        [9.0, 8.0, 4.0, 0.0],
    ]
)


def test_similar_when_distance_is_not_above_threshold() -> None:
    similarity = similarity_matrix(DISTANCES, 2.0)

    assert similarity.tolist() == [[1, 1, 1, 0], [1, 1, 0, 0], [1, 0, 1, 0], [0, 0, 0, 1]]


def test_every_document_is_similar_to_itself() -> None:
    assert np.all(np.diag(similarity_matrix(DISTANCES, 0.0)) == 1)


def test_set_sizes_count_ones_in_rows() -> None:
    assert similar_set_sizes(similarity_matrix(DISTANCES, 3.0)) == [3, 3, 3, 1]


def test_smallest_threshold_gives_every_set_enough_documents() -> None:
    threshold = smallest_threshold(DISTANCES, 3)

    assert threshold == 8.0
    assert min(similar_set_sizes(similarity_matrix(DISTANCES, threshold))) >= 3
    assert min(similar_set_sizes(similarity_matrix(DISTANCES, 7.9))) < 3


@pytest.mark.parametrize("min_similar", [0, 5])
def test_smallest_threshold_rejects_impossible_sizes(min_similar: int) -> None:
    with pytest.raises(ValueError):
        smallest_threshold(DISTANCES, min_similar)
