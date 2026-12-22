import React from 'react';
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import axios from 'axios';
import ExperimentsPanel from './ExperimentsPanel';

jest.mock('axios');
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const flush = () => act(async () => { await Promise.resolve(); await Promise.resolve(); });

const experiments = [
  {
    experiment_id: 'predict-take5-1234567890',
    game: 'take5',
    status: 'COMPLETED',
    type: 'prediction',
    score: 0.91,
    timestamp_iso: '2026-10-21T19:00:00Z',
    prediction: { predicted_main_numbers: [1, 2, 3, 4, 5] },
  },
  {
    experiment_id: 'train-take5-1234567891',
    game: 'take5',
    status: 'COMPLETED',
    type: 'training',
    score: 0.88,
    timestamp_iso: '2026-10-21T18:00:00Z',
  },
];

describe('ExperimentsPanel following-draw proof', () => {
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
    jest.resetAllMocks();
  });

  test('clicking a prediction experiment shows next available draw vs reality', async () => {
    axios.get.mockResolvedValue({
      data: {
        status: 'ok',
        selected_suggestion: {
          experiment_id: 'predict-take5-1234567890',
          status: 'graded',
          numbers: [1, 2, 3, 4, 5],
          actual_draw_date: '2026-10-21',
          actual_draw_session: 'evening',
          actual_numbers: [1, 2, 3, 33, 34],
          matched_numbers: [1, 2, 3],
          hits: 3,
          expected_hits_by_chance: 0.641,
        },
        bias_note: 'The ledger is the unbiased verdict.',
      },
    });
    await act(async () => { root.render(<ExperimentsPanel experiments={experiments} />); });
    expect(container.textContent).toContain('Training score (simulated)');
    expect(container.textContent).toContain('Training score is simulated — not proof');

    const rows = container.querySelectorAll('[data-testid="experiment-row"]');
    await act(async () => { rows[0].click(); });
    await flush();

    expect(axios.get).toHaveBeenCalledWith(
      expect.stringContaining('/api/experiment_accuracy'),
      expect.objectContaining({
        params: { game: 'take5', last: 3, experiment_id: 'predict-take5-1234567890' },
      }),
    );
    const detail = container.querySelector('[data-testid="experiment-proof-detail"]');
    expect(detail.textContent).toContain('Suggestion vs reality');
    expect(detail.textContent).toContain('training score (91.00%) is simulated and is not proof');
    expect(detail.textContent).toContain('Next available draw');
    expect(detail.textContent).toContain('2026-10-21 · evening');
    expect(detail.textContent).toContain('Reality — drawn');
    expect(detail.textContent).toContain('3 hits');
    expect(detail.textContent).toContain('matched 1, 2, 3');
    expect(detail.textContent).toContain('0.64 expected by chance');
    expect(detail.querySelectorAll('.insight-ball-hit').length).toBe(6);
  });

  test('clicking a teaching run says plainly there is no suggestion to prove', async () => {
    await act(async () => { root.render(<ExperimentsPanel experiments={experiments} />); });
    const rows = container.querySelectorAll('[data-testid="experiment-row"]');
    await act(async () => { rows[1].click(); });
    await flush();
    expect(axios.get).not.toHaveBeenCalled();
    const detail = container.querySelector('[data-testid="experiment-proof-detail"]');
    expect(detail.textContent).toContain('saved no suggestion');
    expect(detail.textContent).toContain('score stays simulated only');
  });

  test('pending following draw is not graded or guessed', async () => {
    axios.get.mockResolvedValue({
      data: {
        status: 'ok',
        selected_suggestion: {
          experiment_id: 'predict-take5-1234567890',
          status: 'pending',
          numbers: [1, 2, 3, 4, 5],
          expected_draw_date: '2026-10-22',
          expected_draw_session: 'midday',
        },
      },
    });
    await act(async () => { root.render(<ExperimentsPanel experiments={experiments} />); });
    const rows = container.querySelectorAll('[data-testid="experiment-row"]');
    await act(async () => { rows[0].click(); });
    await flush();
    const detail = container.querySelector('[data-testid="experiment-proof-detail"]');
    expect(detail.textContent).toContain('2026-10-22 · midday');
    expect(detail.textContent).toContain('Pending:');
    expect(detail.textContent).toContain('no reality grade yet');
  });
});
