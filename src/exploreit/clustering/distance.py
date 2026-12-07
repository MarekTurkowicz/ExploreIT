"""Distances between documents, the first step of grouping them by similarity."""

import numpy as np
from numpy.typing import NDArray

type Matrix = NDArray[np.float64]


def manhattan_distances(values: Matrix) -> Matrix:
    """d(x, y) = sum of |x_i - y_i| for every pair of rows, as an n x n matrix."""
    rows = np.asarray(values, dtype=float)
    distances: Matrix = np.abs(rows[:, np.newaxis, :] - rows[np.newaxis, :, :]).sum(axis=2)
    return distances


def cosine_distances(values: Matrix) -> Matrix:
    """1 - cos(angle) between rows: 0 for the same mix of terms, 1 for no term in common.

    It compares which terms a document uses and in what proportion, not how much text
    it has. A row of zeros is at distance 1 from every other row.
    """
    return _angle_distances(np.asarray(values, dtype=float))


def correlation_distances(values: Matrix) -> Matrix:
    """1 - Pearson correlation between rows (from 0 to 2); cosine after centring each row."""
    rows = np.asarray(values, dtype=float)
    return _angle_distances(rows - rows.mean(axis=1, keepdims=True))


def _angle_distances(rows: Matrix) -> Matrix:
    lengths = np.linalg.norm(rows, axis=1, keepdims=True)
    unit = np.divide(rows, lengths, out=np.zeros_like(rows), where=lengths > 0)
    distances: Matrix = np.clip(1 - unit @ unit.T, 0, 2)
    np.fill_diagonal(distances, 0)
    return distances


def euclidean_distances(values: Matrix) -> Matrix:
    """Straight-line distance between every pair of rows."""
    rows = np.asarray(values, dtype=float)
    differences = rows[:, np.newaxis, :] - rows[np.newaxis, :, :]
    distances: Matrix = np.sqrt((differences**2).sum(axis=2))
    return distances


def min_max_normalize(values: Matrix) -> Matrix:
    """Every column scaled to [0, 1], as Weka's distance functions do by default.

    A column with one value for all rows becomes 0, so it adds nothing to distances.
    """
    rows = np.asarray(values, dtype=float)
    if len(rows) == 0:
        return rows.copy()
    low = rows.min(axis=0)
    width = rows.max(axis=0) - low
    scaled: Matrix = np.divide(rows - low, width, out=np.zeros_like(rows), where=width > 0)
    return scaled


def nearest_centers(points: Matrix, centers: Matrix) -> NDArray[np.int64]:
    """Index of the closest center for every point; a tie goes to the first center."""
    squared = ((points[:, np.newaxis, :] - centers[np.newaxis, :, :]) ** 2).sum(axis=2)
    return np.argmin(squared, axis=1)


def document_labels(count: int) -> list[str]:
    """Compact names D1, D2, ... for matrix headers; long URLs make a matrix unreadable."""
    return [f"D{position}" for position in range(1, count + 1)]
