# PocketProNYGames design/build workflow — optimized (Deo 2026-12-27)

Standard 11 for every PocketPro, adopted on next touch, batch dojo,
merge once — no sweep. Adopted 2026-12-30 next-touch batch (standards 1-11 + WiFi).
Combiner stays held; proof rule unchanged. funkStudio is not PocketPro property and is
never in this queue.

## The loop (one repo, one batch, one merge)

1. **Scope lock.** Repo named and locked, repo noun in every report.
   One repo at a time; a list for Deo is not a build instruction.
2. **Fresh main first.** Verify main live (head SHA) before touching
   the dojo; dojo blobs must match main. Diverged main is the
   regression sign — stop, redo on fresh main, never snapshot-push
   over main.
3. **Design before code.** Goal first: layout/workflow shape, one
   obvious next step (ADD-proof), REDUCTION (one clean chat, rest
   subnav), concierge uses every function, typed = tapped = voice.
   Smaller batches: one mergeable outcome per batch, accumulated in
   the dojo — never piecemeal push/PR per little update.
4. **Targeted tests while building.** New + affected areas per
   change; full suite ONCE on the final candidate. Counts dynamic
   from the actual tree/data — a hardcoded expected count is a
   regression. Zero regression is the goal: nothing lands red,
   known environmental failures named plainly.
5. **Denise walk, evidence not claims.** Real app, Deo's real
   starting state, mobile + desktop, every control clicked with
   visible effect, contrast read, chat inspection (standard 9),
   clone names 5 chars (standard 10). Controls/checks counted
   dynamically from the walk; screenshots kept. Every flag is an
   unchecked checklist box, fix + re-walk shown. Denise verbose
   shared inline with every delivery (standard 8).
6. **Preflight before the approval card.** One command verifies
   everything the card will claim, so one approval is enough and a
   timed-out card costs one renewed tap, not re-verification:

   ```bash
   python scripts/workflow_preflight.py \
     --manifest <batch-manifest.txt> \
     --checklist BUILD_CHECKLIST.md --section "<batch name>" \
     --folder "/d/2024 RESET/dvoid-WhiteLabelRag/whitelabel-rag"
   ```

   It checks manifest blob SHAs against the tree, compiles every
   Python file, `bash -n` every shell script, scans batch files
   for real-looking secrets (placeholders allowed, real keys local
   `.env` only), and reads the checklist percent. READY means the
   only unchecked boxes are merge go, live proof, reclaim-last.
7. **Merge once on Deo's separate go.** Present verified work first;
   merge is its own go. Verify every file on main by blob SHA,
   update the git workflow tracker. Timed-out/declined card = stop,
   nothing pushed or merged, renewed go only.
8. **Live proof is the verdict.** Exact folder, Git Bash, one line
   at a time, printed by preflight:

   ```bash
   cd "/d/2024 RESET/dvoid-WhiteLabelRag/whitelabel-rag"
   git pull origin main
   ./start.sh --build
   ```

   Clean-room tests never prove Deo's screen. Checklist stays
   under 100%, Denise not HAPPY, dojo kept until live proof lands.
9. **Reclaim last, only at 100%.** After verified merge + live
   proof: stop dojo servers, delete the copy, report disk freed.
   Never reclaim a held stack, main, or shared venvs.

## Metrics (recorded per batch in the checklist)

| Metric | Why |
|---|---|
| Cycle time: ask → ready → merged → live proof | where time actually goes |
| Approval cards + timeouts | target: one card, zero timeouts |
| Defects found pre-merge (Denise/tests) vs live | escape rate; live finds are workflow failures |
| Full-suite counts + environmental named | zero regression, honestly |
| Checklist % + unchecked boxes | not-complete is stated, never rounded up |

## Anti-patterns (each one already bit us)

- Piecemeal PRs for little updates; sequential fix merges that read
  as one task never finishing.
- Hardcoded counts in code or tests.
- Declared inference / metadata walls instead of conversation.
- Clean-room verification claimed as Deo's screen.
- Snapshot-pushing over a diverged main.
- Sweeping a standard across repos unasked — next touch only,
  one named repo at a time.
