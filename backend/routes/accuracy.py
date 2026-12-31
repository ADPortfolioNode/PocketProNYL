"""Real-world accuracy routes: grade served suggestions against real draws."""

import asyncio

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from services.accuracy_history import build_accuracy_history
from services.accuracy_report import build_accuracy_report, build_all_games_accuracy
from services.accuracy_overview import build_accuracy_overview
from services.ground_truth_table import build_ground_truth_table
from services.suggestion_ledger import suggestion_ledger
from utils.validation import _require_game_key

router = APIRouter()


class ReweightRequest(BaseModel):
    game: str


class ContinuityRequest(BaseModel):
    game: str
    history: list[list[int]] = []


class DrillRequest(BaseModel):
    game: str
    history: list[list[int]] = []
    max_rounds: int = 20


class HeisenbergRequest(BaseModel):
    game: str
    pairs: list[dict] = []


@router.post("/api/continuity_cnn")
async def continuity_cnn_route(request: ContinuityRequest):
    """CNN-simulated pick continuity over game history.

    Accuracy goal: continuity over the game's history, reward-tuned by
    walk-forward simulation. Proof stays the next real draw.
    """
    from prediction.config.loader import game_rules_from_config
    from services.continuity_cnn import continuity_cnn

    try:
        game_key = _require_game_key(request.game)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    rules = game_rules_from_config(game_key)
    # Previous game history is ground truth; experiments are previous
    # attempts. Caller history overrides only when explicitly supplied.
    inputs = await asyncio.to_thread(_ground_truth_inputs, game_key)
    history = request.history or inputs["history"]
    result = await asyncio.to_thread(
        continuity_cnn, history,
        rules.primary_min, rules.primary_max, rules.primary_count,
        attempts=inputs["attempts"])
    return {"game": game_key,
            "inputs": {**inputs["provenance"],
                       "history_source": "caller" if request.history
                       else "ground_truth"},
            **result}


def _ground_truth_inputs(game_key):
    from services.ground_truth_inputs import load_ground_truth_inputs
    return load_ground_truth_inputs(game_key)


@router.post("/api/cnn_drill")
async def cnn_drill_route(request: DrillRequest):
    """Drill CNN weights/balances by recursive retrodiction.

    Pattern formulae (decade/parity continuity) + kernel weights +
    per-number balances drilled on train retrodiction trials until
    validation retrodiction accuracy increases; untouched outer
    holdout walk-forward is the transfer measure. Proof: next draw.
    """
    from prediction.config.loader import game_rules_from_config
    from services.continuity_cnn import drill_cnn

    try:
        game_key = _require_game_key(request.game)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    rules = game_rules_from_config(game_key)
    inputs = await asyncio.to_thread(_ground_truth_inputs, game_key)
    history = request.history or inputs["history"]
    result = await asyncio.to_thread(
        drill_cnn, history,
        rules.primary_min, rules.primary_max, rules.primary_count,
        max_rounds=request.max_rounds)
    return {"game": game_key,
            "inputs": {**inputs["provenance"],
                       "history_source": "caller" if request.history
                       else "ground_truth"},
            **result}


@router.post("/api/heisenberg")
async def heisenberg_route(request: HeisenbergRequest):
    """Heisenberg uncertainty narrowing.

    Past suggestions = previous attempts (ledger + experiments graded
    against their target real draw); momentum from previous game
    history ground truth. Caller pairs override only when supplied.
    Proof stays the next real draw.
    """
    from prediction.config.loader import game_rules_from_config
    from services.heisenberg import heisenberg

    try:
        game_key = _require_game_key(request.game)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    rules = game_rules_from_config(game_key)
    inputs = await asyncio.to_thread(_ground_truth_inputs, game_key)
    pairs = request.pairs or inputs["attempts"]
    result = await asyncio.to_thread(
        heisenberg, pairs,
        rules.primary_min, rules.primary_max, rules.primary_count,
        history=inputs["history"])
    return {"game": game_key,
            "inputs": {**inputs["provenance"],
                       "pairs_source": "caller" if request.pairs
                       else "ground_truth_attempts"},
            **result}


@router.get("/api/accuracy_report")
async def accuracy_report(
    game: str = Query(..., description="Game key, e.g. take5"),
    last: int = Query(3, ge=1, le=50, description="How many of the most recent served suggestions to show"),
):
    """Per-suggestion hits vs chance, prize tier, exact p-values, pooled results, backtest gap."""
    try:
        game_key = _require_game_key(game)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    try:
        return await asyncio.to_thread(build_accuracy_report, game_key, last)
    except Exception as exc:
        return {"status": "error", "game": game_key, "message": str(exc)}


@router.get("/api/accuracy_overview")
async def accuracy_overview():
    """All games at once: graded counts, verdicts, reweight readiness.

    Read-only. Grades every game's ledger (ingested draws + verified
    fallback) and reports which games have reached the 30-unique-graded
    threshold for a reweight proposal. Quick Draw is excluded (draws
    every 4 minutes cannot be pinned by date).
    """
    try:
        return await asyncio.to_thread(build_accuracy_overview)
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


@router.get("/api/accuracy_history")
async def accuracy_history(
    game: str = Query(...),
    period: str = Query("monthly"),
):
    """Accuracy tracked over time, bucketed by suggestion_date.

    Ledger and experiments are separate series (the same pick exists
    in both — never add them together). Read-only; the history is
    computed from the persistent suggestion records, so it accumulates
    as new suggestions are served and graded.
    """
    if period not in ("monthly", "weekly"):
        raise HTTPException(status_code=400, detail="period must be 'monthly' or 'weekly'")
    try:
        game_key = _require_game_key(game)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    try:
        return await asyncio.to_thread(build_accuracy_history, game_key, period)
    except Exception as exc:
        return {"status": "error", "game": game_key, "message": str(exc)}


@router.get("/api/accuracy_all_games")
async def accuracy_all_games():
    """Process all games at once: which games are Real, which Simulated, why.

    Read-only. Every game (except Quick Draw) is graded from its
    merged suggestion history — ledger + experiments — against its
    game record (ingested draws + verified official fallback). A game
    with no suggestions stays Simulated with a plain reason; that is
    absence of history, not a grading failure.
    """
    try:
        return await asyncio.to_thread(build_all_games_accuracy)
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


@router.get("/api/ground_truth_table")
async def ground_truth_table(
    game: str | None = Query(None, description="Optional game key; omit for every game"),
    include_simulated: bool = Query(True, description="Include retro-test rows, labelled simulated"),
    limit: int = Query(1000, ge=1, le=5000, description="Maximum rows to return"),
):
    """Single cross-reference table: every suggestion vs its real target draw.

    Each row names the suggestion date, the next draw after it (its
    target), the real draw record for that target when present, and the
    grade against that record. Served suggestions and experiments are
    real evidence; retro-test rows are included only as simulated
    evidence and never count toward the real totals.
    """
    game_key = None
    if game:
        try:
            game_key = _require_game_key(game)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    try:
        return await asyncio.to_thread(
            build_ground_truth_table,
            game_key,
            include_simulated=include_simulated,
            limit=limit,
        )
    except Exception as exc:
        return {"status": "error", "game": game_key, "message": str(exc)}


@router.get("/api/suggestion_ledger")
async def suggestion_ledger_entries(
    game: str = Query(...),
    limit: int = Query(25, ge=1, le=500),
):
    """Raw ledger entries for one game (newest first). The ledger is append-only."""
    try:
        game_key = _require_game_key(game)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    entries = await asyncio.to_thread(suggestion_ledger.read_suggestions, game_key)
    entries.sort(key=lambda e: float(e.get("served_at_epoch") or 0), reverse=True)
    return {"status": "ok", "game": game_key, "total": len(entries), "entries": entries[:limit]}


def _graded_for_reweight(game_key: str):
    """Reweight evidence from the canonical ground-truth table.

    Ledger rows only: the ledger is the unbiased archive, and strategy
    credit must not learn from the top-accuracy-kept experiment file.
    Same table the report reads — no separate grading path.
    """
    from services.ground_truth_table import canonical_game_rows, table_row_to_graded

    canonical = canonical_game_rows(game_key)
    return [table_row_to_graded(row) for row in canonical["rows"]
            if row.get("source_type") == "ledger"]


@router.get("/api/reweight_proposal")
async def reweight_proposal(game: str = Query(...)):
    """Read-only graded-reweight proposal: candidate weights or a hold verdict.

    Nothing is changed. The proposal states its evidence (unique graded
    tickets, per-strategy lifts and p-values) and its reasons for holding.
    """
    try:
        game_key = _require_game_key(game)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    try:
        from prediction.state.weight_store import WeightStore
        from services.graded_reweight import propose_reweight

        graded = await asyncio.to_thread(_graded_for_reweight, game_key)
        state = await asyncio.to_thread(WeightStore().load, game_key)
        proposal = propose_reweight(game_key, graded, state.weights)
        return {"status": "ok", **proposal}
    except Exception as exc:
        return {"status": "error", "game": game_key, "message": str(exc)}


@router.post("/api/graded_reweight")
async def graded_reweight(request: ReweightRequest):
    """Apply a graded-reweight move only when every gate passes.

    Gates live in services.graded_reweight: 30 unique graded tickets, a
    significant material per-strategy lift, a capped shrinkage blend, and a
    recorded history entry with the previous weights. When any gate fails
    the weights are left untouched and the hold reasons are returned.
    """
    try:
        game_key = _require_game_key(request.game)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    try:
        from services.graded_reweight import apply_reweight

        graded = await asyncio.to_thread(_graded_for_reweight, game_key)
        result = await asyncio.to_thread(apply_reweight, game_key, graded)
        return {"status": "ok", **result}
    except Exception as exc:
        return {"status": "error", "game": game_key, "message": str(exc)}
