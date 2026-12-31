"""Concierge API system actions: training/tuning via conversation.

Deo 2026-12-31: concierge API system actions — training and tuning run
from conversation (typed = tapped = voice, same handlers as the cards),
the action's card renders in the thread when the action fires, and the
thread scrolls over time: status arrives as timestamped thread events
appended in order, never a snapshot whose label silently changes.

Registry is the single source: each action names its tool, card section,
status endpoint and plain label. Adding a system action = one row here;
chat, API routes and the frontend card all read the same row.
"""
from __future__ import annotations

import re
import time

ACTIONS = {
    "train": {
        "id": "train", "label": "Teach the app (training)",
        "tool": "train_models", "section": "train",
        "card": {"title": "Teach the app", "kind": "training"},
        "status_endpoint": "/api/concierge/actions/train/status",
        "pattern": r"\b(retrain|start training|train|teach)\b",
    },
    "tune": {
        "id": "tune", "label": "Adjust the picks (tuning)",
        "tool": "optimize_suggestions", "section": "tuning",
        "card": {"title": "Adjust the picks", "kind": "tuning"},
        "status_endpoint": "/api/concierge/actions/tune/status",
        "pattern": r"\b(optimi[sz]e|tune|tuning|retune|re-tune)\b",
    },
}

_QUESTION = re.compile(
    r"^\s*(how|what|why|when|where|can|could|should|do i|please explain)\b|\?\s*$",
    re.I)


def list_actions():
    return [{k: v for k, v in a.items() if k != "pattern"}
            for a in ACTIONS.values()]


def parse_system_action(text):
    """Conversation -> system action id, or None. Questions never fire."""
    blob = str(text or "").strip()
    if not blob or _QUESTION.search(blob):
        return None
    # Tuning words win over training ("tune the training" = tune).
    for action_id in ("tune", "train"):
        if re.search(ACTIONS[action_id]["pattern"], blob, re.I):
            return action_id
    return None


def thread_event(action_id, label, *, state="active", game=None, at=None):
    """One timestamped thread event. Events append; labels never rewrite."""
    return {
        "action_id": action_id,
        "label": label,
        "state": state,
        "game": game,
        "at": at if at is not None else time.time(),
    }


def action_payload(action_id, game, result=None):
    """Action object the frontend renders as a card in the thread."""
    action = ACTIONS[action_id]
    running = bool(result) and str(
        (result or {}).get("status") or "").lower() not in (
        "error", "failed", "idle", "done", "completed")
    return {
        "type": "system_action",
        "action_id": action_id,
        "label": action["label"],
        "section": action["section"],
        "game": game,
        "card": {**action["card"], "game": game, "action_id": action_id},
        "status_endpoint": action["status_endpoint"],
        "running": running,
        "thread_event": thread_event(
            action_id,
            f"{action['label']} started for {game or 'all games'}"
            if running else f"{action['label']} requested for {game or 'all games'}",
            state="active" if running else "done", game=game),
    }


def status_event(action_id, game=None, *, train_jobs=None, tuning=None):
    """Live status as a new thread event (append, don't relabel).

    train_jobs / tuning injectable for tests; defaults read the same
    stores the panels poll. Unknown/idle is said plainly.
    """
    action = ACTIONS[action_id]
    if action_id == "train":
        if train_jobs is None:
            from state.train_jobs import list_jobs
            train_jobs = list_jobs()
        jobs = train_jobs or {}
        if game and game != "all":
            jobs = {game: jobs.get(game) or {"status": "idle", "game": game}}
        states = [str(j.get("status") or "idle").lower()
                  for j in jobs.values()] or ["idle"]
        running = any(s in ("running", "queued") for s in states)
        done = all(s in ("done", "completed", "idle") for s in states)
        label = (f"Training {', '.join(sorted(set(states)))}"
                 f" ({len(jobs)} game{'s' if len(jobs) != 1 else ''})")
        detail = {"jobs": jobs}
    else:
        if tuning is None:
            from services.game_tuner import game_tuner
            tuning = game_tuner.status()
        state = str((tuning or {}).get("status") or
                    ("running" if (tuning or {}).get("running") else "idle")).lower()
        running = state in ("running", "queued", "tuning")
        done = not running
        label = f"Tuning {state}"
        detail = {"tuning_status": state}
    return {
        "action_id": action_id,
        "label": action["label"],
        "game": game,
        "running": running,
        "done": done and not running,
        "detail": detail,
        "thread_event": thread_event(
            action_id, label,
            state="active" if running else "done", game=game),
    }
