"""Ground-truth inputs for Heisenberg / continuity models.

Deo 2026-12-31: previous game history is ground truth; experiments are
the history of previous attempts. So the models do not need caller-
invented pairs/history:

- history  = previous real draws of the game (draw record via the same
  loader grading uses, merged with graded actual draws from the
  canonical ground-truth table, deduped, chronological).
- attempts = previous attempts graded against their target real draw:
  canonical ground-truth rows (served-suggestion ledger + prediction
  experiments, deduped to one row per served pick) with status graded.
  Retro/simulated rows never count as attempts.

Nothing is invented: a source that cannot load is named in ``errors``
and contributes zero rows; empty inputs stay empty and the models
answer need_history / need_pairs honestly.
"""
from __future__ import annotations


def _ints(value):
    out = []
    for n in value or []:
        try:
            out.append(int(n))
        except (TypeError, ValueError):
            continue
    return out


def attempts_from_rows(rows):
    """Graded canonical rows -> [{suggested, winning, source_type, ...}]."""
    attempts, counts = [], {"ledger": 0, "experiment": 0}
    for row in rows or []:
        if row.get("evidence_class") not in (None, "real"):
            continue  # retro/simulated is not a previous attempt
        if row.get("ground_truth_status") != "graded":
            continue
        suggested = _ints(row.get("predicted_numbers"))
        winning = _ints(row.get("actual_numbers"))
        if not suggested or not winning:
            continue
        source = row.get("source_type") or "ledger"
        if source in counts:
            counts[source] += 1
        attempts.append({
            "suggested": suggested,
            "winning": winning,
            "source_type": source,
            "also_recorded_as_experiment": bool(
                row.get("also_recorded_as_experiment")),
            "suggestion_date": row.get("suggestion_date"),
            "target_draw_date": row.get("target_draw_date"),
            "target_draw_session": row.get("target_draw_session"),
            "hits": row.get("hits"),
        })
    return attempts, counts


def history_from_draws(draws, rows=None):
    """Previous real draws chronological, deduped by date+session+numbers.

    Draw-record draws first; graded actual draws from canonical rows fill
    gaps the record missed. Undated draws keep loader order after dated.
    """
    seen, dated, undated = set(), [], []
    for draw in draws or []:
        primary = _ints(getattr(draw, "primary", None) or
                        (draw.get("primary") if isinstance(draw, dict) else []))
        if not primary:
            continue
        day = getattr(draw, "draw_date", None)
        meta = getattr(draw, "metadata", None) or {}
        session = str(meta.get("draw_session") or "").lower()
        key = (str(day) if day else None, session, tuple(sorted(primary)))
        if key in seen:
            continue
        seen.add(key)
        (dated if day else undated).append(
            (str(day), {"midday": 0, "evening": 1}.get(session, 2), primary))
    for row in rows or []:
        if row.get("evidence_class") not in (None, "real"):
            continue
        if row.get("ground_truth_status") != "graded":
            continue
        winning = _ints(row.get("actual_numbers"))
        day = row.get("actual_draw_date") or row.get("target_draw_date")
        session = str(row.get("actual_draw_session") or
                      row.get("target_draw_session") or "").lower()
        if not winning or not day:
            continue
        key = (str(day), session, tuple(sorted(winning)))
        if key in seen:
            continue
        seen.add(key)
        dated.append((str(day),
                      {"midday": 0, "evening": 1}.get(session, 2), winning))
    dated.sort(key=lambda item: (item[0], item[1]))
    history = [primary for _, _, primary in dated]
    history.extend(primary for _, _, primary in undated)
    dates = [day for day, _, _ in dated]
    return history, (dates[0] if dates else None, dates[-1] if dates else None)


def load_ground_truth_inputs(game, *, canonical=None, draw_loader=None,
                             official_loader=None):
    """Load {history, attempts, provenance} for one game. Never invents."""
    errors = []
    if canonical is None:
        try:
            from services.ground_truth_table import canonical_game_rows
            canonical = canonical_game_rows(game)
        except Exception as exc:  # named, zero rows — never faked
            errors.append(f"ground_truth_table: {exc}")
            canonical = {"rows": [], "ledger_size": 0, "experiments_size": 0}
    rows = canonical.get("rows") or []
    attempts, attempt_counts = attempts_from_rows(rows)

    draws = []
    if draw_loader is None:
        try:
            from services.suggestion_grader import default_draw_loader
            draw_loader = default_draw_loader
        except Exception as exc:
            errors.append(f"draw_loader: {exc}")
    if draw_loader is not None:
        try:
            draws = draw_loader(game) or []
        except Exception as exc:  # e.g. Chroma unavailable on this host
            errors.append(f"draw_history: {exc}")
            draws = []
    official_draws = 0
    if not draws:
        # Draw record unreachable (e.g. Chroma down): previous game
        # history still exists as official published draws.
        try:
            from datetime import date, timedelta
            from services.verified_draws import (
                official_draws_in_range, verified_draws_enabled)
            if official_loader is not None or verified_draws_enabled():
                today = date.today()
                fetch = official_loader or official_draws_in_range
                fetched, err = fetch(
                    game, today - timedelta(days=180), today)
                draws = fetched or []
                official_draws = len(draws)
                if err:
                    errors.append(f"official_draws: {err}")
        except Exception as exc:
            errors.append(f"official_draws: {exc}")
    history, (first, last) = history_from_draws(draws, rows)
    return {
        "history": history,
        "attempts": attempts,
        "provenance": {
            "source": "ground_truth",
            "game": game,
            "history_draws": len(history),
            "history_first_draw": first,
            "history_last_draw": last,
            "draw_record_draws": len(draws) - official_draws,
            "official_draws": official_draws,
            "attempts": len(attempts),
            "attempts_by_source": attempt_counts,
            "ledger_size": canonical.get("ledger_size"),
            "experiments_size": canonical.get("experiments_size"),
            "errors": errors,
        },
    }
