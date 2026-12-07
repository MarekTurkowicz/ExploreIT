"""Farthest-first grouping, as Weka's FarthestFirst does it.

The first center is a random document (seed 1). Each next center is the document
farthest from all centers chosen so far. Every document then joins its closest
center. Attributes are scaled to [0, 1] and compared by Euclidean distance.
"""

import numpy as np
from numpy.typing import NDArray

from exploreit.clustering.distance import Matrix, min_max_normalize, nearest_centers

SEED = 1


def farthest_first_centers(scaled: Matrix, clusters: int, seed: int = SEED) -> list[int]:
    first = int(np.random.default_rng(seed).integers(len(scaled)))
    centers = [first]
    closest = np.sqrt(((scaled - scaled[first]) ** 2).sum(axis=1))
    while len(centers) < min(clusters, len(scaled)):
        candidates = np.where(np.isin(np.arange(len(scaled)), centers), -1.0, closest)
        farthest = int(np.argmax(candidates))
        centers.append(farthest)
        closest = np.minimum(closest, np.sqrt(((scaled - scaled[farthest]) ** 2).sum(axis=1)))
    return centers


def farthest_first(values: Matrix, clusters: int, seed: int = SEED) -> NDArray[np.int64]:
    """The group of every document."""
    if clusters < 1:
        raise ValueError("clusters must be at least 1")
    scaled = min_max_normalize(np.asarray(values, dtype=float))
    if len(scaled) == 0:
        raise ValueError("there are no documents to group")
    return nearest_centers(scaled, scaled[farthest_first_centers(scaled, clusters, seed)])
