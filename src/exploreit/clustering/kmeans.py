"""k-means with the defaults of Weka's SimpleKMeans.

- attributes are scaled to [0, 1] and compared by Euclidean distance;
- the starting centers are k different documents drawn at random (seed 10);
- every round assigns each document to its closest center and moves each center to
  the mean of its documents, until no document changes group (at most 500 rounds);
- a group left empty is dropped, so the result may have fewer groups than asked for.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from exploreit.clustering.distance import Matrix, min_max_normalize, nearest_centers

SEED = 10
MAX_ITERATIONS = 500


@dataclass(frozen=True)
class KMeansResult:
    """Groups found by k-means; centers and spreads are in the original units."""

    assignments: NDArray[np.int64]
    centers: Matrix
    std_devs: Matrix
    iterations: int
    squared_error: float

    @property
    def sizes(self) -> list[int]:
        return [int(np.sum(self.assignments == group)) for group in range(len(self.centers))]


def random_starts(values: Matrix, clusters: int, seed: int) -> list[int]:
    """Documents to start from: drawn in random order, skipping repeats of the same values."""
    starts: list[int] = []
    seen: set[bytes] = set()
    for row in np.random.default_rng(seed).permutation(len(values)):
        key = values[row].tobytes()
        if key not in seen:
            seen.add(key)
            starts.append(int(row))
            if len(starts) == clusters:
                break
    return starts


def simple_kmeans(
    values: Matrix, clusters: int, seed: int = SEED, max_iterations: int = MAX_ITERATIONS
) -> KMeansResult:
    if clusters < 1:
        raise ValueError("clusters must be at least 1")
    data = np.asarray(values, dtype=float)
    if len(data) == 0:
        raise ValueError("there are no documents to group")
    scaled = min_max_normalize(data)
    centers = scaled[random_starts(data, clusters, seed)]
    assignments = np.full(len(data), -1)
    iterations = 0
    while iterations < max_iterations:
        iterations += 1
        nearest = nearest_centers(scaled, centers)
        used = np.unique(nearest)
        nearest = np.searchsorted(used, nearest)
        centers = np.array([scaled[nearest == group].mean(axis=0) for group in range(len(used))])
        if np.array_equal(nearest, assignments):
            break
        assignments = nearest
    squared_error = float(((scaled - centers[assignments]) ** 2).sum())
    groups = [data[assignments == group] for group in range(len(centers))]
    return KMeansResult(
        assignments=assignments,
        centers=np.array([group.mean(axis=0) for group in groups]),
        std_devs=np.array([_sample_std(group) for group in groups]),
        iterations=iterations,
        squared_error=squared_error,
    )


def _sample_std(rows: Matrix) -> Matrix:
    if len(rows) < 2:
        return np.zeros(rows.shape[1])
    spread: Matrix = rows.std(axis=0, ddof=1)
    return spread
