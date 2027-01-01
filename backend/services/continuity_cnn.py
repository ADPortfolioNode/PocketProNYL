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


def _retro_scores(before, after, lo, hi, decay=0.5):
    """Two-sided retrodiction scores (heisenberg _side_scores shape):
    distance-decayed number credit from draws nearest-first each side,
    plus slot-interpolation credit between neighbouring slots."""
    scores = {n: 0.0 for n in range(lo, hi + 1)}
    for side in (before, after):
        for dist, draw in enumerate(side, start=1):
            w = decay ** (dist - 1)
            for n in draw:
                if lo <= n <= hi:
                    scores[n] += w
    if before and after:
        for a, b in zip(sorted(before[0]), sorted(after[0])):
            mid = (a + b) / 2.0
            for n in scores:
                scores[n] += 0.5 * math.exp(-((n - mid) ** 2) / 8.0)
    return scores


def _pattern_scores(history, lo, hi, recent=20):
    """Pattern formulae per number from recent draws: decade-band
    continuity + parity continuity, centred on chance expectation.
    score(n) = (share of recent winners in n's decade - decade/pool)
             + (share of recent winners with n's parity - 1/2)."""
    pool = hi - lo + 1
    draws = history[-recent:]
    total = sum(len(d) for d in draws) or 1
    decade_counts, parity_counts = {}, {0: 0, 1: 0}
    for d in draws:
        for n in d:
            decade_counts[n // 10] = decade_counts.get(n // 10, 0) + 1
            parity_counts[n % 2] += 1
    out = {}
    for n in range(lo, hi + 1):
        decade_size = sum(1 for m in range(lo, hi + 1) if m // 10 == n // 10)
        out[n] = ((decade_counts.get(n // 10, 0) / total - decade_size / pool)
                  + (parity_counts[n % 2] / total - 0.5))
    return out


def drill_cnn(history, lo=1, hi=39, count=5, max_rounds=20, window=5):
    """Drill CNN weights + per-number balances by recursive retrodiction.

    Deo 2026-12-31: drill numbers/weights/balances until accuracy
    increases, recursively applying retrodiction.

    Honest measurement design:
    - Outer holdout (last 20%, min 10 draws) is NEVER drilled on. It is
      walk-forward graded once, baseline vs drilled, fixed weights.
    - Drill segment (draws before holdout, capped 140) is drilled by
      recursive leave-one-out retrodiction: hide each middle draw,
      estimate it from CNN features (before side) + two-sided
      retrodiction scores + per-number balance; residuals update the
      balances (missed winners up, wrong picks down, near misses half),
      kernel weights + retrodiction weight hill-climb on the same
      trials. Drill trials split chronologically train/validation:
      residuals and hill-climb touch train only; rounds repeat with
      decaying step until VALIDATION retrodiction accuracy (trials
      never drilled on) increases past baseline or max_rounds is hit.
      Train accuracy is in-sample and labelled as such; validation
      stops the drill, untouched outer holdout measures transfer. Forward picks use drilled
      weights+balances (no future side exists yet).
    - Proof stays the next real draw.
    """
    clean = [[int(n) for n in draw if lo <= int(n) <= hi]
             for draw in (history or [])]
    clean = [sorted(set(d)) for d in clean if d]
    if len(clean) < 35:
        return {"status": "need_history", "draws": len(clean),
                "message": "Drill needs at least 35 ground-truth draws "
                           "(drill segment + untouched holdout)."}
    max_rounds = max(1, min(50, int(max_rounds or 20)))
    holdout_n = max(10, len(clean) // 5)
    holdout = clean[-holdout_n:]
    segment = clean[:-holdout_n][-140:]
    pool = list(range(lo, hi + 1))

    # Cache drill trials: CNN features (before side) + retrodiction
    # scores (both sides) + hidden actual. Weights/balances then apply
    # cheaply every round.
    trials = []
    for i in range(10, len(segment) - 1):
        before = segment[max(0, i - window):i][::-1]
        after = segment[i + 1:i + 1 + window]
        trials.append({
            "feats": _features(segment[:i], lo, hi),
            "retro": _retro_scores(before, after, lo, hi),
            "pattern": _pattern_scores(segment[:i], lo, hi),
            "actual": set(segment[i]),
        })

    split = int(len(trials) * 0.7)
    train_trials, val_trials = trials[:split], trials[split:]

    def evaluate(weights, retro_w, balances, subset, pattern_w=0.3):
        hits = 0
        errors = []
        for t in subset:
            scores = {n: sum(weights[k] * t["feats"][n][k] for k in KERNELS)
                      + retro_w * t["retro"][n]
                      + pattern_w * t["pattern"][n] + balances[n]
                      for n in pool}
            ranked = sorted(pool, key=lambda n: (-scores[n], n))
            picks = sorted(ranked[:count])
            hits += len(set(picks) & t["actual"])
            errors.extend(b - a for a, b in zip(picks, sorted(t["actual"])))
        mse = sum(e * e for e in errors) / len(errors) if errors else 0.0
        return hits, mse

    weights = dict(DEFAULT_WEIGHTS)
    retro_w = 0.5
    pattern_w = 0.3
    balances = {n: 0.0 for n in pool}
    base_hits, base_mse = evaluate(weights, retro_w, balances, train_trials, pattern_w)
    base_val_hits, base_val_mse = evaluate(weights, retro_w, balances,
                                           val_trials, pattern_w)
    rounds = []
    best = (base_val_hits, -base_val_mse, dict(weights), retro_w,
            dict(balances), base_hits, base_mse, pattern_w)
    stopped = "max_rounds"
    for rnd in range(1, max_rounds + 1):
        # Recursive retrodiction residual pass -> balance update.
        lr = (2.0 / len(train_trials)) / (1.0 + 0.15 * (rnd - 1))
        for t in train_trials:
            scores = {n: sum(weights[k] * t["feats"][n][k] for k in KERNELS)
                      + retro_w * t["retro"][n]
                      + pattern_w * t["pattern"][n] + balances[n]
                      for n in pool}
            ranked = sorted(pool, key=lambda n: (-scores[n], n))
            picks = set(ranked[:count])
            for n in t["actual"] - picks:
                balances[n] += lr
            for n in picks - t["actual"]:
                near = min(abs(n - m) for m in t["actual"]) <= 2
                balances[n] -= lr / 2.0 if near else lr
        # Hill-climb kernel weights + retrodiction weight on drill trials.
        cur_hits, cur_mse = evaluate(weights, retro_w, balances, train_trials, pattern_w)
        for key in list(KERNELS) + ["retro", "pattern"]:
            for delta in (0.1, -0.1, 0.05, -0.05):
                trial_w, trial_r, trial_p = dict(weights), retro_w, pattern_w
                if key == "retro":
                    trial_r = max(0.0, retro_w + delta)
                elif key == "pattern":
                    trial_p = max(0.0, pattern_w + delta)
                else:
                    trial_w[key] = max(0.0, weights[key] + delta)
                h, m = evaluate(trial_w, trial_r, balances, train_trials,
                                trial_p)
                if (h, -m) > (cur_hits, -cur_mse):
                    weights, retro_w, pattern_w = trial_w, trial_r, trial_p
                    cur_hits, cur_mse = h, m
        val_hits, val_mse = evaluate(weights, retro_w, balances, val_trials, pattern_w)
        rounds.append({
            "round": rnd, "train_hits": cur_hits,
            "train_hits_per_draw": round(cur_hits / len(train_trials), 4),
            "train_slot_mse": round(cur_mse, 4),
            "validation_hits": val_hits,
            "validation_hits_per_draw": round(val_hits / len(val_trials), 4),
            "validation_slot_mse": round(val_mse, 4),
            "weights": {k: round(v, 3) for k, v in weights.items()},
            "retro_weight": round(retro_w, 3),
            "pattern_weight": round(pattern_w, 3),
            "balance_min": round(min(balances.values()), 4),
            "balance_max": round(max(balances.values()), 4),
        })
        if (val_hits, -val_mse) > (best[0], best[1]):
            best = (val_hits, -val_mse, dict(weights), retro_w,
                    dict(balances), cur_hits, cur_mse, pattern_w)
        if rnd >= 3 and val_hits >= base_val_hits + max(
                2, round(0.05 * base_val_hits)):
            stopped = "validation_accuracy_increased"
            break
    (_, _, weights, retro_w, balances, best_train_hits,
     best_train_mse, pattern_w) = best

    # Untouched outer holdout: walk-forward, baseline vs drilled fixed.
    def holdout_hits(w, bal, pat_w):
        hits = 0
        start = len(clean) - holdout_n
        for t in range(start, len(clean)):
            prior = clean[max(0, t - 140):t]
            feats = _features(prior, lo, hi)
            pattern = _pattern_scores(prior, lo, hi)
            scores = {n: sum(w[k] * feats[n][k] for k in KERNELS)
                      + pat_w * pattern[n] + bal[n] for n in pool}
            ranked = sorted(pool, key=lambda n: (-scores[n], n))
            hits += len(set(ranked[:count]) & set(clean[t]))
        return hits

    zero_bal = {n: 0.0 for n in pool}
    base_hold = holdout_hits(dict(DEFAULT_WEIGHTS), zero_bal, 0.3)
    drilled_hold = holdout_hits(weights, balances, pattern_w)
    chance_hold = holdout_n * count * count / len(pool)

    feats = _features(clean[-140:], lo, hi)
    pattern = _pattern_scores(clean, lo, hi)
    scores = {n: sum(weights[k] * feats[n][k] for k in KERNELS)
              + pattern_w * pattern[n] + balances[n] for n in pool}
    ranked = sorted(pool, key=lambda n: (-scores[n], n))
    picks = sorted(ranked[:count])
    top_bal = sorted(pool, key=lambda n: (-balances[n], n))[:count]
    bottom_bal = sorted(pool, key=lambda n: (balances[n], n))[:count]
    return {
        "status": "ok",
        "model": "cnn_drill_recursive_retrodiction",
        "history_draws": len(clean),
        "drill_segment_draws": len(segment),
        "drill_trials": len(trials),
        "holdout_draws": holdout_n,
        "rounds_run": len(rounds),
        "stopped": stopped,
        "rounds": rounds,
        "train_trials": len(train_trials),
        "validation_trials": len(val_trials),
        "drill_baseline": {
            "train_hits": base_hits,
            "train_hits_per_draw": round(base_hits / len(train_trials), 4),
            "validation_hits": base_val_hits,
            "validation_hits_per_draw": round(
                base_val_hits / len(val_trials), 4),
            "validation_slot_mse": round(base_val_mse, 4),
            "note": "before drilling; validation trials never drilled on"},
        "drill_final": {
            "train_hits": best_train_hits,
            "train_hits_per_draw": round(
                best_train_hits / len(train_trials), 4),
            "validation_hits": best[0],
            "validation_hits_per_draw": round(best[0] / len(val_trials), 4),
            "validation_slot_mse": round(-best[1], 4),
            "validation_accuracy_increased": best[0] > base_val_hits,
            "note": "train is in-sample (balances memorise residuals); "
                    "validation is the drill stopping measure"},
        "holdout_untouched": {
            "baseline_hits": base_hold,
            "drilled_hits": drilled_hold,
            "baseline_hits_per_draw": round(base_hold / holdout_n, 4),
            "drilled_hits_per_draw": round(drilled_hold / holdout_n, 4),
            "chance_hits": round(chance_hold, 4),
            "accuracy_increased": drilled_hold > base_hold,
            "note": "walk-forward on draws never drilled on; fixed "
                    "weights+balances; this is the transfer measure"},
        "weights": {k: round(v, 3) for k, v in weights.items()},
        "retro_weight": round(retro_w, 3),
        "pattern_weight": round(pattern_w, 3),
        "pattern_formulae": "decade-band continuity + parity continuity, "
                            "centred on chance (recent 20 draws)",
        "balances_top": {str(n): round(balances[n], 4) for n in top_bal},
        "balances_bottom": {str(n): round(balances[n], 4) for n in bottom_bal},
        "picks": picks,
        "proof": "Forward picks graded against the next real draw; drill "
                 "and holdout results are measurement, not proof.",
    }
