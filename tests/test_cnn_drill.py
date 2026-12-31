import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from services.continuity_cnn import drill_cnn, _pattern_scores  # noqa: E402


def _history(n=90):
    # Continuity + pattern structure: 3,7,11 recur; decade/parity skew.
    base = [[3, 7, 11, 20, 30], [3, 7, 15, 22, 31], [3, 11, 18, 25, 33],
            [7, 11, 19, 27, 35], [3, 7, 11, 21, 36]]
    return [base[i % len(base)] for i in range(n)]


def test_drill_recursive_retrodiction_structure():
    out = drill_cnn(_history(), lo=1, hi=39, count=5, max_rounds=6)
    assert out["status"] == "ok"
    assert out["rounds_run"] >= 1
    assert out["train_trials"] > 0 and out["validation_trials"] > 0
    assert out["holdout_draws"] >= 10
    # Holdout is disjoint from drill segment + validation.
    assert out["drill_segment_draws"] + out["holdout_draws"] <= 90
    assert len(out["picks"]) == 5
    assert "next real draw" in out["proof"]
    # Honest labels: train in-sample, holdout untouched transfer measure.
    assert "in-sample" in out["drill_final"]["note"]
    assert "never drilled on" in out["holdout_untouched"]["note"]
    assert isinstance(out["holdout_untouched"]["accuracy_increased"], bool)


def test_drill_weights_balances_move():
    out = drill_cnn(_history(), lo=1, hi=39, count=5, max_rounds=6)
    assert set(out["weights"]) == {"recency", "streak", "gap_return",
                                    "interval", "pair"}
    assert out["balances_top"] and out["balances_bottom"]
    assert max(out["balances_top"].values()) > 0


def test_pattern_formulae_centred():
    scores = _pattern_scores(_history(), 1, 39)
    # Recurring low numbers sit in favoured decade/parity bands.
    assert scores[3] > scores[38]
    assert abs(sum(scores.values())) < 2.0  # centred near chance


def test_drill_need_history_honest():
    out = drill_cnn([[1, 2, 3]] * 5, lo=1, hi=39, count=5)
    assert out["status"] == "need_history"
