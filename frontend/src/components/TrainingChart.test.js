import React, { act } from 'react';
import { createRoot } from 'react-dom/client';

// eslint-disable-next-line import/first
import TrainingChart from './TrainingChart';

global.IS_REACT_ACT_ENVIRONMENT = true;

// The chart preloads each frame and swaps it in on load; jsdom never
// loads images, so stand in a synchronous Image that honors MockImage.fail.
class MockImage {
  set src(value) {
    this._src = value;
    if (MockImage.fail) {
      this.onerror?.();
    } else {
      this.onload?.();
    }
  }

  get src() {
    return this._src;
  }
}
MockImage.fail = false;
global.Image = MockImage;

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
    MockImage.fail = false;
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

  it('keeps a visible placeholder instead of blanking when a frame fails', () => {
    MockImage.fail = true;
    const { el, root } = renderChart({ active: true, testId: 'training-chart-train' });
    expect(el.querySelector('[data-testid="training-chart-train"]')).not.toBeNull();
    expect(el.querySelector('img')).toBeNull();
    expect(el.textContent).toContain('still loading');
    act(() => root.unmount());
  });

  it('retries on the next refresh tick after an image failure', () => {
    MockImage.fail = true;
    const { el, root } = renderChart({ active: true, testId: 'training-chart-train' });
    expect(el.querySelector('img')).toBeNull();
    MockImage.fail = false;
    act(() => {
      jest.advanceTimersByTime(2000);
    });
    expect(el.querySelector('img')).not.toBeNull();
    expect(el.querySelector('[data-testid="training-chart-train"]')).not.toBeNull();
    act(() => root.unmount());
  });

  it('keeps the last good frame when a later refresh fails', () => {
    const { el, root } = renderChart({ active: true, testId: 'training-chart-train' });
    const firstSrc = el.querySelector('img').getAttribute('src');
    MockImage.fail = true;
    act(() => {
      jest.advanceTimersByTime(2000);
    });
    const img = el.querySelector('img');
    expect(img).not.toBeNull();
    expect(img.getAttribute('src')).toBe(firstSrc);
    act(() => root.unmount());
  });
});
