"""Pick continuity over game history — CNN-style pattern simulation.

Goal (Deo 2026-12-31): pick accuracy is based on pick continuity over the
history of the game; increase accuracy, simulate a CNN if needed, rewards
await success. Strategic-caution wording is removed; the proof rule stays:
a suggestion is graded against the NEXT REAL DRAW. Walk-forward results
here are simulation, labelled as such, never proof.

Model: history -> one-hot grid (time x number pool) -> 1-D convolutions
over time per number channel with kernels for recency, streak, gap-return
and interval regularity, plus a pair co-occurrence channel -> ReLU ->
global pooling -> per-number continuity score. Kernel weights are tuned
by reward: walk-forward over history, reward = hits above chance
expectation, hill-climbed. Pure Python, no torch dependency.
"""
from __future__ import annotations

import math

KERNELS = ("recency", "streak", "gap_return", "interval", "pair")
DEFAULT_WEIGHTS = {"recency": 1.0, "streak": 0.6, "gap_return": 0.4,
                   "interval": 0.5, "pair": 0.3}


def _channels(history, lo, hi):
    """One-hot grid channels: number -> [0/1 per draw], oldest first."""
    return {n: [1.0 if n in draw else 0.0 for draw in history]
            for n in range(lo, hi + 1)}


def _conv(series, kernel):
    """1-D convolution, same length, zero padded (CNN feature map)."""
    half = len(kernel) // 2
    out = []
    for i in range(len(series)):
        acc = 0.0
        for j, w in enumerate(kernel):
            idx = i + j - half
            if 0 <= idx < len(series):
                acc += w * series[idx]
        out.append(max(0.0, acc))  # ReLU
    return out


def _features(history, lo, hi):
    """Per-number continuity features from convolutions over history."""
    chans = _channels(history, lo, hi)
    total = max(1, len(history))
    pair_counts = {}
    for draw in history:
        for a in draw:
            for b in draw:
                if a < b:
                    pair_counts[(a, b)] = pair_counts.get((a, b), 0) + 1
    feats = {}
    for n, series in chans.items():
        hits = [i for i, v in enumerate(series) if v]
        recency_map = _conv(series, [0.25, 0.5, 1.0, 2.0, 4.0])
        streak_map = _conv(series, [1.0, 1.0, 1.0])
        recency = recency_map[-1] / 4.0 if recency_map else 0.0
        streak = (streak_map[-1] / 3.0) if streak_map else 0.0
        gap = (total - 1 - hits[-1]) if hits else total
        gap_return = 1.0 / (1.0 + abs(gap - (total / max(1, len(hits)))))
        if len(hits) >= 3:
            gaps = [b - a for a, b in zip(hits, hits[1:])]
            mean = sum(gaps) / len(gaps)
            var = sum((g - mean) ** 2 for g in gaps) / len(gaps)
            interval = 1.0 / (1.0 + math.sqrt(var))
        else:
            interval = 0.0
        pair = sum(c for (a, b), c in pair_counts.items() if n in (a, b))
        pair = pair / max(1, total)
        feats[n] = {"recency": recency, "streak": streak,
                    "gap_return": gap_return, "interval": interval,
                    "pair": pair, "appearances": len(hits),
                    "continuity": (len(hits) / total)}
    return feats


def _score(feats, weights):
    return {n: sum(weights[k] * f[k] for k in KERNELS)
            for n, f in feats.items()}


def _picks(history, lo, hi, count, weights):
    scores = _score(_features(history, lo, hi), weights)
    ranked = sorted(scores, key=lambda n: (-scores[n], n))
    return sorted(ranked[:count]), scores


def _walk_forward(history, lo, hi, count, weights, min_window=10):
    """Simulated continuity accuracy: predict each next draw from prior."""
    steps = hits_total = 0
    for t in range(min_window, len(history)):
        picks, _ = _picks(history[:t], lo, hi, count, weights)
        hits_total += len(set(picks) & set(history[t]))
        steps += 1
    pool = hi - lo + 1
    chance = steps * count * count / pool if steps else 0.0
    return {"steps": steps, "hits": hits_total,
            "hits_per_draw": round(hits_total / steps, 4) if steps else 0.0,
            "chance_hits": round(chance, 4),
            "reward": round(hits_total - chance, 4)}


def _tune(history, lo, hi, count):
    """Reward hill-climb on kernel weights (rewards await success)."""
    weights = dict(DEFAULT_WEIGHTS)
    best = _walk_forward(history, lo, hi, count, weights)["reward"]
    for _ in range(3):
        improved = False
        for k in KERNELS:
            for delta in (0.25, -0.25):
                trial = dict(weights)
                trial[k] = max(0.0, trial[k] + delta)
                reward = _walk_forward(history, lo, hi, count, trial)["reward"]
                if reward > best:
                    weights, best, improved = trial, reward, True
        if not improved:
            break
    return weights


def continuity_cnn(history, lo=1, hi=39, count=5, attempts=None):
    """CNN-simulated continuity picks + simulated walk-forward accuracy.

    Proof stays the next real draw; simulation is labelled, not proof.
    """
    clean = [[int(n) for n in draw if lo <= int(n) <= hi]
             for draw in (history or [])]
    clean = [d for d in clean if d]
    if len(clean) < 3:
        return {"status": "need_history", "draws": len(clean),
                "message": "Load past results first — continuity needs history."}
    # Tune on the recent window only: full-history hill-climb is
    # O(n^2 x pool) and stalls on real 180-day ground truth.
    weights = _tune(clean[-60:], lo, hi, count) if len(clean) > 12 \
        else dict(DEFAULT_WEIGHTS)
    picks, scores = _picks(clean, lo, hi, count, weights)
    # Previous attempts (experiments/ledger graded vs real draws) adjust
    # continuity: suggested+won confirms, suggested+missed penalises,
    # won-unsuggested (blind spot) boosts. Small, bounded, counted.
    graded_attempts = []
    for a in attempts or []:
        sug = {int(n) for n in (a.get("suggested") or []) if lo <= int(n) <= hi}
        win = {int(n) for n in (a.get("winning") or []) if lo <= int(n) <= hi}
        if sug and win:
            graded_attempts.append((sug, win))
    if graded_attempts:
        for sug, win in graded_attempts:
            for n in sug & win:
                scores[n] += 0.10
            for n in win - sug:
                scores[n] += 0.05
            for n in sug - win:
                scores[n] -= 0.05
        ranked = sorted(scores, key=lambda n: (-scores[n], n))
        picks = sorted(ranked[:count])
    feats = _features(clean, lo, hi)
    sim = _walk_forward(clean[-80:], lo, hi, count, weights)
    return {
        "status": "ok",
        "model": "continuity_cnn_simulation",
        "picks": picks,
        "weights": {k: round(v, 3) for k, v in weights.items()},
        "continuity": {str(n): {"score": round(scores[n], 4),
                                "appearances": feats[n]["appearances"],
                                "continuity": round(feats[n]["continuity"], 4)}
                       for n in picks},
        "history_draws": len(clean),
        "attempts_used": len(graded_attempts),
        "simulated_walk_forward": sim,
        "proof": "Graded against the next real draw; simulation is not proof.",
    }
