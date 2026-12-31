import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from prediction.core.types import Draw
from services.continuity_cnn import continuity_cnn
from services.ground_truth_inputs import (
    attempts_from_rows, history_from_draws, load_ground_truth_inputs)
from services.heisenberg import heisenberg

ROWS = [
    {"evidence_class": "real", "source_type": "ledger",
     "ground_truth_status": "graded", "predicted_numbers": [3, 7, 11, 21, 36],
     "actual_numbers": [3, 8, 11, 22, 36], "actual_draw_date": "2026-12-28",
     "target_draw_date": "2026-12-28", "hits": 3},
    {"evidence_class": "real", "source_type": "experiment",
     "ground_truth_status": "graded", "predicted_numbers": [3, 7, 11, 21, 36],
     "actual_numbers": [4, 7, 12, 21, 35], "actual_draw_date": "2026-12-29",
     "target_draw_date": "2026-12-29", "hits": 2},
    {"evidence_class": "real", "source_type": "experiment",
     "ground_truth_status": "graded", "predicted_numbers": [1, 9, 15, 25, 30],
     "actual_numbers": [3, 7, 11, 21, 36], "actual_draw_date": "2026-12-30",
     "target_draw_date": "2026-12-30", "hits": 0},
    {"evidence_class": "simulated", "source_type": "retro_backtest",
     "ground_truth_status": "graded", "predicted_numbers": [1, 2, 3, 4, 5],
     "actual_numbers": [1, 2, 3, 4, 5], "actual_draw_date": "2026-12-30"},
    {"evidence_class": "real", "source_type": "ledger",
     "ground_truth_status": "pending_draw_not_in_record",
     "predicted_numbers": [2, 4, 6, 8, 10], "actual_numbers": []},
]
DRAWS = [Draw(primary=[3, 8, 11, 22, 36], date=date(2026, 12, 28)),
         Draw(primary=[1, 5, 9, 13, 17], date=date(2026, 12, 27))]


def test_attempts_are_previous_attempts_only():
    attempts, counts = attempts_from_rows(ROWS)
    assert len(attempts) == 3  # retro + pending excluded
    assert counts == {"ledger": 1, "experiment": 2}


def test_history_is_ground_truth_chronological_deduped():
    history, (first, last) = history_from_draws(DRAWS, ROWS)
    assert history[0] == [1, 5, 9, 13, 17]
    assert history.count([3, 8, 11, 22, 36]) == 1  # record + row deduped
    assert [3, 7, 11, 21, 36] in history  # graded actual fills gap
    assert (first, last) == ("2026-12-27", "2026-12-30")


def test_load_inputs_provenance_and_honest_errors():
    def boom(game):
        raise RuntimeError("chroma down")
    out = load_ground_truth_inputs(
        "take5", canonical={"rows": ROWS, "ledger_size": 2,
                            "experiments_size": 2}, draw_loader=boom,
        official_loader=lambda g, a, b: ([], None))
    assert out["provenance"]["attempts"] == 3
    assert out["provenance"]["history_draws"] == 3  # from graded actuals
    assert any("chroma down" in e for e in out["provenance"]["errors"])


def test_models_consume_ground_truth_inputs():
    out = load_ground_truth_inputs(
        "take5", canonical={"rows": ROWS, "ledger_size": 2,
                            "experiments_size": 2},
        draw_loader=lambda game: DRAWS,
        official_loader=lambda g, a, b: ([], None))
    h = heisenberg(out["attempts"], 1, 39, 5, history=out["history"])
    assert h["status"] == "ok" and h["graded_pairs"] == 3
    assert h["history_draws"] == len(out["history"]) and h["delta_momentum"] > 0
    c = continuity_cnn(out["history"], 1, 39, 5, attempts=out["attempts"])
    assert c["status"] == "ok" and c["attempts_used"] == 3
    assert c["history_draws"] == len(out["history"])
