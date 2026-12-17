import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import axios from 'axios';
import WorkingAnimation from './WorkingAnimation';

jest.mock('axios');
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let container;
let root;
beforeEach(() => {
  jest.useFakeTimers();
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});
afterEach(() => {
  act(() => root.unmount());
  container.remove();
  jest.useRealTimers();
  jest.clearAllMocks();
});

async function renderWorking() {
  await act(async () => { root.render(<WorkingAnimation />); });
}

describe('WorkingAnimation — runs when threads run, collapses when none', () => {
  test('collapsed and invisible when nothing is running', async () => {
    axios.get.mockResolvedValue({ data: { running: false, count: 0, threads: [] } });
    await renderWorking();
    expect(container.textContent).toBe('');
    expect(container.querySelector('img')).toBeNull();
  });

  test('shows plain Working on it with the matplotlib frame while running', async () => {
    axios.get.mockResolvedValue({
      data: {
        running: true, count: 1,
        threads: [{ kind: 'teach', label: 'Teaching the app (Take 5)', game: 'take5' }],
      },
    });
    await renderWorking();
    expect(container.textContent).toContain('Working on it…');
    expect(container.textContent).toContain('Teaching the app (Take 5)');
    expect(container.textContent.toLowerCase()).not.toContain('thread');
    const img = container.querySelector('img.working-animation-frame');
    expect(img).not.toBeNull();
    expect(img.getAttribute('src')).toContain('/api/threads/animation.png');
    const firstSrc = img.getAttribute('src');
    await act(async () => { jest.advanceTimersByTime(800); });
    // Frame refreshes, so the matplotlib picture animates
    expect(container.querySelector('img').getAttribute('src')).not.toBe(firstSrc);
  });

  test('collapses again when the work finishes', async () => {
    axios.get
      .mockResolvedValueOnce({
        data: { running: true, count: 1, threads: [{ kind: 'load', label: 'Loading past results', game: null }] },
      })
      .mockResolvedValue({ data: { running: false, count: 0, threads: [] } });
    await renderWorking();
    expect(container.textContent).toContain('Working on it…');
    await act(async () => { jest.advanceTimersByTime(2100); });
    expect(container.textContent).toBe('');
  });
});
