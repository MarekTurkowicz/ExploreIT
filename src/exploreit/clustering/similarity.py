"""Which documents are similar: those closer to each other than a chosen threshold."""

import numpy as np

from exploreit.clustering.distance import Matrix

MIN_SIMILAR = 3


def similarity_matrix(distances: Matrix, threshold: float) -> Matrix:
    """S[i, j] = 1 when documents i and j are at most `threshold` apart, else 0.

    The diagonal is always 1: a document is at distance 0 from itself, so it belongs
    to its own set of similar documents.
    """
    similar: Matrix = (np.asarray(distances) <= threshold).astype(float)
    return similar


def similar_set_sizes(similarity: Matrix) -> list[int]:
    """How many documents each document is similar to, itself included (ones in its row)."""
    return [int(count) for count in similarity.sum(axis=1)]


def smallest_threshold(distances: Matrix, min_similar: int = MIN_SIMILAR) -> float:
    """The lowest threshold at which every document has at least `min_similar` similar ones.

    A row reaches `min_similar` ones once the threshold covers its `min_similar`-th
    smallest distance (the 0 to itself counts first), so the answer is the largest of
    these distances over all rows.
    """
    count = len(distances)
    if min_similar < 1:
        raise ValueError("min_similar must be at least 1")
    if count < min_similar:
        raise ValueError(f"{count} documents cannot form sets of {min_similar}")
    return float(np.sort(distances, axis=1)[:, min_similar - 1].max())
