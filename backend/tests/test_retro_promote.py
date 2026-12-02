"""Champion-gated retro promotion (services/retro_promote.py).

No network, no Chroma, no live ledger: draws are synthetic Draw objects,
the engine is a deterministic blended-score stand-in whose picks move with
the weights, and the weight store is a tmp dir. Proves the gate:

- a candidate is promoted only when it beats the champion on the tuning
  window AND on the untouched tail reserve (paired permutation, alpha 0.05);
- a hold leaves the store byte-identical (weights + history);
- a dry run passes the gates but writes nothing;
- the challenger replay sees only past draws (no peeking);
- simulated rows never touch the live suggestion ledger.
"""

import random
import sys
from datetime import date, timedelta
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import pytest  # noqa: E402
from prediction.core.types import Draw, WeightState  # noqa: E402
from prediction.state.weight_store import WeightStore  # noqa: E402
from services.retro_backtest import read_simulated  # noqa: E402
from services.retro_promote import promote_from_retro  # noqa: E402
from services.suggestion_ledger import suggestions_path  # noqa: E402

GAME = "take5"  # 5 numbers from 1..39, unique
HOT = list(range(1, 11))  # biased drum: these numbers keep recurring


def _biased_draws(n=250, seed=7, unbiased_tail=0):
    """First n-unbiased_tail draws favour HOT; the tail (if any) is uniform."""
    rng = random.Random(seed)
    day = date(2026, 1, 1)
    draws = []
    for i in range(n):
        biased = i < n - unbiased_tail
        picks = set()
        while len(picks) < 5:
            if biased and rng.random() < 0.8:
                picks.add(rng.choice(HOT))
            else:
                picks.add(rng.randint(1, 39))
        draws.append(Draw(primary=sorted(picks), bonus=[], draw_id=f"d{i}",
                          metadata={}, date=day + timedelta(days=i)))
    return draws


def _uniform_draws(n=250, seed=7):
    return _biased_draws(n=n, seed=seed, unbiased_tail=n)


class _BlendedEngine:
    """Deterministic ensemble stand-in: the ticket mixes k numbers from the
    frequency ranking and 5-k from the overdue ranking, where
    k = round(5 * w_freq). Small weight moves therefore shift the ticket
    gradually, the way a real weighted ensemble does — and each number is
    credited to the ranking it came from, so strategy credit is exact."""

    def __init__(self, champion_weights):
        self.champion_weights = dict(champion_weights)
        self.seen = []          # draw_id lists, one per predict call
        self.overrides = []     # weights_override received per call (None = champion)

    def predict(self, game, history=None, use_nn=True, weights_override=None):
        history = list(history or [])
        self.seen.append([d.draw_id for d in history])
        self.overrides.append(dict(weights_override) if weights_override else None)
        weights = dict(weights_override) if weights_override else dict(self.champion_weights)
        wf = float(weights.get("freq", 0.5))
        counts = {}
        last_seen = {}
        for idx, d in enumerate(history):
            for n in d.primary:
                counts[n] = counts.get(n, 0) + 1
                last_seen[n] = idx
        n_hist = len(history)
        freq_rank = sorted(range(1, 40), key=lambda n: (-counts.get(n, 0), n))
        gap = {n: (n_hist - 1 - last_seen[n]) if n in last_seen else n_hist for n in range(1, 40)}
        rare_rank = sorted(range(1, 40), key=lambda n: (-gap[n], n))
        k = max(0, min(5, int(round(5 * wf))))
        picks, freq_part, rare_part = [], [], []
        for n in freq_rank:
            if len(freq_part) >= k:
                break
            if n not in picks:
                picks.append(n)
                freq_part.append(n)
        for n in rare_rank:
            if len(picks) >= 5:
                break
            if n not in picks:
                picks.append(n)
                rare_part.append(n)
        picks = sorted(picks)
        contributions = {}
        if freq_part:
            contributions["freq"] = sorted(freq_part)
        if rare_part:
            contributions["rare"] = sorted(rare_part)
        return _FakeTicket(picks, contributions, weights)


class _FakeTicket:
    def __init__(self, primary, contributions, weights):
        self.primary = primary
        self.bonus = []
        self.strategy_used = "ensemble"
        self.weights_used = dict(weights)
        self.strategy_contributions = contributions
        self.metrics = {}


def _seed_store(tmp_path, weights):
    store = WeightStore(str(tmp_path / "state"))
    store.save(WeightState(game=GAME, weights=dict(weights)))
    return store


def _setup(monkeypatch, tmp_path):
    monkeypatch.setenv("RETRO_DIR", str(tmp_path / "retro"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LEDGER_DIR", str(tmp_path / "ledger"))


def _assert_no_peeking(engine, draws, history_window=500):
    """Every history the engine saw is a contiguous past-only slice."""
    for seen in engine.seen:
        assert seen, "engine was called with an empty history"
        last = int(seen[-1][1:])
        start = max(0, last + 1 - history_window)
        assert seen == [f"d{j}" for j in range(start, last + 1)], \
            f"history is not a past-only slice ending at d{last}"


def test_promote_when_candidate_beats_champion_twice(tmp_path, monkeypatch):
    _setup(monkeypatch, tmp_path)
    draws = _biased_draws()
    champion = {"freq": 0.2, "rare": 0.8}
    engine = _BlendedEngine(champion)
    store = _seed_store(tmp_path, champion)
    result = promote_from_retro(
        GAME, draws=draws, engine=engine, store=store,
        warmup=30, max_trials=200, tail_reserve=25)
    assert result["verdict"] == "promoted", result["reasons"]
    assert result["applied"] is True
    assert result["tuning_gate"]["accepted"] is True
    assert result["tail"]["gate"]["accepted"] is True
    assert result["candidate_weights"] == result["weights"]
    assert result["weights"] != champion
    assert result["weights"]["freq"] > champion["freq"]
    state = store.load(GAME)
    assert state.weights == result["weights"]
    entry = state.history[-1]
    assert entry["source"] == "retro_backtest"
    assert entry["previous_weights"] == champion
    assert entry["promoted"] is True
    assert entry["retro_run_ids"]["baseline"] == result["baseline"]["run_id"]
    # The challenger replay really ran with the candidate weights.
    assert result["candidate_weights"] in engine.overrides
    assert None in engine.overrides  # baseline + tail champion ran on live weights
    _assert_no_peeking(engine, draws)
    # Simulated rows only; the live ledger was never created.
    assert not Path(suggestions_path(GAME)).exists()
    for row in read_simulated(GAME):
        assert row["simulated"] is True


def test_hold_when_advisory_has_no_edge(tmp_path, monkeypatch):
    _setup(monkeypatch, tmp_path)
    draws = _uniform_draws()
    champion = {"freq": 0.5, "rare": 0.5}
    engine = _BlendedEngine(champion)
    store = _seed_store(tmp_path, champion)
    before = store.load(GAME)
    result = promote_from_retro(
        GAME, draws=draws, engine=engine, store=store,
        warmup=30, max_trials=200, tail_reserve=25)
    assert result["verdict"] == "held"
    assert result["applied"] is False
    assert result["weights"] == champion
    after = store.load(GAME)
    assert after.weights == before.weights
    assert len(after.history) == len(before.history)
    _assert_no_peeking(engine, draws)


def test_hold_when_candidate_wins_tuning_but_loses_tail(tmp_path, monkeypatch):
    _setup(monkeypatch, tmp_path)
    # Biased history, uniform tail: the edge exists where tuning happens
    # and vanishes where it is verified.
    draws = _biased_draws(n=250, seed=7, unbiased_tail=25)
    champion = {"freq": 0.2, "rare": 0.8}
    engine = _BlendedEngine(champion)
    store = _seed_store(tmp_path, champion)
    result = promote_from_retro(
        GAME, draws=draws, engine=engine, store=store,
        warmup=30, max_trials=200, tail_reserve=25)
    assert result["tuning_gate"]["accepted"] is True
    assert result["tail"]["gate"]["accepted"] is False
    assert result["verdict"] == "held"
    assert result["applied"] is False
    assert store.load(GAME).weights == champion
    assert result["reasons"], "a hold must say why"


def test_dry_run_passes_gates_but_writes_nothing(tmp_path, monkeypatch):
    _setup(monkeypatch, tmp_path)
    draws = _biased_draws()
    champion = {"freq": 0.2, "rare": 0.8}
    engine = _BlendedEngine(champion)
    store = _seed_store(tmp_path, champion)
    result = promote_from_retro(
        GAME, draws=draws, engine=engine, store=store,
        warmup=30, max_trials=200, tail_reserve=25, dry_run=True)
    assert result["verdict"] == "promoted"
    assert result["applied"] is False
    assert result["dry_run"] is True
    assert store.load(GAME).weights == champion
    assert store.load(GAME).history == []


def test_hold_when_tail_too_small_to_verify(tmp_path, monkeypatch):
    _setup(monkeypatch, tmp_path)
    draws = _biased_draws(n=120, seed=7)
    champion = {"freq": 0.2, "rare": 0.8}
    engine = _BlendedEngine(champion)
    store = _seed_store(tmp_path, champion)
    result = promote_from_retro(
        GAME, draws=draws, engine=engine, store=store,
        warmup=30, max_trials=80, tail_reserve=3)
    assert result["verdict"] == "held"
    assert result["applied"] is False
    assert any("tail reserve" in r for r in result["reasons"])
    assert store.load(GAME).weights == champion


def test_paired_alignment_uses_trial_index_not_draw_id():
    """Regression: rows whose draw ids are all missing (or shared) still
    pair up trial by trial on target_index; rows without an index fall
    back to the draw id."""
    from services.retro_promote import _paired_hits

    champion = [
        {"target_index": 10, "target_draw_id": None, "hits": 1},
        {"target_index": 11, "target_draw_id": None, "hits": 0},
        {"target_index": 12, "target_draw_id": None, "hits": 2},
    ]
    challenger = [
        {"target_index": 10, "target_draw_id": None, "hits": 2},
        {"target_index": 11, "target_draw_id": None, "hits": 0},
        {"target_index": 12, "target_draw_id": None, "hits": 2},
    ]
    champ, chall, n = _paired_hits(champion, challenger)
    assert n == 3
    assert champ == [1, 0, 2]
    assert chall == [2, 0, 2]
    legacy_champ = [{"target_draw_id": "d5", "hits": 1}]
    legacy_chall = [{"target_draw_id": "d5", "hits": 3}]
    _, _, n_legacy = _paired_hits(legacy_champ, legacy_chall)
    assert n_legacy == 1


def test_weights_override_reaches_the_engine(tmp_path, monkeypatch):
    """run_retro_backtest forwards weights_override; without it the engine
    is called exactly as before (no new kwarg)."""
    from services.retro_backtest import run_retro_backtest

    _setup(monkeypatch, tmp_path)
    draws = _biased_draws(n=60, seed=7)
    engine = _BlendedEngine({"freq": 0.5, "rare": 0.5})
    run_retro_backtest(GAME, draws=draws, engine=engine, warmup=10,
                       max_trials=5, tail_reserve=5)
    assert all(o is None for o in engine.overrides)
    engine.overrides.clear()
    run_retro_backtest(GAME, draws=draws, engine=engine, warmup=10,
                       max_trials=5, tail_reserve=5,
                       weights_override={"freq": 0.9, "rare": 0.1})
    assert all(o == {"freq": 0.9, "rare": 0.1} for o in engine.overrides)


@pytest.mark.asyncio
async def test_promote_route_reports_and_rejects_bad_game(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from routes import retro as retro_routes

    _setup(monkeypatch, tmp_path)
    app = FastAPI()
    app.include_router(retro_routes.router)
    client = TestClient(app, raise_server_exceptions=False)
    canned = {"verdict": "held", "applied": False, "game": GAME, "reasons": ["test"]}
    monkeypatch.setattr(retro_routes, "promote_from_retro", lambda *a, **k: canned)
    response = client.post("/api/retro_backtest/promote",
                           json={"game": GAME, "dry_run": True})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["verdict"] == "held"
    assert body["applied"] is False
    bad = client.post("/api/retro_backtest/promote", json={"game": "not a game"})
    assert bad.status_code == 400
