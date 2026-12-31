"""
Chat API routes with RAG support.
"""
from io import BytesIO

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any
from config import settings
from services.lm_router import lm_router
from services.rag_service import rag_service
from services.gemini_client import LM_UNAVAILABLE_PREFIX
from services.llm_common import strip_api_keys
from services.concierge import detect_intent, infer, local_reply, timeline
from utils.chat_tools import (
    _render_tool_response,
    detect_chat_tool,
    execute_chat_tool,
    is_all_games_scope,
    resolve_tool_game,
)


router = APIRouter()


@router.get("/api/llm/status")
async def llm_status():
    """Provider-chain status: chain order, per-provider configured /
    available / model / last error, and whether retrieved text is the
    last rung. Never returns any API key value."""
    # Audit lazily so a fresh process reports live provider state, but
    # do not force a re-probe on every call (audit_connections caches).
    await lm_router.audit_connections()
    return lm_router.status()


@router.get("/api/concierge/actions")
async def concierge_actions():
    """System actions the concierge can run from conversation."""
    from services.concierge_actions import list_actions
    return {"actions": list_actions()}


class ConciergeActionRequest(BaseModel):
    game: Optional[str] = None


@router.post("/api/concierge/actions/{action_id}")
async def concierge_action_run(action_id: str, request: ConciergeActionRequest):
    """Run a system action (train/tune) — same handler as conversation."""
    from services.concierge_actions import ACTIONS, action_payload
    action = ACTIONS.get(action_id)
    if not action:
        raise HTTPException(status_code=404, detail=f"Unknown action: {action_id}")
    game = request.game or "all"
    result = await execute_chat_tool(action["tool"], {"game": game})
    return {"result": result, "action": action_payload(action_id, game, result)}


@router.get("/api/concierge/actions/{action_id}/status")
async def concierge_action_status(action_id: str, game: Optional[str] = None):
    """Live status as a timestamped thread event (append, never relabel)."""
    from services.concierge_actions import ACTIONS, status_event
    if action_id not in ACTIONS:
        raise HTTPException(status_code=404, detail=f"Unknown action: {action_id}")
    return status_event(action_id, game)


@router.get("/api/tuning_status")
async def tuning_status():
    """Return current background per-game suggestion-tuning activity."""
    from services.game_tuner import game_tuner

    return game_tuner.status()


@router.get("/api/tuning_chart")
def tuning_chart(game: Optional[str] = None):
    """Render current tuning telemetry as a matplotlib PNG for the tuning section."""
    from services.game_tuner import game_tuner
    from services.tuning_chart import render_tuning_chart

    image = BytesIO(render_tuning_chart(game_tuner.status(), game=game))
    return StreamingResponse(image, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/api/training_chart")
def training_chart(game: Optional[str] = None):
    """Render the training validation/holdout gap as a matplotlib PNG.

    Same data source as /api/tuning_chart (game_tuner.status()): accuracy
    by validation round, the kept-weights validation score vs the untouched
    holdout, the gap against the 2-point line, and the warning reason in
    words. The training panel fetches this next to the workflow chart.
    """
    from services.game_tuner import game_tuner
    from services.training_chart import render_training_chart, with_live_training_metrics
    from state.train_jobs import get_job

    game_key = str(game or "").strip().lower() or None
    status = with_live_training_metrics(
        game_tuner.status(), get_job(game_key) if game_key else {}, game_key
    )
    image = BytesIO(render_training_chart(status, game=game))
    return StreamingResponse(image, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/api/workflow_chart")
def workflow_chart(flow: str = "pipeline", game: Optional[str] = None):
    """Render one live workflow as a matplotlib PNG.

    flow is pipeline | startup | ingest | train | predict. The frontend
    refreshes the image every couple of seconds while a flow runs, so the
    picture is the live state, not a cached one. Every label comes from
    the same status stores the panels already poll; nothing is invented.
    """
    from routes.health import get_ingestion_status
    from services.workflow_chart import render_workflow_chart
    from state.ingest_state import get_manual_ingest_state
    from state.predict_jobs import get_predict_batch
    from state.train_jobs import list_jobs

    flow_key = str(flow or "pipeline").strip().lower()
    if flow_key not in {"pipeline", "startup", "ingest", "train", "predict"}:
        raise HTTPException(status_code=400, detail=f"Unknown workflow: {flow_key}")

    game_key = str(game or "").strip().lower() or None
    image = BytesIO(
        render_workflow_chart(
            flow_key,
            startup=get_ingestion_status(),
            jobs=list_jobs(),
            ingest=get_manual_ingest_state(game_key) if game_key else None,
            predict=get_predict_batch(),
            game=game_key,
        )
    )
    return StreamingResponse(image, media_type="image/png", headers={"Cache-Control": "no-store"})


class ChatRequest(BaseModel):
    text: str = ""
    # Optional: the frontend sends game: null for the all-games scope,
    # and pydantic v2 rejects an explicit null for a plain `str` field,
    # which made every default-scope chat request fail validation.
    game: Optional[str] = None
    use_rag: bool = True
    lm_provider: str = "auto"
    tool: Optional[Dict[str, Any]] = None


class ChatResponse(BaseModel):
    response: str
    sources: list = []
    context_used: bool = False
    sources_count: int = 0
    lm_provider: Optional[str] = None
    # Step-by-step RAG trace for the dynamic process display. Values are
    # real request facts (scope, retrieval outcome, provider), never
    # invented: retrieval is "done" / "skipped" / "failed", and the
    # detail string is never raw exception text.
    rag_trace: Optional[Dict[str, Any]] = None
    # Joined, key-stripped chain error (capped at 1000 chars) when every
    # LM rung failed; None when a provider (or retrieved text) answered.
    lm_error: Optional[str] = None
    tool_name: Optional[str] = None
    tool_result: Optional[Dict[str, Any]] = None
    # Concierge always infers (Deo 2026-12-22): every reply carries an
    # inference + lit timeline + optional app action to open.
    inference: Optional[Dict[str, Any]] = None
    timeline: list = []
    action: Optional[Dict[str, Any]] = None
    intent: Optional[str] = None


def _system_action_for_tool(tool_name, tool_params, tool_result):
    from services.concierge_actions import ACTIONS, action_payload
    for action_id, action in ACTIONS.items():
        if action["tool"] == tool_name:
            return action_payload(
                action_id, (tool_params or {}).get("game") or "all", tool_result)
    return {"type": "open_section", "section": "tuning"}


def _surface_lm_error(lm_response: str, chain_error: Optional[str] = None) -> str:
    """Replace the old generic apology with the surfaced chain error.

    Previously /api/chat hid every LM failure behind "I apologize, but
    I'm currently unable to connect...", which made provider failures
    undiagnosable. Now the caller sees which rungs failed and why
    (keys already stripped by the router/clients).
    """
    detail = chain_error
    if not detail and lm_response.startswith(LM_UNAVAILABLE_PREFIX):
        detail = lm_response[len(LM_UNAVAILABLE_PREFIX):].lstrip(":")
    if detail:
        return f"All language-model providers failed: {detail}"
    return lm_response


@router.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    AI chat endpoint with optional RAG context and tool calling.
    """
    try:
        intent = detect_intent(request.text)
        local = local_reply(intent, game=request.game, text=request.text)
        if local is not None and not request.tool:
            text, action = local
            uncertainty = None
            if intent in ("open:predict", "open:roi") and request.game \
                    and not is_all_games_scope(request.game):
                try:
                    import asyncio as _asyncio
                    from services.accuracy_report import build_accuracy_report
                    from utils.validation import _require_game_key
                    _report = await _asyncio.to_thread(
                        build_accuracy_report, _require_game_key(request.game), 3,
                        include_backtest=False)
                    uncertainty = _report.get("uncertainty")
                except Exception:
                    uncertainty = None  # honest absence, never invented numbers
            return ChatResponse(
                response=text, sources=[], context_used=False, sources_count=0,
                lm_provider="concierge", intent=intent, action=action,
                inference=infer(intent, game=request.game, provider="concierge",
                                uncertainty=uncertainty),
                timeline=timeline(intent),
                rag_trace={"rag_enabled": request.use_rag, "retrieval": "skipped",
                           "reason": "concierge answered from the app itself",
                           "scope": None, "sources_count": 0,
                           "provider": "concierge", "fallback": False},
            )
        tool = request.tool
        if not tool:
            inferred = detect_chat_tool(request.text)
            if inferred:
                tool = {
                    "name": inferred,
                    "params": {"game": resolve_tool_game(request.text, request.game)},
                }

        if tool:
            tool_name = tool.get("name")
            if not tool_name:
                raise HTTPException(status_code=400, detail="Tool name is required")

            tool_params = tool.get("params") or {}
            tool_result = await execute_chat_tool(tool_name, tool_params)
            response_text = _render_tool_response(tool_name, tool_result)

            return ChatResponse(
                response=response_text,
                sources=[],
                context_used=False,
                sources_count=0,
                lm_provider=None,
                tool_name=tool_name,
                tool_result=tool_result,
                intent=intent,
                inference=infer(intent, game=(tool_params or {}).get("game"), tool=tool_name),
                timeline=timeline(intent, tool=tool_name),
                action=_system_action_for_tool(tool_name, tool_params, tool_result),
                rag_trace={
                    "rag_enabled": request.use_rag,
                    "retrieval": "skipped",
                    "reason": "tool action does not use RAG retrieval",
                    "scope": None,
                    "sources_count": 0,
                    "provider": None,
                    "fallback": False,
                },
            )

        # Prepare context if RAG is enabled. Previously retrieval only
        # ran for a single selected game, so with the Dashboard default
        # (no game / all games) RAG ON silently retrieved nothing and
        # the answer was ungrounded. Now RAG ON always retrieves:
        # one game's collection when a game is selected, otherwise
        # across all game collections (the retrieval service's own
        # default for game=None).
        context_docs = []
        retrieval_status = "skipped"
        retrieval_scope = None
        if request.use_rag:
            retrieval_status = "done"
            try:
                if request.game and not is_all_games_scope(request.game):
                    from utils.validation import _require_game_key
                    game_key = _require_game_key(request.game)
                    retrieval_scope = game_key
                    context_docs = rag_service.retrieve_context(
                        query=request.text,
                        game=game_key,
                        top_k=3,
                    )
                else:
                    retrieval_scope = "all games"
                    context_docs = rag_service.retrieve_context(
                        query=request.text,
                        game=None,
                        use_all_games=True,
                        top_k=3,
                    )
            except (ValueError, Exception):
                # Invalid game key or retrieval failure — continue
                # without RAG, but report it in the trace instead of
                # silently returning an ungrounded answer.
                retrieval_status = "failed"
                context_docs = []

        # Build prompt with context if available
        if context_docs:
            context_text = "\n".join([doc.get("content", "") for doc in context_docs])
            augmented_prompt = f"Context:\n{context_text}\n\nUser Question: {request.text}"
            context_used = True
        else:
            augmented_prompt = request.text
            context_used = False

        # Get response from language model via router (fixed-order chain:
        # gemini -> groq -> ollama -> grok -> chatgpt, then retrieved text)
        selected_provider = request.lm_provider or "auto"
        lm_error = None
        try:
            result = await lm_router.generate_with_provider(
                augmented_prompt,
                preferred_provider=request.lm_provider,
            )
            selected_provider = result.get("provider", selected_provider)
            lm_response = result.get("response", "")
            lm_error = result.get("error")

            if lm_response.startswith(LM_UNAVAILABLE_PREFIX):
                # Auto mode only: the retrieved-text rung is the last
                # rung of the chain. An explicit lm_provider means that
                # provider only, so its failure is surfaced, not papered
                # over with retrieved text.
                if (request.lm_provider or "auto").strip().lower() in ("auto", ""):
                    lm_response = rag_service._build_local_fallback_response(
                        request.text, context_docs
                    )
                    selected_provider = "retrieved_text"
                else:
                    lm_response = _surface_lm_error(lm_response, lm_error)

        except Exception as e:
            lm_error = strip_api_keys(str(e), [
                k for k in (
                    settings.GEMINI_API_KEY,
                    settings.GROK_API_KEY,
                    settings.GROQ_API_KEY,
                    settings.CHAT_GPT_API_KEY,
                    settings.OPENAI_API_KEY,
                ) if k
            ])
            lm_response = _surface_lm_error("", lm_error)
            selected_provider = "fallback"

        return ChatResponse(
            response=lm_response,
            sources=context_docs,
            context_used=context_used,
            sources_count=len(context_docs),
            lm_provider=selected_provider,
            lm_error=lm_error if selected_provider in ("fallback", "retrieved_text") else None,
            tool_name=None,
            tool_result=None,
            intent=intent,
            inference=infer(intent, game=request.game, sources_count=len(context_docs),
                            scope=retrieval_scope, provider=selected_provider,
                            fallback=selected_provider == "retrieved_text",
                            retrieval=retrieval_status),
            timeline=timeline(intent, sources_count=len(context_docs),
                              provider=selected_provider,
                              fallback=selected_provider == "retrieved_text"),
            rag_trace={
                "rag_enabled": request.use_rag,
                "retrieval": retrieval_status,
                "scope": retrieval_scope,
                "sources_count": len(context_docs),
                "provider": selected_provider,
                "fallback": selected_provider == "retrieved_text",
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))