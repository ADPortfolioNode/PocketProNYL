"""Champion-gated promotion of a retro backtest reweight proposal.

The merged retro harness (``services.retro_backtest``) replays history
walk-forward and proposes a reweight from the simulated evidence — but the
proposal is advisory only: it is never compared against the weights that
are live, and it is never applied. This module closes that loop, with the
same discipline the engine's own backtest uses (``engine.backtest``):

1. Baseline: replay the tuning window with the champion weights (the live
   committed mix) and grade every pick.
2. Advisory: ``propose_reweight`` on the baseline rows. A hold verdict
   ends here — nothing moves.
3. Challenger: replay the SAME tuning window with the candidate weights
   (``weights_override`` — the store is never touched for the comparison).
4. Gate 1 (tuning window): the candidate must beat the champion on the
   same target draws — paired sign-flip permutation test
   (``champion_challenger_decision``), one comparison, alpha 0.05.
5. Gate 2 (tail reserve, untouched): both weight sets replay the reserved
   tail the tuning never saw; the candidate must beat the champion there
   too, same test. A tail too small to test holds instead of promoting.
6. Promote: the candidate becomes the live mix in the WeightStore, with a
   history entry carrying the previous weights (reversible from the stored
   record alone, as ``apply_reweight`` does) and both gate decisions.

Everything measured here is simulated evidence, labelled that way end to
end; the live suggestion ledger is never read or written. ``dry_run`` runs
both gates and reports what would happen without writing weights.
"""

from __future__ import annotations

import time
import uuid

from prediction.config.loader import game_rules_from_config
from prediction.metrics.evaluator import (
    DEFAULT_SIGNIFICANCE_ALPHA,
    champion_challenger_decision,
)
from prediction.state.weight_store import WeightStore
from services.graded_reweight import dedupe_graded, propose_reweight
from services.retro_backtest import (
    DEFAULT_HISTORY_WINDOW,
    DEFAULT_MAX_TRIALS,
    DEFAULT_WARMUP,
    read_simulated,
    run_retro_backtest,
)

MIN_PAIRED_TRIALS = 10
MIN_TAIL_DRAWS = 5


def _champion_weights(game: str, engine, store: WeightStore) -> dict:
    """Live committed mix: the engine's resolver when available, else store."""
    if engine is not None:
        try:
            return dict(engine._resolve_weights(game, engine._load_config(game)))
        except AttributeError:
            pass
    return dict(store.load(game).weights or {})


def _side_stats(rows: list[dict], game: str) -> dict:
    """Ticket-level accuracy for one run's rows (unique graded only)."""
    rules = game_rules_from_config(game)
    unique = dedupe_graded([r for r in rows if r.get("status") == "graded"])
    total_hits = sum(int(r.get("hits") or 0) for r in unique)
    total_expected = sum(float(r.get("expected_hits_by_chance") or 0.0) for r in unique)
    mean_hits = round(total_hits / len(unique), 4) if unique else None
    return {
        "trials": len(unique),
        "total_hits": total_hits,
        "expected_hits_by_chance": round(total_expected, 4),
        "mean_hits": mean_hits,
        "accuracy_percent": (
            round(mean_hits / max(rules.primary_count, 1) * 100, 2)
            if mean_hits is not None else None
        ),
        "lift_vs_random": round(total_hits / total_expected, 4) if total_expected > 0 else None,
    }


def _paired_hits(champion_rows: list[dict], challenger_rows: list[dict]):
    """Per-draw hits aligned on the trial index (champion order).

    The index is the identity of a trial: both runs replay the same draws
    with the same parameters, so the same index is the same target draw.
    Draw ids are the fallback for rows written before the index was
    recorded — ids can be missing or shared across sessions, so they are
    never trusted as the join key when an index exists.
    """
    def key(row: dict):
        idx = row.get("target_index")
        if idx is not None:
            return ("index", idx)
        return ("draw_id", row.get("target_draw_id"))

    champion = {key(r): int(r.get("hits") or 0) for r in champion_rows}
    challenger = {key(r): int(r.get("hits") or 0) for r in challenger_rows}
    common = [k for k in champion if k in challenger]
    return [champion[k] for k in common], [challenger[k] for k in common], len(common)


def _rows_for_run(game: str, run_id: str) -> list[dict]:
    return [r for r in read_simulated(game) if r.get("run_id") == run_id]


def _gate(challenger_hits, champion_hits, game: str, *, alpha: float) -> dict:
    """Paired champion/challenger decision on the same target draws."""
    rules = game_rules_from_config(game)
    return champion_challenger_decision(
        challenger_hits, champion_hits, comparisons=1, alpha=alpha,
        primary_count=rules.primary_count,
    )


def promote_from_retro(
    game: str,
    *,
    draws: list | None = None,
    adapter=None,
    engine=None,
    max_trials: int = DEFAULT_MAX_TRIALS,
    stride: int = 1,
    warmup: int = DEFAULT_WARMUP,
    history_window: int = DEFAULT_HISTORY_WINDOW,
    tail_reserve: int | None = None,
    alpha: float = DEFAULT_SIGNIFICANCE_ALPHA,
    min_paired_trials: int = MIN_PAIRED_TRIALS,
    store: WeightStore | None = None,
    persist: bool = True,
    dry_run: bool = False,
) -> dict:
    """Run the retro loop and promote the candidate only if it beats the
    champion on the tuning window AND on the untouched tail reserve.

    The gate reads its evidence back from the retro store, so ``persist``
    must stay True. Weights are written only on a double-gated promote
    (or never, with ``dry_run``).
    """
    if not persist:
        raise ValueError("promote_from_retro reads its evidence back from the retro store; pass persist=True")
    key = str(game or "").strip().lower()
    if draws is None:
        from prediction.core.draw_loader import from_chroma

        draws = from_chroma(key, limit=200_000)
    draws = list(draws or [])
    total = len(draws)
    store = store or WeightStore()

    if adapter is None and engine is None:
        from services.prediction_adapter import PredictionAdapter

        adapter = PredictionAdapter()
    resolved_engine = engine or (adapter.engine if adapter is not None else None)
    champion_weights = _champion_weights(key, resolved_engine, store)

    report: dict = {
        "game": key,
        "simulated": True,
        "source": "retro_promote",
        "verdict": "held",
        "applied": False,
        "dry_run": bool(dry_run),
        "reasons": [],
        "draws_available": total,
        "champion_weights": dict(champion_weights),
        "candidate_weights": None,
        "advisory": None,
        "baseline": None,
        "challenger": None,
        "tuning_gate": None,
        "tail": None,
        "previous_weights": None,
        "weights": dict(champion_weights),
    }

    # 1. Baseline: tuning window, champion weights.
    baseline_run_id = f"promote-base-{uuid.uuid4().hex[:8]}"
    baseline_summary = run_retro_backtest(
        key, draws=draws, adapter=adapter, engine=resolved_engine,
        max_trials=max_trials, stride=stride, warmup=warmup,
        history_window=history_window, tail_reserve=tail_reserve,
        persist=True, run_id=baseline_run_id,
    )
    baseline_rows = _rows_for_run(key, baseline_run_id)
    report["baseline"] = {
        "run_id": baseline_run_id,
        "summary": baseline_summary,
        "stats": _side_stats(baseline_rows, key),
    }
    reserve = int(baseline_summary.get("tail_reserved") or 0)

    # 2. Advisory proposal from the baseline evidence.
    proposal = propose_reweight(key, baseline_rows, champion_weights)
    report["advisory"] = proposal
    if proposal.get("verdict") != "promote" or not proposal.get("candidate_weights"):
        report["reasons"].extend(proposal.get("reasons") or ["advisory held"])
        return report
    candidate = dict(proposal["candidate_weights"])
    report["candidate_weights"] = candidate

    # 3. Challenger: the same tuning window, candidate weights.
    challenger_run_id = f"promote-chall-{uuid.uuid4().hex[:8]}"
    challenger_summary = run_retro_backtest(
        key, draws=draws, adapter=adapter, engine=resolved_engine,
        max_trials=max_trials, stride=stride, warmup=warmup,
        history_window=history_window, tail_reserve=tail_reserve,
        persist=True, run_id=challenger_run_id, weights_override=candidate,
    )
    challenger_rows = _rows_for_run(key, challenger_run_id)
    report["challenger"] = {
        "run_id": challenger_run_id,
        "summary": challenger_summary,
        "stats": _side_stats(challenger_rows, key),
    }

    # 4. Gate 1: candidate must beat the champion on the same targets.
    champion_hits, challenger_hits, n_paired = _paired_hits(baseline_rows, challenger_rows)
    if n_paired < max(1, int(min_paired_trials)):
        report["reasons"].append(
            f"only {n_paired} paired tuning trials; need {min_paired_trials}")
        return report
    tuning_gate = _gate(challenger_hits, champion_hits, key, alpha=alpha)
    tuning_gate["paired_draws"] = n_paired
    report["tuning_gate"] = tuning_gate
    if not tuning_gate.get("accepted"):
        report["reasons"].append(
            "candidate did not beat the champion on the tuning window "
            f"(diff={tuning_gate.get('mean_hit_diff')}, p={tuning_gate.get('p_value')})")
        return report

    # 5. Gate 2: the same comparison, once, on the untouched tail reserve.
    tail_start = total - reserve
    tail_report: dict = {"reserve": reserve, "tail_start": tail_start, "gate": None}
    report["tail"] = tail_report
    if reserve < MIN_TAIL_DRAWS:
        report["reasons"].append(f"tail reserve too small to verify ({reserve} draws)")
        return report
    tail_champion_id = f"promote-tail-champ-{uuid.uuid4().hex[:8]}"
    tail_challenger_id = f"promote-tail-chall-{uuid.uuid4().hex[:8]}"
    run_retro_backtest(
        key, draws=draws, adapter=adapter, engine=resolved_engine,
        max_trials=reserve, stride=stride, warmup=tail_start,
        history_window=history_window, include_tail=True,
        persist=True, run_id=tail_champion_id,
    )
    run_retro_backtest(
        key, draws=draws, adapter=adapter, engine=resolved_engine,
        max_trials=reserve, stride=stride, warmup=tail_start,
        history_window=history_window, include_tail=True,
        persist=True, run_id=tail_challenger_id, weights_override=candidate,
    )
    tail_champion_rows = _rows_for_run(key, tail_champion_id)
    tail_challenger_rows = _rows_for_run(key, tail_challenger_id)
    tail_report["champion_run_id"] = tail_champion_id
    tail_report["challenger_run_id"] = tail_challenger_id
    tail_report["champion_stats"] = _side_stats(tail_champion_rows, key)
    tail_report["challenger_stats"] = _side_stats(tail_challenger_rows, key)
    tail_champ_hits, tail_chall_hits, n_tail = _paired_hits(
        tail_champion_rows, tail_challenger_rows)
    if n_tail < max(1, int(min_paired_trials)):
        report["reasons"].append(
            f"only {n_tail} paired tail trials; need {min_paired_trials}")
        return report
    tail_gate = _gate(tail_chall_hits, tail_champ_hits, key, alpha=alpha)
    tail_gate["paired_draws"] = n_tail
    tail_report["gate"] = tail_gate
    if not tail_gate.get("accepted"):
        report["reasons"].append(
            "candidate did not beat the champion on the untouched tail "
            f"(diff={tail_gate.get('mean_hit_diff')}, p={tail_gate.get('p_value')})")
        return report

    # 6. Double-gated promote.
    report["verdict"] = "promoted"
    report["previous_weights"] = dict(champion_weights)
    report["weights"] = dict(candidate)
    if dry_run:
        report["reasons"].append("dry run: gates passed, weights not written")
        return report
    state = store.load(key)
    previous = dict(state.weights or {})
    state.weights = dict(candidate)
    state.updated_at = time.time()
    state.history.append({
        "timestamp": state.updated_at,
        "source": "retro_backtest",
        "n_graded_unique": proposal.get("n_graded_unique"),
        "alpha": proposal.get("alpha"),
        "previous_weights": previous,
        "candidate_weights": dict(candidate),
        "strategy_lifts": {
            name: row["lift"] for name, row in (proposal.get("strategies") or {}).items()
        },
        "promoted": True,
        "retro_run_ids": {
            "baseline": baseline_run_id,
            "challenger": challenger_run_id,
            "tail_champion": tail_champion_id,
            "tail_challenger": tail_challenger_id,
        },
        "tuning_gate": tuning_gate,
        "tail_gate": tail_gate,
    })
    store.save(state)
    report["applied"] = True
    return report


def main():  # pragma: no cover - CLI convenience
    import argparse
    import json

    from prediction.core.draw_loader import from_chroma, from_chroma_path
    from prediction.engine import LotteryPredictionEngine

    parser = argparse.ArgumentParser(
        description="Champion-gated retro promotion: promote a retro reweight "
                    "only if it beats the live weights on the tuning window "
                    "and on the untouched tail reserve.")
    parser.add_argument("--game", required=True)
    parser.add_argument("--store-path", default=None,
                        help="Local Chroma store directory to read draws from "
                             "instead of the live Chroma server (offline "
                             "verification; point at a copy of the store).")
    parser.add_argument("--max-trials", type=int, default=DEFAULT_MAX_TRIALS)
    parser.add_argument("--stride", type=int, default=1)
    parser.add_argument("--warmup", type=int, default=DEFAULT_WARMUP)
    parser.add_argument("--history-window", type=int, default=DEFAULT_HISTORY_WINDOW)
    parser.add_argument("--tail-reserve", type=int, default=None)
    parser.add_argument("--limit", type=int, default=200_000)
    parser.add_argument("--dry-run", action="store_true",
                        help="Run both gates and report; do not write weights.")
    args = parser.parse_args()
    engine = LotteryPredictionEngine()
    if args.store_path:
        history = from_chroma_path(args.game, args.store_path, limit=args.limit)
    else:
        history = from_chroma(args.game, limit=args.limit)
    print(json.dumps(promote_from_retro(
        args.game, draws=history, engine=engine,
        max_trials=args.max_trials, stride=args.stride, warmup=args.warmup,
        history_window=args.history_window, tail_reserve=args.tail_reserve,
        dry_run=args.dry_run,
    ), indent=2, default=str))


if __name__ == "__main__":  # pragma: no cover
    main()
