import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from services.concierge_actions import (
    ACTIONS, action_payload, list_actions, parse_system_action, status_event)

def test_parse_training_tuning_via_conversation():
    assert parse_system_action("train take5") == "train"
    assert parse_system_action("teach the app") == "train"
    assert parse_system_action("tune pick3") == "tune"
    assert parse_system_action("optimize suggestions") == "tune"
    assert parse_system_action("how do I train?") is None  # question never fires
    assert parse_system_action("show picks") is None

def test_registry_cards_and_status_endpoints():
    actions = {a["id"]: a for a in list_actions()}
    assert set(actions) == {"train", "tune"}
    for a in actions.values():
        assert a["card"]["title"] and a["status_endpoint"].endswith("/status")
        assert a["section"] in ("train", "tuning")

def test_action_payload_card_and_thread_event():
    p = action_payload("train", "take5", {"status": "queued"})
    assert p["type"] == "system_action" and p["running"] is True
    assert p["card"]["kind"] == "training" and p["card"]["game"] == "take5"
    assert p["thread_event"]["at"] > 0 and "started" in p["thread_event"]["label"]

def test_status_events_append_over_time():
    e1 = status_event("train", "take5", train_jobs={"take5": {"status": "running"}})
    e2 = status_event("train", "take5", train_jobs={"take5": {"status": "done"}})
    assert e1["running"] and not e1["done"]
    assert e2["done"] and not e2["running"]
    # distinct timestamped events, labels are facts at that time
    assert e1["thread_event"]["label"] != e2["thread_event"]["label"]
    t = status_event("tune", "all", tuning={"status": "idle"})
    assert t["done"] and "idle" in t["thread_event"]["label"]
