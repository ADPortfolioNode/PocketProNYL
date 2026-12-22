"""One canonical cross-reference table for suggestions vs real draws.

PocketProNYGames keeps suggestion evidence in more than one place: the
append-only served-suggestion ledger, prediction experiments, and the
simulated retro-test store. This module flattens those sources into a
single table with one schema, so every row answers the same questions:

- when was the suggestion made (``suggestion_datetime`` / ``suggestion_date``)?
- what was its target (the next draw after the suggestion)?
- what did the real draw record say for that target, if it is in yet?
- how did the suggestion score against that real draw?

The rule is deliberately plain: a suggestion's target is the next draw
after it was served. When that draw is in the game record, the row is
graded against that real draw. When it is not in yet, the row stays
pending with the scheduled next draw named. Retro-test rows are
included only as simulated evidence: they are graded against real past
draws, but they were not served live and never count as real evidence.

This table is also the app's single source for real-world accuracy:
the accuracy report, overview, history, experiment accuracy, and the
graded-reweight evidence all derive from these canonical rows (via
``canonical_game_rows`` / ``table_row_to_graded``) instead of grading
the ledger or experiments through separate paths. Consumers that need
the unbiased archive filter to ``source_type == "ledger"`` rows; the
report uses every real row. No separate accuracy UI exists or is
needed — the existing panels read the same payloads, now backed by
this one cross-reference.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from config import GAME_CONFIGS
from services.suggestion_dates import parse_served, suggestion_date
from services.suggestion_grader import grade_entries
from services.suggestion_ledger import suggestion_ledger


def _dedupe_key(entry: dict):
    """Identity of one served pick: serve minute + numbers.

    The ledger and the experiment store record the SAME serve event
    twice (both are written by _normalize_prediction_result, seconds
    apart), so the table must not show or count it twice. Minute
    granularity absorbs that skew; identical numbers served in the
    same minute are the same suggestion for grading purposes. Entries
    without a serve timestamp are never deduped.
    """
    epoch = entry.get("served_at_epoch")
    try:
        minute = int(float(epoch) // 60) if epoch is not None else None
    except (TypeError, ValueError):
        minute = None
    return (minute, tuple(entry.get("primary") or []),
            tuple(entry.get("bonus") or []))


def _merged_entries(ledger_entries, experiment_entries):
    """Ledger + experiment suggestions, one row per served pick.

    The ledger is kept whole (it carries the stored targets); an
    experiment row that duplicates a ledger row is dropped, and the
    ledger row is flagged ``_also_experiment`` so experiment-scoped
    views can still include that pick without grading it twice. The
    result is sorted by serve time, so the last-N slice is the most
    recent suggestions from either source.
    """
    seen: dict[tuple, dict] = {}
    merged = []
    for entry in ledger_entries:
        entry = dict(entry)
        key = _dedupe_key(entry)
        if key[0] is not None:
            seen[key] = entry
        merged.append(entry)
    for entry in experiment_entries or []:
        key = _dedupe_key(entry)
        if key[0] is not None and key in seen:
            seen[key]["_also_experiment"] = True
            # Preserve the experiment identity through dedupe: clicking that
            # experiment must still find this one canonical proof row.
            seen[key]["_also_experiment_id"] = entry.get("id")
            continue
        merged.append(dict(entry))
    merged.sort(key=lambda e: float(e.get("served_at_epoch") or 0))
    return merged

SCHEMA_VERSION = 1

COLUMNS: list[dict[str, str]] = [
    {"name": "row_id", "type": "string", "meaning": "Stable id for this cross-reference row."},
    {"name": "game", "type": "string", "meaning": "Game key the suggestion and draw belong to."},
    {"name": "evidence_class", "type": "string", "meaning": "real for served suggestions/experiments; simulated for retro-test rows."},
    {"name": "source_type", "type": "string", "meaning": "ledger, experiment, or retro_backtest."},
    {"name": "source_id", "type": "string|null", "meaning": "Ledger id, experiment id, or retro run/trial id when available."},
    {"name": "suggestion_datetime", "type": "string|null", "meaning": "When the suggestion was served; retro rows use their as-of moment when stored."},
    {"name": "suggestion_date", "type": "string|null", "meaning": "Lottery-timezone date of the suggestion."},
    {"name": "scheduled_target_draw_date", "type": "string|null", "meaning": "Next scheduled draw date after the suggestion."},
    {"name": "scheduled_target_draw_session", "type": "string|null", "meaning": "Session of the next scheduled draw, for session games."},
    {"name": "scheduled_target_draw_time", "type": "string|null", "meaning": "Scheduled datetime of the next draw, when known."},
    {"name": "target_draw_date", "type": "string|null", "meaning": "The draw this row is judged against: actual graded draw when graded, otherwise the scheduled next draw."},
    {"name": "target_draw_session", "type": "string|null", "meaning": "Session of target_draw_date."},
    {"name": "target_basis", "type": "string", "meaning": "Why target_draw_date is the target."},
    {"name": "predicted_numbers", "type": "integer[]", "meaning": "Primary numbers in the suggestion."},
    {"name": "predicted_bonus_numbers", "type": "integer[]", "meaning": "Bonus numbers in the suggestion."},
    {"name": "ground_truth_status", "type": "string", "meaning": "graded, pending_draw_not_in_record, not_gradable, or rejected_other_game."},
    {"name": "actual_draw_date", "type": "string|null", "meaning": "Real draw date used for grading, when graded."},
    {"name": "actual_draw_session", "type": "string|null", "meaning": "Real draw session used for grading, when graded."},
    {"name": "actual_numbers", "type": "integer[]", "meaning": "Real winning primary numbers, when graded."},
    {"name": "actual_bonus_numbers", "type": "integer[]", "meaning": "Real winning bonus numbers, when graded."},
    {"name": "draw_source", "type": "string|null", "meaning": "Where the real draw came from (ingested, verified official, user_reported, retro history)."},
    {"name": "matched_numbers", "type": "integer[]", "meaning": "Predicted primary numbers that matched the real draw."},
    {"name": "hits", "type": "integer|null", "meaning": "Primary-number hit count, when graded."},
    {"name": "bonus_hit", "type": "boolean|null", "meaning": "Whether the first bonus pick matched, for bonus-pool games."},
    {"name": "expected_hits_by_chance", "type": "number|null", "meaning": "Expected primary hits for a random ticket of this shape."},
    {"name": "p_value_at_least_these_hits", "type": "number|null", "meaning": "Exact chance of at least this many hits, when graded."},
    {"name": "model", "type": "string|null", "meaning": "Model/strategy that produced the suggestion."},
    {"name": "model_version", "type": "string|null", "meaning": "Fingerprint of the producing configuration, when available."},
    {"name": "source", "type": "string|null", "meaning": "Recorded source of the suggestion (api, experiment, retro_backtest, ...)."},
    {"name": "recent_k", "type": "integer|null", "meaning": "Recent-draw window used for the suggestion, when recorded."},
    {"name": "strategy_weights", "type": "object", "meaning": "Strategy weights behind the suggestion, when recorded."},
    {"name": "strategy_contributions", "type": "object", "meaning": "Numbers each strategy contributed to the suggestion, when recorded."},
    {"name": "hit_distribution_by_chance", "type": "number[]", "meaning": "Exact chance distribution of primary hits for a random ticket of this shape."},
    {"name": "prize_tier", "type": "object|null", "meaning": "Prize tier the graded ticket reached, when graded."},
    {"name": "also_recorded_as_experiment", "type": "boolean", "meaning": "True when this served pick was also recorded as a prediction experiment (deduped to one row)."},
    {"name": "experiment_id", "type": "string|null", "meaning": "Prediction experiment id for this suggestion, preserved through ledger dedupe."},
    {"name": "run_id", "type": "string|null", "meaning": "Retro-test run id for simulated rows."},
    {"name": "reason", "type": "string|null", "meaning": "Plain reason a row is pending or not gradable."},
]

_COLUMN_NAMES = [column["name"] for column in COLUMNS]


def _row_id(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:16]


def _ints(value) -> list[int]:
    out: list[int] = []
    for item in value or []:
        try:
            out.append(int(item))
        except (TypeError, ValueError):
            continue
    return out


def _scheduled_target(game: str, entry: dict, graded: dict) -> tuple[str | None, str | None, str | None]:
    if entry.get("target_basis") == "requested":
        return (
            str(entry.get("target_draw_date") or "")[:10] or None,
            entry.get("target_draw_session"),
            entry.get("target_draw_time") or graded.get("target_draw_time"),
        )
    served = parse_served(entry.get("served_at") or graded.get("served_at"))
    if served is not None:
        try:
            from services.draw_schedule import next_draw

            nxt = next_draw(game, served)
            return nxt.get("draw_date"), nxt.get("draw_session"), nxt.get("draw_time")
        except Exception:
            pass
    return (
        graded.get("expected_draw_date") or entry.get("target_draw_date"),
        graded.get("expected_draw_session") or entry.get("target_draw_session"),
        graded.get("target_draw_time") or entry.get("target_draw_time"),
    )


def _status(graded_status: str | None) -> str:
    if graded_status == "graded":
        return "graded"
    if graded_status == "pending":
        return "pending_draw_not_in_record"
    if graded_status == "rejected_other_game":
        return "rejected_other_game"
    return "not_gradable"


def _real_row(game: str, entry: dict, graded: dict) -> dict[str, Any]:
    source_type = "experiment" if (
        entry.get("target_basis") == "experiment" or entry.get("source") == "experiment"
    ) else "ledger"
    scheduled_date, scheduled_session, scheduled_time = _scheduled_target(game, entry, graded)
    status = _status(graded.get("status"))
    actual_date = graded.get("actual_draw_date")
    actual_session = graded.get("actual_draw_session")
    if status == "graded" and actual_date:
        target_date, target_session = actual_date, actual_session
        target_basis = "immediate_next_real_draw_after_suggestion"
    elif entry.get("target_basis") == "requested":
        target_date, target_session = scheduled_date, scheduled_session
        target_basis = "requested_target_draw"
    else:
        target_date, target_session = scheduled_date, scheduled_session
        target_basis = "scheduled_next_draw_after_suggestion"
    row = {
        "row_id": "",
        "game": game,
        "evidence_class": "real",
        "source_type": source_type,
        "source_id": entry.get("id") or graded.get("id"),
        "suggestion_datetime": entry.get("served_at") or graded.get("served_at"),
        "suggestion_date": graded.get("suggestion_date") or suggestion_date(entry.get("served_at")),
        "scheduled_target_draw_date": scheduled_date,
        "scheduled_target_draw_session": scheduled_session,
        "scheduled_target_draw_time": scheduled_time,
        "target_draw_date": target_date,
        "target_draw_session": target_session,
        "target_basis": target_basis,
        "predicted_numbers": _ints(graded.get("numbers") or entry.get("primary")),
        "predicted_bonus_numbers": _ints(graded.get("bonus_numbers") or entry.get("bonus")),
        "ground_truth_status": status,
        "actual_draw_date": actual_date,
        "actual_draw_session": actual_session,
        "actual_numbers": _ints(graded.get("actual_numbers")),
        "actual_bonus_numbers": _ints(graded.get("actual_bonus_numbers")),
        "draw_source": graded.get("draw_source"),
        "matched_numbers": _ints(graded.get("matched_numbers")),
        "hits": graded.get("hits"),
        "bonus_hit": graded.get("bonus_hit"),
        "expected_hits_by_chance": graded.get("expected_hits_by_chance"),
        "p_value_at_least_these_hits": graded.get("p_value_at_least_these_hits"),
        "model": graded.get("model") or entry.get("model"),
        "model_version": graded.get("model_version") or entry.get("model_version"),
        "source": graded.get("source") or entry.get("source"),
        "recent_k": graded.get("recent_k") if graded.get("recent_k") is not None else entry.get("recent_k"),
        "strategy_weights": graded.get("strategy_weights") or entry.get("strategy_weights") or {},
        "strategy_contributions": graded.get("strategy_contributions") or entry.get("strategy_contributions") or {},
        "hit_distribution_by_chance": graded.get("hit_distribution_by_chance") or [],
        "prize_tier": graded.get("tier"),
        "also_recorded_as_experiment": bool(entry.get("_also_experiment")),
        "experiment_id": entry.get("_also_experiment_id") or (
            entry.get("id") if source_type == "experiment" else None),
        "run_id": None,
        "reason": graded.get("reason"),
    }
    row["row_id"] = _row_id({
        "game": game,
        "source_type": source_type,
        "source_id": row["source_id"],
        "suggestion_datetime": row["suggestion_datetime"],
        "predicted_numbers": row["predicted_numbers"],
        "predicted_bonus_numbers": row["predicted_bonus_numbers"],
        "target_draw_date": row["target_draw_date"],
        "target_draw_session": row["target_draw_session"],
    })
    return {name: row.get(name) for name in _COLUMN_NAMES}


def _retro_row(game: str, stored: dict) -> dict[str, Any]:
    target_date = stored.get("target_draw_date") or stored.get("actual_draw_date")
    target_session = stored.get("target_draw_session") or stored.get("actual_draw_session")
    suggestion_dt = stored.get("suggestion_datetime") or stored.get("as_of_draw_datetime")
    suggestion_day = stored.get("suggestion_date") or stored.get("as_of_draw_date")
    row = {
        "row_id": "",
        "game": game,
        "evidence_class": "simulated",
        "source_type": "retro_backtest",
        "source_id": stored.get("target_draw_id") or stored.get("run_id"),
        "suggestion_datetime": suggestion_dt,
        "suggestion_date": suggestion_day,
        "scheduled_target_draw_date": target_date,
        "scheduled_target_draw_session": target_session,
        "scheduled_target_draw_time": stored.get("target_draw_time"),
        "target_draw_date": target_date,
        "target_draw_session": target_session,
        "target_basis": "retro_next_real_draw_after_history",
        "predicted_numbers": _ints(stored.get("numbers")),
        "predicted_bonus_numbers": _ints(stored.get("bonus_numbers")),
        "ground_truth_status": "graded" if stored.get("status") == "graded" else "not_gradable",
        "actual_draw_date": stored.get("actual_draw_date"),
        "actual_draw_session": stored.get("actual_draw_session"),
        "actual_numbers": _ints(stored.get("actual_numbers")),
        "actual_bonus_numbers": _ints(stored.get("actual_bonus_numbers")),
        "draw_source": "retro_history",
        "matched_numbers": _ints(stored.get("matched_numbers")),
        "hits": stored.get("hits"),
        "bonus_hit": stored.get("bonus_hit"),
        "expected_hits_by_chance": stored.get("expected_hits_by_chance"),
        "p_value_at_least_these_hits": stored.get("p_value_at_least_these_hits"),
        "model": stored.get("model"),
        "model_version": stored.get("model_version"),
        "source": stored.get("source") or "retro_backtest",
        "recent_k": stored.get("history_draws_used"),
        "strategy_weights": stored.get("strategy_weights") or {},
        "strategy_contributions": stored.get("strategy_contributions") or {},
        "hit_distribution_by_chance": stored.get("hit_distribution_by_chance") or [],
        "prize_tier": stored.get("tier"),
        "also_recorded_as_experiment": False,
        "experiment_id": None,
        "run_id": stored.get("run_id"),
        "reason": None,
    }
    row["row_id"] = _row_id({
        "game": game,
        "source_type": "retro_backtest",
        "run_id": row["run_id"],
        "target_index": stored.get("target_index"),
        "predicted_numbers": row["predicted_numbers"],
        "target_draw_date": row["target_draw_date"],
        "target_draw_session": row["target_draw_session"],
    })
    return {name: row.get(name) for name in _COLUMN_NAMES}


def _sort_key(row: dict[str, Any]) -> tuple:
    moment = parse_served(row.get("suggestion_datetime"))
    epoch = moment.timestamp() if moment is not None else float("inf")
    return (
        str(row.get("game") or ""),
        str(row.get("target_draw_date") or "9999-12-31"),
        str(row.get("target_draw_session") or ""),
        epoch,
        str(row.get("row_id") or ""),
    )


def _summary(rows: list[dict[str, Any]], games: list[str], excluded: dict[str, str]) -> dict[str, Any]:
    by_game: dict[str, dict[str, int]] = {}
    for game in games:
        by_game[game] = {
            "rows": 0,
            "real_rows": 0,
            "simulated_rows": 0,
            "real_graded": 0,
            "simulated_graded": 0,
            "pending": 0,
            "not_gradable": 0,
        }
    real_unique: set[tuple] = set()
    for row in rows:
        bucket = by_game.setdefault(row["game"], {
            "rows": 0, "real_rows": 0, "simulated_rows": 0,
            "real_graded": 0, "simulated_graded": 0, "pending": 0, "not_gradable": 0,
        })
        bucket["rows"] += 1
        if row["evidence_class"] == "real":
            bucket["real_rows"] += 1
            if row["ground_truth_status"] == "graded":
                bucket["real_graded"] += 1
                real_unique.add((
                    row["game"], row["actual_draw_date"], row["actual_draw_session"],
                    tuple(row["predicted_numbers"]), tuple(row["predicted_bonus_numbers"]),
                ))
        else:
            bucket["simulated_rows"] += 1
            if row["ground_truth_status"] == "graded":
                bucket["simulated_graded"] += 1
        if row["ground_truth_status"] == "pending_draw_not_in_record":
            bucket["pending"] += 1
        elif row["ground_truth_status"] in ("not_gradable", "rejected_other_game"):
            bucket["not_gradable"] += 1
    return {
        "rows": len(rows),
        "real_rows": sum(1 for row in rows if row["evidence_class"] == "real"),
        "simulated_rows": sum(1 for row in rows if row["evidence_class"] == "simulated"),
        "real_graded_rows": sum(1 for row in rows
                                if row["evidence_class"] == "real" and row["ground_truth_status"] == "graded"),
        "real_graded_unique_tickets": len(real_unique),
        "simulated_graded_rows": sum(1 for row in rows
                                     if row["evidence_class"] == "simulated" and row["ground_truth_status"] == "graded"),
        "pending_rows": sum(1 for row in rows if row["ground_truth_status"] == "pending_draw_not_in_record"),
        "not_gradable_rows": sum(1 for row in rows if row["ground_truth_status"] in ("not_gradable", "rejected_other_game")),
        "by_game": by_game,
        "excluded_games": excluded,
    }


def table_row_to_graded(row: dict[str, Any]) -> dict[str, Any]:
    """Adapt one canonical table row to the graded-row shape stats use.

    This is the only bridge between the table and the statistics code:
    accuracy consumers take canonical rows, adapt them here, and never
    grade ledger/experiment entries through a separate path.
    """
    status = {
        "graded": "graded",
        "pending_draw_not_in_record": "pending",
    }.get(row.get("ground_truth_status"), row.get("ground_truth_status"))
    return {
        "id": row.get("source_id"),
        "row_id": row.get("row_id"),
        "game": row.get("game"),
        "status": status,
        "ground_truth_status": row.get("ground_truth_status"),
        "evidence_class": row.get("evidence_class"),
        "source_type": row.get("source_type"),
        "also_recorded_as_experiment": bool(row.get("also_recorded_as_experiment")),
        "experiment_id": row.get("experiment_id"),
        "numbers": list(row.get("predicted_numbers") or []),
        "bonus_numbers": list(row.get("predicted_bonus_numbers") or []),
        "served_at": row.get("suggestion_datetime"),
        "suggestion_date": row.get("suggestion_date"),
        "expected_draw_date": row.get("target_draw_date"),
        "expected_draw_session": row.get("target_draw_session"),
        "target_draw_date": row.get("target_draw_date"),
        "target_draw_session": row.get("target_draw_session"),
        "target_draw_time": row.get("scheduled_target_draw_time"),
        "target_basis": row.get("target_basis"),
        "actual_draw_date": row.get("actual_draw_date"),
        "actual_draw_session": row.get("actual_draw_session"),
        "actual_numbers": list(row.get("actual_numbers") or []),
        "actual_bonus_numbers": list(row.get("actual_bonus_numbers") or []),
        "draw_source": row.get("draw_source"),
        "matched_numbers": list(row.get("matched_numbers") or []),
        "hits": row.get("hits"),
        "bonus_hit": row.get("bonus_hit"),
        "expected_hits_by_chance": row.get("expected_hits_by_chance"),
        "p_value_at_least_these_hits": row.get("p_value_at_least_these_hits"),
        "hit_distribution_by_chance": row.get("hit_distribution_by_chance") or [],
        "tier": row.get("prize_tier"),
        "model": row.get("model"),
        "model_version": row.get("model_version"),
        "source": row.get("source"),
        "recent_k": row.get("recent_k"),
        "strategy_weights": row.get("strategy_weights") or {},
        "strategy_contributions": row.get("strategy_contributions") or {},
        "reason": row.get("reason"),
    }


def canonical_game_rows(
    game: str,
    *,
    ledger=None,
    ledger_entries=None,
    draws=None,
    experiment_entries=None,
    loader=None,
    include_experiments: bool = True,
) -> dict[str, Any]:
    """Canonical real rows for one game, in serve-time order.

    This is the single grading path for real-world accuracy: merged
    ledger + experiment entries (deduped to one row per served pick)
    graded once against the game record. ``draws=None`` uses the live
    loader plus verified fallback; an explicit list is a closed world.
    """
    ledger_obj = ledger or suggestion_ledger
    if ledger_entries is None:
        ledger_entries = sorted(
            ledger_obj.read_suggestions(game),
            key=lambda e: float(e.get("served_at_epoch") or 0),
        )
    else:
        ledger_entries = sorted(
            ledger_entries,
            key=lambda e: float(e.get("served_at_epoch") or 0),
        )
    if not include_experiments:
        experiment_entries = []
    elif experiment_entries is None:
        try:
            from services.experiment_accuracy import read_prediction_experiments

            experiment_entries = read_prediction_experiments(game)
        except Exception:
            experiment_entries = []
    try:
        reported = ledger_obj.read_feedback(game)
    except Exception:
        reported = []
    entries = _merged_entries(ledger_entries, experiment_entries)
    graded, info = grade_entries(
        game, entries, draws=draws, reported=reported, loader=loader)
    rows = [_real_row(game, entry, graded_row)
            for entry, graded_row in zip(entries, graded)]
    return {
        "game": game,
        "rows": rows,
        "graded": [table_row_to_graded(row) for row in rows],
        "ledger_size": len(ledger_entries),
        "experiments_size": len(experiment_entries),
        "info": info,
    }


def build_ground_truth_table(
    game: str | None = None,
    *,
    include_simulated: bool = True,
    limit: int | None = None,
    ledgers_by_game: dict[str, Any] | None = None,
    draws_by_game: dict[str, Any] | None = None,
    experiments_by_game: dict[str, Any] | None = None,
    retro_rows_by_game: dict[str, Any] | None = None,
    loader=None,
) -> dict[str, Any]:
    """Build the single suggestion-to-real-draw cross-reference table.

    ``draws_by_game`` is a closed world when supplied (tests): games not
    present in it get no draws and no network fetch. When it is omitted,
    grading uses the live draw loader plus the verified official fallback,
    exactly like the accuracy report.
    """
    requested = str(game).strip().lower() if game else None
    games = [requested] if requested else sorted(GAME_CONFIGS.keys())
    excluded: dict[str, str] = {}
    rows: list[dict[str, Any]] = []
    errors: dict[str, str] = {}

    for game_key in games:
        if game_key == "quickdraw":
            excluded[game_key] = (
                "Draws every 4 minutes cannot be pinned by date; "
                "same exclusion as the verified-draw fallback."
            )
            continue
        try:
            ledger = (ledgers_by_game or {}).get(game_key) or suggestion_ledger
            draws = draws_by_game.get(game_key, []) if draws_by_game is not None else None
            canonical = canonical_game_rows(
                game_key,
                ledger=ledger,
                draws=draws,
                experiment_entries=(
                    experiments_by_game.get(game_key) or []
                    if experiments_by_game is not None else None
                ),
                loader=loader,
            )
            rows.extend(canonical["rows"])
            if include_simulated:
                if retro_rows_by_game is not None:
                    retro_rows = retro_rows_by_game.get(game_key) or []
                else:
                    try:
                        from services.retro_backtest import read_simulated

                        retro_rows = read_simulated(game_key)
                    except Exception:
                        retro_rows = []
                for stored in retro_rows:
                    if stored.get("simulated"):
                        rows.append(_retro_row(game_key, stored))
        except Exception as exc:
            errors[game_key] = str(exc)

    rows.sort(key=_sort_key)
    total_rows = len(rows)
    if limit is not None:
        rows = rows[: max(0, int(limit))]
    return {
        "status": "ok",
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "rule": (
            "Every suggestion's target is the next draw after the suggestion. "
            "A row is graded only against the real draw record for that target; "
            "if that draw is not in the record yet, the row stays pending."
        ),
        "columns": COLUMNS,
        "rows": rows,
        "summary": _summary(rows, [g for g in games if g not in excluded], excluded),
        "total_rows_before_limit": total_rows,
        "errors": errors,
    }
