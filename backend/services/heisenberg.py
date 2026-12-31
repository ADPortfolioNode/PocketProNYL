"""Heisenberg uncertainty solution — narrow prediction from graded picks.

Deo 2026-12-31: use the Heisenberg uncertainty solution to analyse past
lottery suggestions against their target game winning numbers and narrow
prediction moving forward.

Analogy made operational: a number has a position (its value/slot) and a
momentum (how fast the winning position moves draw to draw). Pinning the
exact position raises momentum uncertainty and vice versa — so instead of
claiming exact picks, measure the error distribution of past suggestions
vs winning numbers (slot error, near-miss distance, hit/miss calibration)
and narrow the forward candidate pool to the band where winners actually
landed relative to suggestions. Posterior per number: rewarded when it won
(especially when suggested), credited for near misses, penalised when
suggested and absent, boosted when it won unsuggested (blind spot).

Proof rule stays: narrowed picks are graded against the NEXT REAL DRAW.
Back-analysis of past pairs is measurement, not proof of future accuracy.
"""
from __future__ import annotations

import math


def _clean(draw, lo, hi):
    return sorted({int(n) for n in (draw or []) if lo <= int(n) <= hi})


def heisenberg(pairs, lo=1, hi=39, count=5, history=None):
    """pairs: [{suggested:[...], winning:[...]}] graded past suggestions."""
    graded = []
    for p in pairs or []:
        s = _clean(p.get("suggested"), lo, hi)
        w = _clean(p.get("winning"), lo, hi)
        if s and w:
            graded.append((s, w))
    if len(graded) < 3:
        return {"status": "need_pairs", "graded_pairs": len(graded),
                "message": "Need at least 3 past suggestions graded against "
                           "their winning numbers to measure uncertainty."}

    pool = list(range(lo, hi + 1))
    slot_errors, momenta = [], []
    post = {n: 0.0 for n in pool}
    hits = near = suggested_total = 0
    # Momentum from previous game history (ground truth) when supplied:
    # how fast winning positions actually moved draw to draw.
    hist = [_clean(d, lo, hi) for d in (history or [])]
    hist = [d for d in hist if d]
    for a, b in zip(hist, hist[1:]):
        momenta.extend(y - x for x, y in zip(a, b))
    prev_winning = None
    for s, w in graded:
        hits += len(set(s) & set(w))
        suggested_total += len(s)
        for a, b in zip(s, w):  # slot position error
            slot_errors.append(b - a)
        if prev_winning and not hist:
            momenta.extend(b - a for a, b in zip(prev_winning, w))
        prev_winning = w
        for n in pool:
            if n in w and n in s:
                post[n] += 2.0            # suggested and won: confirmed
            elif n in w:
                post[n] += 1.5            # won unsuggested: blind spot
            elif n in s:
                d = min(abs(n - m) for m in w)
                if d <= 2:
                    near += 1
                    post[n] += 0.5 / d    # near miss: position almost right
                else:
                    post[n] -= 1.0        # suggested, nowhere near
    mean_err = sum(slot_errors) / len(slot_errors)
    var = sum((e - mean_err) ** 2 for e in slot_errors) / len(slot_errors)
    delta_position = math.sqrt(var)                       # Δx
    delta_momentum = (math.sqrt(sum(m * m for m in momenta) / len(momenta))
                      if momenta else 0.0)                # Δp
    uncertainty = delta_position * delta_momentum

    # Narrow: keep the strongest posterior band, at least count*3 numbers,
    # at most half the pool — narrowing must actually narrow.
    ranked = sorted(pool, key=lambda n: (-post[n], n))
    positive = [n for n in ranked if post[n] > 0]
    keep = max(count, min(len(pool) // 2, len(positive)))
    narrowed = sorted(ranked[:keep])
    picks = sorted(ranked[:count])
    chance_hits = suggested_total * count / len(pool)
    return {
        "status": "ok",
        "model": "heisenberg_uncertainty_narrowing",
        "graded_pairs": len(graded),
        "history_draws": len(hist),
        "hits": hits, "near_misses": near,
        "hit_rate": round(hits / suggested_total, 4) if suggested_total else 0.0,
        "chance_hits": round(chance_hits, 4),
        "mean_slot_error": round(mean_err, 4),
        "delta_position": round(delta_position, 4),
        "delta_momentum": round(delta_momentum, 4),
        "uncertainty_product": round(uncertainty, 4),
        "pool_size": len(pool),
        "narrowed_pool": narrowed,
        "narrowed_size": len(narrowed),
        "narrowing_ratio": round(len(narrowed) / len(pool), 4),
        "picks": picks,
        "posterior": {str(n): round(post[n], 3) for n in narrowed},
        "retrodiction": retrodiction_loo(hist, lo, hi, count),
        "proof": "Narrowed picks graded against the next real draw; "
                 "past-pair analysis is measurement, not proof.",
    }


def _side_scores(draws, lo, hi, decay=0.5):
    """Distance-weighted number scores from draws ordered nearest-first."""
    scores = {n: 0.0 for n in range(lo, hi + 1)}
    for dist, draw in enumerate(draws, start=1):
        w = decay ** (dist - 1)
        for n in draw:
            scores[n] += w
    return scores


def _estimate(before, after, lo, hi, count, decay=0.5):
    """Estimate a missing middle draw from both sides (retrodiction).

    before/after: draws nearest-first on each side. Two-state weighting:
    each side contributes distance-decayed number scores, plus slot
    interpolation credit near the average of the neighbouring slot
    values. after=[] is the past-only (forward) estimator.
    """
    scores = _side_scores(before, lo, hi, decay)
    for n, v in _side_scores(after, lo, hi, decay).items():
        scores[n] += v
    if before and after:
        for a, b in zip(before[0], after[0]):
            mid = (a + b) / 2.0
            for n in scores:
                scores[n] += 0.5 * math.exp(-((n - mid) ** 2) / 8.0)
    ranked = sorted(scores, key=lambda n: (-scores[n], n))
    return sorted(ranked[:count]), scores


def retrodiction_loo(history, lo=1, hi=39, count=5, window=5):
    """Leave-one-out grading: hide each middle draw, estimate it from
    before-only vs before+after, grade hits and slot-error variance.

    This is the measured analog of the video's 21%: variance of the
    two-sided estimate vs the past-only estimate on known draws.
    Measurement on past draws, not proof of future accuracy.
    """
    hist = [d for d in (_clean(d, lo, hi) for d in (history or [])) if d]
    if len(hist) < 5:
        return {"status": "need_history", "history_draws": len(hist),
                "message": "Need at least 5 ground-truth draws for "
                           "leave-one-out retrodiction grading."}
    results = {}
    for mode in ("past_only", "two_sided"):
        hits = trials = 0
        errors = []
        for i in range(1, len(hist) - 1):
            before = hist[max(0, i - window):i][::-1]
            after = hist[i + 1:i + 1 + window] if mode == "two_sided" else []
            picks, _ = _estimate(before, after, lo, hi, count)
            actual = hist[i]
            hits += len(set(picks) & set(actual))
            trials += 1
            errors.extend(b - a for a, b in zip(picks, actual))
        mse = sum(e * e for e in errors) / len(errors)
        results[mode] = {"trials": trials, "hits": hits,
                         "hits_per_draw": round(hits / trials, 4),
                         "slot_error_mse": round(mse, 4)}
    past_var = results["past_only"]["slot_error_mse"]
    two_var = results["two_sided"]["slot_error_mse"]
    reduction = (round((past_var - two_var) / past_var * 100, 2)
                 if past_var else 0.0)
    # Forward picks: past-only estimator (no future exists yet), tuned
    # by the same window the LOO grading just measured.
    forward, _ = _estimate(hist[-window:][::-1], [], lo, hi, count)
    return {
        "status": "ok",
        "model": "two_sided_retrodiction_loo",
        "history_draws": len(hist), "window": window,
        **results,
        "variance_reduction_pct": reduction,
        "chance_hits_per_draw": round(count * count / (hi - lo + 1), 4),
        "forward_picks": forward,
        "proof": "Leave-one-out grades estimates against known middle "
                 "draws; forward picks graded against the next real draw.",
    }
