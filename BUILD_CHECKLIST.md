# PocketProNYGames Jan 1 2027 next-touch checklist

Base main `d7a9a50a` (PR #70) verified live 2027-01-01, one dojo
reconciled to main (PR #69/#70 manifests blob-verified). Deo
2027-01-01: next-touch todo one repo at a time, merge once each.
Under 100% = not done, Denise not HAPPY, no reclaim. A Denise flag
is an unchecked box, never a comment.

- [x] Audit first: WiFi nginx/compose already right, apiBase LAN gap;
  spider missing; thread events right, message timestamps missing
- [x] (1) Dynamic WiFi SBA PR #42: private-LAN origin always
  same-origin /api ignoring baked/stale API URL/backend_host,
  nginx server_name _ + no-store index.html guarded, .env* ignored
- [x] (2) Recursive spider: children can be parents, path-addressed,
  cycle+depth guard, dynamic counts, open-by-hand, no invented data,
  GET /api/spider over existing DATASET_ENDPOINTS
- [x] (3) Thread scroll over time: timestamped message appends,
  labels never change (appendThreadEvent), action thread preserved
- [x] Targeted tests zero regression (counts in delivery)
- [x] Denise walk (flags below as unchecked boxes if any)
- [ ] Single merge on Deo's go (this batch)
- [ ] Live proof on Deo's machine: Git Bash cd "/d/2024 RESET/PocketProNYL",
  git pull origin main, ./start.sh --build, network link chat + /api/spider
- [ ] Reclaim last, only at 100%
