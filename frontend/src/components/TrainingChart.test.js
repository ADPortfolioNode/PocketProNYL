import React, { act } from 'react';
import { createRoot } from 'react-dom/client';

// eslint-disable-next-line import/first
import TrainingChart from './TrainingChart';

global.IS_REACT_ACT_ENVIRONMENT = true;

function renderChart(props) {
  const el = document.createElement('div');
  document.body.appendChild(el);
  const root = createRoot(el);
  act(() => {
    root.render(<TrainingChart game="take5" {...props} />);
  });
  return { el, root };
}

describe('<TrainingChart />', () => {
  beforeEach(() => {
    jest.useFakeTimers();
  });

  afterEach(() => {
    jest.useRealTimers();
    document.body.innerHTML = '';
  });

  it('renders the training overfit chart for the game', () => {
    const { el, root } = renderChart({ active: true, testId: 'training-chart-train' });
    const figure = el.querySelector('[data-testid="training-chart-train"]');
    expect(figure).not.toBeNull();
    const img = el.querySelector('img');
    expect(img.getAttribute('src')).toContain('/api/training_chart?');
    expect(img.getAttribute('src')).toContain('game=take5');
    act(() => root.unmount());
  });

  it('retries on the next refresh tick after an image failure', () => {
    const { el, root } = renderChart({ active: true, testId: 'training-chart-train' });
    const img = el.querySelector('img');
    act(() => {
      img.dispatchEvent(new Event('error'));
    });
    expect(el.querySelector('[data-testid="training-chart-train"]')).toBeNull();
    act(() => {
      jest.advanceTimersByTime(2000);
    });
    expect(el.querySelector('img')).not.toBeNull();
    expect(el.querySelector('[data-testid="training-chart-train"]')).not.toBeNull();
    act(() => root.unmount());
  });
});
