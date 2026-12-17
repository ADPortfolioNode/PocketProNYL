"""Thread animation: runs when threads run, collapses when none."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from routes.threads import render_frame, running_threads  # noqa: E402
from state import train_jobs  # noqa: E402


def test_no_threads_when_idle():
    train_jobs.set_job("take5", {"status": "idle"})
    assert running_threads() == []


def test_running_teach_job_is_plain_language():
    train_jobs.set_job("take5", {"status": "running"})
    try:
        threads = running_threads()
        teach = [t for t in threads if t["label"] == "Teaching the app (Take 5)"]
        assert teach and teach[0]["steps"] == ["Start", "Study past results", "Finish up"]
        assert 1 <= teach[0]["lit"] <= 3
        assert all("thread" not in t["label"].lower() for t in threads)
    finally:
        train_jobs.set_job("take5", {"status": "idle"})


def test_matplotlib_frame_animates():
    threads = [{"kind": "teach", "label": "Teaching the app (Take 5)", "game": "take5",
                    "steps": ["Start", "Study past results", "Finish up"], "lit": 2}]
    a = render_frame(threads, phase=1.0)
    b = render_frame(threads, phase=1.4)
    assert a[:4] == b"\x89PNG"
    assert a != b  # the wave actually moves
