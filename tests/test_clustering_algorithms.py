from collections.abc import Callable

import numpy as np
import pytest
from numpy.typing import NDArray
from scipy.cluster.hierarchy import fcluster, linkage

from exploreit.clustering.distance import min_max_normalize
from exploreit.clustering.em import em
from exploreit.clustering.farthest import farthest_first
from exploreit.clustering.hierarchical import hierarchical
from exploreit.clustering.kmeans import random_starts, simple_kmeans


def blobs(sizes: list[int], seed: int = 0) -> tuple[NDArray[np.float64], list[int]]:
    """Points in tight groups far apart, and the group each point came from."""
    rng = np.random.default_rng(seed)
    points = [rng.normal(10.0 * number, 0.5, size=(size, 3)) for number, size in enumerate(sizes)]
    truth = [number for number, size in enumerate(sizes) for _ in range(size)]
    return np.vstack(points), truth


def same_partition(found: NDArray[np.int64], truth: list[int]) -> bool:
    pairs = set(zip(found.tolist(), truth, strict=True))
    return len(pairs) == len(set(truth)) == len(set(found.tolist()))


ALGORITHMS: dict[str, Callable[[NDArray[np.float64], int], NDArray[np.int64]]] = {
    "kmeans": lambda values, k: simple_kmeans(values, k).assignments,
    "farthest": farthest_first,
    "hierarchical": hierarchical,
    "em": lambda values, k: em(values, k).assignments,
}


@pytest.mark.parametrize("name", ALGORITHMS)
def test_algorithm_finds_well_separated_groups(name: str) -> None:
    values, truth = blobs([7, 6, 7])

    assert same_partition(ALGORITHMS[name](values, 3), truth)


@pytest.mark.parametrize("name", ALGORITHMS)
def test_algorithm_is_repeatable(name: str) -> None:
    values, _ = blobs([5, 5, 5, 5], seed=4)

    assert np.array_equal(ALGORITHMS[name](values, 3), ALGORITHMS[name](values, 3))


@pytest.mark.parametrize("name", ALGORITHMS)
def test_algorithm_rejects_zero_groups(name: str) -> None:
    with pytest.raises(ValueError):
        ALGORITHMS[name](np.ones((3, 2)), 0)


def test_normalize_scales_columns_to_unit_range() -> None:
    scaled = min_max_normalize(np.array([[1.0, 5.0], [3.0, 5.0], [2.0, 5.0]]))

    assert scaled.tolist() == [[0, 0], [1, 0], [0.5, 0]]


def test_kmeans_starts_skip_repeated_documents() -> None:
    values = np.array([[1.0], [1.0], [1.0], [2.0]])

    starts = random_starts(values, 3, seed=10)

    assert len(starts) == 2
    assert sorted(values[starts, 0].tolist()) == [1.0, 2.0]


def test_kmeans_centers_are_group_means_in_original_units() -> None:
    values, _ = blobs([4, 4])

    result = simple_kmeans(values, 2)

    for group, center in enumerate(result.centers):
        assert np.allclose(center, values[result.assignments == group].mean(axis=0))
    assert result.sizes == [4, 4]


def test_hierarchical_matches_scipy_single_link() -> None:
    values = np.random.default_rng(7).random((15, 4))
    expected = fcluster(linkage(min_max_normalize(values), "single"), 4, "maxclust")

    assert same_partition(hierarchical(values, 4), expected.tolist())


def test_hierarchical_numbers_groups_by_first_document() -> None:
    values = np.array([[0.0], [10.0], [0.1], [10.1]])

    assert hierarchical(values, 2).tolist() == [0, 1, 0, 1]


def test_farthest_first_puts_outlier_alone() -> None:
    values = np.array([[0.0], [0.1], [0.2], [0.3], [9.0]])

    assert farthest_first(values, 2).tolist() == [0, 0, 0, 0, 1] or farthest_first(
        values, 2
    ).tolist() == [1, 1, 1, 1, 0]


def test_em_memberships_give_its_groups() -> None:
    values, truth = blobs([6, 6])

    result = em(values, 2)

    assert result.clusters == 2
    assert result.mixture.priors.sum() == pytest.approx(1)
    assert same_partition(result.assignments, truth)


def test_em_without_count_chooses_it_by_cross_validation() -> None:
    values, truth = blobs([10, 10, 10], seed=5)

    result = em(values)

    assert result.clusters == 3
    assert list(result.cv_log_likelihoods) == [1, 2, 3, 4]
    assert same_partition(result.assignments, truth)
