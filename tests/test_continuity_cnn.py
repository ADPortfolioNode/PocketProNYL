import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from services.continuity_cnn import continuity_cnn  # noqa: E402


def _history():
    # Continuity pattern: 3, 7, 11 recur steadily across history.
    base = [[3, 7, 11, 20, 30], [3, 7, 15, 22, 31], [3, 11, 18, 25, 33],
            [7, 11, 19, 27, 35], [3, 7, 11, 21, 36]] * 6
    return base


def test_continuity_picks_follow_history():
    out = continuity_cnn(_history(), lo=1, hi=39, count=5)
    assert out["status"] == "ok"
    assert len(out["picks"]) == 5
    assert {3, 7, 11} <= set(out["picks"])
    assert out["history_draws"] == 30


def test_simulation_labelled_proof_next_real_draw():
    out = continuity_cnn(_history(), lo=1, hi=39, count=5)
    assert "next real draw" in out["proof"]
    assert out["simulated_walk_forward"]["steps"] == 20
    assert "reward" in out["simulated_walk_forward"]


def test_need_history_honest():
    out = continuity_cnn([[1, 2, 3]], lo=1, hi=39, count=5)
    assert out["status"] == "need_history"


def test_no_strategic_caution_wording():
    root = Path(__file__).resolve().parents[1]
    for rel in ("backend/services/concierge.py",
                "frontend/src/components/Dashboard.js",
                "frontend/src/components/GoalChainPanel.js"):
        text = (root / rel).read_text()
        assert "never change the odds" not in text
        assert "next real draw" in text
