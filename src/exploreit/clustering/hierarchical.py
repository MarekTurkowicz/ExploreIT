"""Bottom-up grouping, as Weka's HierarchicalClusterer does it with its defaults.

Every document starts as its own group. The two closest groups are merged until the
asked number of groups is left. Two groups are as close as their closest pair of
documents (single link). Attributes are scaled to [0, 1] and compared by Euclidean
distance. Groups are numbered in the order of their first document.
"""

import numpy as np
from numpy.typing import NDArray

from exploreit.clustering.distance import Matrix, euclidean_distances, min_max_normalize


def hierarchical(values: Matrix, clusters: int) -> NDArray[np.int64]:
    """The group of every document. Equal distances merge the pair that comes first."""
    if clusters < 1:
        raise ValueError("clusters must be at least 1")
    links = euclidean_distances(min_max_normalize(np.asarray(values, dtype=float)))
    count = len(links)
    owner = np.arange(count)
    np.fill_diagonal(links, np.inf)
    for _ in range(count - clusters):
        first, second = sorted(np.unravel_index(int(np.argmin(links)), links.shape))
        owner[owner == second] = first
        links[first] = np.minimum(links[first], links[second])
        links[:, first] = links[first]
        links[first, first] = np.inf
        links[second] = np.inf
        links[:, second] = np.inf
    return np.searchsorted(np.unique(owner), owner)
