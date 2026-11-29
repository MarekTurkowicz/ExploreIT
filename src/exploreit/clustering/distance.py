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
