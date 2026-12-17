/**
 * Guided mode config — data, not screens (Deo 2026-12-17).
 *
 * The one-question-at-a-time path is defined here as data so it
 * scales: a new game, workflow, or question slots in by adding a
 * row below — no new screen, no hardcoded counts. Step totals are
 * counted from the path a person actually takes through this data.
 *
 * Shape:
 *   WORKFLOWS: every workflow the guide can open.
 *     id        — stable key
 *     icon      — SimpleIcon name
 *     label     — plain words, what the big button says
 *     hint      — one plain line under the label
 *     section   — card key to open at the end
 *     openLabel — plain words on the final "show me" button
 *     doneText  — plain explanation; {game} is filled in when asked
 *     askGame   — true when the guide asks "Which game?" first
 *     primary   — true when shown on the first question
 *     next      — optional follow-up workflow id offered when done
 *     related   — workflow ids whose cards apply to this topic;
 *                 the guide surfaces only those cards in context
 *   GAME_NAMES: plain display name per game key. Games not listed
 *     still work — their key is shown as-is.
 */

export const GAME_NAMES = {
  take5: 'Take 5',
  pick3: 'Pick 3',
  pick10: 'Pick 10',
  numbers: 'Numbers',
  win4: 'Win 4',
  powerball: 'Powerball',
  megamillions: 'Mega Millions',
  cash4life: 'Cash4Life',
  quickdraw: 'Quick Draw',
  nylotto: 'NY Lotto',
  millionaireforlife: 'Millionaire for Life',
};

export const ALL_GAMES_VALUE = '__all_games__';

export const WORKFLOWS = [
  {
    id: 'picks', related: ['check', 'games'], icon: 'ticket', primary: true, askGame: true, next: 'check',
    label: 'See number picks', hint: 'Ideas for the next draw',
    section: 'predict', openLabel: 'Show my picks',
    doneText: 'Here are number picks for {game}. They are ideas to look at — no pick can change the odds of a draw.',
    nextLabel: 'Check how picks did before',
  },
  {
    id: 'ask', related: ['picks', 'check'], icon: 'chat', primary: true,
    label: 'Ask a question', hint: 'Type it in plain words',
    section: 'chat', openLabel: 'Ask my question',
    doneText: 'Type your question in plain words and tap Send. The answer uses real past results.',
  },
  {
    id: 'check', related: ['picks', 'runs'], icon: 'check', primary: true, askGame: true, next: 'picks',
    label: 'Check how picks did', hint: 'Real wins and real cost',
    section: 'roi', openLabel: 'Show how picks did',
    doneText: 'Here is how picks did for {game} — real wins, real cost, plain odds.',
    nextLabel: 'See new number picks',
  },
  {
    id: 'load', related: ['teach', 'games'], icon: 'book',
    label: 'Load past results', hint: 'Bring in the real winning numbers',
    section: 'ingest', openLabel: 'Load past results',
    doneText: 'Pick a game, tap Load game data, and wait for Done. Then teach the app next.',
  },
  {
    id: 'teach', related: ['runs', 'load'], icon: 'chart',
    label: 'Teach the app', hint: 'The app studies past results',
    section: 'train', openLabel: 'Teach the app',
    doneText: 'Tap Teach and let the app study the past results. When it says Done, look at the number picks.',
  },
  {
    id: 'adjust', related: ['picks', 'check'], icon: 'sliders',
    label: 'Adjust the picks', hint: 'Try settings, keep what works',
    section: 'tuning', openLabel: 'Adjust the picks',
    doneText: 'Try a setting, see if the picks get better, and keep what works best.',
  },
  {
    id: 'games', related: ['load', 'saved'], icon: 'list',
    label: 'Games and saved results', hint: 'What is saved for each game',
    section: 'games', openLabel: 'See games',
    doneText: 'Find your game and see how many past results are saved. Nothing to do here — this is for looking.',
  },
  {
    id: 'saved', related: ['games', 'load'], icon: 'folder',
    label: 'Saved data', hint: 'Where past results are stored',
    section: 'chroma', openLabel: 'See saved data',
    doneText: 'This shows where past results are stored. If a game is empty, load its results first.',
  },
  {
    id: 'runs', related: ['teach', 'check'], icon: 'clipboard',
    label: 'Past teaching runs', hint: 'What was tried before',
    section: 'experiments', openLabel: 'See past runs',
    doneText: 'These are past teaching runs, newest at the top. Nothing to do here — this is the record.',
  },
];

export const QUESTIONS = {
  start: 'What do you want to do?',
  more: 'Which one?',
  game: 'Which game?',
  ready: 'Ready?',
  done: 'Done — it is open below.',
  whatNext: 'What next?',
};

/**
 * Follow-up answers after a workflow opens, built from the data so
 * the conversation never ends: the workflow's own next step, the
 * same thing for another game (when a game was asked), asking a
 * question, and starting over. Kinds: 'next' | 'another-game' |
 * 'ask' | 'start-over'. A new workflow joins the loop just by
 * naming its `next` — no screen changes, no hardcoded list.
 */
export function followUps(workflow, workflows = WORKFLOWS) {
  if (!workflow) return [{ kind: 'start-over' }];
  const out = [];
  const next = workflow.next ? workflowById(workflow.next, workflows) : null;
  if (next) out.push({ kind: 'next', workflow: next, label: workflow.nextLabel || next.label });
  if (workflow.askGame) {
    out.push({ kind: 'another-game', label: 'Another game', hint: 'Same thing, different game' });
  }
  const ask = workflowById('ask', workflows);
  if (ask && workflow.id !== ask.id) {
    out.push({ kind: 'ask', workflow: ask, label: ask.label, hint: ask.hint });
  }
  out.push({ kind: 'start-over', label: 'Do something else' });
  return out;
}

export function workflowById(id, workflows = WORKFLOWS) {
  return workflows.find((w) => w.id === id) || null;
}

export function prettyGame(game, names = GAME_NAMES) {
  if (!game || game === ALL_GAMES_VALUE) return 'All games';
  return names[String(game).toLowerCase()] || String(game);
}

/**
 * Questions on the path to a workflow, counted from the data:
 * start question (+ more-choices question when not primary)
 * (+ game question when askGame) + ready question.
 */
export function pathLength(workflow) {
  if (!workflow) return 1;
  return 1 + (workflow.primary ? 0 : 1) + (workflow.askGame ? 1 : 0) + 1;
}

/**
 * Cards that apply to a topic, from the data: the workflow itself
 * plus its related workflows, in order, no duplicates. A new
 * workflow joins a topic by naming it in `related` — scalable,
 * no screen changes. Unknown ids are dropped, never shown.
 */
export function applicableCards(workflow, workflows = WORKFLOWS) {
  if (!workflow) return [];
  const ids = [workflow.id, ...(workflow.related || [])];
  const seen = new Set();
  return ids
    .filter((id) => !seen.has(id) && seen.add(id))
    .map((id) => workflowById(id, workflows))
    .filter(Boolean);
}
