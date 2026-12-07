import pytest

from exploreit.clustering.evaluation import classes_to_clusters
from exploreit.clustering.pipeline import confusion_text


def test_perfect_match_has_no_errors() -> None:
    result = classes_to_clusters([1, 1, 0, 0], ["G1", "G1", "G2", "G2"])

    assert result.group_classes == ("G2", "G1")
    assert result.incorrect == 0


def test_documents_outside_their_class_group_are_errors() -> None:
    result = classes_to_clusters([0, 0, 0, 1, 1, 1], ["A", "A", "B", "B", "B", "A"])

    assert result.counts.tolist() == [[2, 1], [1, 2]]
    assert result.group_classes == ("A", "B")
    assert result.incorrect == 2
    assert result.error_rate == pytest.approx(2 / 6)


def test_more_groups_than_classes_leave_a_group_without_class() -> None:
    result = classes_to_clusters([0, 0, 1, 2], ["A", "A", "A", "B"])

    assert result.group_classes == ("A", None, "B")
    assert result.incorrect == 1


def test_each_class_names_at_most_one_group() -> None:
    result = classes_to_clusters([0, 1, 1], ["A", "A", "A"])

    assert sorted(result.group_classes, key=str) == ["A", None]
    assert result.incorrect == 1


def test_groups_and_classes_must_have_the_same_length() -> None:
    with pytest.raises(ValueError):
        classes_to_clusters([0, 1], ["A"])


def test_confusion_text_lists_class_counts_per_cluster() -> None:
    result = classes_to_clusters([0, 0, 1], ["A", "B", "B"])

    assert confusion_text(result) == "0:[1 1] 1:[0 1]"
