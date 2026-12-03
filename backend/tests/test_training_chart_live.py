"""Live training metrics must animate the training chart during a run."""

from services.training_chart import render_training_chart, with_live_training_metrics

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

FINAL_STATUS = {
    "metrics_by_game": {
        "take5": {
            "holdout_accuracy_percent": 10.5,
            "kept_validation_accuracy_percent": 12.0,
            "overfit_gap_percent": 1.5,
            "round_metrics": [
                {"round": 1, "accuracy_percent": 11.0, "held_accuracy_percent": 11.0}
            ],
        }
    }
}

LIVE_JOB = {
    "status": "running",
    "game": "take5",
    "progress": 40,
    "training_metrics": {
        "run_state": "running",
        "round": 2,
        "max_rounds": 5,
        "validation_draws": 40,
        "evaluated": 80,
        "held_accuracy_percent": 12.5,
        "rolling_accuracy_percent": 12.1,
        "best_round_accuracy_percent": 13.0,
        "target_accuracy_percent": 15.0,
        "round_metrics": [
            {
                "round": 1,
                "accuracy_percent": 11.0,
                "held_accuracy_percent": 11.0,
                "rolling_accuracy_percent": 11.0,
            },
            {
                "round": 2,
                "accuracy_percent": 13.0,
                "held_accuracy_percent": 12.5,
                "rolling_accuracy_percent": 12.1,
            },
        ],
    },
}


def test_live_overlay_keeps_final_holdout_and_uses_live_rounds():
    merged = with_live_training_metrics(FINAL_STATUS, LIVE_JOB, "take5")
    metrics = merged["metrics_by_game"]["take5"]
    assert metrics["holdout_accuracy_percent"] == 10.5
    assert metrics["kept_validation_accuracy_percent"] == 12.0
    assert len(metrics["round_metrics"]) == 2
    assert metrics["evaluated"] == 80
    assert merged["live_training"]["status"] == "running"


def test_live_rounds_render_a_chart_not_the_idle_placeholder():
    idle = render_training_chart({}, game="take5")
    live = render_training_chart(
        with_live_training_metrics(FINAL_STATUS, LIVE_JOB, "take5"), game="take5"
    )
    assert live.startswith(PNG_MAGIC)
    assert live != idle


def test_round_changes_render_in_the_combined_chart():
    with_deltas = render_training_chart(
        with_live_training_metrics(FINAL_STATUS, LIVE_JOB, "take5"), game="take5"
    )
    no_delta_job = {
        **LIVE_JOB,
        "training_metrics": {
            **LIVE_JOB["training_metrics"],
            "round_metrics": [
                {"round": 1, "accuracy_percent": 11.0, "held_accuracy_percent": 11.0},
                {"round": 2, "accuracy_percent": 11.0, "held_accuracy_percent": 11.0},
            ],
        },
    }
    flat = render_training_chart(
        with_live_training_metrics(FINAL_STATUS, no_delta_job, "take5"), game="take5"
    )
    assert with_deltas.startswith(PNG_MAGIC)
    assert with_deltas != flat


def test_first_round_still_evaluating_renders_live_progress():
    job = {
        "status": "running",
        "game": "take5",
        "training_metrics": {
            "run_state": "running",
            "round": 1,
            "max_rounds": 5,
            "validation_draws": 40,
            "evaluated": 17,
            "held_accuracy_percent": 9.4,
            "round_metrics": [],
        },
    }
    idle = render_training_chart({}, game="take5")
    live = render_training_chart(with_live_training_metrics({}, job, "take5"), game="take5")
    assert live.startswith(PNG_MAGIC)
    assert live != idle
