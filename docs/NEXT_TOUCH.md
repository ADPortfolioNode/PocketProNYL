# PocketProNYGames next-touch standards 1-11 + WiFi (Deo 2026-12-30)

Audit against the PocketPro template standards, gaps fixed in this
batch only. Combiner stays held; proof rule unchanged (every
suggestion vs the next real draw, backtest simulated, no edge claim).

1. **Concierge brain architecture** — already concierge-central
   (PR #65) + REDUCTION chat face (PR #67); now explicit in
   `backend/services/pocketpro_standards.py` ARCHITECTURE
   (brain/body/face/nerves, information as food).
2. **Administrative clones** — CloneTask: populated checklist +
   metadata, ID-first report, timeline, reclaim only at 100%.
3. **Dynamic network start + WiFi** — compose ports bare (bind
   0.0.0.0), native backend binds 0.0.0.0, resolver bind-tests
   wildcard + 127.0.0.1 + ::1, busy = plain words + next port,
   holder untouched, identity-probed network link PRIMARY
   (`scripts/network_link.sh`, LAN_IP override, honest
   not-available/firewall status), local 127.0.0.1 second,
   never localhost.
4. **Always infers** — already `concierge.infer`; park/recall/lost
   intents infer too, cited or honest none.
5. **Checklist gate** — BUILD_CHECKLIST.md; flag = unchecked box,
   under 100% not done / Denise not HAPPY / no reclaim.
6. **ADD-proof** — Focus in pocketpro_standards: one next step,
   step X of Y, park a thought + recall, I'm-lost recovery, wired
   into concierge intents (typed = tapped = voice handlers).
7. **Verbose start** — start.sh banner + `[step N]` before every
   phase, failures name the step, total start time, PowerShell note.
8. **Denise verbose always** — denise_verbose() + verbose walk in
   every delivery, dynamic counts, flags as unchecked boxes.
9. **Denise chat inspection** — dialogue list in
   pocketpro_standards; walked rendered mobile + desktop in batch.
10. **Clone names 5 characters** — clone_name() task-derived,
    exactly 5, disambiguated inside the 5; timeline carries it.
11. **Optimized workflow** — docs/BUILD_WORKFLOW.md +
    scripts/workflow_preflight.py before the one approval card;
    dynamic counts, zero regression, full suite once.
