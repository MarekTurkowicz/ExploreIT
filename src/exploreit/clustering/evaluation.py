"""Classes to clusters evaluation, as in Weka: how well found groups match known classes.

Every found group is given one class (or none), each class at most one group, so
that as few documents as possible end up in a group of another class. Those
documents are the incorrectly clustered ones.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import linear_sum_assignment


@dataclass(frozen=True)
class ClassesToClusters:
    classes: tuple[str, ...]
    counts: NDArray[np.int64]
    """counts[group, class]: documents of a class in a found group."""
    group_classes: tuple[str | None, ...]
    incorrect: int

    @property
    def total(self) -> int:
        return int(self.counts.sum())

    @property
    def error_rate(self) -> float:
        return self.incorrect / self.total if self.total else 0.0


def classes_to_clusters(
    assignments: Sequence[int] | NDArray[np.int64], labels: Sequence[str]
) -> ClassesToClusters:
    """Match found groups (`assignments`) with known classes (`labels`), document by document."""
    if len(assignments) != len(labels):
        raise ValueError("every document needs both a group and a class")
    classes = tuple(dict.fromkeys(labels))
    groups = int(max(assignments, default=-1)) + 1
    counts = np.zeros((groups, len(classes)), dtype=np.int64)
    for group, label in zip(assignments, labels, strict=True):
        counts[int(group), classes.index(label)] += 1

    group_classes: list[str | None] = [None] * groups
    correct = 0
    for group, c in zip(*linear_sum_assignment(counts, maximize=True), strict=True):
        if counts[group, c] > 0:
            group_classes[group] = classes[c]
            correct += int(counts[group, c])
    return ClassesToClusters(
        classes=classes,
        counts=counts,
        group_classes=tuple(group_classes),
        incorrect=int(counts.sum()) - correct,
    )
