"""Measured uncertainty for picks — honest, plain, never an edge claim.

Leverage from recent uncertainty research (2025-2026 correlation-
disturbance / entropic-uncertainty work) is discipline, not prediction:
quantify the trade-off, state the bound, never claim past it. Quantum
uncertainty gives no edge in classical lottery draws. Everything here
is measured from graded suggestions vs the exact chance baseline the
accuracy report already computes; counts are dynamic, never hardcoded.
"""
from __future__ import annotations

import math
from collections import Counter

NO_EDGE = ("Accuracy is measured, not an edge: picks never change the "
           "odds of a draw, and no uncertainty result makes them do so.")
COVERAGE = 0.90


def _numbers(graded):
    out = []
    for row in graded or []:
        for n in row.get("numbers") or row.get("predicted_numbers") or []:
            try:
                out.append(int(n))
            except (TypeError, ValueError):
                pass
    return out


def measured_uncertainty(pooled, graded, rules, backtest=None):
    """Panel dict from pooled stats + graded rows + game rules."""
    pooled = pooled or {}
    n = int(pooled.get("graded") or 0)
    mean = pooled.get("mean_hits")
    expected = pooled.get("expected_mean_hits_by_chance")
    p_value = pooled.get("p_value_exact")
    if n == 0:
        verdict = ("No graded picks yet — uncertainty is unknown, not low. "
                   "Grade real picks first; until then chance is the only honest baseline.")
    elif p_value is not None and p_value < 0.05 and mean is not None and expected is not None and mean > expected:
        verdict = (f"Above chance on {n} graded picks (exact p = {p_value:.4f}) — "
                   "still not an edge claim; small samples swing, keep grading.")
    else:
        verdict = (f"Inside chance noise on {n} graded picks: measured hits are what "
                   "random tickets would get. That is the bound — stated, not wished past.")

    # Entropy of the pick distribution vs uniform (chance).
    nums = _numbers(graded)
    pool = max(int(rules.get("primary_max", 0)) - int(rules.get("primary_min", 1)) + 1, 1)
    entropy = None
    if nums and pool > 1:
        counts = Counter(nums)
        total = len(nums)
        h = -sum((c / total) * math.log2(c / total) for c in counts.values())
        h_max = math.log2(pool)
        ratio = h / h_max if h_max else None
        entropy = {
            "bits": round(h, 4), "uniform_bits": round(h_max, 4),
            "ratio_to_uniform": round(ratio, 4) if ratio is not None else None,
            "picked_numbers_counted": total,
            "plain": ("Near-uniform: the data is not telling us much — history only "
                      "reduces uncertainty by the measured correlation amount."
                      if ratio is not None and ratio >= 0.9 else
                      "Picks concentrate on fewer numbers than chance would; "
                      "concentration is not accuracy — grading decides."),
        }

    # Conformal-style set: how many distinct numbers cover COVERAGE of
    # historically picked numbers (dynamic, from graded rows only).
    conformal = None
    if nums:
        counts = Counter(nums).most_common()
        total = len(nums)
        covered, needed = 0, 0
        for _num, c in counts:
            covered += c
            needed += 1
            if covered / total >= COVERAGE:
                break
        conformal = {
            "coverage": COVERAGE,
            "numbers_needed": needed,
            "pool_size": pool,
            "plain": (f"At {int(COVERAGE * 100)}% coverage of past picks, the honest set is "
                      f"{needed} of {pool} numbers wide — wider set, more honest uncertainty. "
                      "Coverage describes past picks, never the next draw."),
        }

    # Prime-number mapping readout (recent prime-pattern research noted
    # in docs): share of picks that are prime vs the pool's prime share.
    # Descriptive mapping only — primes in a pool do not change draw odds.
    def _is_prime(v):
        if v < 2:
            return False
        return all(v % d for d in range(2, int(v ** 0.5) + 1))

    prime_mapping = None
    if nums:
        lo = int(rules.get("primary_min", 1))
        pool_primes = sum(1 for v in range(lo, lo + pool) if _is_prime(v))
        pick_primes = sum(1 for v in nums if _is_prime(v))
        prime_mapping = {
            "pick_prime_share": round(pick_primes / len(nums), 4),
            "pool_prime_share": round(pool_primes / pool, 4) if pool else None,
            "primes_in_pool": pool_primes, "pool_size": pool,
            "plain": ("Prime mapping is a description of the picks, not a signal: "
                      "recent prime-pattern discoveries describe primes themselves; "
                      "a draw does not favour prime numbers."),
        }

    # Correlation-disturbance analogue: tuning on past draws (simulated
    # lift) vs predicting real next draws (real lift), both numbers shown.
    bt = backtest or {}
    sim_lift = bt.get("simulated_lift_vs_random")
    real_lift = pooled.get("lift_vs_chance")
    trade = {
        "tuning_lift_simulated": sim_lift,
        "predictive_lift_real": real_lift,
        "plain": ("Tuning harder on past draws disturbs the picks; only the real "
                  "graded lift counts as correlation with future draws."
                  + (" Tuning gain is inside chance noise, so weights stay held."
                     if not (p_value is not None and p_value < 0.05) else
                     " Real lift is above chance on this sample — keep grading before trusting it.")),
    }
    return {
        "sample_size": n,
        "mean_hits": mean,
        "expected_mean_hits_by_chance": expected,
        "p_value_exact": p_value,
        "verdict": verdict,
        "entropy": entropy,
        "conformal_style_set": conformal,
        "prime_mapping": prime_mapping,
        "correlation_disturbance": trade,
        "no_edge": True,
        "disclaimer": NO_EDGE,
        "research_note": ("Discipline borrowed from 2025-2026 uncertainty research "
                          "(correlation-disturbance bound, entropic uncertainty with "
                          "memory, conformal calibration): quantify, state the bound, "
                          "never claim past it."),
    }
