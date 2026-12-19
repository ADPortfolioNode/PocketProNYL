"""QA fortification: hit counting for every game (Deo 2026-12-19).

Why this file exists: repeat-digit draws (7-7-7) were under-scored by
set-based hit counting and zero regression never caught it — no test ever
fed a repeat-digit ticket/draw pair through scoring, and one test even
asserted the wrong set semantics. These tests pin the correct multiset
semantics with golden fixtures, seeded fuzz invariants, exact-distribution
brute force, gate/weight invariants, malformed-input handling, determinism,
and a performance bound, for every game in the catalog.
"""

import random
import sys
import time
from collections import Counter
from itertools import product
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from config import GAME_CONFIGS  # noqa: E402
from prediction.config.loader import game_rules_from_config  # noqa: E402
from prediction.core.types import Draw, PredictionTicket  # noqa: E402
from prediction.metrics.evaluator import (  # noqa: E402
    champion_challenger_decision,
    partial_hits,
    random_baseline_metrics,
    random_hits_p_value,
    score_plugin_on_draw,
    score_prediction,
)
from services import accuracy_stats, game_odds  # noqa: E402

ALL_GAMES = sorted(GAME_CONFIGS)
DIGIT_GAMES = [g for g in ALL_GAMES if not GAME_CONFIGS[g]["primary_unique"]]
UNIQUE_GAMES = [g for g in ALL_GAMES if GAME_CONFIGS[g]["primary_unique"]]
BONUS_GAMES = [g for g in ALL_GAMES if GAME_CONFIGS[g].get("bonus_count")]


def _multiset(ticket, draw):
    return sum((Counter(ticket) & Counter(draw)).values())


# ------------------------------------------------------------- golden draws --

@pytest.mark.parametrize("ticket,draw,expected", [
    ([7, 7, 7], [7, 7, 7], 3),   # the reported bug: was 1
    ([1, 1, 2], [1, 1, 2], 3),   # was 2
    ([1, 1, 2], [2, 1, 1], 3),   # box order still 3
    ([7, 7, 1], [7, 1, 1], 2),   # each digit capped by ticket count
    ([7, 7, 7], [7, 7, 1], 2),
    ([0, 0, 0], [0, 0, 0], 3),   # zero digit edge
    ([1, 2, 3], [4, 5, 6], 0),
    ([1, 2, 3, 4], [4, 3, 2, 1], 4),      # win4 box
    ([9, 9, 9, 9], [9, 9, 9, 9], 4),      # win4 quad
    ([1, 2, 3, 4, 5], [5, 4, 3, 2, 1], 5),  # unique game unchanged
    ([1, 2, 3, 4, 5], [1, 2, 9, 10, 11], 2),
    ([], [1, 2, 3], 0),          # malformed/empty never crashes
    ([1, 2, 3], [], 0),
    ([], [], 0),
])
def test_golden_hit_counts(ticket, draw, expected):
    assert partial_hits(ticket, draw) == expected


@pytest.mark.parametrize("game", DIGIT_GAMES)
def test_digit_games_score_repeat_draws_full(game):
    rules = game_rules_from_config(game)
    n = rules.primary_count
    ticket = [7] * n
    result = score_prediction(ticket, Draw(primary=[7] * n), rules)
    assert result["partial_hits"] == n
    assert result["partial_hit_rate"] == 1.0
    assert result["exact_match"] is True
    assert score_plugin_on_draw(ticket, Draw(primary=[7] * n), rules) == 1.0


@pytest.mark.parametrize("game", ALL_GAMES)
def test_every_game_exact_draw_scores_full(game):
    rules = game_rules_from_config(game)
    if rules.primary_unique:
        draw = list(range(rules.primary_min, rules.primary_min + rules.primary_count))
    else:
        draw = [3] * rules.primary_count
    result = score_prediction(list(draw), Draw(primary=list(draw)), rules)
    assert result["partial_hits"] == rules.primary_count
    assert result["partial_hit_rate"] == 1.0


# ------------------------------------------------------------------- fuzz --

@pytest.mark.parametrize("game", ALL_GAMES)
def test_fuzz_hit_invariants_all_games(game):
    rules = game_rules_from_config(game)
    rng = random.Random(f"qa-{game}")  # seeded: deterministic forever
    pool = list(range(rules.primary_min, rules.primary_max + 1))
    for _ in range(300):
        if rules.primary_unique:
            ticket = rng.sample(pool, rules.primary_count)
            draw = rng.sample(pool, rules.primary_count)
        else:
            ticket = [rng.choice(pool) for _ in range(rules.primary_count)]
            draw = [rng.choice(pool) for _ in range(rules.primary_count)]
        hits = partial_hits(ticket, draw)
        assert hits == _multiset(ticket, draw)
        assert 0 <= hits <= min(len(ticket), len(draw))  # never exceeds picks
        assert hits == partial_hits(draw, ticket)        # symmetric
        assert partial_hits(ticket, ticket) == len(ticket)
        if rules.primary_unique:
            assert hits == len(set(ticket) & set(draw))  # unique = set semantics


def test_fuzz_malformed_inputs_never_crash_or_overcount():
    rng = random.Random(20261219)
    for _ in range(300):
        ticket = [rng.randint(-5, 99) for _ in range(rng.randint(0, 8))]
        draw = [rng.randint(-5, 99) for _ in range(rng.randint(0, 8))]
        hits = partial_hits(ticket, draw)
        assert 0 <= hits <= min(len(ticket), len(draw))


# ------------------------------------------------- exact chance distributions --

@pytest.mark.parametrize("ticket", [[7, 7, 7], [7, 7, 1], [1, 2, 3], [0, 0, 1]])
def test_digit_distribution_matches_multiset_brute_force(ticket):
    rules = game_rules_from_config("pick3")
    pmf = accuracy_stats.hit_distribution(ticket, rules)
    brute = [0] * 4
    for outcome in product(range(10), repeat=3):
        brute[_multiset(ticket, list(outcome))] += 1
    assert pmf == pytest.approx([c / 1000 for c in brute])
    assert sum(pmf) == pytest.approx(1.0)
    # A perfect repeat hit is possible and priced: P(3 hits) > 0.
    assert pmf[3] > 0


def test_win4_distribution_full_length():
    rules = game_rules_from_config("win4")
    pmf = accuracy_stats.hit_distribution([9, 9, 9, 9], rules)
    assert len(pmf) == 5
    assert pmf[4] == pytest.approx(1 / 10_000)
    assert sum(pmf) == pytest.approx(1.0)


@pytest.mark.parametrize("game", UNIQUE_GAMES)
def test_unique_game_distribution_sums_to_one(game):
    rules = game_rules_from_config(game)
    ticket = list(range(rules.primary_min, rules.primary_min + min(rules.primary_count, 10)))
    pmf = accuracy_stats.hit_distribution(ticket, rules)
    assert sum(pmf) == pytest.approx(1.0)
    assert all(p >= 0 for p in pmf)


def test_random_null_matches_multiset_counting():
    # Repeat-digit draws: the Monte Carlo null must allow 3-hit tickets,
    # else observed repeat hits look impossibly significant.
    rules = game_rules_from_config("pick3")
    draws = [Draw(primary=[7, 7, 7]) for _ in range(10)]
    p = random_hits_p_value(30, draws, rules, replicates=2000, seed=7)
    assert p is not None and 0 < p < 0.01  # 30/30 is rare but not impossible
    baseline = random_baseline_metrics(draws * 5, rules, trials=500)
    assert baseline["mean_partial_hits"] == pytest.approx(0.3, abs=0.15)


# ------------------------------------------------------------ bonus / tiers --

@pytest.mark.parametrize("game", BONUS_GAMES)
def test_bonus_games_config_sane(game):
    cfg = GAME_CONFIGS[game]
    assert cfg["bonus_count"] == 1
    assert cfg["bonus_min"] <= cfg["bonus_max"]
    rules = game_rules_from_config(game)
    assert rules.bonus_count == 1


def test_bonus_hit_never_inflates_primary_hits():
    rules = game_rules_from_config("powerball")
    ticket = PredictionTicket(game="powerball", primary=[1, 2, 3, 4, 5], bonus=[7])
    result = score_prediction(ticket, Draw(primary=[6, 7, 8, 9, 10], bonus=[7]), rules)
    assert result["partial_hits"] == 0  # bonus ball is not a primary hit


def test_straight_box_repeat_digits():
    assert game_odds.tier_for("pick3", [7, 7, 7], [7, 7, 7])["tier"] == "Straight"
    assert game_odds.tier_for("numbers", [1, 1, 2], [1, 2, 1])["tier"] == "Box (3-way)"
    assert game_odds.tier_for("win4", [9, 9, 9, 9], [9, 9, 9, 9])["tier"] == "Straight"
    # Triple has one way only: no box prize invented.
    assert game_odds.tier_for("pick3", [7, 7, 7], [7, 7, 1])["tier"] == "No prize"


# ------------------------------------------------------- gate / weights QA --

def test_gate_single_perfect_hit_still_rejected_honestly():
    # One 3/3 among many equal draws must not pass the Bonferroni gate;
    # the UI message (not the gate) is what changed.
    challenger = [3] + [1] * 39
    champion = [0] + [1] * 39
    decision = champion_challenger_decision(challenger, champion, comparisons=10,
                                            primary_count=3)
    assert decision["accepted"] is False
    assert decision["alpha_adjusted"] == pytest.approx(0.005)


def test_gate_sustained_edge_accepted():
    challenger = [2] * 40
    champion = [1] * 40
    decision = champion_challenger_decision(challenger, champion, comparisons=10,
                                            primary_count=3)
    assert decision["accepted"] is True


def test_weight_normalize_invariant():
    from prediction.learning.weight_updater import WeightUpdater

    updater = WeightUpdater.__new__(WeightUpdater)
    for raw in ({"a": 0.0, "b": 0.0}, {"a": 5.0, "b": 1.0, "c": -3.0}, {"a": 1.0}):
        out = updater._normalize(raw, 0.01)
        assert sum(out.values()) == pytest.approx(1.0)
        assert all(v > 0 for v in out.values())


def test_tuning_rejection_message_says_hit_counted():
    source = (BACKEND / "services" / "tuning_assistant.py").read_text(encoding="utf-8")
    assert "hit counted, weights held (gain within noise)" in source


# ------------------------------------------------- determinism / performance --

def test_scoring_deterministic():
    rng = random.Random(42)
    pairs = [([rng.randint(0, 9) for _ in range(3)],
              [rng.randint(0, 9) for _ in range(3)]) for _ in range(200)]
    first = [partial_hits(t, d) for t, d in pairs]
    second = [partial_hits(t, d) for t, d in pairs]
    assert first == second


def test_scoring_performance_bound():
    pairs = [([7, 7, 1], [7, 1, 1])] * 20_000
    start = time.perf_counter()
    total = sum(partial_hits(t, d) for t, d in pairs)
    elapsed = time.perf_counter() - start
    assert total == 40_000
    assert elapsed < 2.0  # generous bound; catches accidental blowups only
