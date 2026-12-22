"""Concierge central: chat is the face, timeline lights, always infers."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from services.concierge import detect_intent, infer, local_reply, timeline  # noqa: E402


def test_greeting_help_where_next_are_verbal_and_local():
    for text, intent in [("hi", "greeting"), ("what can you do?", "help"),
                         ("where am i", "where_am_i"), ("next", "next"),
                         ("thanks", "thanks")]:
        assert detect_intent(text) == intent
        reply = local_reply(intent)
        assert reply and len(reply[0]) > 30  # verbal persona, never silence


def test_open_commands_carry_app_action():
    assert detect_intent("show picks for Take 5") == "open:predict"
    text, action = local_reply("open:predict")
    assert action == {"type": "open_section", "section": "predict"}
    assert "open" in text


def test_questions_stay_questions_for_rag_llm():
    assert detect_intent("What's hot in Take 5 lately?") == "question"
    assert local_reply("question") is None


def test_timeline_lights_in_order():
    steps = timeline("open:predict")
    assert [s["id"] for s in steps] == ["heard", "understood", "worked", "inferred", "next"]
    assert steps[-1]["state"] == "active"
    assert all(s["state"] in ("done", "warn", "active") for s in steps)


def test_inference_always_present_evidence_or_honest_none():
    grounded = infer("question", sources_count=3, scope="take5", provider="gemini")
    assert grounded["always_infers"] and "3 saved" in grounded["inference"]
    none = infer("question", sources_count=0, scope="take5")
    assert none["always_infers"] and "honest none" in none["inference"]
    failed = infer("question", retrieval="failed")
    assert "could not check" in failed["inference"]


def test_chat_route_local_reply_never_silence():
    # Route-level: greeting answered by concierge itself, with timeline.
    import asyncio
    from routes.chat import ChatRequest, chat

    result = asyncio.run(chat(ChatRequest(text="hi")))
    assert result.lm_provider == "concierge"
    assert result.inference["always_infers"] is True
    assert [s["id"] for s in result.timeline][0] == "heard"
    opened = asyncio.run(chat(ChatRequest(text="show picks")))
    assert opened.action["section"] == "predict"
