import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import GuidedPath, { prettyGame } from './GuidedPath';

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let container;
let root;
beforeEach(() => {
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});
afterEach(() => {
  act(() => root.unmount());
  container.remove();
});

function renderGuided(props = {}) {
  const onOpenSection = props.onOpenSection || jest.fn();
  const onPickGame = props.onPickGame || jest.fn();
  act(() => {
    root.render(
      <GuidedPath
        games={props.games || ['take5', 'powerball']}
        onOpenSection={onOpenSection}
        onPickGame={onPickGame}
      />
    );
  });
  return { onOpenSection, onPickGame };
}

function tap(label) {
  const btn = [...container.querySelectorAll('button')].find((b) =>
    b.textContent.includes(label)
  );
  if (!btn) throw new Error(`No button with "${label}". Saw: ${container.textContent}`);
  act(() => { btn.click(); });
  return btn;
}

describe('GuidedPath — one question at a time', () => {
  test('starts with one plain question and big answers', () => {
    renderGuided();
    expect(container.textContent).toContain('What do you want to do?');
    expect(container.textContent).toContain('Step 1 of 2');
    expect(container.textContent).toContain('See number picks');
    const back = [...container.querySelectorAll('button')].find((b) => b.textContent.includes('Back'));
    expect(back.disabled).toBe(true);
  });

  test('picks path: question, game, ready, done, then check how picks did', () => {
    const { onOpenSection, onPickGame } = renderGuided();
    tap('See number picks');
    expect(container.textContent).toContain('Which game?');
    expect(container.textContent).toContain('Step 2 of 3');
    tap('Take 5');
    expect(container.textContent).toContain('number picks for Take 5');
    tap('Show my picks');
    expect(onPickGame).toHaveBeenCalledWith('take5');
    expect(onOpenSection).toHaveBeenCalledWith('predict');
    expect(container.textContent).toContain('What next?');
    expect(container.textContent).toContain('Done — it is open below.');
    tap('Check how picks did before');
    expect(container.textContent).toContain('how picks did for Take 5');
  });

  test('back always works and start over resets', () => {
    renderGuided();
    tap('More choices');
    expect(container.textContent).toContain('Which one?');
    tap('Back');
    expect(container.textContent).toContain('What do you want to do?');
    tap('Ask a question');
    tap('Start over');
    expect(container.textContent).toContain('What do you want to do?');
  });

  test('every workflow is reachable through More choices', () => {
    const { onOpenSection } = renderGuided({ games: [] });
    const routes = [
      ['Load past results', 'Load past results', 'ingest'],
      ['Teach the app', 'Teach the app', 'train'],
      ['Adjust the picks', 'Adjust the picks', 'tuning'],
      ['Games and saved results', 'See games', 'games'],
      ['Saved data', 'See saved data', 'chroma'],
      ['Past teaching runs', 'See past runs', 'experiments'],
    ];
    routes.forEach(([label, openLabel, section]) => {
      tap('More choices');
      tap(label);
      tap(openLabel);
      expect(onOpenSection).toHaveBeenCalledWith(section);
      tap('Do something else');
    });
  });

  test('no jargon in guided words', () => {
    renderGuided();
    tap('More choices');
    const text = container.textContent.toLowerCase();
    ['ingest', 'chroma', 'roi', 'backend', 'tuning', 'dataset'].forEach((word) => {
      expect(text).not.toContain(word);
    });
  });

  test('scales from data: a new workflow row slots in with dynamic step count', () => {
    const onOpenSection = jest.fn();
    const workflows = [
      ...require('./guidedConfig').WORKFLOWS,
      {
        id: 'brand-new', icon: 'search', askGame: true,
        label: 'Brand new thing', hint: 'Added as data only',
        section: 'brand-new-section', openLabel: 'Show the new thing',
        doneText: 'Here is the new thing for {game}.',
      },
    ];
    act(() => {
      root.render(
        <GuidedPath games={['take5']} workflows={workflows} onOpenSection={onOpenSection} onPickGame={jest.fn()} />
      );
    });
    tap('More choices');
    tap('Brand new thing');
    // start + more + game + ready = 4, counted from the data
    expect(container.textContent).toContain('Step 3 of 4');
    tap('Take 5');
    expect(container.textContent).toContain('Step 4 of 4');
    tap('Show the new thing');
    expect(onOpenSection).toHaveBeenCalledWith('brand-new-section');
  });

  test('topic cards: only cards that apply surface, in context', () => {
    const { onOpenSection } = renderGuided();
    // No topic yet — no applicable cards to sort through
    expect(container.textContent).not.toContain('Cards that fit this');
    tap('See number picks');
    const row = container.querySelector('.guided-applicable');
    expect(row).not.toBeNull();
    expect(row.textContent).toContain('See number picks');
    expect(row.textContent).toContain('Check how picks did');
    expect(row.textContent).toContain('Games and saved results');
    expect(row.textContent).not.toContain('Teach the app');
    expect(row.textContent).not.toContain('Past teaching runs');
    // Tapping an applicable card opens that section directly
    const checkBtn = [...row.querySelectorAll('button')]
      .find((b) => b.textContent.includes('Check how picks did'));
    act(() => { checkBtn.click(); });
    expect(onOpenSection).toHaveBeenCalledWith('roi');
  });

  test('teaching topic shows teach + past runs, nothing irrelevant', () => {
    renderGuided();
    tap('More choices');
    tap('Teach the app');
    const row = container.querySelector('.guided-applicable');
    expect(row.textContent).toContain('Teach the app');
    expect(row.textContent).toContain('Past teaching runs');
    expect(row.textContent).toContain('Load past results');
    expect(row.textContent).not.toContain('See number picks');
    expect(row.textContent).not.toContain('Saved data');
  });

  test('conversation never ends: What next loops across topics and games', () => {
    const { onOpenSection, onPickGame } = renderGuided();
    tap('See number picks');
    tap('Take 5');
    tap('Show my picks');
    // Done is not an ending — plain follow-ups, big answers
    expect(container.textContent).toContain('What next?');
    expect(container.textContent).toContain('Keep going');
    expect(container.textContent).toContain('Another game');
    expect(container.textContent).toContain('Ask a question');
    expect(container.textContent).toContain('Do something else');
    // Another game: same workflow, back to Which game?
    tap('Another game');
    expect(container.textContent).toContain('Which game?');
    tap('Powerball');
    tap('Show my picks');
    expect(onPickGame).toHaveBeenCalledWith('powerball');
    expect(container.textContent).toContain('What next?');
    // Next topic: check how picks did, game carried over
    tap('Check how picks did before');
    expect(container.textContent).toContain('how picks did for Powerball');
    tap('Show how picks did');
    expect(onOpenSection).toHaveBeenCalledWith('roi');
    expect(container.textContent).toContain('What next?');
    // Ask something else, then loop again from there
    tap('Ask a question');
    tap('Ask my question');
    expect(onOpenSection).toHaveBeenCalledWith('chat');
    expect(container.textContent).toContain('What next?');
    expect(container.textContent).toContain('Do something else');
    tap('Do something else');
    expect(container.textContent).toContain('What do you want to do?');
  });

  test('topic cards fade: old topic leaves, new topic fades in', () => {
    jest.useFakeTimers();
    try {
      renderGuided();
      tap('See number picks');
      expect(container.querySelector('.guided-applicable-leaving')).toBeNull();
      tap('Take 5');
      tap('Show my picks');
      tap('Ask a question');
      // Ask topic cards are current; picks-topic cards are fading out
      const current = container.querySelector('.guided-applicable:not(.guided-applicable-leaving)');
      expect(current.textContent).toContain('Ask a question');
      const leaving = container.querySelector('.guided-applicable-leaving');
      expect(leaving).not.toBeNull();
      expect(leaving.getAttribute('aria-hidden')).toBe('true');
      expect(leaving.querySelectorAll('button').length).toBe(0);
      // Screen fades on each question change (keyed screen wrapper)
      expect(container.querySelector('.guided-screen')).not.toBeNull();
      act(() => { jest.advanceTimersByTime(400); });
      expect(container.querySelector('.guided-applicable-leaving')).toBeNull();
    } finally {
      jest.useRealTimers();
    }
  });

  test('prettyGame names games in plain words', () => {
    expect(prettyGame('take5')).toBe('Take 5');
    expect(prettyGame('megamillions')).toBe('Mega Millions');
    expect(prettyGame('__all_games__')).toBe('All games');
    expect(prettyGame(null)).toBe('All games');
  });
});
