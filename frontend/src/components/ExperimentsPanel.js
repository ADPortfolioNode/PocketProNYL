import React, { useRef, useState } from 'react';
import axios from 'axios';
import getApiBase from '../utils/apiBase';
import { formatExperimentTimestamp } from '../utils/timestampUtils';
import './InsightPanels.css';

function Balls({ numbers = [], hits = [] }) {
  const hitSet = new Set(hits || []);
  if (!numbers || numbers.length === 0) return <span className="insight-muted">—</span>;
  return (
    <span>
      {numbers.map((n, i) => (
        <span key={`${n}-${i}`} className={`insight-ball${hitSet.has(n) ? ' insight-ball-hit' : ''}`}>{n}</span>
      ))}
    </span>
  );
}

function trainingScore(exp) {
  const value = exp.score ?? exp.final_accuracy ?? exp.accuracy;
  return value != null && !Number.isNaN(Number(value))
    ? `${(Number(value) * 100).toFixed(2)}%`
    : 'N/A';
}

export function ExperimentProofDetail({ experiment, proof, loading, error, onClose }) {
  if (!experiment) return null;
  const selected = proof?.selected_suggestion;
  const isPrediction = experiment.type === 'prediction' || Boolean(experiment.prediction);
  return (
    <div className="insight-stat mt-2" data-testid="experiment-proof-detail">
      <div className="d-flex align-items-center justify-content-between gap-2 flex-wrap">
        <strong>Suggestion vs reality</strong>
        <button type="button" className="insight-btn" onClick={onClose} data-testid="experiment-proof-close">
          Close
        </button>
      </div>
      <div className="insight-muted mt-1">
        Critical distinction: the training score ({trainingScore(experiment)}) is simulated and is not proof.
        Reality is this suggestion beside the next available real draw after it was served.
      </div>

      {!isPrediction ? (
        <p className="mb-0 mt-2">
          This teaching run saved no suggestion, so there is no following-draw comparison for it.
          Its score stays simulated only.
        </p>
      ) : loading ? (
        <p className="mb-0 mt-2">Checking the following real draw…</p>
      ) : error ? (
        <p className="mb-0 mt-2">Could not check reality yet: {error}</p>
      ) : !selected ? (
        <p className="mb-0 mt-2">
          No following-draw proof row found for this experiment yet. Nothing is guessed:
          load past results, then click it again.
        </p>
      ) : (
        <div className="mt-2">
          <div>
            <span className="insight-stat-label">Suggestion</span>{' '}
            <Balls numbers={selected.numbers} hits={selected.matched_numbers || []} />
            {(selected.bonus_numbers || []).length > 0 && (
              <span className="insight-muted"> Bonus: {selected.bonus_numbers.join(', ')}</span>
            )}
          </div>
          <div className="mt-2">
            <span className="insight-stat-label">Next available draw</span>{' '}
            <strong>
              {selected.actual_draw_date || selected.expected_draw_date || selected.target_draw_date || '—'}
              {(selected.actual_draw_session || selected.expected_draw_session || selected.target_draw_session)
                ? ` · ${selected.actual_draw_session || selected.expected_draw_session || selected.target_draw_session}`
                : ''}
            </strong>
          </div>
          {selected.status === 'graded' ? (
            <>
              <div className="mt-2">
                <span className="insight-stat-label">Reality — drawn</span>{' '}
                <Balls numbers={selected.actual_numbers} hits={selected.matched_numbers || []} />
                {(selected.actual_bonus_numbers || []).length > 0 && (
                  <span className="insight-muted"> Bonus: {selected.actual_bonus_numbers.join(', ')}</span>
                )}
              </div>
              <div className="mt-2">
                <strong>{selected.hits} hit{selected.hits === 1 ? '' : 's'}</strong>
                {selected.matched_numbers?.length > 0
                  ? ` — matched ${selected.matched_numbers.join(', ')}`
                  : ' — no numbers matched'}
                {selected.expected_hits_by_chance != null
                  ? ` · ${Number(selected.expected_hits_by_chance).toFixed(2)} expected by chance`
                  : ''}
                {selected.tier?.tier ? ` · ${selected.tier.tier}` : ''}
              </div>
            </>
          ) : (
            <div className="mt-2">
              <strong>Pending:</strong> that following draw is not in the record yet,
              so this suggestion has no reality grade yet.
            </div>
          )}
          {proof?.bias_note && <div className="insight-muted mt-2">{proof.bias_note}</div>}
        </div>
      )}
    </div>
  );
}

export default function ExperimentsPanel({ experiments = [] }) {
  const [selectedId, setSelectedId] = useState(null);
  const [proof, setProof] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const requestRef = useRef(0);
  const selected = experiments.find((exp) => exp.experiment_id === selectedId) || null;

  const choose = async (exp) => {
    if (selectedId === exp.experiment_id) {
      requestRef.current += 1;
      setSelectedId(null);
      setProof(null);
      setLoading(false);
      setError('');
      return;
    }
    const request = requestRef.current + 1;
    requestRef.current = request;
    setSelectedId(exp.experiment_id);
    setProof(null);
    setError('');
    const isPrediction = exp.type === 'prediction' || Boolean(exp.prediction);
    if (!isPrediction || !exp.game) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const r = await axios.get(`${getApiBase()}/api/experiment_accuracy`, {
        params: { game: exp.game, last: 3, experiment_id: exp.experiment_id },
        timeout: 120000,
      });
      if (requestRef.current !== request) return;
      if (r.data?.status === 'error') throw new Error(r.data.message || 'Reality check failed.');
      setProof(r.data || {});
    } catch (e) {
      if (requestRef.current !== request) return;
      setError(e.response?.data?.detail || e.message || 'Reality check failed.');
    } finally {
      if (requestRef.current === request) setLoading(false);
    }
  };

  return (
    <div className="card p-3 insight-panel">
      <h5>Past teaching runs</h5>
      <p className="insight-muted">
        Click any run. Training score is simulated — not proof. The proof is the
        suggestion beside the next available real draw after it was served.
      </p>
      {experiments.length === 0 ? (
        <p>No teaching runs yet. Teach the app first, then runs show up here.</p>
      ) : (
        <div className="table-responsive">
          <table className="table table-sm insight-table">
            <thead>
              <tr>
                <th>Run</th>
                <th>Game</th>
                <th>Status</th>
                <th>Training score (simulated)</th>
                <th>What happened</th>
                <th>When</th>
              </tr>
            </thead>
            <tbody>
              {experiments.map((exp) => {
                const isSelected = selectedId === exp.experiment_id;
                return (
                  <tr
                    key={exp.experiment_id}
                    data-testid="experiment-row"
                    onClick={() => choose(exp)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        choose(exp);
                      }
                    }}
                    tabIndex={0}
                    aria-selected={isSelected}
                    title="Click: suggestion vs following real draw"
                    style={{ cursor: 'pointer', background: isSelected ? 'var(--ip-line, #eee)' : undefined }}
                  >
                    <td title={exp.experiment_id}>{String(exp.experiment_id || '').slice(0, 8)}...</td>
                    <td>{exp.game}</td>
                    <td>{exp.status || 'N/A'}</td>
                    <td>{trainingScore(exp)}</td>
                    <td>{exp.description || exp.message || exp.error || 'Click for suggestion vs reality'}</td>
                    <td>{formatExperimentTimestamp(exp)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {selected && (
        <ExperimentProofDetail
          experiment={selected}
          proof={proof}
          loading={loading}
          error={error}
          onClose={() => choose(selected)}
        />
      )}
    </div>
  );
}
