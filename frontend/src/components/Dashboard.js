import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { resolveTuningMetrics } from '../utils/tuningView';
import axios from 'axios';
import getApiBase from '../utils/apiBase';
import PredictionPanel from './PredictionPanel';
import RoiPanel from './RoiPanel';
import PatternSearchPanel from './PatternSearchPanel';
import ChatPanelRAG from './ChatPanelRAG';
import WorkflowSummary from './WorkflowSummary';
import ExperimentsPanel from './ExperimentsPanel';
import GameSummaryPanel from './GameSummaryPanel';
import ChromaStatusPanel from './ChromaStatusPanel';
import GameSelector from './GameSelector';
import { RETIRED_LABEL } from './RetiredBadge';
import IngestionProgressPanel from './IngestionProgressPanel';
import ExpandableCard from './ExpandableCard';
import SimpleIcon from './SimpleIcon';
import GuidedPath from './GuidedPath';
import GoalChainPanel from './GoalChainPanel';
import WorkingAnimation from './WorkingAnimation';
import ProgressiveProgressBar from './ProgressiveProgressBar';
import WorkflowChart from './WorkflowChart';
import TrainingChart from './TrainingChart';
import chromaStateManager from '../utils/chromaStateManager';
import { startPolling } from '../utils/polling';
import { formatApiError } from '../utils/errorUtils';
import { formatExperimentTimestamp, parseExperimentTimestampMs } from '../utils/timestampUtils';
import { runTrainingJob, runTrainAllJobs } from '../utils/runTrainJob';
import {
  BASE_MODEL_TYPE,
  buildTrainRequestBody,
  formatModelTypeLabel,
  formatTrainSizePercent,
  normalizeTrainSizeFraction,
  normalizeNEstimators,
  normalizeMaxDepth,
  normalizeMaxIterations,
  formatTrainingSuccessMessage,
  isTrainSuccessStatus,
  formatTrainingErrorMessage,
  isCompletedTrainingExperiment,
  pickHighestAccuracyExperiment,
  resolveBestTrainParams,
  experimentToTrainParams,
  trainingDataBadgeClass,
  trainingDataStatusLabel,
  gameNeedsTraining,
} from '../utils/trainingUtils';

const ALL_GAMES_VALUE = '__all_games__';
const GAME_COLOR_SCHEMES = ['primary', 'success', 'warning', 'info', 'danger', 'secondary', 'dark'];
const FILMSTRIP = [
  { src: '/css/assets/nyl-bg/skyline.jpg', alt: 'New York skyline at blue hour', label: 'City', section: 'chat' },
  { src: '/css/assets/nyl-bg/bodega.jpg', alt: 'Night bodega lottery counter', label: 'Draw night', section: 'ingest' },
  { src: '/css/assets/nyl-bg/concierge.jpg', alt: 'Analyst reviewing draw data', label: 'Concierge', section: 'chat' },
  { src: '/css/assets/nyl-bg/take5.jpg', alt: 'Five lottery balls on black glass', label: 'Take 5', section: 'games' },
  { src: '/css/assets/nyl-bg/jackpot.jpg', alt: 'Times Square lights on wet pavement', label: 'Jackpot', section: 'predict' },
  { src: '/css/assets/nyl-bg/training.jpg', alt: 'Training dashboard on a laptop', label: 'Teach', section: 'train' },
  { src: '/css/assets/nyl-bg/dashboard.jpg', alt: 'Operations wall of lottery dashboards', label: 'Saved data', section: 'chroma' },
  { src: '/css/assets/nyl-bg/subway.jpg', alt: 'Subway commuter checking a phone', label: 'On the go', section: 'predict' },
];

function resolveTuningViewGame(status, selectedGame) {
  const latestGame = status?.current_game || status?.latest_result?.game || status?.progress?.game || '';
  if (!selectedGame || selectedGame === ALL_GAMES_VALUE) return latestGame;
  return selectedGame;
}

function formatAccuracyDelta(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return 'n/a';
  const sign = number > 0 ? '+' : '';
  return `${sign}${number.toFixed(1)} pts`;
}

// Name the actual overfit reason in words: a validation/holdout gap or a
// missing holdout is an overfit warning; a holdout that merely did not beat
// random is the normal lottery outcome and gets its own label, not the
// warning. Returns { text, title, isNote } or null when there is no warning.
function overfitBadgeFor(metrics) {
  if (!metrics || metrics.overfit_warning !== true) return null;
  const reasons = Array.isArray(metrics.overfit_warning_reasons) ? metrics.overfit_warning_reasons : [];
  const pValue = Number(metrics.holdout_p_value);
  if (reasons.length === 1 && reasons[0] === 'holdout_not_significant_vs_random') {
    return {
      text: 'No edge vs random',
      title: `Holdout did not beat random picks at p < 0.05${Number.isFinite(pValue) ? ` (p = ${pValue.toFixed(3)})` : ''} — the usual lottery outcome for a 5–60-draw holdout, not evidence of memorization.`,
      isNote: true,
    };
  }
  if (reasons.includes('validation_beats_holdout')) {
    const gap = Number(metrics.overfit_gap_percent);
    const gapText = Number.isFinite(gap) ? `${gap.toFixed(1)} pp` : 'a wide margin';
    const margin = metrics.holdout_noise_margin_percent != null
      ? `; holdout noise margin ${Number(metrics.holdout_noise_margin_percent).toFixed(1)} pp`
      : '';
    return {
      text: 'Overfit warning',
      title: `Validation (kept weights) beats the holdout by ${gapText} (boundary ${Number(metrics.overfit_boundary_percent ?? 2).toFixed(1)} pp${margin}).`,
      isNote: false,
    };
  }
  return {
    text: 'Overfit warning',
    title: 'No untouched holdout was available, so the score was selected on the draws it is scored on.',
    isNote: false,
  };
}

function TuningTelemetryGraph({ status, selectedGame, apiBase }) {
  const game = resolveTuningViewGame(status, selectedGame);
  const metrics = resolveTuningMetrics(status, game, selectedGame);
  const updatedAt = Number(status?.updated_at || 0);
  const params = new URLSearchParams();
  if (game) params.set('game', game);
  if (updatedAt) params.set('t', String(updatedAt));
  const src = `${apiBase}/api/tuning_chart?${params.toString()}`;
  const state = String(status?.status || 'idle');
  const regressions = metrics.regression_count;
  const promotions = metrics.promotion_count;

  return (
    <div className="tuning-section-graph" aria-label={`Matplotlib tuner graph for ${game || 'all games'}`}>
      <div className="tuning-hero-meta">
        <span>Matplotlib tuner graph</span>
        <strong>
          {state}
          {Number.isFinite(Number(promotions)) ? ` · ${Number(promotions)} promoted` : ''}
          {Number.isFinite(Number(regressions)) ? ` · ${Number(regressions)} regressions blocked` : ''}
        </strong>
      </div>
      <img src={src} alt={`Tuner accuracy graph for ${game || 'all games'}`} />
    </div>
  );
}

function TuningRunProgress({ status, selectedGame }) {
  const game = resolveTuningViewGame(status, selectedGame);
  const metrics = resolveTuningMetrics(status, game, selectedGame);
  const runs = (metrics.run_history || status?.run_history || []).filter((run) => (
    !game || run.game === game || selectedGame === ALL_GAMES_VALUE
  ));
  const last = status?.last_run || status?.progress || runs[runs.length - 1];
  if (!runs.length && !last) return null;

  return (
    <div className="tuning-run-progress" aria-live="polite">
      <div className="tuning-ledger-heading">
        <span>ASSISTANT PROGRESS</span>
        <span>{status?.assistant?.label ? `${status.assistant.label} trial` : (last?.message || (last?.round ? `Run ${last.round}` : 'Waiting'))}</span>
      </div>
      {(status?.run_state === 'between_runs' || status?.progress?.between_runs) && (
        <div className="tuning-between-runs">
          {status?.progress?.message
            || `Between runs: held ${Number.isFinite(Number(last?.held_accuracy_percent ?? last?.accuracy_percent)) ? `${Number(last.held_accuracy_percent ?? last.accuracy_percent).toFixed(1)}%` : 'n/a'}. Next run must beat that floor.`}
        </div>
      )}
      {status?.assistant?.learning_rate != null && (
        <div className="tuning-run-delta">
          Optimizing lr={status.assistant.learning_rate}, window={status.assistant.rolling_window ?? 'n/a'}
          {status.assistant.trial ? ` · trial ${status.assistant.trial}/${status.assistant.trials_total || '?'}` : ''}
        </div>
      )}
      {Number.isFinite(Number(last?.delta_percent)) && (
        <div className={`tuning-run-delta ${Number(last.delta_percent) > 0 ? 'is-up' : Number(last.delta_percent) < 0 ? 'is-down' : ''}`}>
          This run {Number.isFinite(Number(last.accuracy_percent)) ? `${Number(last.accuracy_percent).toFixed(1)}%` : 'n/a'}
          {' '}({formatAccuracyDelta(last.delta_percent)} vs previous run)
        </div>
      )}
      {runs.length > 0 && (
        <ol className="tuning-run-list">
          {runs.map((run, index) => (
            <li key={`${run.game || 'game'}-${run.round || index}`}>
              <span>{String(run.game || game || 'game').toUpperCase()} run {run.round || index + 1}</span>
              <strong>{Number.isFinite(Number(run.accuracy_percent)) ? `${Number(run.accuracy_percent).toFixed(1)}%` : 'n/a'}</strong>
              <em className={Number(run.delta_percent) > 0 ? 'is-up' : Number(run.delta_percent) < 0 ? 'is-down' : ''}>
                {run.delta_percent == null ? 'baseline' : formatAccuracyDelta(run.delta_percent)}
              </em>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function TuningMetricsChart({ status, selectedGame }) {
  const latestGame = status?.latest_result?.game || status?.current_game;
  const game = resolveTuningViewGame(status, selectedGame);
  const metrics = resolveTuningMetrics(status, game, selectedGame);
  const hasMatchingMetrics = Boolean(game && status?.metrics_by_game?.[game])
    || !latestGame
    || selectedGame === ALL_GAMES_VALUE
    || latestGame === selectedGame;
  const weights = hasMatchingMetrics ? (metrics.best_weights || metrics.weights || {}) : {};
  const values = [
    ['Holdout (unseen)', hasMatchingMetrics && metrics.holdout_accuracy_percent != null ? Number(metrics.holdout_accuracy_percent) : NaN],
    ['Validation', hasMatchingMetrics && metrics.validation_accuracy_percent != null ? Number(metrics.validation_accuracy_percent) : NaN],
    ['Kept validation', hasMatchingMetrics && metrics.kept_validation_accuracy_percent != null ? Number(metrics.kept_validation_accuracy_percent) : NaN],
    ['Held accuracy', hasMatchingMetrics ? Number(metrics.held_accuracy_percent ?? metrics.accuracy_percent) : NaN],
    ['This run', hasMatchingMetrics ? Number(metrics.this_run_accuracy_percent ?? metrics.accuracy_percent) : NaN],
    ['Next must beat', hasMatchingMetrics ? Number(metrics.next_run_target_percent) : NaN],
    ['Best run (optimistic)', hasMatchingMetrics ? Number(metrics.best_round_accuracy_percent) : NaN],
    ['Rolling (held)', hasMatchingMetrics ? Number(metrics.highest_rolling_accuracy_percent ?? metrics.rolling_accuracy_percent) : NaN],
    ['Target floor', hasMatchingMetrics ? Number(metrics.target_accuracy_percent) : NaN],
  ].filter(([, value]) => Number.isFinite(value));

  if (!values.length) {
    return <div className="tuning-metrics-empty">Adjust the picks to see how well they did on past draws.</div>;
  }
  const overfitGap = Number(metrics.overfit_gap_percent);
  const holdoutP = Number(metrics.holdout_p_value);
  const overfitBadge = hasMatchingMetrics ? overfitBadgeFor(metrics) : null;

  return (
    <div className="tuning-metrics-chart" aria-label={`Tuning metadata chart for ${game || 'selected game'}`}>
      <div className="tuning-metrics-heading">
        <span>{String(game || 'selected game').toUpperCase()}</span>
        <strong>HOW PICKS DID ON PAST DRAWS</strong>
        {overfitBadge && (
          <span
            className={`tuning-overfit-badge${overfitBadge.isNote ? ' is-note' : ''}`}
            title={overfitBadge.title}
          >
            {overfitBadge.text}
          </span>
        )}
      </div>
      <div className="tuning-metrics-bars">
        {values.map(([label, value]) => (
          <div className="tuning-metric-row" key={label}>
            <span>{label}</span>
            <div className="tuning-metric-track">
              <span className={`tuning-metric-fill ${label === 'Target floor' ? 'is-target' : ''} ${label.toLowerCase().includes('rolling') ? 'is-rolling' : ''} ${label.startsWith('Holdout') ? 'is-holdout' : ''}`} style={{ width: `${Math.max(0, Math.min(value, 100))}%` }} />
            </div>
            <strong>{value.toFixed(1)}%</strong>
          </div>
        ))}
      </div>
      <div className="tuning-metrics-meta">
        <span>Random baseline: {hasMatchingMetrics && Number.isFinite(Number(metrics.random_baseline?.mean_partial_hits)) ? Number(metrics.random_baseline.mean_partial_hits).toFixed(2) : 'n/a'} hits</span>
        <span>Lift: {hasMatchingMetrics && Number.isFinite(Number(metrics.lift_vs_random)) ? `${Number(metrics.lift_vs_random).toFixed(2)}x` : 'n/a'}</span>
        {hasMatchingMetrics && metrics.overfit_gap_percent != null && Number.isFinite(overfitGap) && (
          <span>Memorizing gap: {formatAccuracyDelta(overfitGap)}</span>
        )}
        {hasMatchingMetrics && metrics.holdout_p_value != null && Number.isFinite(holdoutP) && (
          <span>Luck check: {holdoutP.toFixed(3)}</span>
        )}
        <span>Batches: {hasMatchingMetrics ? (metrics.suggestion_history_count ?? 'n/a') : 'n/a'}</span>
        <span>Worse tries stopped: {hasMatchingMetrics ? (metrics.regression_count ?? 'n/a') : 'n/a'}</span>
      </div>
      {Object.keys(weights).length > 0 && (
        <div className="tuning-weight-chart">
          <span className="tuning-weight-title">BEST WEIGHT BALANCE</span>
          {Object.entries(weights).map(([name, value]) => (
            <div className="tuning-weight-row" key={name}>
              <span>{name}</span>
              <div className="tuning-weight-track"><span style={{ width: `${Math.max(0, Math.min(Number(value) * 100, 100))}%` }} /></div>
              <strong>{(Number(value) * 100).toFixed(0)}%</strong>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function TuningValidationLedger({ status, selectedGame }) {
  const latestGame = status?.latest_result?.game || status?.current_game;
  const game = resolveTuningViewGame(status, selectedGame);
  const metrics = resolveTuningMetrics(status, game, selectedGame);
  const hasMatchingHistory = Boolean(game && status?.metrics_by_game?.[game])
    || !latestGame
    || selectedGame === ALL_GAMES_VALUE
    || latestGame === selectedGame;
  const history = hasMatchingHistory ? (metrics.suggestion_history || []) : [];

  if (!history.length) return null;

  return (
    <div className="tuning-validation-ledger">
      <div className="tuning-ledger-heading">
        <span>{String(game || 'selected game').toUpperCase()} VALIDATION LEDGER</span>
        <span>Recent {history.length}</span>
      </div>
      <div className="table-responsive">
        <table className="table table-sm align-middle mb-0 tuning-ledger-table">
          <thead>
            <tr>
              <th>Suggestion date</th>
              <th>Ground-truth draw date</th>
              <th>Lead</th>
              <th>Suggested numbers</th>
              <th>Ground-truth numbers</th>
              <th>Winning numbers</th>
              <th>Bonus</th>
              <th>Accuracy</th>
              <th>Weights</th>
            </tr>
          </thead>
          <tbody>
            {[...history].reverse().map((entry, index) => (
              <tr key={`${entry.draw_id || entry.draw_date || 'draw'}-${index}`}>
                <td>{entry.suggestion_date || 'n/a'}</td>
                <td>{entry.ground_truth_draw_date || entry.actual_draw_date || entry.draw_date || 'n/a'}</td>
                <td>{Number.isFinite(Number(entry.lead_days)) ? `${Number(entry.lead_days)} day${Number(entry.lead_days) === 1 ? '' : 's'}` : 'n/a'}</td>
                <td>{(entry.predicted_numbers || []).join(', ') || 'n/a'}</td>
                <td>{(entry.ground_truth_numbers || entry.actual_numbers || []).join(', ') || 'n/a'}</td>
                <td className={entry.validation_status === 'hit' ? 'text-success fw-semibold' : 'text-muted'}>
                  {entry.winning_numbers_count ?? entry.numbers_won ?? entry.partial_hits ?? 0} / {entry.winning_numbers_possible ?? 'n/a'}
                </td>
                <td>{entry.bonus_possible ? `${entry.bonus_hits ?? 0} / ${entry.bonus_possible}` : 'n/a'}</td>
                <td>{Number.isFinite(Number(entry.accuracy_percent)) ? `${Number(entry.accuracy_percent).toFixed(1)}%` : 'n/a'}</td>
                <td className={entry.balance_promoted ? 'text-success' : entry.balance_regressed ? 'text-danger' : 'text-muted'}>
                  {entry.balance_promoted ? 'Promoted' : entry.balance_regressed ? 'Rejected' : 'Held'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function Dashboard({ startupStatus = { status: 'unknown', progress: 0, total: 0, elapsed_s: 0 }, startupErrorMessage = '' }) {
  const API_BASE = getApiBase();
  // Use runtime-computed API base
  // eslint-disable-next-line no-console
  console.debug('API base:', API_BASE || '(same-origin via nginx proxy)');
  const [ingestStatus, setIngestStatus] = useState('idle');
  const [ingestErrorMessage, setIngestErrorMessage] = useState('');

  // A ref to ensure the auto-ingestion check runs only once per component mount
  const hasCheckedForAutoIngestion = useRef(false);

  // Function to fetch startup status directly from the backend for the auto-ingestion check
  const getBackendStartupStatus = useCallback(async () => {
    try {
      const response = await axios.get(`${API_BASE}/api/startup_status`, { timeout: 660000 }); // Increased timeout to 11 minutes (660s)
      return response.data;
    } catch (err) {
      console.error("Failed to fetch backend startup status for auto-ingestion:", err);
      return null;
    }
  }, [API_BASE]);
  const [ingestingGame, setIngestingGame] = useState(null);
  const [ingestStartTime, setIngestStartTime] = useState(null);
  const [trainStatus, setTrainStatus] = useState('idle');
  const [trainPhase, setTrainPhase] = useState('idle');
  const [trainErrorMessage, setTrainErrorMessage] = useState('');
  const [trainProgress, setTrainProgress] = useState(0);
  const [trainStartTime, setTrainStartTime] = useState(null);
  const [trainTelemetry, setTrainTelemetry] = useState(null);
  const [games, setGames] = useState([]);
  const [gameTitles, setGameTitles] = useState({});
  const [gameCatalog, setGameCatalog] = useState([]);
  const [gameContents, setGameContents] = useState({});
  const [gameContentsErrorMessage, setGameContentsErrorMessage] = useState('');
  const [experiments, setExperiments] = useState([]);
  const [experimentsErrorMessage, setExperimentsErrorMessage] = useState('');
  const [selectedGame, setSelectedGame] = useState('');
  const [forceReingest, setForceReingest] = useState(false);
  const [selectedTrainGame, setSelectedTrainGame] = useState('');
  const [selectedExperimentReadyGame, setSelectedExperimentReadyGame] = useState('');
  const [selectedTrainingExperimentId, setSelectedTrainingExperimentId] = useState('');
  const [expandedCard, setExpandedCard] = useState('chat');
  // Card widths she chooses herself: 'big' = full width, 'half' = half
  // width. First card (Ask PocketPro) starts Big; choice is remembered.
  const [cardWidths, setCardWidths] = useState(() => {
    try {
      const saved = JSON.parse(window.localStorage.getItem('pocketpronygames-card-widths') || '{}');
      return { chat: 'big', ...saved };
    } catch (e) {
      return { chat: 'big' };
    }
  });
  useEffect(() => {
    try {
      window.localStorage.setItem('pocketpronygames-card-widths', JSON.stringify(cardWidths));
    } catch (e) { /* remembering is a nicety, never a blocker */ }
  }, [cardWidths]);
  const widthProps = (cardKey) => ({
    widthSize: cardWidths[cardKey] === 'big' ? 'big' : 'half',
    onWidthChange: (size) => setCardWidths((prev) => ({ ...prev, [cardKey]: size })),
  });
  const [chatIsActive, setChatIsActive] = useState(false);
  // Ingest -> chat link: the latest completed ingest, so the Concierge
  // card can offer a prefilled question about it. This persists after
  // the ingest card auto-collapses, unlike a button inside that card.
  const [lastIngest, setLastIngest] = useState(null);
  const [chatPrefill, setChatPrefill] = useState(null);
  const [tuningStatus, setTuningStatus] = useState({
    status: 'idle',
    game: null,
    games_total: 0,
    games_completed: 0,
    current_game: null,
    current_task: null,
    updated_at: Date.now(),
  });
  const [tuningErrorMessage, setTuningErrorMessage] = useState('');
  const [selectedTuningGame, setSelectedTuningGame] = useState(ALL_GAMES_VALUE);

  // Function to trigger backend startup initialization
  const triggerBackendStartupInit = useCallback(async () => {
    try {
      console.log("Attempting to trigger backend startup initialization via /api/startup_init...");
      await axios.post(`${API_BASE}/api/startup_init`, {});
      console.log("Backend startup initialization triggered successfully.");
      // The parent component should eventually update the startupStatus prop via its own polling
    } catch (err) {
      console.error("Failed to trigger backend startup initialization:", err);
      // Optionally, set a local error state or show a notification
    }
  }, [API_BASE]);
  const [summaryRefreshKey, setSummaryRefreshKey] = useState(0);
  const [allGamesProgress, setAllGamesProgress] = useState({});

  // New useEffect to sync internal ingestion state with startupStatus prop
  useEffect(() => {
    if (!startupStatus) return;

    const backendIngestStatus = startupStatus.status;
    const backendGamesProgress = startupStatus.games || {};

    // Update overall ingestStatus
    if (backendIngestStatus === 'ingesting') {
      setIngestStatus('in progress');
    } else if (backendIngestStatus === 'completed') {
      setIngestStatus('completed');
    } else if (backendIngestStatus === 'failed') {
      setIngestStatus('error');
    } else {
      setIngestStatus('idle'); // Or 'ready'
    }

    // Update game-specific progress
    setAllGamesProgress((prev) => {
      const newProgress = { ...prev };
      for (const gameName in backendGamesProgress) {
        const gameData = backendGamesProgress[gameName];
        const rowsFetched = Number(gameData.current_game_rows_fetched || 0);
        const totalRows = Number(gameData.current_game_rows_total || 0);

        // Determine status for individual game
        let gameStatus = 'pending';
        if (gameData.status === 'ingesting') {
          gameStatus = 'active';
        } else if (gameData.status === 'completed') {
          gameStatus = 'completed';
        } else if (gameData.status === 'failed') {
          gameStatus = 'error';
        }

        newProgress[gameName] = {
          ...(prev[gameName] || {}),
          status: gameStatus,
          rowsFetched,
          totalRows,
        };
      }
      return newProgress;
    });

    // Update ingestingGame if a specific game is being processed
    if (startupStatus.current_game && startupStatus.status === 'ingesting') {
      setIngestingGame(startupStatus.current_game);
    } else {
      setIngestingGame(null);
    }

    // Update ingestStartTime if ingestion just started
    if (startupStatus.status === 'ingesting' && !ingestStartTime) {
      setIngestStartTime(Date.now());
    } else if (startupStatus.status !== 'ingesting' && ingestStartTime) {
      setIngestStartTime(null); // Reset if ingestion is no longer active
    }

  }, [startupStatus, setIngestStatus, setAllGamesProgress, setIngestingGame, ingestStartTime, setIngestStartTime]); // Dependencies

  useEffect(() => {
    if (ingestStatus !== 'in progress' || selectedGame !== ALL_GAMES_VALUE) {
      return;
    }

    let eventSource;
    let cancelled = false;

    const mapIngestStatus = (backendStatus) => (
      backendStatus === 'completed'
        ? 'completed'
        : backendStatus === 'error'
          ? 'error'
          : backendStatus === 'ingesting'
            ? 'active'
            : 'pending'
    );

    const applyGameProgress = (gameName, progressData) => {
      const rowsFetched = Number(progressData.rows_fetched || 0);
      const totalRows = Number(progressData.total_rows || 0);
      const mappedStatus = mapIngestStatus(String(progressData.status || '').toLowerCase());
      setAllGamesProgress((prev) => ({
        ...prev,
        [gameName]: {
          ...(prev[gameName] || {}),
          status: mappedStatus,
          rowsFetched,
          totalRows,
        },
      }));
    };

    const handleStreamPayload = (payload) => {
      if (!payload || typeof payload !== 'object') return;
      for (const [gameName, gameState] of Object.entries(payload)) {
        if (gameState && typeof gameState === 'object') {
          applyGameProgress(gameName, gameState);
        }
      }
    };

    const pollAllGamesProgress = async () => {
      if (cancelled || !games.length) return;
      await Promise.all(games.map(async (gameName) => {
        try {
          const response = await axios.get(`${API_BASE}/api/ingest_progress?game=${gameName}`);
          if (!cancelled && response?.data) {
            applyGameProgress(gameName, response.data);
          }
        } catch {
          // transient failures ignored
        }
      }));
    };

    const tryStartSSE = () => {
      try {
        const url = `${API_BASE}/api/ingest_stream`;
        eventSource = new EventSource(url);
        eventSource.onmessage = (e) => {
          try {
            handleStreamPayload(JSON.parse(e.data) || {});
          } catch {
            // ignore parse errors
          }
        };
        eventSource.onerror = () => {
          try { eventSource.close(); } catch (e) {}
          eventSource = null;
        };
      } catch {
        eventSource = null;
      }
    };

    tryStartSSE();
    pollAllGamesProgress();

    const stopPolling = startPolling({
      intervalMs: 5000,
      tick: async () => {
        if (!eventSource) {
          await pollAllGamesProgress();
        }
      },
    });

    return () => {
      cancelled = true;
      try { if (eventSource) eventSource.close(); } catch (e) {}
      stopPolling();
    };
  }, [ingestStatus, selectedGame, ingestingGame, API_BASE, games]);

  // Training parameters
  const [trainParams, setTrainParams] = useState({
    testSize: 0.25,
    randomState: 42,
    nEstimators: 250,
    maxDepth: 18,
    maxIterations: 40,
    targetAccuracy: 0.90,
    windowSize: 3,
    autoTune: true,
    blendStep: 0.05,
  });
  const [trainDefaultsForGame, setTrainDefaultsForGame] = useState(null);
  const [trainIncremental, setTrainIncremental] = useState(null);
  const [trainDataByGame, setTrainDataByGame] = useState({});
  const trainParamsAutoAppliedForGame = useRef(null);
  const trainParamsExperimentSource = useRef(null);

  useEffect(() => {
    if (!selectedTrainGame) return;
    let cancelled = false;

    const mapDefaults = (defaults, prev) => ({
      testSize: normalizeTrainSizeFraction(
        defaults.train_size ?? prev?.testSize ?? 0.25,
        0.25,
      ),
      randomState: defaults.random_state ?? prev?.randomState ?? 42,
      nEstimators: normalizeNEstimators(defaults.n_estimators ?? prev?.nEstimators ?? 250),
      maxDepth: normalizeMaxDepth(defaults.max_depth ?? prev?.maxDepth ?? 18),
      maxIterations: normalizeMaxIterations(defaults.max_iterations ?? prev?.maxIterations ?? 40),
      targetAccuracy: defaults.target_accuracy ?? prev?.targetAccuracy ?? 0.90,
      windowSize: defaults.window_size ?? prev?.windowSize ?? 3,
      autoTune: defaults.auto_tune ?? prev?.autoTune ?? true,
      blendStep: defaults.blend_step ?? prev?.blendStep ?? 0.05,
    });

    const shallowEqual = (a, b, keys) => {
      if (!a || !b) return false;
      return keys.every((key) => (a[key] ?? null) === (b[key] ?? null));
    };

    const fetchSettings = async () => {
      try {
        const response = await axios.get(`${API_BASE}/api/train_settings?game=${selectedTrainGame}`, { timeout: 15000 });
        if (cancelled || !response?.data) return;
        const recreateDefaults = response.data.recreate_defaults
          || response.data.incremental?.recreate_defaults
          || response.data.incremental?.best_training_params
          || {};
        const mapped = mapDefaults(
          { ...(response.data.defaults || {}), ...recreateDefaults },
          trainParams,
        );
        const keys = ['testSize', 'randomState', 'nEstimators', 'maxDepth', 'maxIterations', 'targetAccuracy', 'windowSize', 'autoTune', 'blendStep'];
        const shouldOverwrite = trainDefaultsForGame === null || shallowEqual(trainParams, trainDefaultsForGame, keys);
        if (shouldOverwrite) {
          setTrainParams((prev) => ({ ...prev, ...mapped }));
        }
        setTrainDefaultsForGame(mapped);
        setTrainIncremental(response.data.incremental || null);
        if (response.data.training_data) {
          setTrainDataByGame((prev) => ({
            ...prev,
            [selectedTrainGame]: response.data.training_data,
          }));
        }
      } catch (_) {
        // Keep current params when settings endpoint is unavailable.
      }
    };

    fetchSettings();
    return () => { cancelled = true; };
  }, [selectedTrainGame, API_BASE]);

  useEffect(() => {
    let cancelled = false;

    const refreshTrainingDataStatus = async () => {
      try {
        const response = await axios.get(`${API_BASE}/api/train_settings`, { timeout: 30000 });
        if (cancelled || !response?.data?.per_game) return;
        const next = {};
        for (const [gameKey, payload] of Object.entries(response.data.per_game)) {
          if (payload?.training_data) {
            next[gameKey] = payload.training_data;
          }
        }
        setTrainDataByGame(next);
      } catch (_) {
        // Non-fatal: training screen still works without freshness badges.
      }
    };

    refreshTrainingDataStatus();
    return () => { cancelled = true; };
  }, [API_BASE, summaryRefreshKey, ingestStatus, trainStatus, experiments.length, gameContents]);

  useEffect(() => {
    async function fetchGamesAndContents() {
      try {
        // Dynamic catalog from API: all configured games + draw counts + rule-derived training defaults
        const r = await axios.get(`${API_BASE}/api/games`, { timeout: 15000 });
        setGameContentsErrorMessage('');
        const catalog = Array.isArray(r.data?.catalog) ? r.data.catalog : [];
        const gameList = catalog.length
          ? catalog.map((entry) => entry.key || entry.id).filter(Boolean)
          : (r.data.games || []);
        const titleMap = r.data?.titles || {};
        catalog.forEach((entry) => {
          if (entry?.key) titleMap[entry.key] = entry.title || entry.name || entry.key;
        });
        setGames(gameList);
        setGameTitles(titleMap);
        setGameCatalog(catalog);
        setSelectedTrainGame((prev) => prev || gameList[0] || '');
        const contents = {};
        try {
          const summaryRes = await axios.get(`${API_BASE}/api/games/summaries`, { timeout: 20000 });
          const summaries = summaryRes.data?.summaries || {};
          for (const game of gameList) {
            const fromSummary = summaries[game]?.draw_count;
            const fromCatalog = catalog.find((e) => (e.key || e.id) === game)?.draw_count;
            contents[game] = Number(fromSummary ?? fromCatalog ?? 0);
          }
        } catch {
          for (const game of gameList) {
            const fromCatalog = catalog.find((e) => (e.key || e.id) === game)?.draw_count;
            contents[game] = Number(fromCatalog ?? 0);
          }
        }
        setGameContents(contents);
      } catch (e) {
        setGameContentsErrorMessage(e?.response?.data?.detail || e.message || 'Failed to fetch game contents.');
      }
    }
    fetchGamesAndContents();
  }, [API_BASE]);

  useEffect(() => {
    if (trainStatus === 'in progress' || ingestStatus === 'in progress') {
      return undefined;
    }

    return startPolling({
      intervalMs: 30000,
      maxBackoffMs: 120000,
      tick: async () => {
        try {
          const r = await axios.get(`${API_BASE}/api/experiments?limit=100`, { timeout: 30000 });
          const experimentsPayload = Array.isArray(r.data)
            ? r.data
            : (Array.isArray(r.data?.experiments) ? r.data.experiments : []);
          setExperiments(experimentsPayload);
          setExperimentsErrorMessage('');
        } catch (e) {
          if (e?.response) {
            setExperimentsErrorMessage(e?.response?.data?.detail || e.message || 'Failed to fetch experiments.');
            return;
          }
          // Backend restarting or busy — backoff silently without UI error spam
          throw e;
        }
      },
    });
  }, [API_BASE, trainStatus, ingestStatus]);

  const startIngest = useCallback(async () => {
    if (!selectedGame) return;
    setIngestStatus('in progress');
    setIngestErrorMessage('');
    setIngestStartTime(Date.now());
    setExpandedCard('ingest');

    try {
      if (selectedGame === ALL_GAMES_VALUE) {
        setAllGamesProgress(
          games.reduce((acc, game) => {
            acc[game] = { status: 'pending', totalRows: 0, rowsFetched: 0 };
            return acc;
          }, {})
        );
        setIngestingGame(ALL_GAMES_VALUE);

        const gameTasks = games.map((game) => (async () => {
          setAllGamesProgress((prev) => ({
            ...prev,
            [game]: {
              ...(prev[game] || {}),
              status: 'active',
            },
          }));

          let pollCancelled = false;
          const pollCurrentGameProgress = async () => {
            try {
              const progressRes = await axios.get(`${API_BASE}/api/ingest_progress?game=${game}`);
              const progressData = progressRes?.data || {};
              if (pollCancelled) return;

              const rowsFetched = Number(progressData.rows_fetched || 0);
              const totalRows = Number(progressData.total_rows || 0);
              const backendStatus = String(progressData.status || '').toLowerCase();
              const mappedStatus = backendStatus === 'completed'
                ? 'completed'
                : backendStatus === 'error'
                  ? 'error'
                  : backendStatus === 'ingesting'
                    ? 'active'
                    : 'pending';

              setAllGamesProgress((prev) => ({
                ...prev,
                [game]: {
                  ...(prev[game] || {}),
                  status: mappedStatus,
                  rowsFetched,
                  totalRows,
                },
              }));
            } catch {
              // transient progress polling failures should not break ingestion
            }
          };

          const stopPoll = startPolling({
            intervalMs: 5000,
            tick: pollCurrentGameProgress,
          });
          await pollCurrentGameProgress();

          try {
            const response = await axios.post(`${API_BASE}/api/ingest`, { game, force: forceReingest });
            const normalizedIngestStatus = String(response?.data?.status || '').toLowerCase();
            
            // Handle queued status - ingestion is processed in background, wait for progress polling
            if (normalizedIngestStatus === 'queued') {
              // Don't mark as error, let progress polling handle the final status
              // Keep status as 'active' since progress polling will update it
              return {
                game,
                status: 'pending',
                message: response?.data?.message || 'Loading past results.',
              };
            }

            const isIngestSuccess = normalizedIngestStatus === 'completed' || normalizedIngestStatus === 'success';

            if (!isIngestSuccess) {
              setAllGamesProgress((prev) => ({
                ...prev,
                [game]: {
                  ...(prev[game] || {}),
                  status: 'error',
                },
              }));

              return {
                game,
                status: 'error',
                message: response?.data?.message || 'Loading past results failed.',
              };
            }

            setAllGamesProgress((prev) => ({
              ...prev,
              [game]: {
                ...(prev[game] || {}),
                status: 'completed',
                rowsFetched: response.data.total || prev[game]?.rowsFetched || 0,
                totalRows: response.data.total || prev[game]?.totalRows || 0,
              },
            }));

            return {
              game,
              status: 'completed',
              message: '',
            };
          } catch (err) {
            console.error(`Error ingesting ${game}:`, err);

            setAllGamesProgress((prev) => ({
              ...prev,
              [game]: {
                ...(prev[game] || {}),
                status: 'error',
              },
            }));

            return {
              game,
              status: 'error',
              message: err?.response?.data?.message || err.message || 'Loading past results failed.',
            };
          } finally {
            pollCancelled = true;
            stopPoll();

            try {
              const res = await axios.get(`${API_BASE}/api/games/${game}/summary`);
              const drawCount = res.data.draw_count;
              setGameContents((prev) => ({
                ...prev,
                [game]: drawCount,
              }));
              chromaStateManager.notifyCollectionUpdate(game, 0, drawCount);
              setSummaryRefreshKey((prev) => prev + 1);
              setAllGamesProgress((prev) => ({
                ...prev,
                [game]: {
                  ...(prev[game] || {}),
                  rowsFetched: drawCount,
                  totalRows: drawCount,
                },
              }));
            } catch {
              // ignore per-game summary refresh failures
            }
          }
        })());

        // Run ingestions sequentially to avoid excessive concurrent requests
        const resolvedResults = [];
        for (const promise of gameTasks) {
          try {
            const val = await promise;
            resolvedResults.push(val);
          } catch (err) {
            resolvedResults.push({ game: undefined, status: 'error', message: err?.message || 'Loading past results failed.' });
          }
        }

        const failures = resolvedResults.filter((item) => item.status === 'error');
        setIngestingGame(null);
        setIngestStatus(failures.length > 0 ? 'error' : 'completed');

        if (failures.length > 0) {
          const failureMessage = failures
            .map((item) => `${item.game.toUpperCase()}: ${item.message}`)
            .join(' | ');
          setIngestErrorMessage(failureMessage);
        } else {
          setIngestErrorMessage('');
          setExpandedCard(null);
        }
      } else {
        setAllGamesProgress({});
        setIngestingGame(selectedGame);
        const response = await axios.post(`${API_BASE}/api/ingest`, { game: selectedGame, force: forceReingest });
        const normalizedIngestStatus = String(response?.data?.status || '').toLowerCase();
        const isIngestSuccess = normalizedIngestStatus === 'completed' || normalizedIngestStatus === 'success';

        if (isIngestSuccess) {
          setIngestStatus('completed');
          setIngestingGame(null);
          setIngestErrorMessage('');
          const res = await axios.get(`${API_BASE}/api/games/${selectedGame}/summary`);
          const drawCount = res.data.draw_count;
          setGameContents(prev => ({
            ...prev,
            [selectedGame]: drawCount
          }));
          chromaStateManager.notifyCollectionUpdate(selectedGame, response.data.added || 0, drawCount);
          setSummaryRefreshKey((prev) => prev + 1);
          setExpandedCard(null);
        } else {
          setIngestStatus('error');
          setIngestErrorMessage(response?.data?.message || `Ingestion failed for ${selectedGame.toUpperCase()}.`);
          setIngestingGame(null);
        }
      }
    } catch (e) {
      console.error("Error starting ingestion:", e);
      setIngestStatus('error');
      setIngestErrorMessage(e?.response?.data?.message || e.message || 'Could not start loading past results.');
      setIngestingGame(null);
    }
  }, [selectedGame, games, API_BASE, forceReingest]);

  const handleIngestionComplete = useCallback((progress) => {
    if (progress.status === 'completed') {
      setIngestStatus('completed');
      setIngestErrorMessage('');
      setLastIngest({ game: selectedGame, at: Date.now() });
      setTimeout(() => setExpandedCard(null), 2000); // Auto-collapse after 2s
    } else if (progress.status === 'error') {
      setIngestStatus('error');
      setIngestErrorMessage(progress?.error || `Ingestion failed for ${selectedGame?.toUpperCase() || 'selected game'}.`);
    }
    setIngestingGame(null);
    
    // Refresh game contents
    if (selectedGame) {
      axios.get(`${API_BASE}/api/games/${selectedGame}/summary`)
        .then(res => {
          const drawCount = res.data.draw_count;
          setGameContents(prev => ({
            ...prev,
            [selectedGame]: drawCount
          }));
          chromaStateManager.notifyCollectionUpdate(selectedGame, progress.added || 0, drawCount);
          setSummaryRefreshKey((prev) => prev + 1);
        })
        .catch(e => console.error("Error refreshing game content:", e));
    }
  }, [selectedGame, API_BASE]);

  const totalStoredDraws = useMemo(
    () => Object.values(gameContents).reduce((sum, count) => sum + Number(count || 0), 0),
    [gameContents]
  );

  const selectedGameStoredDraws = useMemo(() => {
    if (!selectedGame || selectedGame === ALL_GAMES_VALUE) {
      return totalStoredDraws;
    }
    return Number(gameContents[selectedGame] || 0);
  }, [selectedGame, gameContents, totalStoredDraws]);

  const hasStoredDataForSelection = selectedGameStoredDraws > 0;

  const completedTrainingExperiments = useMemo(() => {
    return (experiments || [])
      .filter((exp) => isCompletedTrainingExperiment(exp))
      .sort((a, b) => (parseExperimentTimestampMs(b) ?? 0) - (parseExperimentTimestampMs(a) ?? 0));
  }, [experiments]);

  const trainingReadyGames = useMemo(() => {
    return [...new Set(completedTrainingExperiments.map((exp) => exp.game).filter(Boolean))];
  }, [completedTrainingExperiments]);

  const experimentsForReadyGame = useMemo(() => {
    if (!selectedExperimentReadyGame) return [];
    return completedTrainingExperiments
      .filter((exp) => exp.game === selectedExperimentReadyGame)
      .sort((a, b) => {
        const scoreA = Number(a.score ?? a.final_accuracy ?? a.accuracy ?? 0);
        const scoreB = Number(b.score ?? b.final_accuracy ?? b.accuracy ?? 0);
        if (scoreB !== scoreA) return scoreB - scoreA;
        return (parseExperimentTimestampMs(b) ?? 0) - (parseExperimentTimestampMs(a) ?? 0);
      });
  }, [completedTrainingExperiments, selectedExperimentReadyGame]);

  const selectedTrainingExperiment = useMemo(() => {
    if (!selectedTrainingExperimentId) return null;
    return experimentsForReadyGame.find((exp) => exp.experiment_id === selectedTrainingExperimentId) || null;
  }, [experimentsForReadyGame, selectedTrainingExperimentId]);

  useEffect(() => {
    if (!trainingReadyGames.length) {
      setSelectedExperimentReadyGame('');
      return;
    }

    if (!selectedExperimentReadyGame || !trainingReadyGames.includes(selectedExperimentReadyGame)) {
      setSelectedExperimentReadyGame(trainingReadyGames[0]);
    }
  }, [trainingReadyGames, selectedExperimentReadyGame]);

  useEffect(() => {
    if (!experimentsForReadyGame.length) {
      setSelectedTrainingExperimentId('');
      return;
    }

    const selectedStillExists = experimentsForReadyGame.some((exp) => exp.experiment_id === selectedTrainingExperimentId);
    if (!selectedStillExists) {
      const bestForGame = pickHighestAccuracyExperiment(experimentsForReadyGame, selectedExperimentReadyGame);
      setSelectedTrainingExperimentId(bestForGame?.experiment_id || experimentsForReadyGame[0].experiment_id);
    }
  }, [experimentsForReadyGame, selectedTrainingExperimentId, selectedExperimentReadyGame]);

  useEffect(() => {
    if (!selectedTrainGame) return;
    let cancelled = false;

    const applyHighestAccuracySettings = async () => {
      const shouldAutoApply = trainParamsAutoAppliedForGame.current !== selectedTrainGame;
      const bestExperiment = pickHighestAccuracyExperiment(completedTrainingExperiments, selectedTrainGame);
      const shouldMergeExperiment = Boolean(
        bestExperiment
        && trainParamsExperimentSource.current !== bestExperiment.experiment_id,
      );
      try {
        const response = await axios.get(
          `${API_BASE}/api/train_settings?game=${selectedTrainGame}`,
          { timeout: 15000 },
        );
        if (cancelled || !response?.data) return;

        const mapped = resolveBestTrainParams({
          defaults: response.data.defaults || {},
          recreateDefaults: response.data.recreate_defaults
            || response.data.incremental?.recreate_defaults
            || {},
          bestTrainingParams: response.data.best_training_params
            || response.data.incremental?.best_training_params
            || {},
          experiment: bestExperiment,
        });

        if (shouldAutoApply || shouldMergeExperiment || trainParamsAutoAppliedForGame.current === null) {
          setTrainParams(mapped);
          trainParamsAutoAppliedForGame.current = selectedTrainGame;
          if (bestExperiment) {
            trainParamsExperimentSource.current = bestExperiment.experiment_id;
          }
        }
        setTrainDefaultsForGame(mapped);
        setTrainIncremental(response.data.incremental || null);

        if (bestExperiment) {
          setSelectedExperimentReadyGame(selectedTrainGame);
          setSelectedTrainingExperimentId(bestExperiment.experiment_id);
        }
      } catch (_) {
        // Keep current params when settings endpoint is unavailable.
      }
    };

    applyHighestAccuracySettings();
    return () => { cancelled = true; };
  }, [selectedTrainGame, API_BASE, completedTrainingExperiments]);

  const selectedTrainGameStoredDraws = useMemo(
    () => Number(gameContents[selectedTrainGame] || 0),
    [gameContents, selectedTrainGame]
  );

  const effectiveIngestStatus = useMemo(() => {
    if (ingestStatus === 'in progress') {
      return ingestStatus;
    }

    if (hasStoredDataForSelection) {
      return 'completed';
    }

    if (ingestStatus === 'error' || ingestStatus === 'completed') {
      return ingestStatus;
    }

    return 'idle';
  }, [ingestStatus, hasStoredDataForSelection]);

  const effectiveTrainingTarget = useMemo(() => {
    const requested = Number(trainParams.targetAccuracy ?? 0.9);
    const prior = trainIncremental?.highest_accuracy ?? trainIncremental?.baseline_accuracy;
    const safeRequested = Number.isFinite(requested) ? Math.min(0.99, Math.max(0.5, requested)) : 0.9;
    if (prior == null || !Number.isFinite(Number(prior))) return safeRequested;
    return Math.max(safeRequested, Number(prior));
  }, [trainParams.targetAccuracy, trainIncremental]);

  const startTrain = useCallback(async () => {
    if (effectiveIngestStatus !== 'completed' || !selectedTrainGame) {
      alert('Load past results first, then pick a game.');
      return;
    }
    if (selectedTrainGameStoredDraws <= 0) {
      alert('That game has no saved results yet. Load its past results first.');
      return;
    }
    setTrainStatus('in progress');
    setTrainPhase('fit');
    setTrainErrorMessage('');
    setTrainProgress(0);
    setTrainTelemetry(null);
    setTrainStartTime(Date.now());
    setExpandedCard('train');
    try {
      const response = { data: await runTrainingJob(
        axios,
        API_BASE,
        buildTrainRequestBody(selectedTrainGame, {
          ...trainParams,
          targetAccuracy: effectiveTrainingTarget,
        }),
        {
          onStatus: (job) => {
            const metrics = job?.training_metrics;
            if (metrics) {
              setTrainTelemetry({
                game: job.game || selectedTrainGame,
                message: job.message,
                metrics,
              });
              setTrainProgress((current) => Math.max(current, Number(job.progress) || 0));
            }
            if (String(job?.phase || '').toLowerCase() === 'optimize_weights') {
              setTrainPhase('optimize_weights');
              setTrainProgress((p) => Math.max(p, 96));
            }
          },
        },
      ) };
      setTrainProgress(100);
      if (isTrainSuccessStatus(response?.data?.status)) {
        setTrainStatus('completed');
        setTrainPhase('completed');
        setTrainTelemetry({
          game: selectedTrainGame,
          message: response.data.message,
          metrics: response.data,
        });
        setTrainErrorMessage('');
        setSummaryRefreshKey((prev) => prev + 1);
        // Refresh experiments
        const r = await axios.get(`${API_BASE}/api/experiments`);
        const experimentsPayload = Array.isArray(r.data)
          ? r.data
          : (Array.isArray(r.data?.experiments) ? r.data.experiments : []);
        setExperiments(experimentsPayload);
        setExperimentsErrorMessage('');
        try {
          const settingsRes = await axios.get(`${API_BASE}/api/train_settings?game=${selectedTrainGame}`, { timeout: 15000 });
          const bestExperiment = pickHighestAccuracyExperiment(experimentsPayload, selectedTrainGame);
          const mapped = resolveBestTrainParams({
            defaults: settingsRes.data?.defaults || {},
            recreateDefaults: settingsRes.data?.recreate_defaults
              || settingsRes.data?.incremental?.recreate_defaults
              || {},
            bestTrainingParams: settingsRes.data?.best_training_params
              || settingsRes.data?.incremental?.best_training_params
              || {},
            experiment: bestExperiment,
          });
          setTrainParams(mapped);
          setTrainDefaultsForGame(mapped);
          trainParamsAutoAppliedForGame.current = selectedTrainGame;
          if (bestExperiment) {
            trainParamsExperimentSource.current = bestExperiment.experiment_id;
            setSelectedExperimentReadyGame(selectedTrainGame);
            setSelectedTrainingExperimentId(bestExperiment.experiment_id);
          }
          setTrainIncremental(settingsRes.data?.incremental || null);
        } catch (_) {
          // ignore refresh errors
        }
        alert(formatTrainingSuccessMessage(selectedTrainGame, response.data));
        setTimeout(() => setExpandedCard(null), 2000);
      } else {
        setTrainStatus('error');
      setTrainPhase('error');
        setTrainErrorMessage(response.data.error || response.data.message || 'Training failed.');
        alert(`Training failed: ${response.data.error || response.data.message}`);
      }
    } catch (e) {
      setTrainStatus('error');
      setTrainPhase('error');
      setTrainProgress(0);
      const errText = formatTrainingErrorMessage(e, formatApiError);
      setTrainErrorMessage(errText);
      alert(`Training failed due to an error: ${errText}`);
    }
  }, [effectiveIngestStatus, selectedTrainGame, selectedTrainGameStoredDraws, trainParams, effectiveTrainingTarget, API_BASE]);

  const gamesWithDraws = useMemo(
    () => (games || []).filter((game) => Number(gameContents[game] || 0) > 0),
    [games, gameContents],
  );

  const openSection = useCallback((section) => {
    if (!section) return;
    setExpandedCard(section);
    window.requestAnimationFrame(() => {
      document.getElementById(`section-${section}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  }, []);

  const startTrainAll = useCallback(async () => {
    if (effectiveIngestStatus !== 'completed') {
      alert('Load past results first.');
      return;
    }
    if (!gamesWithDraws.length) {
      alert('No games have saved results yet. Load past results first.');
      return;
    }
    setTrainStatus('in progress');
    setTrainPhase('fit');
    setTrainErrorMessage('');
    setTrainProgress(0);
    setTrainTelemetry(null);
    setTrainStartTime(Date.now());
    setExpandedCard('train');
    try {
      const sample = buildTrainRequestBody(gamesWithDraws[0], {
        ...trainParams,
        targetAccuracy: effectiveTrainingTarget,
      });
      const { game: _ignoredGame, ...allBody } = sample;
      const response = {
        data: await runTrainAllJobs(axios, API_BASE, { ...allBody, games: gamesWithDraws }, {
          onStatus: (job) => {
            const activeJob = (job?.jobs || []).find((item) => item?.training_metrics)
              || (job?.jobs || []).find((item) => ['running', 'queued'].includes(String(item?.status || '').toLowerCase()));
            if (activeJob?.training_metrics) {
              setTrainTelemetry({
                game: activeJob.game,
                message: activeJob.message,
                metrics: activeJob.training_metrics,
              });
              setTrainProgress((current) => Math.max(current, Number(activeJob.progress) || 0));
            }
            if (String(job?.phase || '').toLowerCase() === 'optimize_weights') {
              setTrainPhase('optimize_weights');
              setTrainProgress((p) => Math.max(p, 96));
            }
          },
        }),
      };
      setTrainProgress(100);
      if (isTrainSuccessStatus(response?.data?.status)) {
        setTrainStatus('completed');
        setTrainPhase('completed');
        setTrainTelemetry({
          game: 'all games',
          message: response.data.message,
          metrics: response.data,
        });
        setTrainErrorMessage('');
        setSummaryRefreshKey((prev) => prev + 1);
        try {
          const r = await axios.get(`${API_BASE}/api/experiments`);
          const experimentsPayload = Array.isArray(r.data)
            ? r.data
            : (Array.isArray(r.data?.experiments) ? r.data.experiments : []);
          setExperiments(experimentsPayload);
          setExperimentsErrorMessage('');
        } catch (_) {}
        alert(response.data.message || `Training finished for ${gamesWithDraws.length} game(s).`);
        setTimeout(() => setExpandedCard(null), 2000);
      } else {
        setTrainStatus('error');
      setTrainPhase('error');
        setTrainErrorMessage(response.data.error || response.data.message || 'Train all failed.');
        alert(`Train all failed: ${response.data.error || response.data.message}`);
      }
    } catch (e) {
      setTrainStatus('error');
      setTrainPhase('error');
      setTrainProgress(0);
      const errText = formatTrainingErrorMessage(e, formatApiError);
      setTrainErrorMessage(errText);
      alert(`Train all failed due to an error: ${errText}`);
    }
  }, [effectiveIngestStatus, gamesWithDraws, trainParams, effectiveTrainingTarget, API_BASE]);


  const trainingModelTypeLabel = useMemo(() => {
    const strategy =
      selectedTrainingExperiment?.model_strategy
      ?? trainIncremental?.model_strategy
      ?? null;
    const blendWeight =
      selectedTrainingExperiment?.blend_weight
      ?? trainIncremental?.blend_weight
      ?? null;
    return formatModelTypeLabel({ strategy, blendWeight }) || BASE_MODEL_TYPE;
  }, [selectedTrainingExperiment, trainIncremental]);

  const isTrained = completedTrainingExperiments.length > 0;

  const selectedTrainData = useMemo(
    () => (selectedTrainGame ? trainDataByGame[selectedTrainGame] : null),
    [selectedTrainGame, trainDataByGame],
  );

  // The live charts follow the game actually training: during Train All
  // that is the telemetry job's game, not the (disabled) select's game.
  const chartTrainGame = (
    trainStatus === 'in progress'
    && trainTelemetry?.game
    && trainTelemetry.game !== 'all games'
  ) ? trainTelemetry.game : selectedTrainGame;

  const gamesWithUntrainedData = useMemo(
    () => games.filter((game) => gameNeedsTraining(trainDataByGame[game])),
    [games, trainDataByGame],
  );

  // Retired games (e.g. Cash4Life) stay listed for history, with a label.
  const retiredByGame = useMemo(() => {
    const map = {};
    (gameCatalog || []).forEach((entry) => {
      const key = entry && (entry.key || entry.id);
      if (key && entry.retired) map[key] = entry.retired_date || true;
    });
    return map;
  }, [gameCatalog]);

  const formatTrainGameOptionLabel = useCallback((game) => {
    const data = trainDataByGame[game];
    const title = retiredByGame[game]
      ? `${gameTitles[game] || game} · ${RETIRED_LABEL}`
      : (gameTitles[game] || game);
    const draws = Number(gameContents[game] || 0);
    const base = draws > 0 ? `${title} (${draws.toLocaleString()} draws)` : title;
    if (!data) return base;
    if (data.status === 'never_trained') return `${base} — untrained data`;
    if (data.status === 'stale') {
      const n = Number(data.new_draws || 0);
      return n > 0 ? `${base} — +${n.toLocaleString()} new draws` : `${base} — new data`;
    }
    if (data.status === 'current') return `${base} — up to date`;
    return base;
  }, [trainDataByGame, gameTitles, gameContents, retiredByGame]);

  const gameSelectorOptions = useMemo(
    () => games.map((game) => ({
      id: game,
      name: gameTitles[game] || game,
      draw_count: Number(gameContents[game] || 0),
      retired: Boolean(retiredByGame[game]),
      retired_date: typeof retiredByGame[game] === 'string' ? retiredByGame[game] : undefined,
    })),
    [games, gameTitles, gameContents, retiredByGame]
  );

  const getGameColorScheme = (gameName) => {
    const idx = games.findIndex((name) => name === gameName);
    if (idx < 0) return 'primary';
    return GAME_COLOR_SCHEMES[idx % GAME_COLOR_SCHEMES.length];
  };

  const getGameLabelColor = (scheme) => {
    switch (scheme) {
      case 'primary': return '#0d6efd';
      case 'success': return '#198754';
      case 'warning': return '#996500';
      case 'info': return '#0dcaf0';
      case 'danger': return '#dc3545';
      case 'secondary': return '#6c757d';
      case 'dark': return '#212529';
      default: return '#0d6efd';
    }
  };

  const getGameProgressFraction = useCallback((progressItem) => {
    if (!progressItem) return 0;

    if (progressItem.status === 'completed') {
      return 1;
    }

    const totalRows = Number(progressItem.totalRows || 0);
    const rowsFetched = Number(progressItem.rowsFetched || 0);

    if (totalRows > 0) {
      return Math.max(0, Math.min(rowsFetched / totalRows, 1));
    }

    if (progressItem.status === 'active') {
      return 0.5;
    }

    return 0;
  }, []);

  const allGamesOverallProgressCurrent = useMemo(() => {
    if (!games.length) return 0;
    return games.reduce((acc, game) => acc + getGameProgressFraction(allGamesProgress[game]), 0);
  }, [games, allGamesProgress, getGameProgressFraction]);

  const initializationDisplay = useMemo(() => {
    const status = startupStatus.status;
    if (status === 'completed') return 'Done';
    if (status === 'ready') return 'Ready';
    if (status === 'ingesting') return 'Loading…';
    if (status === 'failed') return 'Problem — try again';
    if (status === 'pending') return 'Waiting to start';
    return 'Starting up…';
  }, [startupStatus.status]);

  const handleCardFocus = (cardKey) => (expanded) => {
    setExpandedCard(expanded ? cardKey : null);
  };

  useEffect(() => {
    if (!selectedGame) {
      setSelectedTuningGame(ALL_GAMES_VALUE);
      return;
    }
    setSelectedTuningGame((prev) => {
      if (prev === ALL_GAMES_VALUE || games.includes(prev)) return prev;
      return selectedGame;
    });
  }, [selectedGame, games]);

  useEffect(() => {
    let cancelled = false;

    const loadTuningStatus = async () => {
      try {
        const response = await axios.get(`${API_BASE}/api/tuning_status`, { timeout: 30000 });
        if (!cancelled) {
          setTuningStatus(response.data || { status: 'idle' });
          setTuningErrorMessage('');
        }
      } catch (error) {
        if (!cancelled) {
          setTuningErrorMessage(formatApiError(error, 'Unable to fetch tuning status'));
        }
      }
    };

    loadTuningStatus();
    const stopPolling = startPolling({
      intervalMs: tuningStatus.status === 'running' ? 1500 : 6000,
      tick: loadTuningStatus,
    });

    return () => {
      cancelled = true;
      stopPolling();
    };
  }, [API_BASE, tuningStatus.status]);

  const startSuggestionTuning = useCallback(async (scopeOverride = null) => {
    const requestedScope = scopeOverride === null ? selectedTuningGame : scopeOverride;
    const normalizedScope = requestedScope === ALL_GAMES_VALUE ? 'all' : (requestedScope || selectedGame || 'all');

    setTuningErrorMessage('');
    try {
      const response = await axios.post(`${API_BASE}/api/chat`, {
        text: '',
        tool: {
          name: 'optimize_suggestions',
          params: { game: normalizedScope },
        },
      }, { timeout: 120000 });

      const result = response?.data?.tool_result || { status: 'started' };
      setTuningStatus((prev) => ({
        ...prev,
        status: ['already_running', 'started', 'running'].includes(result.status) ? 'running' : (result.status || 'running'),
        game: normalizedScope,
        current_game: result.current_game || normalizedScope,
        games_total: result.games_total || prev.games_total || 0,
        games_completed: result.games_completed || prev.games_completed || 0,
      }));

      return response.data;
    } catch (error) {
      const message = formatApiError(error, 'Suggestion tuning could not start');
      setTuningErrorMessage(message);
      throw error;
    }
  }, [API_BASE, selectedGame, selectedTuningGame]);

  const getFocusColClass = (cardKey) => (
    `focus-cards-col${expandedCard === cardKey || cardWidths[cardKey] === 'big' ? ' focus-cards-col-maximized' : ''}`
  );

  const renderCardErrorAlert = (title, message, className = 'mt-3 mb-0') => {
    if (!message) return null;
    return (
      <div className={`alert alert-danger ${className}`} role="alert">
        <strong>{title}:</strong> {message}
      </div>
    );
  };
  
  const conciergeCard = (
        <div id="section-chat" className={getFocusColClass('chat')}>
          <ExpandableCard
            title="Ask PocketPro"
            subtitle="Type a question in plain words"
            icon="chat"
            steps={['Type your question in plain words', 'Tap Send', 'Read the answer — it uses real past results']}
            cardKey="chat"
            {...widthProps('chat')}
            focusedCard={expandedCard}
            neonBorder={true}
            alwaysExpanded={true}
            isActive={chatIsActive}
            metadata={{
              'Game': selectedGame || 'All games',
              'Status': chatIsActive ? 'Responding' : 'Ready',
            }}
            onToggle={handleCardFocus('chat')}
          >
            <p className="mb-3 text-muted">
              This chat is the face of the app — tell PocketPro what to do and watch the timeline light up.
            </p>
            {lastIngest && (
              <div className="chat-ingest-note">
                <span>
                  New past results are loaded
                  {lastIngest.game && lastIngest.game !== ALL_GAMES_VALUE
                    ? ` for ${String(lastIngest.game).toUpperCase()}`
                    : ' for all games'}
                  .
                </span>
                <button
                  type="button"
                  className="chat-ingest-btn"
                  onClick={() => setChatPrefill({
                    at: Date.now(),
                    text: lastIngest.game && lastIngest.game !== ALL_GAMES_VALUE
                      ? `What changed for ${String(lastIngest.game).toUpperCase()} after the new results loaded, and what numbers are hot lately?`
                      : "What changed after the new results loaded, and what numbers are hot lately?",
                  })}
                >
                  Ask what changed
                </button>
              </div>
            )}
            <ChatPanelRAG
              game={selectedGame}
              isExpanded={expandedCard === 'chat' || chatIsActive}
              onActivityChange={setChatIsActive}
              prefill={chatPrefill}
              onAction={(action) => {
                if (action?.type === 'open_section' && action.section) openSection(action.section);
              }}
            />
          </ExpandableCard>
        </div>
  );

  return (
    <div className="magazine-desk">
      <section className={`hero-split ${cardWidths.chat === 'big' ? 'hero-split-chat-big' : 'hero-split-chat-half'}`}>
        <div className="hero-copy">
          <p className="magazine-badge">New York Lottery workspace</p>
          <div className="hero-title-row">
            <h1>PocketProNYGames Concierge</h1>
            <WorkingAnimation />
          </div>
          <p className="lead">
            Ask about Take 5, Pick 3, Powerball, Mega Millions, and every other NY game.
            Answers use the real past winning numbers saved in the app.
            Picks are ideas to look at — they never change the odds of a draw.
          </p>
          <div className="guide-next" role="note">
            <strong>Start here:</strong>{' '}
            {effectiveIngestStatus !== 'completed'
              ? 'First load the past results (step 1 below), then teach the app, then look at the number picks.'
              : isTrained
                ? 'Past results are loaded and the app has studied them. Tap "See number picks" for ideas, or "Check how picks did" to see the real record.'
                : 'Past results are loaded. Next, teach the app (step 2 below) so the picks use what it learned.'}
          </div>
          <GuidedPath games={games} onOpenSection={openSection} onPickGame={setSelectedGame} />
        </div>
        {conciergeCard}
      </section>
      <section className="filmstrip" aria-label="Layout photography">
        {FILMSTRIP.map((photo) => (
          <figure key={photo.src}>
            <button
              type="button"
              className="film-link"
              onClick={() => openSection(photo.section)}
              aria-label={`Open ${photo.label} section`}
            >
              <img src={photo.src} alt={photo.alt} />
              <figcaption>{photo.label}</figcaption>
            </button>
          </figure>
        ))}
      </section>
      <div className="container-fluid magazine-tools">
      <div className="card mb-4">
        <div className="card-body">
          <h4 className="text-neon mb-2">Getting the past results ready</h4>
          <p className="mb-0 text-muted">
            Status: {initializationDisplay}
            {startupStatus.total > 0 ? ` (${startupStatus.progress} of ${startupStatus.total} games)` : ''}
          </p>
          {startupErrorMessage && (
            <p className="mb-0 mt-2 text-danger">Error: {startupErrorMessage}</p>
          )}
        </div>
      </div>
      <WorkflowSummary />
      <div className="mb-4">
        <h4 className="text-neon">Where things stand</h4>
        <div className="mb-2">
          <ProgressiveProgressBar
            current={effectiveIngestStatus === 'completed' ? 1 : effectiveIngestStatus === 'in progress' ? 0.5 : 0}
            total={1}
            status={effectiveIngestStatus === 'completed' ? 'completed' : effectiveIngestStatus === 'in progress' ? 'active' : effectiveIngestStatus === 'error' ? 'error' : 'idle'}
            label="1. Load past results"
            showMetadata={false}
          />
        </div>
        <div className="mb-2">
          <ProgressiveProgressBar
            current={trainProgress}
            total={100}
            status={trainStatus === 'completed' ? 'completed' : trainStatus === 'in progress' ? 'active' : 'idle'}
            label="2. Teach the app"
            showMetadata={trainStatus === 'in progress'}
            startTime={trainStartTime}
          />
        </div>
        <div className="mb-2">
          <ProgressiveProgressBar
            current={isTrained ? 1 : 0}
            total={1}
            status={isTrained ? 'completed' : 'idle'}
            label="3. Make number picks"
            showMetadata={false}
          />
        </div>
      </div>

      <div className="focus-cards-row">
        {/* Goal-driven chain: pick a goal, steps resolve it (max card, others minimized) */}
        <div id="section-goals" className={getFocusColClass('goals')}>
          <ExpandableCard
            title="Pick a goal — we chain the steps"
            subtitle="Fix weights, check accuracy, tune, get picks"
            icon="target"
            steps={['Pick a goal', 'Steps run one after another', 'Confirm only where something changes']}
            cardKey="goals"
            {...widthProps('goals')}
            focusedCard={expandedCard}
            neonBorder={true}
            metadata={{ 'Game': selectedGame || 'All games' }}
            onToggle={handleCardFocus('goals')}
          >
            <GoalChainPanel apiBase={API_BASE} game={selectedGame} onOpenSection={openSection} />
          </ExpandableCard>
        </div>
        {/* Data Ingestion Card */}
        <div id="section-ingest" className={getFocusColClass('ingest')}>
          <ExpandableCard
            title="Load past results"
            subtitle="Bring in the real winning numbers"
            icon="book"
            steps={['Pick a game', 'Tap Load game data', 'Wait for Done — then teach the app next']}
            cardKey="ingest"
            {...widthProps('ingest')}
            focusedCard={expandedCard}
            neonBorder={true}
            isActive={effectiveIngestStatus === 'in progress'}
            metadata={selectedGame ? {
              'Selected Game': selectedGame.toUpperCase(),
              'Saved results': `${selectedGame === ALL_GAMES_VALUE ? totalStoredDraws : Number(gameContents[selectedGame] || 0)} draws`,
              'Status': effectiveIngestStatus,
              'Load again': forceReingest ? 'On' : 'Off',
              ...(ingestErrorMessage ? { 'Error Message': ingestErrorMessage } : {}),
              'API Endpoint': `${API_BASE}/api/ingest`
            } : {}}
            statusBadge={
              <span className={`badge ${effectiveIngestStatus === 'completed' ? 'bg-success' : effectiveIngestStatus === 'in progress' ? 'bg-warning' : effectiveIngestStatus === 'error' ? 'bg-danger' : 'bg-secondary'}`}>
                {({idle:'Waiting',completed:'Done',error:'Problem','in progress':'Loading…'}[effectiveIngestStatus] || effectiveIngestStatus)}
              </span>
            }
            onToggle={handleCardFocus('ingest')}
          >
            <p>Bring in the real past winning numbers from New York's public lottery records.</p>
            <div className="mb-3">
              <label htmlFor="gameSelect" className="form-label text-neon">Select Game</label>
              <GameSelector games={gameSelectorOptions} onGameSelect={setSelectedGame} includeAllOption={true} allOptionValue={ALL_GAMES_VALUE} allOptionLabel="All Games" />
            </div>
            <div className="form-check mb-3">
              <input
                id="forceReingestToggle"
                type="checkbox"
                className="form-check-input"
                checked={forceReingest}
                onChange={(e) => setForceReingest(e.target.checked)}
                disabled={ingestStatus === 'in progress'}
              />
              <label className="form-check-label" htmlFor="forceReingestToggle">
                Load again even if results are already saved
              </label>
            </div>
            {selectedGame && (
              <div className="alert alert-info">
                {selectedGame === ALL_GAMES_VALUE ? (
                  <><strong>ALL GAMES</strong>: Load past results for every game, one at a time</>
                ) : (
                  <><strong>{selectedGame.toUpperCase()}</strong>: {gameContents[selectedGame] || 0} draws currently stored</>
                )}
              </div>
            )}
            <button 
              className="btn btn-primary me-2" 
              onClick={startIngest} 
              disabled={ingestStatus === 'in progress' || !selectedGame}
            >
              {ingestStatus === 'in progress' ? 'Loading game data…' : 'Load game data'}
            </button>
            {renderCardErrorAlert('Loading problem', ingestErrorMessage, 'mt-3 mb-0')}
            
            {/* Ingestion Progress Panel */}
            {selectedGame !== ALL_GAMES_VALUE && (
              <IngestionProgressPanel 
                game={ingestingGame}
                isActive={ingestStatus === 'in progress'}
                onComplete={handleIngestionComplete}
              />
            )}

            {selectedGame === ALL_GAMES_VALUE && Object.keys(allGamesProgress).length > 0 && (
              <div className="mt-3">
                <h6 className="mb-2">Loading progress — all games</h6>
                <ProgressiveProgressBar
                  current={allGamesOverallProgressCurrent}
                  total={games.length || 1}
                  status={ingestStatus === 'error' ? 'error' : ingestStatus === 'completed' ? 'completed' : 'active'}
                  label="Loading all games"
                  showMetadata={true}
                  startTime={ingestStartTime}
                  colorScheme="success"
                />
                {games.map((game) => {
                  const gameProgress = allGamesProgress[game] || { status: 'pending', totalRows: 0, rowsFetched: 0 };
                  const gameColorScheme = getGameColorScheme(game);
                  const progressStatus = gameProgress.status === 'completed'
                    ? 'completed'
                    : gameProgress.status === 'error'
                      ? 'error'
                      : gameProgress.status === 'active'
                        ? 'active'
                        : 'idle';
                  const hasRowProgress = Number(gameProgress.totalRows) > 0;
                  const progressCurrent = hasRowProgress
                    ? Number(gameProgress.rowsFetched || 0)
                    : getGameProgressFraction(gameProgress);
                  const progressTotal = hasRowProgress ? Number(gameProgress.totalRows) : 1;

                  return (
                    <ProgressiveProgressBar
                      key={game}
                      current={progressCurrent}
                      total={progressTotal}
                      status={progressStatus}
                      label={`Load ${game.toUpperCase()}${gameProgress.totalRows ? ` (${gameProgress.totalRows.toLocaleString()} draws)` : ''}`}
                      labelColor={getGameLabelColor(gameColorScheme)}
                      showMetadata={true}
                      startTime={ingestStartTime}
                      colorScheme={gameColorScheme}
                    />
                  );
                })}
              </div>
            )}
          </ExpandableCard>
        </div>

        {/* Model Training Card */}
        <div id="section-train" className={getFocusColClass('train')}>
          <ExpandableCard
            title="Teach the app"
            subtitle="The app studies past results"
            icon="chart"
            steps={['Pick a game with loaded results', 'Tap Teach the app', 'Wait for it to finish — then see number picks']}
            cardKey="train"
            {...widthProps('train')}
            focusedCard={expandedCard}
            neonBorder={true}
            isActive={trainStatus === 'in progress'}
            metadata={{
              'Model Type': trainingModelTypeLabel || BASE_MODEL_TYPE,
              'Test Size': formatTrainSizePercent(trainParams.testSize),
              'How many tries': normalizeNEstimators(trainParams.nEstimators),
              'How deep it looks': normalizeMaxDepth(trainParams.maxDepth),
              'Most rounds': normalizeMaxIterations(trainParams.maxIterations),
              'Target Accuracy': `${((trainParams.targetAccuracy ?? 0.90) * 100).toFixed(0)}%`,
              'Effective Target': `${(effectiveTrainingTarget * 100).toFixed(1)}%`,
              ...(trainIncremental?.highest_accuracy != null
                ? { 'Prior Highest': `${(Number(trainIncremental.highest_accuracy) * 100).toFixed(2)}%` }
                : {}),
              'Shuffle number': trainParams.randomState,
              'Ready Games': trainingReadyGames.length,
              'Games Needing Training': gamesWithUntrainedData.length,
              ...(selectedTrainData
                ? { 'Selected Game Data': trainingDataStatusLabel(selectedTrainData.status, selectedTrainData) }
                : {}),
              ...(selectedTrainingExperiment ? { 'Selected Experiment': selectedTrainingExperiment.experiment_id } : {}),
              'Status': trainStatus,
              ...(trainErrorMessage ? { 'Error Message': trainErrorMessage } : {})
            }}
            statusBadge={
              <>
                {gamesWithUntrainedData.length > 0 && (
                  <span className="badge bg-warning text-dark" title="These games have new results the app has not studied yet">
                    {gamesWithUntrainedData.length} untrained
                  </span>
                )}
                <span className={`badge ${trainStatus === 'completed' ? 'bg-success' : trainStatus === 'in progress' ? 'bg-warning' : trainStatus === 'error' ? 'bg-danger' : 'bg-secondary'}`}>
                  {trainStatus}
                </span>
              </>
            }
            onToggle={handleCardFocus('train')}
          >
            <p>Train machine learning model on lottery draw history. Each run fits the model, verifies accuracy, then rebalances suggestion weights. Only mixes that beat the held floor are kept, so accuracy can climb.</p>
            <p className="small text-neon mb-3">
              <strong>Model Type:</strong> {trainingModelTypeLabel || BASE_MODEL_TYPE}
            </p>

            {trainIncremental?.incremental_learning && trainIncremental?.highest_accuracy != null && (
              <div className="alert alert-secondary mb-3">
                <strong>Incremental learning:</strong>{' '}
                prior highest {(Number(trainIncremental.highest_accuracy) * 100).toFixed(2)}% — effective training target{' '}
                {(effectiveTrainingTarget * 100).toFixed(2)}% (max of your target and prior best). New models are only saved if they beat the prior floor; otherwise the previous model is retained or ensemble-blended.
                {Array.isArray(trainIncremental.accuracy_history) && trainIncremental.accuracy_history.length > 0 && (
                  <span>{' '}Top accuracies stored: {trainIncremental.accuracy_history.map((v) => `${(Number(v) * 100).toFixed(2)}%`).join(', ')}.</span>
                )}
              </div>
            )}

            {gamesWithUntrainedData.length > 0 && (
              <div className="training-data-summary mb-3">
                <div className="small text-neon mb-2">Games with new results the app has not studied yet</div>
                <div className="d-flex flex-wrap gap-2">
                  {gamesWithUntrainedData.map((game) => {
                    const data = trainDataByGame[game] || {};
                    return (
                      <button
                        key={game}
                        type="button"
                        className={`btn btn-sm training-data-chip ${trainingDataBadgeClass(data.status)}`}
                        onClick={() => {
                          trainParamsAutoAppliedForGame.current = null;
                          trainParamsExperimentSource.current = null;
                          setSelectedTrainGame(game);
                          setExpandedCard('train');
                        }}
                        disabled={trainStatus === 'in progress'}
                        title={data.message || trainingDataStatusLabel(data.status, data)}
                      >
                        {game.toUpperCase()}
                        {data.new_draws > 0 ? ` +${Number(data.new_draws).toLocaleString()}` : ''}
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {selectedTrainData?.has_untrained_data && (
              <div className={`alert mb-3 training-data-alert ${selectedTrainData.status === 'never_trained' ? 'alert-warning' : 'alert-info'}`}>
                <strong>
                  {selectedTrainData.status === 'never_trained' ? 'Untrained data' : 'New data since last training'}
                </strong>
                <div className="small mt-1 mb-0">
                  {selectedTrainData.message || trainingDataStatusLabel(selectedTrainData.status, selectedTrainData)}
                </div>
              </div>
            )}

            <div className="mb-3">
              <label htmlFor="trainGameSelect" className="form-label text-neon">Pick a game to teach</label>
              <select
                id="trainGameSelect"
                className="form-select"
                value={selectedTrainGame}
                onChange={(e) => {
                  trainParamsAutoAppliedForGame.current = null;
                  trainParamsExperimentSource.current = null;
                  setSelectedTrainGame(e.target.value);
                }}
                disabled={trainStatus === 'in progress'}
              >
                <option value="">Select game</option>
                {games.map((game) => (
                  <option key={game} value={game}>{formatTrainGameOptionLabel(game)}</option>
                ))}
              </select>
              {selectedTrainData && (
                <div className="form-text">
                  <span className={`badge ${trainingDataBadgeClass(selectedTrainData.status)}`}>
                    {trainingDataStatusLabel(selectedTrainData.status, selectedTrainData)}
                  </span>
                </div>
              )}
            </div>

            <div className="mb-3">
              <label htmlFor="readyGamesSelect" className="form-label text-neon">Games ready to teach</label>
              <select
                id="readyGamesSelect"
                className="form-select"
                value={selectedExperimentReadyGame}
                onChange={(e) => setSelectedExperimentReadyGame(e.target.value)}
                disabled={trainStatus === 'in progress' || trainingReadyGames.length === 0}
              >
                <option value="">Select ready game</option>
                {trainingReadyGames.map((game) => (
                  <option key={game} value={game}>{game.toUpperCase()}</option>
                ))}
              </select>
            </div>

            <div className="mb-3">
              <label htmlFor="trainingExperimentSelect" className="form-label text-neon">Past teaching runs</label>
              <select
                id="trainingExperimentSelect"
                className="form-select"
                value={selectedTrainingExperimentId}
                onChange={(e) => {
                  const experimentId = e.target.value;
                  setSelectedTrainingExperimentId(experimentId);
                  const picked = experimentsForReadyGame.find((exp) => exp.experiment_id === experimentId);
                  if (picked) {
                    setTrainParams((prev) => ({ ...prev, ...experimentToTrainParams(picked) }));
                  }
                }}
                disabled={trainStatus === 'in progress' || experimentsForReadyGame.length === 0}
              >
                <option value="">Select experiment</option>
                {experimentsForReadyGame.map((exp) => (
                  <option key={exp.experiment_id} value={exp.experiment_id}>
                    {`${exp.experiment_id} | Accuracy: ${(Number(exp.score ?? exp.final_accuracy ?? exp.accuracy ?? 0) * 100).toFixed(2)}% | ${formatExperimentTimestamp(exp)}`}
                  </option>
                ))}
              </select>
            </div>

            {selectedTrainingExperiment && (
              <div className="alert alert-info mb-3">
                <strong>Experiment Description:</strong>{' '}
                {selectedTrainingExperiment.description || 'No description available for this experiment.'}
              </div>
            )}
            
            {/* Training Parameters */}
            <div className="mb-3 training-params-panel">
              <h6 className="mb-2">Teaching settings</h6>
              <div className="row g-2">
                <div className="col-md-6">
                  <label className="form-label small" title="Share of past draws the app studies (10–50%)">Share to study (%)</label>
                  <input 
                    type="number" 
                    className="form-control form-control-sm"
                    value={Math.round(normalizeTrainSizeFraction(trainParams.testSize) * 100)}
                    onChange={(e) => setTrainParams({
                      ...trainParams,
                      testSize: normalizeTrainSizeFraction(parseFloat(e.target.value), 0.25),
                    })}
                    min="10"
                    max="50"
                    step="5"
                    disabled={trainStatus === 'in progress'}
                  />
                </div>
                <div className="col-md-6">
                  <label className="form-label small">How many tries</label>
                  <input 
                    type="number" 
                    className="form-control form-control-sm"
                    value={normalizeNEstimators(trainParams.nEstimators)}
                    onChange={(e) => setTrainParams({
                      ...trainParams,
                      nEstimators: normalizeNEstimators(parseInt(e.target.value, 10)),
                    })}
                    min="50"
                    max="600"
                    step="50"
                    disabled={trainStatus === 'in progress'}
                  />
                </div>
                <div className="col-md-6">
                  <label className="form-label small">How deep it looks</label>
                  <input 
                    type="number" 
                    className="form-control form-control-sm"
                    value={normalizeMaxDepth(trainParams.maxDepth)}
                    onChange={(e) => setTrainParams({
                      ...trainParams,
                      maxDepth: normalizeMaxDepth(parseInt(e.target.value, 10)),
                    })}
                    min="4"
                    max="32"
                    step="1"
                    disabled={trainStatus === 'in progress'}
                  />
                </div>
                <div className="col-md-6">
                  <label className="form-label small">Most rounds</label>
                  <input
                    type="number"
                    className="form-control form-control-sm"
                    value={normalizeMaxIterations(trainParams.maxIterations)}
                    onChange={(e) => setTrainParams({
                      ...trainParams,
                      maxIterations: normalizeMaxIterations(parseInt(e.target.value, 10)),
                    })}
                    min="10"
                    max="100"
                    step="5"
                    disabled={trainStatus === 'in progress'}
                  />
                </div>
                <div className="col-md-6">
                  <label className="form-label small">Target Accuracy (%)</label>
                  <input
                    type="number"
                    className="form-control form-control-sm"
                    value={(trainParams.targetAccuracy ?? 0.90) * 100}
                    onChange={(e) => setTrainParams({...trainParams, targetAccuracy: parseFloat(e.target.value) / 100})}
                    min="50"
                    max="99"
                    step="1"
                    disabled={trainStatus === 'in progress'}
                  />
                </div>
                <div className="col-md-6">
                  <label className="form-label small">Shuffle number</label>
                  <input 
                    type="number" 
                    className="form-control form-control-sm"
                    value={trainParams.randomState}
                    onChange={(e) => setTrainParams({...trainParams, randomState: parseInt(e.target.value)})}
                    disabled={trainStatus === 'in progress'}
                  />
                </div>
                <div className="col-md-6">
                  <label className="form-label small">Window Size (draws)</label>
                  <input
                    type="number"
                    className="form-control form-control-sm"
                    value={trainParams.windowSize}
                    onChange={(e) => setTrainParams({ ...trainParams, windowSize: parseInt(e.target.value, 10) })}
                    min="1"
                    max="8"
                    step="1"
                    disabled={trainStatus === 'in progress'}
                  />
                </div>
                <div className="col-md-6">
                  <label className="form-label small">Blend Step (prior mix)</label>
                  <input
                    type="number"
                    className="form-control form-control-sm"
                    value={trainParams.blendStep}
                    onChange={(e) => setTrainParams({ ...trainParams, blendStep: parseFloat(e.target.value) })}
                    min="0.01"
                    max="0.5"
                    step="0.01"
                    disabled={trainStatus === 'in progress'}
                  />
                </div>
                <div className="col-md-6 d-flex align-items-end">
                  <div className="form-check mb-2">
                    <input
                      className="form-check-input"
                      type="checkbox"
                      id="autoTuneCheck"
                      checked={Boolean(trainParams.autoTune)}
                      onChange={(e) => setTrainParams({ ...trainParams, autoTune: e.target.checked })}
                      disabled={trainStatus === 'in progress'}
                    />
                    <label className="form-check-label small" htmlFor="autoTuneCheck">Pick the best share for me</label>
                  </div>
                </div>
              </div>
            </div>

            {(trainStatus === 'in progress' || trainStatus === 'completed') && (
              <div className="mb-3">
                <ProgressiveProgressBar
                  current={trainProgress}
                  total={100}
                  status={trainStatus === 'completed' ? 'completed' : 'active'}
                  label={trainPhase === 'optimize_weights' ? 'Verify + rebalance weights' : 'Training Progress'}
                  showMetadata={trainStatus === 'in progress'}
                  startTime={trainStartTime}
                  colorScheme="success"
                />
                <div className="training-live-status" aria-live="polite">
                  {trainTelemetry ? (
                    <>
                      <strong>{String(trainTelemetry.game || selectedTrainGame || '').toUpperCase()}</strong>
                      <span>{trainTelemetry.message || 'Evaluating chronological validation draws.'}</span>
                      <span>
                        Round {trainTelemetry.metrics.round || 0}/{trainTelemetry.metrics.max_rounds || '?'}
                        {' · '}
                        {trainTelemetry.metrics.evaluated || 0} validation draw(s)
                      </span>
                      {trainStatus === 'in progress' && trainTelemetry.metrics.accuracy_percent != null && (
                        <span>
                          Provisional validation score: {Number(trainTelemetry.metrics.accuracy_percent).toFixed(1)}%
                          {' · '}final holdout score is measured separately
                        </span>
                      )}
                      {trainStatus === 'completed' && trainTelemetry.metrics.validation_accuracy_percent != null && (
                        <span>
                          Validation: {Number(trainTelemetry.metrics.validation_accuracy_percent).toFixed(1)}%
                          {trainTelemetry.metrics.holdout_accuracy_percent != null
                            ? ` · untouched holdout: ${Number(trainTelemetry.metrics.holdout_accuracy_percent).toFixed(1)}%`
                            : ' · no untouched holdout was available'}
                        </span>
                      )}
                      {trainTelemetry.metrics.overfit_gap_percent != null && (
                        <span>
                          Validation/holdout gap: {Number(trainTelemetry.metrics.overfit_gap_percent).toFixed(1)} pp
                          {' · '}boundary {Number(trainTelemetry.metrics.overfit_boundary_percent ?? 2).toFixed(1)} pp
                          {trainTelemetry.metrics.overfit_boundary_reached ? ' reached' : ' not reached'}
                          {trainTelemetry.metrics.holdout_noise_margin_percent != null
                            ? ` · holdout noise margin ${Number(trainTelemetry.metrics.holdout_noise_margin_percent).toFixed(1)} pp`
                            : ''}
                          {trainTelemetry.metrics.overfit_gap_significant === false && trainTelemetry.metrics.overfit_boundary_reached
                            ? ' · within holdout noise, not overfit'
                            : ''}
                        </span>
                      )}
                      {(() => {
                        const trainBadge = overfitBadgeFor(trainTelemetry.metrics);
                        return trainBadge ? (
                          <span className={`tuning-overfit-badge${trainBadge.isNote ? ' is-note' : ''}`} title={trainBadge.title}>
                            {trainBadge.text}
                          </span>
                        ) : null;
                      })()}
                    </>
                  ) : (
                    <span>Preparing this game’s profile and chronological validation split…</span>
                  )}
                </div>
              </div>
            )}
            <WorkflowChart flow="train" game={chartTrainGame} active={trainStatus === 'in progress'} refreshMs={15000} title="Teaching chart" testId="workflow-chart-train" />
            <TrainingChart game={chartTrainGame} active={trainStatus === 'in progress'} refreshMs={15000} title="Memorizing check" testId="training-chart-train" />
            <div className="d-flex flex-wrap gap-2">
            <button 
              className="btn btn-success" 
              onClick={startTrain} 
              disabled={trainStatus === 'in progress' || effectiveIngestStatus !== 'completed' || !selectedTrainGame || selectedTrainGameStoredDraws <= 0}
            >
              {trainStatus === 'in progress' ? 'Teaching…' : 'Teach the app'}
            </button>
            <button
              type="button"
              className="btn btn-outline-light"
              onClick={startTrainAll}
              disabled={trainStatus === 'in progress' || effectiveIngestStatus !== 'completed' || gamesWithDraws.length === 0}
            >
              {trainStatus === 'in progress' ? 'Teaching…' : `Teach all games (${gamesWithDraws.length})`}
            </button>
            </div>
            {renderCardErrorAlert('Teaching problem', trainErrorMessage, 'mt-3 mb-0')}
          </ExpandableCard>
        </div>

        {/* Suggestion Tuning */}
        <div id="section-tuning" className={getFocusColClass('tuning')}>
          <ExpandableCard
            title="Adjust the picks"
            subtitle="Try settings and keep what works best"
            icon="sliders"
            steps={['Pick a game', 'Tap Adjust the picks', 'The app keeps the settings that did best']}
            cardKey="tuning"
            {...widthProps('tuning')}
            focusedCard={expandedCard}
            neonBorder={true}
            metadata={{
              'Status': tuningStatus.status || 'idle',
              'Game': selectedTuningGame === ALL_GAMES_VALUE ? 'All games' : (selectedTuningGame || selectedGame || 'All games'),
              'Games done': tuningStatus.games_total > 0
                ? `${Number(tuningStatus.games_completed || 0)}/${Number(tuningStatus.games_total || 0)}`
                : 'n/a',
              'Assistant': tuningStatus.assistant?.label
                ? `${tuningStatus.assistant.label}${tuningStatus.assistant.learning_rate != null ? ` lr=${tuningStatus.assistant.learning_rate}` : ''}`
                : (tuningStatus.status || 'idle'),
              'This run': Number.isFinite(Number(tuningStatus.progress?.accuracy_percent ?? tuningStatus.last_run?.accuracy_percent))
                ? `${Number(tuningStatus.progress?.accuracy_percent ?? tuningStatus.last_run?.accuracy_percent).toFixed(1)}%`
                : 'n/a',
              'Vs previous run': Number.isFinite(Number(tuningStatus.progress?.delta_percent ?? tuningStatus.last_run?.delta_percent))
                ? formatAccuracyDelta(tuningStatus.progress?.delta_percent ?? tuningStatus.last_run?.delta_percent)
                : 'n/a',
              'Worse tries stopped': Number.isFinite(Number(tuningStatus.tuning_metrics?.regression_count))
                ? Number(tuningStatus.tuning_metrics.regression_count)
                : 'n/a',
              ...(tuningErrorMessage ? { 'Error Message': tuningErrorMessage } : {}),
            }}
            statusBadge={
              <span className={`badge ${tuningStatus.status === 'running' ? 'bg-warning text-dark' : tuningStatus.status === 'completed' ? 'bg-success' : tuningStatus.status === 'error' ? 'bg-danger' : 'bg-secondary'}`}>
                {tuningStatus.status || 'idle'}
              </span>
            }
            onToggle={handleCardFocus('tuning')}
          >
            <p className="mb-3 text-muted">
              The app tries a few settings and keeps the mix that did best on past draws it had not seen. If a try does worse, it goes back to the old settings.
            </p>
            <TuningTelemetryGraph
              status={tuningStatus}
              selectedGame={selectedTuningGame}
              apiBase={API_BASE}
            />
            <TuningRunProgress status={tuningStatus} selectedGame={selectedTuningGame} />
            <TuningMetricsChart status={tuningStatus} selectedGame={selectedTuningGame} />
            <TuningValidationLedger status={tuningStatus} selectedGame={selectedTuningGame} />
            <div className="mb-3">
              <label htmlFor="tuningGameSelect" className="form-label text-neon">Pick a game to adjust</label>
              <select
                id="tuningGameSelect"
                className="form-select"
                value={selectedTuningGame}
                onChange={(e) => setSelectedTuningGame(e.target.value)}
                disabled={tuningStatus.status === 'running'}
              >
                <option value={ALL_GAMES_VALUE}>All games</option>
                {games.map((game) => (
                  <option key={game} value={game}>{game.toUpperCase()}</option>
                ))}
              </select>
            </div>
            <div className="d-flex gap-2 flex-wrap mb-3">
              <button
                className="btn btn-warning text-dark"
                onClick={() => startSuggestionTuning(selectedTuningGame)}
                disabled={tuningStatus.status === 'running' || games.length === 0}
              >
                {tuningStatus.status === 'running' ? 'Adjusting…' : 'Adjust the picks'}
              </button>
              <button
                className="btn btn-outline-light"
                onClick={() => startSuggestionTuning(ALL_GAMES_VALUE)}
                disabled={tuningStatus.status === 'running' || games.length === 0}
              >
                Adjust all games
              </button>
            </div>
            {(tuningStatus.status === 'running' || tuningStatus.progress?.message) && (
              <div className="small text-neon">
                {tuningStatus.progress?.message
                  || `Active: ${tuningStatus.current_game || tuningStatus.game || (selectedTuningGame === ALL_GAMES_VALUE ? 'all games' : selectedTuningGame)}`}
                {tuningStatus.games_total > 0 && (
                  <span className="ms-2">({Number(tuningStatus.games_completed || 0)}/{Number(tuningStatus.games_total || 0)})</span>
                )}
              </div>
            )}
            {renderCardErrorAlert('Adjusting problem', tuningErrorMessage, 'mt-3 mb-0')}
          </ExpandableCard>
        </div>

        {/* Suggestion Panel */}
        <div id="section-predict" className={getFocusColClass('predict')}>
          <ExpandableCard
            title="Number picks"
            subtitle="Ideas for the next draw"
            icon="ticket"
            steps={['Pick a game', 'Tap to get picks', 'Picks are ideas — odds never change']}
            cardKey="predict"
            {...widthProps('predict')}
            focusedCard={expandedCard}
            neonBorder={true}
            metadata={{
              'Status': games.length > 0
                ? (isTrained ? 'Ready' : 'Ready (simple number counts)')
                : 'No games loaded',
              'Past teaching runs': experiments.length
            }}
            onToggle={handleCardFocus('predict')}
          >
            {/* Suggestions work without a trained RF model via frequency/statistical fallback. */}
            <PredictionPanel games={games} disabled={games.length === 0} />
          </ExpandableCard>
        </div>

        {/* Odds, ROI and model check */}
        <div id="section-roi" className={getFocusColClass('roi')}>
          <ExpandableCard
            title="How picks did"
            subtitle="Real wins, real cost, plain odds"
            icon="check"
            steps={['Pick what to check', 'Tap the check button', 'See real wins, cost, and plain odds']}
            cardKey="roi"
            {...widthProps('roi')}
            focusedCard={expandedCard}
            neonBorder={true}
            metadata={{ 'Note': 'Picks cannot change draw odds' }}
            onToggle={handleCardFocus('roi')}
          >
            <RoiPanel games={games} />
            {games.length > 0 && <PatternSearchPanel games={games} />}
          </ExpandableCard>
        </div>

        {/* Game Summary */}
        <div id="section-games" className={getFocusColClass('games')}>
          <ExpandableCard
            title="Games and saved results"
            subtitle="What is saved for each game"
            icon="list"
            steps={['Find your game', 'See how many past results are saved', 'Nothing to do here — this is for looking']}
            cardKey="games"
            {...widthProps('games')}
            focusedCard={expandedCard}
            neonBorder={true}
            metadata={{
              'Games': games.length,
              'Saved results': Object.values(gameContents).reduce((a, b) => a + b, 0),
              ...(gameContentsErrorMessage ? { 'Error Message': gameContentsErrorMessage } : {})
            }}
            onToggle={handleCardFocus('games')}
          >
            {renderCardErrorAlert('Game Content Error', gameContentsErrorMessage, 'mb-3')}
            <GameSummaryPanel games={games} refreshKey={summaryRefreshKey} initialSummaries={gameContents} />
          </ExpandableCard>
        </div>

        {/* ChromaDB Status */}
        <div id="section-chroma" className={getFocusColClass('chroma')}>
          <ExpandableCard
            title="Saved data"
            subtitle="Where past results are stored"
            icon="folder"
            steps={['See where past results are stored', 'If a game is empty, load its results first', 'Nothing to change here']}
            cardKey="chroma"
            {...widthProps('chroma')}
            focusedCard={expandedCard}
            neonBorder={true}
            metadata={{
              'Host': 'pocketpro_nygames_chroma',
              'Port': '8000'
            }}
            onToggle={handleCardFocus('chroma')}
          >
            <ChromaStatusPanel />
          </ExpandableCard>
        </div>

        {/* Experiments */}
        <div id="section-experiments" className={getFocusColClass('experiments')}>
          <ExpandableCard
            title="Past teaching runs"
            subtitle="What was tried before"
            icon="clipboard"
            steps={['Look at past teaching runs', 'Newer runs are at the top', 'Nothing to do here — this is the record']}
            cardKey="experiments"
            {...widthProps('experiments')}
            focusedCard={expandedCard}
            neonBorder={true}
            metadata={{
              'Past runs': experiments.length,
              'Last Updated': new Date().toLocaleString(),
              ...(experimentsErrorMessage ? { 'Error Message': experimentsErrorMessage } : {})
            }}
            onToggle={handleCardFocus('experiments')}
          >
            {renderCardErrorAlert('Experiments Error', experimentsErrorMessage, 'mb-3')}
            <ExperimentsPanel experiments={experiments} />
          </ExpandableCard>
        </div>
      </div>
      </div>
    </div>
  );
}
