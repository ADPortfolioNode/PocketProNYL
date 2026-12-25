# REDUCTION — the PocketPro UI process (Deo, 2026-12-25)

Named on PocketProRoot, applied to PocketProNYGames. One clean chat
interface, born not made:

1. **Chat is the screen.** The concierge conversation is the response
   screen — dialogue first, no competing hero, filmstrip, or card wall.
2. **Everything else is a subnav view of the same concierge**
   (Games: Chat · Picks · How picks did · Guide · More). Nothing is
   removed; views stay mounted so state and polling survive switching.
3. **Heavy-use items prominent:** quick-choice chips above the
   composer, a decision-choice row in the thread after each reply.
4. **Industry-standard composer:** pill textarea, Enter sends,
   Shift+Enter newline, auto-grow, Mic, Voice toggle, Send.
5. **Concierge speaks replies** where it fits: 🔊 Voice on/off,
   persisted, muting cancels mid-sentence.
6. **Options folded, not deleted:** helper/model and saved-results
   toggles live under Options; status/workflow cards live under More.
7. Typed = tapped = voice, one handler. Voice partials display only;
   the final transcript sends once.
