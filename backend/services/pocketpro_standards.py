"""PocketPro next-touch standards 1-11 for PocketProNYGames (Deo 2026-12-30).

One explicit home for the standards the app already lived by in pieces:
concierge brain / server body / frontend face / API nerves (1),
administrative clones with 5-character task names (2, 10), always-infers
(4, in concierge.infer), checklist gate (5), ADD-proof focus: one next
step, where-am-I, park a thought, lost/continue recovery (6), Denise
verbose + chat inspection (8, 9), optimized workflow/preflight (11).
Dynamic network/verbose start (3, 7) lives in start.sh +
scripts/network_link.sh. Counts are always derived, never hardcoded.
Combiner stays held; proof rule unchanged (suggestion vs next real draw).
"""
import re
import time

ARCHITECTURE = {
    "brain": "concierge (backend/services/concierge.py): intent, inference, timeline",
    "body": "server (backend/main.py + routes): workflows run here",
    "face": "frontend chat (ChatPanelRAG): main IO, one concierge identity",
    "nerves": "API endpoints: typed = tapped = voice, same handlers",
    "food": "information is consumed/digested; inference blends evidence",
}
DESIGN_PILLARS = (
    "ADD-proof: one obvious next step, completed collapsed, resume",
    "REDUCTION: one clean chat, rest subnav, options folded never deleted",
    "Always infers: cited evidence or honest none, never a raw dump",
    "Proof: every suggestion vs the next real draw; backtest is simulated",
    "Zero regression, dynamic counts, Denise flag = unchecked box",
)
WORKFLOW_ACTIONS = (
    "fresh main verified live first; diverged main = stop, redo fresh",
    "one repo, one batch dojo, accumulate, merge once on Deo's go",
    "targeted tests while building; full suite once on final candidate",
    "preflight before the approval card (scripts/workflow_preflight.py)",
    "Denise verbose inline; flags are unchecked boxes, fix + re-walk",
    "blobs verified on main; tracker updated; live proof is Deo's screen",
)
DENISE_VERBOSE_ACTIONS = (
    "starting state, mobile + desktop, every control clicked",
    "dynamic control/check counts from the actual walk",
    "chat inspection dialogue (standard 9) incl. park/recall/continue",
    "clone names checked: exactly 5 characters, task-derived",
    "checklist percent + unchecked boxes; HAPPY only at 100%",
)
CHAT_INSPECTION_DIALOGUE = (
    "greeting", "identity", "where am i", "what can you do",
    "park a thought + recall", "search", "follow-up fragment",
    "continue/next", "confirm", "nonsense/honest-none", "routed specialist",
)


def clone_name(task, taken=()):
    """Exactly 5 characters, derived from the task (standard 10).

    'fix search trace' -> 'SRCH1'-style: consonant skeleton of the task
    words, padded/truncated to 5; same-task clones disambiguate with a
    trailing digit inside the 5, never by growing the name.
    """
    words = re.findall(r"[A-Za-z0-9]+", str(task or "task"))
    skeleton = "".join(w[0] for w in words)
    skeleton += "".join(re.sub(r"[aeiouAEIOU]", "", w[1:]) for w in words)
    base = (skeleton.upper() + "TASKX")[:5]
    name, n = base, 1
    while name in set(taken):
        name = base[:4] + str(n)
        n += 1
    return name


class CloneTask:
    """Administrative clone: populated checklist + metadata, ID-first."""

    def __init__(self, task, checklist, taken=()):
        self.task = str(task)
        self.name = clone_name(task, taken)
        assert len(self.name) == 5
        self.checklist = [{"label": str(c), "done": False} for c in checklist]
        self.created = time.time()
        self.timeline = [{"clone": self.name, "event": "spawned",
                          "at": self.created}]

    def complete(self, label):
        for item in self.checklist:
            if item["label"] == label:
                item["done"] = True
        self.timeline.append({"clone": self.name, "event": f"done: {label}",
                              "at": time.time()})

    @property
    def percent(self):
        total = len(self.checklist)  # dynamic, never hardcoded
        done = sum(1 for i in self.checklist if i["done"])
        return round(100 * done / total) if total else 0

    @property
    def reclaimable(self):
        return bool(self.checklist) and self.percent == 100

    def report(self):
        unchecked = [i["label"] for i in self.checklist if not i["done"]]
        return {"clone": self.name, "task": self.task,
                "percent": self.percent, "unchecked": unchecked,
                "reclaimable": self.reclaimable, "timeline": self.timeline}


def checklist_gate(checked, total):
    """Standard 5: under 100% = not done, Denise not HAPPY, no reclaim."""
    percent = round(100 * checked / total) if total else 0
    return {"checked": checked, "total": total, "percent": percent,
            "done": percent == 100, "denise_happy": percent == 100,
            "reclaim": percent == 100}


class Focus:
    """ADD-proof focus (standard 6): park, where-am-I, one next step."""

    STEPS = ("Load past results", "Teach the app", "Number picks",
             "How picks did")

    def __init__(self):
        self.parked = []
        self.step_index = 0
        self.last_action = None

    def park(self, thought):
        thought = str(thought or "").strip()
        if thought:
            self.parked.append(thought)
        return list(self.parked)

    def recall(self):
        return list(self.parked)

    def where_am_i(self):
        step = self.STEPS[min(self.step_index, len(self.STEPS) - 1)]
        return {"step": step, "step_number": self.step_index + 1,
                "of": len(self.STEPS), "parked": list(self.parked),
                "last_action": self.last_action,
                "next_step": f"One next step: {step} — say 'next'."}

    def advance(self, action=None):
        self.last_action = action or self.STEPS[
            min(self.step_index, len(self.STEPS) - 1)]
        self.step_index = min(self.step_index + 1, len(self.STEPS) - 1)
        return self.where_am_i()


# Process-wide focus for the concierge park/recall/lost intents.
FOCUS = Focus()


def denise_verbose(*, starting_state, controls, checks, flags,
                   checked, total):
    """Standard 8: the verbose walk every delivery carries."""
    gate = checklist_gate(checked, total)
    lines = [
        f"Denise verbose — starting state: {starting_state}",
        f"Controls clicked: {controls}; checks: {checks} (dynamic).",
    ]
    lines += [f"FLAG (unchecked box): {f}" for f in flags]
    lines.append(f"Checklist {checked}/{total} = {gate['percent']}%; "
                 f"verdict: {'HAPPY' if gate['denise_happy'] else 'NOT HAPPY'}")
    return "\n".join(lines)
