"""Measured uncertainty: honest panel, dynamic counts, no-edge guardrail."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from services.concierge import infer  # noqa: E402
from services.uncertainty import measured_uncertainty  # noqa: E402

RULES = {"primary_min": 1, "primary_max": 39}


def _graded(n, numbers=(1, 2, 3, 4, 5)):
    return [{"numbers": list(numbers), "status": "graded"} for _ in range(n)]


def test_inside_chance_noise_verdict():
    pooled = {"graded": 40, "mean_hits": 0.6, "expected_mean_hits_by_chance": 0.64,
              "p_value_exact": 0.62, "lift_vs_chance": 0.94}
    panel = measured_uncertainty(pooled, _graded(40), RULES)
    assert panel["sample_size"] == 40
    assert "Inside chance noise" in panel["verdict"]
    assert panel["no_edge"] is True
    assert "not an edge" in panel["disclaimer"]


def test_above_chance_still_not_edge_claim():
    pooled = {"graded": 80, "mean_hits": 1.1, "expected_mean_hits_by_chance": 0.64,
              "p_value_exact": 0.001, "lift_vs_chance": 1.72}
    panel = measured_uncertainty(pooled, _graded(80), RULES)
    assert "Above chance on 80" in panel["verdict"]
    assert "still not an edge claim" in panel["verdict"]


def test_no_graded_is_unknown_not_low():
    panel = measured_uncertainty({"graded": 0}, [], RULES)
    assert "unknown, not low" in panel["verdict"]
    assert panel["entropy"] is None and panel["conformal_style_set"] is None


def test_entropy_and_conformal_dynamic_counts():
    graded = [{"numbers": [7, 7, 7], "status": "graded"}]  # repeat digits kept
    panel = measured_uncertainty({"graded": 1, "mean_hits": 3.0,
                                  "expected_mean_hits_by_chance": 0.3,
                                  "p_value_exact": 0.01, "lift_vs_chance": 10.0},
                                 graded, {"primary_min": 0, "primary_max": 9})
    assert panel["entropy"]["picked_numbers_counted"] == 3
    assert panel["conformal_style_set"]["numbers_needed"] == 1
    assert panel["conformal_style_set"]["pool_size"] == 10


def test_correlation_disturbance_both_numbers():
    pooled = {"graded": 10, "mean_hits": 0.5, "expected_mean_hits_by_chance": 0.64,
              "p_value_exact": 0.8, "lift_vs_chance": 0.78}
    panel = measured_uncertainty(pooled, _graded(10), RULES,
                                 backtest={"simulated_lift_vs_random": 1.4})
    trade = panel["correlation_disturbance"]
    assert trade["tuning_lift_simulated"] == 1.4
    assert trade["predictive_lift_real"] == 0.78
    assert "inside chance noise" in trade["plain"]


def test_concierge_inference_carries_uncertainty():
    panel = measured_uncertainty({"graded": 5}, _graded(5), RULES)
    out = infer("open:predict", game="take5", uncertainty=panel)
    assert out["always_infers"] and out["uncertainty"]["sample_size"] == 5
    assert "graded:5" in out["evidence"]


def test_prime_mapping_descriptive_only():
    panel = measured_uncertainty({"graded": 2}, _graded(2, (2, 3, 4, 5, 6)), RULES)
    pm = panel["prime_mapping"]
    assert pm["pick_prime_share"] == 0.6  # 2,3,5 of 2..6
    assert pm["primes_in_pool"] == 12  # primes in 1..39, dynamic count
    assert "not a signal" in pm["plain"]


def test_no_edge_guardrail_copy():
    root = os.path.join(os.path.dirname(__file__), "..")
    banned = ("beat the odds", "guaranteed win", "guaranteed-win", "sure thing")
    for rel in ("backend/services/uncertainty.py", "backend/services/concierge.py",
                "frontend/src/components/ChatPanelRAG.js",
                "frontend/src/components/AccuracyReportPanel.js"):
        text = open(os.path.join(root, rel), encoding="utf-8").read().lower()
        for phrase in banned:
            assert phrase not in text, f"{phrase} in {rel}"
