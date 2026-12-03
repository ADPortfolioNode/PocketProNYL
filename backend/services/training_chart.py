"""Render the training overfit check as a matplotlib PNG.

Mirrors services/tuning_chart.py (same dark theme, lock, and per-game
overlay): accuracy by validation round, the kept-weights validation score
against the untouched holdout, the gap measured against the 2-point line,
and the warning reason in words. The final data comes from
game_tuner.status(), whose metrics_by_game holds the last tune result
(round_metrics plus all honest overfit fields) after _post_train_optimize
runs.

While a training job runs, the evaluator publishes live progress into the
job's training_metrics (round_metrics as rounds complete, evaluated draws,
held/rolling/best accuracy, target). with_live_training_metrics overlays
that live payload so the chart animates during training instead of sitting
on the idle placeholder until the post-train optimize lands: held accuracy
by round is the headline line, with per-round and rolling accuracy, the
best round, and the target as context, plus evaluated/planned progress.
The holdout/gap lines join once the holdout is scored.
"""

from __future__ import annotations

import textwrap
import threading
from io import BytesIO
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from prediction.metrics.overfit_gate import overfit_warning_sentence
from services.tuning_chart import chart_status_for_game

_RENDER_LOCK = threading.Lock()

_BG = "#10182b"
_PANEL = "#151f36"
_GRID = "#273552"
_INK = "#dbe9ff"
_MUTED = "#b7c6df"
_COPPER = "#d38b52"
_BLUE = "#6ea8fe"
_GREEN = "#85e3b0"
_GOLD = "#f4d58d"
_RED = "#e36b6b"


def _as_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return number


def _as_int(value: Any) -> int | None:
    number = _as_float(value)
    return int(number) if number is not None else None


def with_live_training_metrics(
    status: dict[str, Any], job: dict[str, Any] | None, game: str | None = None
) -> dict[str, Any]:
    """Overlay a running train job's live metrics onto tuner status.

    Live fields win where present; final overfit fields (holdout, kept
    validation, gap) survive from the last completed tune until the live
    run scores its own. Round metrics come from the live payload once it
    has any, so the chart animates round by round during training.
    """
    overlay = dict(status or {})
    job = job or {}
    live = job.get("training_metrics")
    if not isinstance(live, dict) or not live:
        return overlay
    game_key = str(game or job.get("game") or "").strip().lower()
    if not game_key:
        return overlay
    by_game = dict(overlay.get("metrics_by_game") or {})
    merged = dict(by_game.get(game_key) or {})
    for key, value in live.items():
        if value is not None and value != []:
            merged[key] = value
    by_game[game_key] = merged
    overlay["metrics_by_game"] = by_game
    overlay["live_training"] = {
        "status": str(job.get("status") or ""),
        "progress": job.get("progress"),
        "message": job.get("message"),
    }
    return overlay


def render_training_chart(status: dict[str, Any], game: str | None = None) -> bytes:
    """Return a PNG of the training validation/holdout gap for one game."""
    view = chart_status_for_game(status, game)
    metrics = view.get("tuning_metrics") or {}
    rounds = metrics.get("round_metrics") or []
    live = view.get("live_training") or {}
    live_running = str(live.get("status") or "").lower() in {"running", "queued"} or str(
        metrics.get("run_state") or ""
    ).lower() in {"running", "between_runs"}

    run_points = [
        (
            _as_float(item.get("round")),
            _as_float(item.get("held_accuracy_percent") or item.get("accuracy_percent")),
            _as_float(item.get("accuracy_percent")),
            _as_float(item.get("rolling_accuracy_percent")),
        )
        for item in rounds
    ]
    run_points = [point for point in run_points if point[0] is not None and point[1] is not None]
    xs = [point[0] for point in run_points]
    held = [point[1] for point in run_points]
    per_round = [point[2] for point in run_points if point[2] is not None]
    rolling_points = [(point[0], point[3]) for point in run_points if point[3] is not None]

    validation = _as_float(metrics.get("validation_accuracy_percent"))
    kept = _as_float(metrics.get("kept_validation_accuracy_percent"))
    holdout = _as_float(metrics.get("holdout_accuracy_percent"))
    gap = _as_float(metrics.get("overfit_gap_percent"))
    boundary = _as_float(metrics.get("overfit_boundary_percent")) or 2.0
    margin = _as_float(metrics.get("holdout_noise_margin_percent"))
    significant = bool(metrics.get("overfit_gap_significant"))
    holdout_n = metrics.get("holdout_evaluated_draws")
    reason = overfit_warning_sentence(metrics)
    active_game = str(
        game or view.get("current_game") or view.get("latest_result", {}).get("game") or "all games"
    )

    # Live training metrics: the animation's moving parts.
    evaluated = _as_int(metrics.get("evaluated")) or 0
    max_rounds = _as_int(metrics.get("max_rounds"))
    validation_draws = _as_int(metrics.get("validation_draws"))
    current_round = _as_int(metrics.get("round"))
    planned = (max_rounds or 0) * (validation_draws or 0)
    live_fraction = min(1.0, evaluated / planned) if planned > 0 else 0.0
    live_held = _as_float(metrics.get("held_accuracy_percent") or metrics.get("accuracy_percent"))
    live_rolling = _as_float(metrics.get("rolling_accuracy_percent"))
    best_round = _as_float(metrics.get("best_round_accuracy_percent"))
    target = _as_float(metrics.get("target_accuracy_percent"))
    live_visible = live_running and (evaluated > 0 or bool(xs))

    # Per-round change: what each round did to the kept score. Bar color
    # carries it in the combined graphic — green improved, red slipped.
    delta_by_round: dict[float, tuple[float | None, bool, bool]] = {}
    previous_held: float | None = None
    for item in rounds:
        round_no = _as_float(item.get("round"))
        held_value = _as_float(item.get("held_accuracy_percent") or item.get("accuracy_percent"))
        delta = _as_float(item.get("delta_percent"))
        if delta is None and held_value is not None and previous_held is not None:
            delta = held_value - previous_held
        if round_no is not None:
            delta_by_round[round_no] = (
                delta,
                bool(item.get("improved")) or (delta is not None and delta > 0),
                bool(item.get("regressed")) or (delta is not None and delta < 0),
            )
        if held_value is not None:
            previous_held = held_value

    with _RENDER_LOCK:
        figure, (axis, footer) = plt.subplots(
            2,
            1,
            figsize=(7.6, 3.85),
            dpi=132,
            gridspec_kw={"height_ratios": [3.15, 0.85]},
        )
        figure.patch.set_facecolor(_BG)
        for ax in (axis, footer):
            ax.set_facecolor(_PANEL)
            for spine in ax.spines.values():
                spine.set_color(_GRID)

        if xs or holdout is not None:
            if xs:
                # One combined graphic: a bar per round up to the score kept,
                # colored by what that round changed, with the trend line
                # joining the bar tops. Waypoints name start / best / now.
                bar_colors = []
                for round_no in xs:
                    _delta, improved, regressed = delta_by_round.get(round_no, (None, False, False))
                    bar_colors.append(_GREEN if improved else _RED if regressed else _GOLD)
                axis.bar(xs, held, color=bar_colors, width=0.55, alpha=0.75, zorder=2)
                axis.plot(
                    xs, held, color=_GOLD, linewidth=2.4, marker="o", markersize=5,
                    label="Score kept — line joins the bar tops", zorder=4,
                )
                for round_no, held_value in zip(xs, held):
                    delta, _improved, _regressed = delta_by_round.get(round_no, (None, False, False))
                    if delta is not None and abs(delta) >= 0.05:
                        axis.annotate(
                            f"{delta:+.1f}", (round_no, held_value),
                            textcoords="offset points", xytext=(0, 7),
                            ha="center", color=_INK, fontsize=7,
                        )
                best_index = held.index(max(held))
                waypoints = [(xs[0], held[0], "start")]
                if best_index not in (0, len(xs) - 1):
                    waypoints.append((xs[best_index], held[best_index], "best so far"))
                if len(xs) > 1:
                    waypoints.append((xs[-1], held[-1], "now"))
                for wx, wy, label in waypoints:
                    axis.annotate(
                        label, (wx, wy), textcoords="offset points", xytext=(0, 16),
                        ha="center", color=_MUTED, fontsize=7,
                    )
            if xs and per_round:
                axis.plot(xs, per_round, color=_COPPER, linewidth=0.9, alpha=0.35, label="This round alone")
            if rolling_points:
                axis.plot(
                    [point[0] for point in rolling_points],
                    [point[1] for point in rolling_points],
                    color=_BLUE, linewidth=1.15, alpha=0.55, label="Recent average",
                )
            if target is not None:
                axis.axhline(target, color=_GREEN, linestyle="--", linewidth=1.0, label=f"Target {target:.1f}%")
            if best_round is not None:
                axis.axhline(
                    best_round, color=_BLUE, linestyle=":", linewidth=1.1, alpha=0.9,
                    label=f"Best round {best_round:.1f}%",
                )
            if holdout is not None:
                axis.axhline(holdout, color=_BLUE, linewidth=1.4, label=f"Final check {holdout:.1f}%")
                axis.axhline(
                    holdout + boundary, color=_RED, linestyle="--", linewidth=1.0,
                    label=f"Too-good line {holdout + boundary:.1f}%",
                )
            if kept is not None:
                axis.axhline(
                    kept, color=_GREEN, linestyle="--", linewidth=1.2,
                    label=f"Score kept {kept:.1f}%",
                )
            if validation is not None:
                axis.axhline(
                    validation, color=_COPPER, linestyle=":", linewidth=1.1, alpha=0.9,
                    label=f"Best round {validation:.1f}% (optimistic)",
                )
            if kept is not None and holdout is not None and xs:
                axis.fill_between(
                    [xs[0], xs[-1]], holdout, kept,
                    color=_RED if significant else _GREEN, alpha=0.15,
                    label=f"Gap {gap:.1f} pp" if gap is not None else "Gap",
                )
            values = [
                *held, *per_round,
                *[point[1] for point in rolling_points],
                holdout or 0, kept or 0, validation or 0,
                target or 0, best_round or 0,
                (holdout + boundary) if holdout is not None else 0, 1,
            ]
            axis.set_ylim(0, min(100, max(max(values) * 1.15, 10)))
            axis.set_xlim(1, max(xs[-1], 2)) if xs else axis.set_xlim(0, 1)
        elif live_visible:
            # First round still evaluating: show live progress, never a blank.
            axis.set_xlim(0, 1)
            axis.set_ylim(0, 1)
            axis.barh([0.62], [1], color=_GRID, height=0.09, transform=axis.transAxes)
            axis.barh([0.62], [live_fraction], color=_GOLD, height=0.09, transform=axis.transAxes)
            round_label = (
                f"VALIDATING ROUND {current_round}/{max_rounds}"
                if current_round and max_rounds
                else "VALIDATING"
            )
            axis.text(
                0.5, 0.78, round_label,
                color=_INK, fontsize=9, fontweight="bold",
                ha="center", va="center", transform=axis.transAxes,
            )
            progress_label = (
                f"{evaluated}/{planned} draws evaluated"
                if planned > 0
                else f"{evaluated} draws evaluated"
            )
            if live_held is not None:
                progress_label += f"   ·   held accuracy {live_held:.1f}%"
            if live_rolling is not None:
                progress_label += f"   ·   rolling {live_rolling:.1f}%"
            axis.text(
                0.5, 0.44, progress_label,
                color=_MUTED, fontsize=7.5,
                ha="center", va="center", transform=axis.transAxes,
            )
            axis.text(
                0.5, 0.30,
                "Held accuracy by round plots here as each validation round completes.",
                color=_MUTED, fontsize=7.5,
                ha="center", va="center", transform=axis.transAxes,
            )
        else:
            axis.set_xlim(0, 1)
            axis.set_ylim(0, 1)
            axis.text(
                0.5, 0.52,
                "RUN TRAINING TO PLOT THE VALIDATION / HOLDOUT GAP",
                color=_INK, fontsize=9, fontweight="bold",
                ha="center", va="center", transform=axis.transAxes,
            )
            axis.text(
                0.5, 0.34,
                "The gap is measured on the weights actually kept, and must clear\n"
                "both the 2-point line and the holdout's own noise before it is overfit.",
                color=_MUTED, fontsize=7.5,
                ha="center", va="center", transform=axis.transAxes,
            )

        axis.set_ylabel("Score kept %", color=_MUTED, fontsize=8)
        if xs:
            axis.set_xlabel("Training round — green bar improved, red bar slipped", color=_MUTED, fontsize=7)
        axis.tick_params(colors=_MUTED, labelsize=7)
        axis.grid(True, color=_GRID, linewidth=0.6, alpha=0.7)
        axis.set_axisbelow(True)
        title_bits = [active_game.upper(), "TRAINING PROGRESS"]
        if live_running:
            title_bits.append("LIVE")
        if gap is not None:
            title_bits.append(f"GAP {gap:+.1f} PP")
            title_bits.append("REAL" if significant else "WITHIN NOISE")
        axis.set_title("   ".join(title_bits), color=_INK, fontsize=9, loc="left", pad=8)
        if xs or holdout is not None:
            legend = axis.legend(
                loc="upper right", fontsize=6.5, framealpha=0.35,
                facecolor=_BG, edgecolor=_GRID, labelcolor=_MUTED,
            )
            for text in legend.get_texts():
                text.set_color(_MUTED)

        footer.set_xlim(0, 1)
        footer.set_ylim(0, 1)
        footer.set_xticks([])
        footer.set_yticks([])
        for spine in footer.spines.values():
            spine.set_visible(False)
        numbers = []
        if live_visible:
            if current_round and max_rounds:
                numbers.append(f"ROUND {current_round}/{max_rounds}")
            if planned > 0:
                numbers.append(f"{evaluated}/{planned} DRAWS")
            if live_held is not None:
                numbers.append(f"HELD {live_held:.1f}%")
            if best_round is not None:
                numbers.append(f"BEST ROUND {best_round:.1f}%")
            if target is not None:
                numbers.append(f"TARGET {target:.1f}%")
        if gap is not None:
            numbers.append(f"GAP {gap:+.1f} PP")
        numbers.append(f"BOUNDARY {boundary:.1f} PP")
        if margin is not None:
            numbers.append(f"HOLDOUT NOISE MARGIN {margin:.1f} PP")
        if holdout_n is not None:
            numbers.append(f"HOLDOUT {int(holdout_n)} DRAWS")
        footer.text(
            0, 0.72, "   ·   ".join(numbers) if numbers else "NO HOLDOUT SCORED YET",
            color=_MUTED, fontsize=7, transform=footer.transAxes,
        )
        footer.text(
            0, 0.30,
            "\n".join(textwrap.wrap(reason or "No overfit warning.", width=110)),
            color=_RED if significant else _MUTED, fontsize=7,
            transform=footer.transAxes, va="top",
        )

        figure.tight_layout(pad=0.7)
        image = BytesIO()
        figure.savefig(image, format="png", transparent=False, facecolor=figure.get_facecolor())
        plt.close(figure)
        image.seek(0)
        return image.getvalue()
