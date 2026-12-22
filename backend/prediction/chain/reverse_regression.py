"""Reverse-regression diagnostic set, compared with forward regression.

Forward regression (the current stacking meta-learner) models
``P(number hits | features before the draw)``. Reverse regression models
the features conditional on the outcome, ``features | hit`` versus
``features | miss``, then inverts that comparison with a ridge-shrunk
diagonal discriminant. Both see exactly the same leak-free feature rows
and the same training window; only the direction of the regression
changes.

This is a disagreement diagnostic, not a new edge claim. Agreement
between two models trained on the same history is expected, and only
walk-forward grading against following real draws can say whether either
set did better than chance.
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np


def reverse_scores(X_train, y_train, X_predict, *, ridge: float = 1.0) -> np.ndarray:
    """Score candidate numbers by inverting hit/miss feature means.

    Features are standardized from the training rows only. The diagonal
    pooled variance is ridge-shrunk so one noisy feature cannot dominate
    the direction. Higher is more hit-like under the reverse model.
    """
    X = np.asarray(X_train, dtype=float)
    y = np.asarray(y_train, dtype=float).reshape(-1)
    Xp = np.asarray(X_predict, dtype=float)
    if X.ndim != 2 or Xp.ndim != 2 or X.shape[1] != Xp.shape[1]:
        raise ValueError("training and prediction features must be 2-D with equal width")
    if len(y) != len(X) or len(y) == 0 or y.min() == y.max():
        return np.zeros(len(Xp), dtype=float)

    centre = X.mean(axis=0)
    scale = X.std(axis=0)
    scale = np.where(scale < 1e-9, 1.0, scale)
    Z = (X - centre) / scale
    Zp = (Xp - centre) / scale
    hit = y > 0.5
    mu_hit = Z[hit].mean(axis=0)
    mu_miss = Z[~hit].mean(axis=0)
    pooled_var = (
        ((Z[hit] - mu_hit) ** 2).sum(axis=0)
        + ((Z[~hit] - mu_miss) ** 2).sum(axis=0)
    ) / max(len(y) - 2, 1)
    direction = (mu_hit - mu_miss) / (pooled_var + float(ridge))
    prior = float(y.mean())
    prior_log_odds = math.log(max(prior, 1e-9) / max(1.0 - prior, 1e-9))
    return (Zp - (mu_hit + mu_miss) / 2.0) @ direction + prior_log_odds


def _top_k(scores, k: int) -> list[int]:
    values = np.asarray(scores, dtype=float)
    return [int(i) for i in np.argsort(-values, kind="stable")[:k]]


def _ranks(scores) -> np.ndarray:
    values = np.asarray(scores, dtype=float)
    return np.argsort(np.argsort(values, kind="stable"), kind="stable").astype(float)


def spearman(left, right) -> float | None:
    if len(left) < 2 or len(left) != len(right):
        return None
    a, b = _ranks(left), _ranks(right)
    if a.std() == 0 or b.std() == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def compare_score_sets(forward_scores, reverse_scores_values, actual_offsets, k: int) -> dict:
    """One following-draw comparison of the two top-k sets."""
    forward = _top_k(forward_scores, k)
    reverse = _top_k(reverse_scores_values, k)
    actual = {int(v) for v in actual_offsets}
    agreed = sorted(set(forward) & set(reverse))
    forward_only = sorted(set(forward) - set(reverse))
    reverse_only = sorted(set(reverse) - set(forward))
    overlap = len(agreed)
    return {
        "forward_offsets": forward,
        "reverse_offsets": reverse,
        "actual_offsets": sorted(actual),
        "agreed_offsets": agreed,
        "forward_only_offsets": forward_only,
        "reverse_only_offsets": reverse_only,
        "overlap": overlap,
        "jaccard": overlap / (2 * k - overlap) if 2 * k > overlap else 1.0,
        "exact_set_match": overlap == k,
        "forward_hits": len(set(forward) & actual),
        "reverse_hits": len(set(reverse) & actual),
        "agreed_hits": len(set(agreed) & actual),
        "forward_only_hits": len(set(forward_only) & actual),
        "reverse_only_hits": len(set(reverse_only) & actual),
        "score_spearman": spearman(forward_scores, reverse_scores_values),
    }


def _hypergeometric_total_p_value(total_hits: int, draws: int, pool: int,
                                  pick_count: int, actual_count: int) -> float | None:
    """Exact P(total hits >= observed) for independent random tickets."""
    if draws <= 0 or pool <= 0:
        return None
    lo = max(0, pick_count + actual_count - pool)
    hi = min(pick_count, actual_count)
    pmf = [
        math.comb(actual_count, hits)
        * math.comb(pool - actual_count, pick_count - hits)
        / math.comb(pool, pick_count)
        for hits in range(lo, hi + 1)
    ]
    dist = [1.0]
    for _ in range(draws):
        nxt = [0.0] * (len(dist) + hi)
        for base, base_p in enumerate(dist):
            if not base_p:
                continue
            for offset, p in enumerate(pmf):
                nxt[base + lo + offset] += base_p * p
        dist = nxt
    return float(sum(dist[max(total_hits, 0):]))


def _sign_test_p_value(forward_wins: int, reverse_wins: int) -> float | None:
    decided = forward_wins + reverse_wins
    if decided == 0:
        return None
    tail = sum(
        math.comb(decided, i) for i in range(min(forward_wins, reverse_wins) + 1)
    ) / (2 ** decided)
    return min(1.0, 2.0 * tail)


def summarize_comparisons(rows: list[dict], *, pool: int, pick_count: int,
                          actual_count: int | None = None) -> dict:
    """Aggregate walk-forward rows; every count is derived from the rows."""
    rows = list(rows or [])
    n = len(rows)
    actual_count = pick_count if actual_count is None else int(actual_count)
    if n == 0:
        return {"draws": 0, "plain": "No following-draw comparisons yet — unknown, not agreement."}

    def total(key):
        return int(sum(int(row.get(key) or 0) for row in rows))

    def mean(key):
        values = [float(row[key]) for row in rows if row.get(key) is not None]
        return float(np.mean(values)) if values else None

    overlap_counts = Counter(int(row.get("overlap") or 0) for row in rows)
    agreed_slots = total("overlap")
    disagreement_slots = n * pick_count - agreed_slots
    forward_hits, reverse_hits = total("forward_hits"), total("reverse_hits")
    chance_mean = pick_count * actual_count / pool if pool else None
    forward_wins = sum(1 for row in rows if row["forward_hits"] > row["reverse_hits"])
    reverse_wins = sum(1 for row in rows if row["reverse_hits"] > row["forward_hits"])
    summary = {
        "draws": n,
        "pool": int(pool),
        "pick_count": int(pick_count),
        "mean_overlap": mean("overlap"),
        "overlap_distribution": {str(k): int(overlap_counts.get(k, 0))
                                 for k in range(pick_count + 1)},
        "exact_set_match_rate": float(np.mean([bool(r["exact_set_match"]) for r in rows])),
        "mean_jaccard": mean("jaccard"),
        "mean_score_spearman": mean("score_spearman"),
        "agreed_slots": agreed_slots,
        "agreed_slot_hit_rate": (total("agreed_hits") / agreed_slots
                                 if agreed_slots else None),
        "forward_only_slot_hit_rate": (total("forward_only_hits") / disagreement_slots
                                       if disagreement_slots else None),
        "reverse_only_slot_hit_rate": (total("reverse_only_hits") / disagreement_slots
                                       if disagreement_slots else None),
        "chance_slot_hit_rate": actual_count / pool if pool else None,
        "forward_total_hits": forward_hits,
        "reverse_total_hits": reverse_hits,
        "forward_mean_hits": forward_hits / n,
        "reverse_mean_hits": reverse_hits / n,
        "chance_mean_hits": chance_mean,
        "forward_p_value_vs_chance": _hypergeometric_total_p_value(
            forward_hits, n, pool, pick_count, actual_count),
        "reverse_p_value_vs_chance": _hypergeometric_total_p_value(
            reverse_hits, n, pool, pick_count, actual_count),
        "forward_better_draws": forward_wins,
        "reverse_better_draws": reverse_wins,
        "tied_draws": n - forward_wins - reverse_wins,
        "paired_sign_p_value": _sign_test_p_value(forward_wins, reverse_wins),
        "no_edge": True,
    }
    summary["plain"] = (
        f"They agree on {summary['mean_overlap']:.2f} of {pick_count} numbers per draw "
        f"over {n} following real draws. Forward {summary['forward_mean_hits']:.3f} hits/draw, "
        f"reverse {summary['reverse_mean_hits']:.3f}, chance {chance_mean:.3f}. "
        "Agreement is a diagnostic, not proof of an edge; disagreement is where the "
        "two regressions read the same history differently."
    )
    return summary


def walk_forward_reverse_comparison(builder, positions, *, window: int = 360) -> dict:
    """Compare forward stacking vs reverse regression on following draws.

    ``builder`` is the existing leak-free FeatureBuilder. For position j,
    both models train only on positions in ``[j-window, j)`` and are graded
    against draw j — the following real draw, never a draw either model saw.
    """
    from prediction.chain.stacking import fit_meta, stack_rows

    rows = []
    for j in positions:
        j = int(j)
        train_positions = list(range(max(builder.min_history, j - int(window)), j))
        if len(train_positions) < 10 or j >= len(builder.history):
            continue
        X_train, y_train = stack_rows(builder, train_positions)
        X_predict = builder.features_at(j)
        forward = fit_meta(X_train, y_train).predict_proba(X_predict)[:, 1]
        reverse = reverse_scores(X_train, y_train, X_predict)
        actual = np.where(builder.labels_at(j) > 0)[0]
        row = compare_score_sets(forward, reverse, actual, builder.rules.primary_count)
        draw = builder.history[j]
        row.update({
            "position": j,
            "actual_draw_date": draw.draw_date.isoformat() if draw.draw_date else None,
            "actual_draw_session": str((draw.metadata or {}).get("draw_session") or "") or None,
            "forward_numbers": [int(v + builder.rules.primary_min)
                                for v in row["forward_offsets"]],
            "reverse_numbers": [int(v + builder.rules.primary_min)
                                for v in row["reverse_offsets"]],
            "actual_numbers": [int(v + builder.rules.primary_min)
                               for v in row["actual_offsets"]],
            "agreed_numbers": [int(v + builder.rules.primary_min)
                               for v in row["agreed_offsets"]],
            "forward_only_numbers": [int(v + builder.rules.primary_min)
                                     for v in row["forward_only_offsets"]],
            "reverse_only_numbers": [int(v + builder.rules.primary_min)
                                     for v in row["reverse_only_offsets"]],
        })
        rows.append(row)
    summary = summarize_comparisons(
        rows,
        pool=builder.size,
        pick_count=builder.rules.primary_count,
        actual_count=builder.rules.primary_count,
    )
    return {
        "method": {
            "current": "forward logistic regression: P(hit | pre-draw features)",
            "reverse": "reverse regression: pre-draw features | hit vs miss, inverted",
            "training_window_draws": int(window),
            "grading": "each set graded only against the following real draw",
            "same_features_same_window": True,
        },
        "summary": summary,
        "rows": rows,
    }
