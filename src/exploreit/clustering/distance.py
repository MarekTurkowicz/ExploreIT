"""Distances between documents, the first step of grouping them by similarity."""

import csv
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

type Matrix = NDArray[np.float64]


def manhattan_distances(values: Matrix) -> Matrix:
    """d(x, y) = sum of |x_i - y_i| for every pair of rows, as an n x n matrix."""
    rows = np.asarray(values, dtype=float)
    distances: Matrix = np.abs(rows[:, np.newaxis, :] - rows[np.newaxis, :, :]).sum(axis=2)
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


def write_documents_legend_csv(urls: Sequence[str], path: Path) -> None:
    """Save which short label stands for which document."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(["label", "url"])
        writer.writerows(zip(document_labels(len(urls)), urls, strict=True))
