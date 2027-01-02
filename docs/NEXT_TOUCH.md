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

## Jan 1 2027 next-touch todo (Deo: one by one, merge once each)

Audit first, gaps only, against main `d7a9a50a` (PR #70):

1. **Dynamic WiFi (SBA PR #42 pattern)** — nginx already
   `server_name _;` + `no-store` index.html and compose bakes an
   empty API base; gap was `apiBase.js` returning a baked
   `REACT_APP_API_BASE` on a private-LAN origin. Now a private-LAN
   page origin (192.168/10/172.16-31) always uses same-origin /api
   through the nginx proxy, ignoring baked/stale API URL and any
   backend_host; `frontend/.dockerignore` excludes `.env*` so no
   local API URL can bake into the bundle. Guarded by
   `tests/test_deploy_config.py` + `apiBase.test.js`.
2. **Recursive spider** — was missing (only a nested-record comment
   in ingest). `backend/services/endpoint_spider.py` +
   `GET /api/spider?path=&depth=`: children can be parents
   (root -> game -> dataset -> rows/metadata/resource forms),
   path-addressed, cycle + depth guards, dynamic counts from
   `DATASET_ENDPOINTS` only, open-by-hand URLs, fetches nothing
   remote, invents no data.
3. **Thread scroll over time** — action thread events already
   timestamped appends with labels never changing (PR #69); gap was
   chat messages carrying no timestamp. Every message is now stamped
   at append time and rendered with its time; the append rule is the
   exported pure `appendThreadEvent` (labels never change, identical
   repeat not re-appended, input untouched).
