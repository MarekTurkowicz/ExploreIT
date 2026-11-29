"""Groups of similar documents, made greedily from the similarity matrix.

1. The row with the most ones (among documents not grouped yet) makes a group:
   its document and every remaining document similar to it.
2. The rows and columns of that group are crossed out.
3. Repeat until no row is left.

Ties go to the row that comes first, so the result does not depend on chance.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from exploreit.clustering.arff import STRING, Attribute, Value, nominal
from exploreit.clustering.distance import Matrix
from exploreit.clustering.similarity import similar_set_sizes, similarity_matrix
from exploreit.clustering.tfidf import TermMatrix, matrix_attributes, matrix_rows

type Group = tuple[int, ...]


def greedy_groups(similarity: Matrix) -> list[Group]:
    """Document indices of each group, in the order the groups were made."""
    remaining = list(range(len(similarity)))
    groups: list[Group] = []
    while remaining:
        rows = similarity[np.ix_(remaining, remaining)]
        best = int(np.argmax(rows.sum(axis=1)))
        group = tuple(remaining[column] for column in np.flatnonzero(rows[best]))
        groups.append(group)
        remaining = [document for document in remaining if document not in group]
    return groups


def group_labels(groups: list[Group], count: int) -> list[str]:
    """The group name of every document: G1 for the first group made, G2 for the next ..."""
    labels = [""] * count
    for number, group in enumerate(groups, start=1):
        for document in group:
            labels[document] = f"G{number}"
    return labels


CLUSTER = "cluster"


def grouped_attributes(
    matrix: TermMatrix, labels: Sequence[str], as_nominal: bool
) -> list[Attribute]:
    """Columns of the term weight database with a group column added at the end.

    The group column is a string (step 4) or, as after StringToNominal, nominal (step 5).
    """
    name = f"{CLUSTER}_" if CLUSTER in matrix.terms else CLUSTER
    return [*matrix_attributes(matrix), (name, nominal(labels) if as_nominal else STRING)]


def grouped_rows(matrix: TermMatrix, labels: Sequence[str]) -> list[list[Value]]:
    return [[*row, label] for row, label in zip(matrix_rows(matrix), labels, strict=True)]


@dataclass(frozen=True)
class ThresholdTrial:
    """What one threshold gives, a row of the table used to pick it by experiment."""

    threshold: float
    smallest_set: int
    groups: int
    smallest_group: int


def threshold_trials(distances: Matrix) -> list[ThresholdTrial]:
    """Try every distinct distance between two documents as the threshold."""
    upper = distances[np.triu_indices(len(distances), k=1)]
    trials = []
    for threshold in np.unique(upper):
        similarity = similarity_matrix(distances, float(threshold))
        groups = greedy_groups(similarity)
        trials.append(
            ThresholdTrial(
                threshold=float(threshold),
                smallest_set=min(similar_set_sizes(similarity)),
                groups=len(groups),
                smallest_group=min(len(group) for group in groups),
            )
        )
    return trials
