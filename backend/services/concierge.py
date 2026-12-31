"""PocketProNYGames concierge brain: verbal persona, intent, timeline, inference.

Deo 2026-12-22: chat is the face / main IO of the app, the concierge
adds the function, tell the AI and watch the timeline light up, and
the concierge always infers. This module is the one place that turns
a typed or spoken line into (a) a friendly verbal reply for the
commands the app itself can run, (b) a timeline of steps that light
up in the chat, and (c) an inference that is always present — cited
evidence when there is some, honest none/no-key when there is not,
never a raw dump and never silence.
"""
import re

try:  # brain/face/nerves + clones + ADD-proof focus (standards 1,2,6,10)
    from services.pocketpro_standards import ARCHITECTURE, FOCUS, clone_name
except ImportError:  # pragma: no cover - direct module import in tests
    from pocketpro_standards import ARCHITECTURE, FOCUS, clone_name

PERSONA_NAME = "PocketPro Concierge"

# Plain-words section map: what the concierge can open in the app.
SECTIONS = {
    "chat": "Ask PocketPro",
    "goals": "Goals",
    "ingest": "Load past results",
    "train": "Teach the app",
    "tuning": "Adjust the picks",
    "predict": "Number picks",
    "roi": "How picks did",
    "games": "Games and saved results",
    "chroma": "Saved data",
    "experiments": "Past teaching runs",
}

_SECTION_WORDS = [
    ("predict", r"\b(picks?|suggestions?|numbers? for|predict\w*)\b"),
    ("roi", r"\b(how (did|do) (the )?picks|accuracy|roi|wins?|cost)\b"),
    ("ingest", r"\b(load|ingest|past results|draws?)\b"),
    ("train", r"\b(teach|train\w*|learn)\b"),
    ("tuning", r"\b(tun\w+|adjust|optimi[sz]e|settings)\b"),
    ("games", r"\b(games?|saved results)\b"),
    ("chroma", r"\b(saved data|storage|chroma\w*)\b"),
    ("experiments", r"\b(past runs|experiments?|history)\b"),
    ("goals", r"\b(goals?)\b"),
]

_GREETING = re.compile(r"^\s*(hi|hello|hey|yo|good (morning|afternoon|evening)|dee\??)\b[\s!.?]*$", re.I)
_HELP = re.compile(r"\b(what can you do|help|who are you|your name|options|menu)\b", re.I)
_WHERE = re.compile(r"\b(where am i|where are we|status|what'?s (going on|happening)|are we ready)\b", re.I)
_NEXT = re.compile(r"^\s*(next|what next|continue|go on|then what)\b[\s!.?]*$", re.I)
_THANKS = re.compile(r"\b(thanks|thank you|nice|great|cool)\b", re.I)
_OPEN = re.compile(r"\b(show|open|go to|take me|bring up|see)\b", re.I)
_PARK = re.compile(r"^\s*park(?: a thought)?[:\s]+(.+)$", re.I)
_RECALL = re.compile(r"\b(what did i park|parked thoughts?|recall)\b", re.I)
_LOST = re.compile(r"\b(i'?m lost|what was i doing)\b", re.I)
_QUESTION = re.compile(r"^\s*(how|what|why|when|where|can|could|should|do i|is|are|which)\b|\?\s*$", re.I)


def detect_intent(text):
    """Name what the person is asking the concierge to do."""
    blob = str(text or "").strip()
    if not blob:
        return "empty"
    if _GREETING.search(blob):
        return "greeting"
    if _HELP.search(blob):
        return "help"
    if _PARK.search(blob):
        return "park"
    if _RECALL.search(blob):
        return "recall"
    if _LOST.search(blob):
        return "lost"
    if _WHERE.search(blob):
        return "where_am_i"
    if _NEXT.search(blob):
        return "next"
    if _THANKS.search(blob) and len(blob.split()) <= 5:
        return "thanks"
    if _OPEN.search(blob) and not _QUESTION.search(blob):
        for section, pattern in _SECTION_WORDS:
            if re.search(pattern, blob, re.I):
                return f"open:{section}"
    return "question"


def timeline(intent, *, tool=None, sources_count=0, provider=None, fallback=False):
    """Steps that light up in the chat, in order, from real facts only."""
    clone = clone_name(intent.replace(":", " ") + " task")
    steps = [
        {"id": "heard", "label": "Heard you", "state": "done", "clone": clone},
        {"id": "understood", "label": f"Understood: {intent.replace('_', ' ').replace(':', ' ')}", "state": "done"},
    ]
    if tool:
        steps.append({"id": "worked", "label": f"Ran {tool.replace('_', ' ')} in the app", "state": "done"})
    elif intent.startswith("open:"):
        steps.append({"id": "worked", "label": f"Opened {SECTIONS.get(intent.split(':', 1)[1], 'that card')}", "state": "done"})
    elif intent in ("greeting", "help", "thanks", "where_am_i", "next", "empty", "park", "recall", "lost"):
        steps.append({"id": "worked", "label": "Answered from the app itself — no model needed", "state": "done"})
    elif sources_count:
        steps.append({"id": "worked", "label": f"Read {sources_count} saved past result{'s' if sources_count != 1 else ''}", "state": "done"})
    else:
        steps.append({"id": "worked", "label": "No saved results matched — saying so plainly", "state": "warn"})
    if provider and not fallback:
        steps.append({"id": "inferred", "label": f"Inferred with {provider}", "state": "done"})
    elif fallback:
        steps.append({"id": "inferred", "label": "Inferred from retrieved text — models unavailable, named plainly", "state": "warn"})
    else:
        steps.append({"id": "inferred", "label": "Inferred the next move", "state": "done"})
    steps.append({"id": "next", "label": "Next step is yours — tap it or just tell me", "state": "active"})
    return steps


def infer(intent, *, game=None, sources_count=0, scope=None, provider=None,
          fallback=False, tool=None, retrieval=None, uncertainty=None):
    """Always an inference: evidence cited, or honest none + next move."""
    where = scope or game or "all games"
    if tool:
        text = (f"I infer the app is now doing the work itself ({tool.replace('_', ' ')}, {where}); "
                "watch that card's progress, then ask me for picks or how picks did.")
        evidence = [f"tool:{tool}"]
    elif intent.startswith("open:"):
        section = intent.split(":", 1)[1]
        text = (f"I infer {SECTIONS.get(section, section)} is what you want in front of you, "
                "so I opened it and lit the timeline. Tell me the game, or say 'next'.")
        evidence = [f"section:{section}"]
    elif intent in ("greeting", "help", "thanks"):
        text = ("I infer you want the lay of the land first: tell me a game and a job — "
                "'show picks for Take 5', 'train Pick 3', 'how did picks do?' — and I will run it, not just talk about it.")
        evidence = ["app:workflows"]
    elif intent in ("park", "recall", "lost"):
        parked = FOCUS.recall()
        text = (f"I infer you want your place kept: {len(parked)} parked "
                f"thought{'s' if len(parked) != 1 else ''}, "
                f"{FOCUS.where_am_i()['next_step']}")
        evidence = [f"parked:{len(parked)}", "app:focus"]
    elif intent in ("where_am_i", "next"):
        text = ("I infer the clearest next move is the guided path in order: load past results, "
                "teach the app, then look at number picks and check how they did. Say 'next' and I open the step.")
        evidence = ["app:workflow-order"]
    elif sources_count:
        text = (f"I infer from {sources_count} saved past result{'s' if sources_count != 1 else ''} in {where} "
                f"(answered by {provider or 'retrieved text'}): the answer above is grounded in those draws, "
                "and pick accuracy is continuity over game history, graded against the next real draw.")
        evidence = [f"sources:{sources_count}", f"scope:{where}"]
    elif retrieval == "failed":
        text = ("I infer I could not check saved results this time, so treat the answer with care; "
                "next move is load past results, then ask me again.")
        evidence = ["retrieval:failed"]
    else:
        text = (f"I infer there is no saved evidence for that in {where} yet — honest none, not a no. "
                "Load past results for the game, or name a game, and I will answer from real draws.")
        evidence = ["sources:0", f"scope:{where}"]
    out = {
        "always_infers": True,
        "inference": text,
        "evidence": evidence,
        "provider": provider,
        "fallback": bool(fallback),
    }
    if uncertainty:
        out["uncertainty"] = uncertainty
        out["evidence"] = evidence + [f"graded:{uncertainty.get('sample_size', 0)}"]
    return out


def local_reply(intent, *, game=None, text=None):
    """Verbal persona reply for commands the app runs itself, or None.

    Returns (text, action) — action tells the frontend what to open so
    the timeline and the page light up together.
    """
    game_label = str(game).upper() if game and str(game).lower() not in ("all", "__all_games__") else "every NY game"
    if intent == "greeting":
        return (f"Hey, I'm here — {PERSONA_NAME}, the face of this app. Talk to me and I run it: "
                f"picks, teaching, tuning, how picks did, for {game_label}. What are we doing first?",
                None)
    if intent == "help":
        return ("Here's what I actually do, not just chat about: show number picks, load past results, "
                "teach the app, adjust the picks, check how picks did, and answer from real saved draws. "
                "Say it plain — 'show picks for Take 5', 'train all games', 'where am i' — typed or by voice, same hands.",
                None)
    if intent == "thanks":
        return ("Anytime. I'm right here — say 'next' and we keep moving, or name a game and a job.", None)
    if intent == "where_am_i":
        return ("You're home, talking to me — this chat is the main way in. The path is: load past results, "
                "teach the app, look at number picks, check how they did. Say 'next' and I'll open the step and light the timeline.",
                {"type": "open_section", "section": "chat"})
    if intent == "next":
        return ("Next up: number picks — ideas from real past results, odds unchanged. I opened them for you; "
                "say 'how did picks do?' after, or name another game.",
                {"type": "open_section", "section": "predict"})
    if intent.startswith("open:"):
        section = intent.split(":", 1)[1]
        return (f"Done — {SECTIONS.get(section, section)} is open and lit up below. "
                "Tell me the game or say 'next' and I'll keep driving.",
                {"type": "open_section", "section": section})
    if intent == "park":
        m = _PARK.search(str(text or ""))
        parked = FOCUS.park(m.group(1) if m else "")
        return (f"Parked. {len(parked)} thought{'s' if len(parked) != 1 else ''} "
                "kept — say 'what did i park' anytime. One next step: "
                f"{FOCUS.where_am_i()['step']}.", None)
    if intent == "recall":
        parked = FOCUS.recall()
        if not parked:
            return ("Nothing parked yet — say 'park: <thought>' and I keep it.", None)
        return ("Parked: " + "; ".join(parked) + ". One next step: "
                f"{FOCUS.where_am_i()['step']}.", None)
    if intent == "lost":
        w = FOCUS.where_am_i()
        return (f"You're on step {w['step_number']} of {w['of']}: {w['step']}. "
                f"{w['next_step']} Parked thoughts: {len(w['parked'])}.",
                {"type": "open_section", "section": "chat"})
    if intent == "empty":
        return ("I'm listening — type it or tap the mic and say it plain.", None)
    return None
