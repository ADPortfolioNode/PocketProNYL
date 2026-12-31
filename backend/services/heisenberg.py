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
    keep = max(count * 3, min(len(pool) // 2, count * 4))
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
        "proof": "Narrowed picks graded against the next real draw; "
                 "past-pair analysis is measurement, not proof.",
    }
