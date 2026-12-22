"""Reverse regression vs forward set: measured agreement, no edge claim."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from prediction.chain.reverse_regression import (  # noqa: E402
    compare_score_sets,
    reverse_scores,
    summarize_comparisons,
)


def test_reverse_scores_rank_hit_like_features_higher():
    # Feature 0 is high exactly when the outcome hits; feature 1 is noise.
    X = np.array([[2.0, 0.0], [3.0, 1.0], [-2.0, 0.0], [-3.0, 1.0]] * 10)
    y = np.array([1, 1, 0, 0] * 10)
    scores = reverse_scores(X, y, np.array([[3.0, 0.5], [-3.0, 0.5], [0.0, 0.5]]))
    assert scores[0] > scores[2] > scores[1]


def test_compare_score_sets_agree_and_disagree_measured():
    row = compare_score_sets(
        [9, 8, 7, 6, 5, 1, 0],
        [9, 8, 1, 6, 0, 5, 7],
        actual_offsets=[0, 1, 5],
        k=5,
    )
    assert row["forward_offsets"] == [0, 1, 2, 3, 4]
    assert row["reverse_offsets"] == [0, 1, 6, 3, 5]
    assert row["agreed_offsets"] == [0, 1, 3]
    assert row["forward_only_offsets"] == [2, 4]
    assert row["reverse_only_offsets"] == [5, 6]
    assert row["forward_hits"] == 2
    assert row["reverse_hits"] == 3
    assert row["agreed_hits"] == 2
    assert row["exact_set_match"] is False


def test_summary_dynamic_counts_and_no_edge():
    rows = [
        compare_score_sets([5, 4, 3, 2, 1, 0], [5, 4, 3, 2, 1, 0], [0, 1, 2], k=3),
        compare_score_sets([5, 4, 3, 2, 1, 0], [0, 1, 2, 3, 4, 5], [3, 4, 5], k=3),
    ]
    summary = summarize_comparisons(rows, pool=6, pick_count=3)
    assert summary["draws"] == 2
    assert summary["mean_overlap"] == 1.5
    assert summary["overlap_distribution"] == {"0": 1, "1": 0, "2": 0, "3": 1}
    assert summary["forward_total_hits"] == 3
    assert summary["reverse_total_hits"] == 6
    assert summary["chance_mean_hits"] == 1.5
    assert summary["no_edge"] is True
    assert "not proof of an edge" in summary["plain"]


def test_empty_summary_is_unknown_not_agreement():
    summary = summarize_comparisons([], pool=39, pick_count=5)
    assert summary["draws"] == 0
    assert "unknown" in summary["plain"]
