import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from services.heisenberg import heisenberg

PAIRS = [{"suggested": [3,7,11,21,36], "winning": [3,8,11,22,36]},
         {"suggested": [3,7,11,21,36], "winning": [4,7,12,21,35]},
         {"suggested": [1,9,15,25,30], "winning": [3,7,11,21,36]},
         {"suggested": [3,11,21,36,38], "winning": [3,11,20,36,39]}]

def test_narrows_pool_and_picks():
    r = heisenberg(PAIRS, 1, 39, 5)
    assert r["status"] == "ok" and r["graded_pairs"] == 4
    assert r["narrowed_size"] < r["pool_size"]
    assert len(r["picks"]) == 5 and set(r["picks"]) <= set(r["narrowed_pool"])
    assert 3 in r["picks"] and 36 in r["picks"]  # repeatedly suggested+wins
    assert r["delta_position"] > 0 and r["uncertainty_product"] > 0

def test_need_pairs_honest():
    assert heisenberg([], 1, 39, 5)["status"] == "need_pairs"
    assert heisenberg(PAIRS[:2], 1, 39, 5)["status"] == "need_pairs"

from services.heisenberg import retrodiction_loo
HIST = [[3,7,11,21,36],[4,7,12,21,35],[3,8,11,22,36],[3,7,11,21,36],
        [5,9,13,23,34],[3,7,11,21,36],[4,8,12,22,35]]

def test_retrodiction_loo_two_sided_beats_past_only_hits():
    r = retrodiction_loo(HIST, 1, 39, 5)
    assert r["status"] == "ok"
    assert r["two_sided"]["trials"] == r["past_only"]["trials"] == 5
    assert r["two_sided"]["hits"] > r["past_only"]["hits"]
    assert "variance_reduction_pct" in r
    assert len(r["forward_picks"]) == 5

def test_retrodiction_need_history_honest():
    assert retrodiction_loo(HIST[:3], 1, 39, 5)["status"] == "need_history"

def test_narrowed_pool_no_zero_posterior_padding():
    hist = [p["winning"] for p in PAIRS] + [[3,7,11,21,36]]
    r = heisenberg(PAIRS, 1, 39, 5, history=hist)
    assert all(v > 0 for v in r["posterior"].values())
    assert r["retrodiction"]["status"] == "ok"
