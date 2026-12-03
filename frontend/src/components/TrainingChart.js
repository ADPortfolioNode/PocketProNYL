import React, { useEffect, useState } from 'react';
import getApiBase from '../utils/apiBase';
import useLiveChartImage from './useLiveChartImage';
import './WorkflowChart.css';

/**
 * TrainingChart — the training overfit check as a live matplotlib chart.
 *
 * Mirrors WorkflowChart: the backend renders accuracy by validation round,
 * the kept-weights validation score vs the untouched holdout, the gap
 * against the 2-point line, and the warning reason in words as a PNG.
 * Refreshes every 2s while training runs (`active`) and at `refreshMs`
 * when idle, so the picture tracks the last completed tuning. Each new
 * frame is preloaded and swapped in only once it loads; the last good
 * frame stays on screen through a slow or failed refresh, so the chart
 * never blanks while training is running.
 */
export default function TrainingChart({ game, refreshMs = 15000, active = false, signal, title, testId }) {
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), active ? 2000 : refreshMs);
    return () => clearInterval(id);
  }, [refreshMs, active]);

  // Stream-driven flows bump the signal so the chart refreshes the moment
  // new data lands, not on the timer.
  useEffect(() => {
    setTick((t) => t + 1);
  }, [signal]);

  const params = new URLSearchParams({ t: String(tick) });
  if (game) params.set('game', game);
  const candidateSrc = `${getApiBase()}/api/training_chart?${params.toString()}`;
  const { displayedSrc, failed } = useLiveChartImage(candidateSrc);

  return (
    <figure className={`workflow-chart${active ? ' is-live' : ''}`} data-testid={testId || 'training-chart'}>
      <figcaption className="workflow-chart__head">
        <span className="workflow-chart__title">{title || 'Training overfit check · matplotlib'}</span>
        <span className={`workflow-chart__live${active ? ' is-live' : ''}`} role="status">
          <i aria-hidden="true" />
          {active ? 'Live' : 'Updated'}
        </span>
      </figcaption>
      <span className="workflow-chart__sweep" aria-hidden="true" />
      {displayedSrc ? (
        <img src={displayedSrc} alt="Training validation/holdout gap chart" />
      ) : (
        <div className="workflow-chart__placeholder" role="status">
          {failed ? 'Chart image retrying…' : 'Loading live chart…'}
        </div>
      )}
    </figure>
  );
}
