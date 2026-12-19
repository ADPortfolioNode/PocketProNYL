import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import axios from 'axios';

// eslint-disable-next-line import/first
import GoalChainPanel, { buildGoals } from './GoalChainPanel';

jest.mock('axios');
global.IS_REACT_ACT_ENVIRONMENT = true;

function renderPanel() {
  const el = document.createElement('div');
  document.body.appendChild(el);
  const root = createRoot(el);
  act(() => {
    root.render(<GoalChainPanel apiBase="" game="pick3" onOpenSection={jest.fn()} />);
  });
  return { el, root };
}

const click = (el, text) => {
  const button = [...el.querySelectorAll('button')]
    .find((b) => b.textContent.includes(text));
  if (!button) throw new Error(`button not found: ${text}`);
  act(() => { button.click(); });
};

describe('<GoalChainPanel /> goal-driven daisy chain', () => {
  afterEach(() => {
    document.body.innerHTML = '';
    jest.clearAllMocks();
  });

  it('shows plain goals Denise can read', () => {
    const { el } = renderPanel();
    expect(el.textContent).toContain('Fix my weights');
    expect(el.textContent).toContain('Check my accuracy');
    expect(el.textContent).toContain("Get today's picks");
  });

  it('chains steps, asks before changing, explains weights held', async () => {
    axios.get
      .mockResolvedValueOnce({ data: { status: 'idle' } })
      .mockResolvedValue({ data: { status: 'done', message: 'pick3 rejected baseline trial — hit counted, weights held (gain within noise)' } });
    axios.post.mockResolvedValue({ data: { tool_result: { status: 'started' } } });
    const { el } = renderPanel();
    click(el, 'Fix my weights');
    await act(async () => { await Promise.resolve(); });
    expect(el.textContent).toContain('Start tuning Pick 3?');
    click(el, 'Yes, go ahead');
    await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
    expect(axios.post).toHaveBeenCalledWith('/api/chat', expect.objectContaining({
      tool: { name: 'optimize_suggestions', params: { game: 'pick3' } },
    }), expect.anything());
    expect(el.textContent).toContain('Hit counted, weights held');
  });

  it('confirm declined changes nothing', async () => {
    axios.get.mockResolvedValue({ data: { status: 'idle' } });
    const { el } = renderPanel();
    click(el, 'Fix my weights');
    await act(async () => { await Promise.resolve(); });
    click(el, 'Not now');
    await act(async () => { await Promise.resolve(); });
    expect(axios.post).not.toHaveBeenCalled();
    expect(el.textContent).toContain('nothing was changed');
  });

  it('buildGoals chains feed ctx step to step', async () => {
    axios.get.mockResolvedValue({ data: { graded: 12, mean_hits: 0.9 } });
    const goals = buildGoals({ apiBase: '', game: 'pick3', onOpenSection: jest.fn() });
    const accuracy = goals.find((g) => g.id === 'check-accuracy');
    const ctx = {};
    const notes = [];
    for (const step of accuracy.steps) {
      // eslint-disable-next-line no-await-in-loop
      notes.push(await step.run(ctx));
    }
    expect(notes[0]).toContain('12 past picks');
    expect(notes[1]).toContain('Average hits per pick: 0.9');
  });
});
