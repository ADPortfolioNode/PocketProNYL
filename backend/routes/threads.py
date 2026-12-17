"""Live "working on it" animation for current background threads.

Deo 2026-12-17: matplotlib animations of current threads — run
when threads run, collapse when no threads.

The backend already tracks real background work in three places:
teaching jobs (state.train_jobs), loading past results
(state.ingest_state), and pick-checking jobs (routes.chain).
This module gathers whichever of those are actually running and
renders one matplotlib frame of them. The frontend polls the
status, shows the frame (refreshing it, so it animates) only
while something runs, and collapses to nothing when idle —
no empty box, no clutter. Labels are plain words.
"""

import io
import math
import time

from fastapi import APIRouter, Response

router = APIRouter()

GAME_NAMES = {
    "take5": "Take 5", "pick3": "Pick 3", "pick10": "Pick 10",
    "numbers": "Numbers", "win4": "Win 4", "powerball": "Powerball",
    "megamillions": "Mega Millions", "cash4life": "Cash4Life",
    "quickdraw": "Quick Draw", "nylotto": "NY Lotto",
    "millionaireforlife": "Millionaire for Life",
}

RUNNING = {"running", "queued", "ingesting", "active", "loading", "training"}

# Plain steps each kind of work branches into on the timeline.
STEPS = {
    "teach": ["Start", "Study past results", "Finish up"],
    "load": ["Start", "Bring in numbers", "Save them"],
    "check": ["Start", "Compare picks", "Show the record"],
}


def _with_steps(thread, progress=None):
    steps = STEPS.get(thread["kind"], ["Start", "Working", "Done"])
    if progress is None:
        lit = 2  # started and in the middle step; honest when unknown
    else:
        lit = 1 + min(len(steps) - 1, int(max(0.0, min(100.0, progress)) / 100.0 * len(steps)))
    return {**thread, "steps": steps, "lit": lit,
            "progress": None if progress is None else round(float(progress), 1)}


def _game_label(game):
    if not game:
        return ""
    return GAME_NAMES.get(str(game).lower(), str(game))


def running_threads():
    """Plain-language list of background work running right now."""
    threads = []

    try:
        from state.train_jobs import list_jobs
        for game, job in sorted((list_jobs() or {}).items()):
            if str((job or {}).get("status") or "").lower() in RUNNING:
                label = _game_label(game)
                threads.append(_with_steps({
                    "kind": "teach",
                    "label": f"Teaching the app{f' ({label})' if label else ''}",
                    "game": game,
                }, (job or {}).get("progress")))
    except Exception:
        pass

    try:
        from state.ingest_state import startup_state, manual_ingest_state
        status = str((startup_state or {}).get("status") or "").lower()
        if status in RUNNING:
            label = _game_label((startup_state or {}).get("current_game"))
            total = float((startup_state or {}).get("total") or 0)
            done = float((startup_state or {}).get("progress") or 0)
            threads.append(_with_steps({
                "kind": "load",
                "label": f"Loading past results{f' ({label})' if label else ''}",
                "game": (startup_state or {}).get("current_game"),
            }, (100.0 * done / total) if total else None))
        for game, job in sorted((manual_ingest_state or {}).items()):
            if isinstance(job, dict) and str(job.get("status") or "").lower() in RUNNING:
                label = _game_label(game)
                threads.append(_with_steps({
                    "kind": "load",
                    "label": f"Loading past results{f' ({label})' if label else ''}",
                    "game": game,
                }, job.get("progress") if isinstance(job, dict) else None))
    except Exception:
        pass

    try:
        from routes.chain import _JOBS, _LOCK
        with _LOCK:
            jobs = {g: dict(j) for g, j in (_JOBS or {}).items()}
        for game, job in sorted(jobs.items()):
            if str((job or {}).get("status") or "").lower() in RUNNING:
                label = _game_label(game)
                threads.append(_with_steps({
                    "kind": "check",
                    "label": f"Checking how picks did{f' ({label})' if label else ''}",
                    "game": game,
                }))
    except Exception:
        pass

    return threads


def render_frame(threads, phase=None):
    """One matplotlib frame: the concierge timeline, branching.

    A main line (the concierge, always there while work runs) with
    a moving dot; each running task branches off it into its plain
    steps, step nodes light up as they complete, and the branch
    curves back to rejoin the main line — when the task finishes it
    leaves the list and the branch is gone. No threads, no frame:
    the frontend collapses the whole thing.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if phase is None:
        phase = time.time()
    n = max(1, len(threads))
    fig, ax = plt.subplots(figsize=(5.6, 0.95 * n + 0.75), dpi=110)
    fig.patch.set_alpha(0)
    ax.set_axis_off()
    main_y = n - 0.15
    xs = [i / 80.0 for i in range(81)]
    # Concierge main line with a travelling dot.
    ax.plot(xs, [main_y] * len(xs), linewidth=4, solid_capstyle="round",
            color="#fbbf24", alpha=0.9)
    dot_x = (phase * 0.22) % 1.0
    ax.scatter([dot_x], [main_y], s=110, color="#fbbf24", zorder=6)
    ax.text(0.0, main_y + 0.16, "Your concierge", fontsize=10.5,
            fontweight="bold", color="#fde68a", va="bottom")
    for row, thread in enumerate(threads):
        branch_y = main_y - 0.85 - row * 0.95
        steps = thread.get("steps") or ["Start", "Working", "Done"]
        lit = int(thread.get("lit") or 1)
        # Branch curve: leaves the main line, runs level, rejoins it.
        bx, by = [], []
        for i in range(81):
            x = i / 80.0
            dip = math.sin(math.pi * min(1.0, max(0.0, x))) ** 0.7
            bx.append(x)
            by.append(main_y + (branch_y - main_y) * dip)
        ax.plot(bx, by, linewidth=3.5, solid_capstyle="round", color="#38bdf8")
        # Moving pulse along the branch.
        px = (phase * 0.3 + row * 0.27) % 1.0
        py = main_y + (branch_y - main_y) * (math.sin(math.pi * px) ** 0.7)
        ax.scatter([px], [py], s=70, color="#e0f2fe", zorder=6)
        ax.text(0.0, branch_y + 0.40, thread["label"], fontsize=10.5,
                fontweight="bold", color="#e2e8f0", va="bottom")
        # Step nodes along the branch: lit = done/current, dim = next.
        for i, step in enumerate(steps):
            sx = 0.14 + 0.72 * (i / max(1, len(steps) - 1))
            sy = main_y + (branch_y - main_y) * (math.sin(math.pi * sx) ** 0.7)
            done = i < lit
            current = i == lit - 1
            ax.scatter([sx], [sy], s=210 if current else 150,
                       color="#fbbf24" if done else "#334155",
                       edgecolors="#38bdf8", linewidths=1.6, zorder=5)
            ax.text(sx, sy - 0.17, step, fontsize=8.2, ha="center", va="top",
                    color="#fde68a" if done else "#94a3b8",
                    fontweight="bold" if current else "normal")
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(main_y - 0.85 - (n - 1) * 0.95 - 0.55, main_y + 0.55)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=True, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


@router.get("/api/threads/status")
async def threads_status():
    threads = running_threads()
    return {"running": bool(threads), "count": len(threads), "threads": threads}


@router.get("/api/threads/animation.png")
async def threads_animation():
    threads = running_threads()
    if not threads:
        return Response(status_code=204)
    return Response(
        content=render_frame(threads),
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )
