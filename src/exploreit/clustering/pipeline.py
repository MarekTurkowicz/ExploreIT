"""Steps 3-7 in one go: distances, similar sets, greedy groups, algorithms and evaluation."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from exploreit.clustering.arff import write_arff
from exploreit.clustering.distance import (
    Matrix,
    correlation_distances,
    cosine_distances,
    document_labels,
    manhattan_distances,
)
from exploreit.clustering.em import EMResult, em
from exploreit.clustering.evaluation import ClassesToClusters, classes_to_clusters
from exploreit.clustering.farthest import farthest_first
from exploreit.clustering.groups import (
    Group,
    ThresholdTrial,
    greedy_groups,
    group_labels,
    grouped_attributes,
    grouped_rows,
    threshold_trials,
)
from exploreit.clustering.hierarchical import hierarchical
from exploreit.clustering.kmeans import simple_kmeans
from exploreit.clustering.similarity import MIN_SIMILAR, similarity_matrix, smallest_threshold
from exploreit.clustering.tfidf import TermMatrix
from exploreit.csvfile import decimal, write_rows
from exploreit.options import Distance
from exploreit.ranking.matrix import write_matrix_csv

ALGORITHMS: dict[str, Callable[[Matrix, int], NDArray[np.int64]]] = {
    "SimpleKMeans": lambda values, k: simple_kmeans(values, k).assignments,
    "FarthestFirst": farthest_first,
    "HierarchicalClusterer": hierarchical,
    "EM": lambda values, k: em(values, k).assignments,
}
EM_AUTO = "EM (number of groups chosen)"
DISTANCES: dict[Distance, Callable[[Matrix], Matrix]] = {
    Distance.MANHATTAN: manhattan_distances,
    Distance.COSINE: cosine_distances,
    Distance.CORRELATION: correlation_distances,
}


@dataclass(frozen=True)
class AlgorithmRun:
    name: str
    assignments: NDArray[np.int64]
    evaluation: ClassesToClusters


@dataclass(frozen=True)
class GroupingReport:
    matrix: TermMatrix
    distances: Matrix
    threshold: float
    similarity: Matrix
    groups: list[Group]
    labels: list[str]
    trials: list[ThresholdTrial]
    runs: list[AlgorithmRun]
    em_auto: EMResult

    @property
    def documents(self) -> list[str]:
        return document_labels(len(self.matrix.urls))


def group_documents(
    matrix: TermMatrix,
    threshold: float | None = None,
    min_similar: int = MIN_SIMILAR,
    distance: Distance = Distance.MANHATTAN,
) -> GroupingReport:
    """Group the documents by similar sets (step 3) and check the algorithms on them (6-7).

    Without a threshold, the smallest one giving every document `min_similar` similar
    documents is taken. The URL column is never used, only the term weights. The
    distance only decides the groups of step 3; the algorithms keep Weka's own measures.
    """
    values = matrix.values
    distances = DISTANCES[distance](values)
    if threshold is None:
        threshold = smallest_threshold(distances, min_similar)
    similarity = similarity_matrix(distances, threshold)
    groups = greedy_groups(similarity)
    labels = group_labels(groups, len(values))
    runs = [
        AlgorithmRun(name, assignments, classes_to_clusters(assignments, labels))
        for name, run in ALGORITHMS.items()
        for assignments in [run(values, len(groups))]
    ]
    em_auto = em(values)
    runs.append(
        AlgorithmRun(EM_AUTO, em_auto.assignments, classes_to_clusters(em_auto.assignments, labels))
    )
    return GroupingReport(
        matrix=matrix,
        distances=distances,
        threshold=threshold,
        similarity=similarity,
        groups=groups,
        labels=labels,
        trials=threshold_trials(distances),
        runs=runs,
        em_auto=em_auto,
    )


def save_report(report: GroupingReport, folder: Path, stem: str) -> list[Path]:
    """Write every result file next to the database and return their paths."""
    paths = {
        "distances": folder / f"{stem}_distances.csv",
        "similarity": folder / f"{stem}_similarity.csv",
        "thresholds": folder / f"{stem}_thresholds.csv",
        "documents": folder / f"{stem}_documents.csv",
        "evaluation": folder / f"{stem}_evaluation.csv",
        "groups": folder / f"{stem}_groups.arff",
        "nominal": folder / f"{stem}_groups_nominal.arff",
    }
    write_matrix_csv(report.distances, report.documents, paths["distances"])
    write_matrix_csv(report.similarity, report.documents, paths["similarity"])
    _write_csv(
        paths["thresholds"],
        ["threshold", "smallest similar set", "groups", "smallest group"],
        [[decimal(t.threshold), t.smallest_set, t.groups, t.smallest_group] for t in report.trials],
    )
    _write_csv(
        paths["documents"],
        ["label", "url", "group", *(run.name for run in report.runs)],
        [
            [label, url, group, *(int(run.assignments[row]) for run in report.runs)]
            for row, (label, url, group) in enumerate(
                zip(report.documents, report.matrix.urls, report.labels, strict=True)
            )
        ],
    )
    _write_csv(
        paths["evaluation"],
        ["algorithm", "clusters", "incorrect", "error rate", "classes of clusters", "counts"],
        [
            [
                run.name,
                len(run.evaluation.counts),
                run.evaluation.incorrect,
                decimal(run.evaluation.error_rate),
                " ".join(
                    f"{cluster}:{name or '-'}"
                    for cluster, name in enumerate(run.evaluation.group_classes)
                ),
                confusion_text(run.evaluation),
            ]
            for run in report.runs
        ],
    )
    rows = grouped_rows(report.matrix, report.labels)
    for key, as_nominal in (("groups", False), ("nominal", True)):
        attributes = grouped_attributes(report.matrix, report.labels, as_nominal)
        write_arff(paths[key], f"{stem}_groups", attributes, rows)
    return list(paths.values())


def confusion_text(evaluation: ClassesToClusters) -> str:
    """Documents of each class in each cluster, e.g. `0:[13 0] 1:[0 7]` (classes in order)."""
    return " ".join(
        f"{cluster}:[{' '.join(str(int(count)) for count in row)}]"
        for cluster, row in enumerate(evaluation.counts)
    )


def _write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    write_rows(path, [header, *rows])
