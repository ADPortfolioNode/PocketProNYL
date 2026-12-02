"""Single ground-truth cross-reference table (services/ground_truth_table.py).

Every suggestion row must name its suggestion date, its target (the next
draw after the suggestion), and the real draw it was graded against.
Retro rows are present only as simulated evidence. No network: draws,
ledgers, experiments, and retro rows are injected.
"""

import sys
from datetime import date, datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from config import GAME_CONFIGS  # noqa: E402
from prediction.core.types import Draw  # noqa: E402
from services.accuracy_history import build_accuracy_history  # noqa: E402
from services.accuracy_report import build_accuracy_report  # noqa: E402
from services.ground_truth_table import COLUMNS, build_ground_truth_table  # noqa: E402


class _StubLedger:
    def __init__(self, entries):
        self._entries = entries

    def read_suggestions(self, game):
        return list(self._entries)

    def read_feedback(self, game):
        return []


def _epoch(iso):
    return datetime.fromisoformat(iso).timestamp()


def _ledger_entry(served, numbers, target_date="2026-10-21", session="evening"):
    return {
        "id": f"ledger-{served}-{numbers[0]}", "game": "take5",
        "primary": numbers, "bonus": [],
        "served_at": served, "served_at_epoch": _epoch(served),
        "target_draw_date": target_date, "target_draw_session": session,
        "target_basis": "schedule_time", "model": "ensemble", "recent_k": 10,
        "strategy_weights": {}, "strategy_contributions": {},
    }


def _exp_entry(served, numbers):
    return {
        "id": f"predict-test-{served}", "primary": numbers, "bonus": [],
        "served_at": served, "served_at_epoch": _epoch(served),
        "target_basis": "experiment", "model": "ensemble", "recent_k": 10,
        "strategy_weights": {}, "strategy_contributions": {},
    }


T5_DRAWS = [
    Draw(primary=[1, 2, 3, 33, 34], date=date(2026, 10, 21),
         metadata={"draw_session": "evening"}),
    Draw(primary=[6, 7, 8, 35, 36], date=date(2026, 10, 22),
         metadata={"draw_session": "evening"}),
]


def _build(**overrides):
    ledgers = {g: _StubLedger([]) for g in GAME_CONFIGS}
    draws = {g: [] for g in GAME_CONFIGS}
    experiments = {g: [] for g in GAME_CONFIGS}
    retro = {g: [] for g in GAME_CONFIGS}
    ledgers.update(overrides.get("ledgers", {}))
    draws.update(overrides.get("draws", {}))
    experiments.update(overrides.get("experiments", {}))
    retro.update(overrides.get("retro", {}))
    return build_ground_truth_table(
        overrides.get("game"),
        include_simulated=overrides.get("include_simulated", True),
        ledgers_by_game=ledgers,
        draws_by_game=draws,
        experiments_by_game=experiments,
        retro_rows_by_game=retro,
    )


def test_table_schema_and_next_draw_target():
    result = _build(
        game="take5",
        ledgers={"take5": _StubLedger([
            _ledger_entry("2026-10-21T15:00:00-04:00", [1, 2, 3, 4, 5]),
        ])},
        draws={"take5": T5_DRAWS},
    )
    assert result["schema_version"] == 1
    assert [c["name"] for c in result["columns"]] == [c["name"] for c in COLUMNS]
    assert len(result["rows"]) == 1
    row = result["rows"][0]
    assert row["evidence_class"] == "real"
    assert row["source_type"] == "ledger"
    assert row["suggestion_date"] == "2026-10-21"
    assert row["scheduled_target_draw_date"] == "2026-10-21"
    assert row["scheduled_target_draw_session"] == "evening"
    assert row["target_draw_date"] == "2026-10-21"
    assert row["target_draw_session"] == "evening"
    assert row["target_basis"] == "immediate_next_real_draw_after_suggestion"
    assert row["ground_truth_status"] == "graded"
    assert row["actual_numbers"] == [1, 2, 3, 33, 34]
    assert row["matched_numbers"] == [1, 2, 3]
    assert row["hits"] == 3
    assert result["summary"]["real_graded_unique_tickets"] == 1


def test_pending_row_names_scheduled_next_draw_without_inventing_a_grade():
    result = _build(
        game="take5",
        ledgers={"take5": _StubLedger([
            _ledger_entry("2026-10-24T15:00:00-04:00", [1, 2, 3, 4, 5],
                          target_date="2026-10-24", session="evening"),
        ])},
        draws={"take5": T5_DRAWS},
    )
    row = result["rows"][0]
    assert row["ground_truth_status"] == "pending_draw_not_in_record"
    assert row["target_draw_date"] == "2026-10-24"
    assert row["target_draw_session"] == "evening"
    assert row["target_basis"] == "scheduled_next_draw_after_suggestion"
    assert row["actual_numbers"] == []
    assert row["hits"] is None
    assert result["summary"]["pending_rows"] == 1
    assert result["summary"]["real_graded_rows"] == 0


def test_experiment_rows_join_the_same_table_and_duplicates_count_once():
    served = "2026-10-21T15:00:00-04:00"
    result = _build(
        game="take5",
        ledgers={"take5": _StubLedger([_ledger_entry(served, [1, 2, 3, 4, 5])])},
        draws={"take5": T5_DRAWS},
        experiments={"take5": [
            _exp_entry("2026-10-21T15:00:20-04:00", [1, 2, 3, 4, 5]),
            _exp_entry("2026-10-22T15:00:00-04:00", [6, 7, 8, 9, 10]),
        ]},
    )
    assert len(result["rows"]) == 2
    by_source = {row["source_type"]: row for row in result["rows"]}
    assert by_source["ledger"]["hits"] == 3
    assert by_source["experiment"]["target_draw_date"] == "2026-10-22"
    assert by_source["experiment"]["hits"] == 3
    assert result["summary"]["real_graded_unique_tickets"] == 2


def test_retro_rows_are_simulated_and_never_count_as_real():
    retro_row = {
        "game": "take5", "simulated": True, "source": "retro_backtest",
        "status": "graded", "run_id": "run-1", "target_index": 7,
        "suggestion_date": "2026-10-20", "as_of_draw_date": "2026-10-20",
        "target_draw_date": "2026-10-21", "target_draw_session": "evening",
        "numbers": [1, 2, 9, 10, 11], "bonus_numbers": [],
        "actual_draw_date": "2026-10-21", "actual_draw_session": "evening",
        "actual_numbers": [1, 2, 3, 33, 34], "actual_bonus_numbers": [],
        "matched_numbers": [1, 2], "hits": 2, "bonus_hit": None,
        "expected_hits_by_chance": 0.64, "model": "ensemble",
        "history_draws_used": 50,
    }
    result = _build(game="take5", retro={"take5": [retro_row]})
    row = result["rows"][0]
    assert row["evidence_class"] == "simulated"
    assert row["source_type"] == "retro_backtest"
    assert row["suggestion_date"] == "2026-10-20"
    assert row["target_draw_date"] == "2026-10-21"
    assert row["target_basis"] == "retro_next_real_draw_after_history"
    assert result["summary"]["simulated_graded_rows"] == 1
    assert result["summary"]["real_graded_rows"] == 0
    assert result["summary"]["real_graded_unique_tickets"] == 0

    real_only = _build(game="take5", retro={"take5": [retro_row]}, include_simulated=False)
    assert real_only["rows"] == []


def test_all_games_table_excludes_quickdraw_with_a_reason():
    result = _build()
    assert result["rows"] == []
    assert result["summary"]["excluded_games"]["quickdraw"].startswith("Draws every 4 minutes")
    assert result["summary"]["by_game"]["take5"]["rows"] == 0


def test_existing_accuracy_consumers_derive_from_the_table():
    """Report and history must agree with the canonical table rows."""
    ledger_entries = [_ledger_entry("2026-10-21T15:00:00-04:00", [1, 2, 3, 4, 5])]
    experiment_entries = [
        # Same served pick as the ledger row (same minute + numbers):
        # one table row, flagged as also an experiment.
        _exp_entry("2026-10-21T15:00:20-04:00", [1, 2, 3, 4, 5]),
        _exp_entry("2026-10-22T15:00:00-04:00", [6, 7, 8, 9, 10]),
    ]
    table = _build(
        game="take5",
        ledgers={"take5": _StubLedger(ledger_entries)},
        draws={"take5": T5_DRAWS},
        experiments={"take5": experiment_entries},
    )
    assert len(table["rows"]) == 2
    flagged = [r for r in table["rows"] if r["also_recorded_as_experiment"]]
    assert len(flagged) == 1
    assert flagged[0]["source_type"] == "ledger"

    report = build_accuracy_report(
        "take5", last=3,
        ledger=_StubLedger(ledger_entries),
        draws=T5_DRAWS,
        include_backtest=False,
        experiment_entries=experiment_entries,
    )
    assert report["ground_truth_rows"] == 2
    assert report["pooled_all_time"]["graded"] == table["summary"]["real_graded_unique_tickets"]
    assert report["pooled_all_time"]["total_hits"] == sum(
        r["hits"] for r in table["rows"] if r["ground_truth_status"] == "graded")
    # The existing panel payload shape is preserved (no new UI).
    recent = report["suggestions"][0]
    assert recent["status"] == "graded"
    assert recent["numbers"] == [6, 7, 8, 9, 10]
    assert recent["expected_draw_date"] == "2026-10-22"

    history = build_accuracy_history(
        "take5", "monthly",
        entries=ledger_entries,
        experiment_entries=experiment_entries,
        draws=T5_DRAWS,
    )
    assert history["ledger"][0]["n"] == 1
    assert history["ledger"][0]["mean_hits"] == 3.0
    # Experiment series includes the flagged duplicate pick plus the
    # experiment-only pick — from the same table, graded once.
    assert history["experiments"][0]["n"] == 2
    assert history["experiments"][0]["mean_hits"] == 3.0
