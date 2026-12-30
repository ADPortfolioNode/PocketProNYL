"""Next-touch standards 1-11 + WiFi (Deo 2026-12-30), PocketProNYGames.

Dynamic counts only; combiner held and proof rule unchanged are
asserted as untouched, not reimplemented here.
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "backend"))

from services.concierge import detect_intent, infer, local_reply, timeline  # noqa: E402
from services.pocketpro_standards import (  # noqa: E402
    ARCHITECTURE, CHAT_INSPECTION_DIALOGUE, CloneTask, Focus,
    checklist_gate, clone_name, denise_verbose)


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_brain_body_face_nerves_explicit():
    assert set(ARCHITECTURE) >= {"brain", "body", "face", "nerves"}
    assert "concierge" in ARCHITECTURE["brain"]


def test_clone_names_exactly_five_from_task():
    for task in ("fix search trace", "merge media ui", "train all games",
                 "show picks", "x"):
        assert len(clone_name(task)) == 5, task
    assert clone_name("fix search trace") != clone_name("train all games")
    taken = {clone_name("show picks task")}
    assert clone_name("show picks task", taken) not in taken
    assert len(clone_name("show picks task", taken)) == 5


def test_clone_checklist_reclaim_only_at_100():
    clone = CloneTask("verify wifi link", ["a", "b"])
    assert len(clone.name) == 5 and not clone.reclaimable
    clone.complete("a")
    assert clone.percent == 50 and not clone.reclaimable
    clone.complete("b")
    assert clone.percent == 100 and clone.reclaimable
    assert clone.report()["unchecked"] == []


def test_checklist_gate_and_denise_verbose():
    assert checklist_gate(1, 2)["denise_happy"] is False
    assert checklist_gate(2, 2)["reclaim"] is True
    text = denise_verbose(starting_state="fresh", controls=3, checks=4,
                          flags=["a flag"], checked=1, total=2)
    assert "FLAG (unchecked box): a flag" in text and "NOT HAPPY" in text


def test_add_proof_park_recall_lost_one_next_step():
    focus = Focus()
    assert focus.park("check Take 5") == ["check Take 5"]
    where = focus.where_am_i()
    assert where["of"] == len(Focus.STEPS)
    assert where["next_step"].startswith("One next step:")
    assert detect_intent("park: call the bank") == "park"
    assert detect_intent("what did i park") == "recall"
    assert detect_intent("i'm lost") == "lost"
    text, _ = local_reply("park", text="park: remember this")
    assert "Parked" in text
    text, _ = local_reply("recall")
    assert "remember this" in text
    assert infer("park")["always_infers"] is True


def test_timeline_carries_five_char_clone():
    steps = timeline("open:predict")
    assert len(steps[0]["clone"]) == 5
    assert [s["id"] for s in steps][0] == "heard"


def test_chat_inspection_dialogue_and_preflight_present():
    assert "park a thought + recall" in CHAT_INSPECTION_DIALOGUE
    assert os.path.exists(os.path.join(ROOT, "scripts/workflow_preflight.py"))
    assert "preflight" in read("docs/BUILD_WORKFLOW.md").lower()
    assert "standards 1" in read("docs/NEXT_TOUCH.md").lower()


def test_proof_rule_and_combiner_held_untouched():
    standards = read("backend/services/pocketpro_standards.py")
    assert "next real draw" in standards
    assert "Combiner stays held" in standards
