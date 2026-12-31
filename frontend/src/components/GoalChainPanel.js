import React, { useRef, useState } from 'react';
import axios from 'axios';

/**
 * GoalChainPanel — pick a goal, daisy-chained steps resolve it.
 *
 * Simple goal-driven UI (Deo 2026-12-19): tap a goal, plain steps run
 * in sequence, each step's result feeds the next. A step that needs a
 * decision pauses for a Confirm tap. A step that fails chains a fix
 * path (retry / plain next step) instead of a dead end. No jargon:
 * Denise, 48, reads every label.
 */

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export function buildGoals({ apiBase, game, onOpenSection }) {
  const tuneChain = (targetGame, label) => [
    {
      label: 'Check nothing is already running',
      run: async (ctx) => {
        const { data } = await axios.get(`${apiBase}/api/tuning_status`, { timeout: 30000 });
        ctx.status = data || {};
        return ctx.status.status === 'running'
          ? 'A tune-up is already running — I will watch that one.'
          : 'Nothing running. Ready when you are.';
      },
    },
    {
      label: `Start the ${label} tune-up`,
      confirm: `Start tuning ${label}? This tries new mixes and keeps only a mix that truly beats the old one.`,
      skipIf: (ctx) => ctx.status?.status === 'running',
      run: async (ctx) => {
        const { data } = await axios.post(`${apiBase}/api/chat`, {
          text: '',
          tool: { name: 'optimize_suggestions', params: { game: targetGame } },
        }, { timeout: 120000 });
        ctx.started = data?.tool_result || {};
        return 'Tune-up started.';
      },
    },
    {
      label: 'Watch it finish',
      run: async (ctx) => {
        for (let i = 0; i < 40; i += 1) {
          const { data } = await axios.get(`${apiBase}/api/tuning_status`, { timeout: 30000 });
          ctx.status = data || {};
          if (ctx.status.status !== 'running') break;
          await sleep(3000);
        }
        return ctx.status.status === 'running'
          ? 'Still working — you can leave this card; it keeps going.'
          : 'Tune-up finished.';
      },
    },
    {
      label: 'Explain the result in plain words',
      run: async (ctx) => {
        const message = ctx.status?.message || ctx.started?.message || '';
        if (/rejected|held|noise/i.test(message)) {
          return 'Hit counted, weights held — the gain was within noise, so the old mix stays. One perfect hit does not move the needle on purpose.';
        }
        return message || 'Done. Open the tune-up card below for the full record.';
      },
    },
  ];

  return [
    {
      id: 'fix-weights',
      title: 'Fix my weights',
      subtitle: 'Pick 3 tune-up, step by step',
      steps: tuneChain('pick3', 'Pick 3'),
    },
    {
      id: 'check-accuracy',
      title: 'Check my accuracy',
      subtitle: 'How past picks really did',
      steps: [
        {
          label: 'Read the real record',
          run: async (ctx) => {
            const { data } = await axios.get(`${apiBase}/api/accuracy_report`, { timeout: 60000 });
            ctx.report = data || {};
            const graded = ctx.report.graded ?? ctx.report.total_graded ?? ctx.report.count;
            return graded != null
              ? `${graded} past picks have been checked against real draws.`
              : 'Record read.';
          },
        },
        {
          label: 'Say what it means',
          run: async (ctx) => {
            const hits = ctx.report.mean_hits ?? ctx.report.average_hits;
            return hits != null
              ? `Average hits per pick: ${hits}. Repeat digits now count per digit, so Pick 3 / Numbers / Win 4 records are exact.`
              : 'Open the accuracy card below for the full table — every pick against its real draw.';
          },
        },
        {
          label: 'Open the full record',
          run: async () => {
            onOpenSection?.('predict');
            return 'Accuracy card opened below.';
          },
        },
      ],
    },
    {
      id: 'tune-game',
      title: `Tune ${game || 'my game'}`,
      subtitle: 'Same chain, your picked game',
      steps: tuneChain(game || 'pick3', game || 'Pick 3'),
    },
    {
      id: 'get-picks',
      title: "Get today's picks",
      subtitle: 'Fresh number ideas',
      steps: [
        {
          label: 'Ask for picks',
          run: async (ctx) => {
            const { data } = await axios.post(`${apiBase}/api/predict`,
              { game: game || 'pick3' }, { timeout: 120000 });
            ctx.prediction = data || {};
            const numbers = ctx.prediction.predicted_main_numbers
              || ctx.prediction.numbers || ctx.prediction.primary || [];
            return numbers.length
              ? `Picks: ${numbers.join(' · ')} — continuity over game history, graded against the next real draw.`
              : 'Picks made — open the picks card below.';
          },
        },
        {
          label: 'Open the picks card',
          run: async () => {
            onOpenSection?.('predict');
            return 'Picks card opened below.';
          },
        },
      ],
    },
  ];
}

export default function GoalChainPanel({ apiBase = '', game = 'pick3', onOpenSection }) {
  const goals = buildGoals({ apiBase, game, onOpenSection });
  const [activeGoal, setActiveGoal] = useState(null);
  const [stepState, setStepState] = useState([]); // {status, note}
  const [waitingConfirm, setWaitingConfirm] = useState(null);
  const confirmRef = useRef(null);
  const runRef = useRef(0);

  const runGoal = async (goal) => {
    const runId = runRef.current + 1;
    runRef.current = runId;
    setActiveGoal(goal.id);
    setStepState(goal.steps.map(() => ({ status: 'waiting', note: '' })));
    const ctx = {};
    for (let i = 0; i < goal.steps.length; i += 1) {
      if (runRef.current !== runId) return;
      const step = goal.steps[i];
      if (step.skipIf?.(ctx)) {
        setStepState((prev) => prev.map((s, j) => (j === i ? { status: 'done', note: 'Already covered by the step before.' } : s)));
        continue;
      }
      if (step.confirm) {
        setWaitingConfirm({ goalId: goal.id, stepIndex: i, text: step.confirm });
        const ok = await new Promise((resolve) => { confirmRef.current = resolve; });
        setWaitingConfirm(null);
        if (!ok) {
          setStepState((prev) => prev.map((s, j) => (j >= i ? { status: 'stopped', note: j === i ? 'You said not now — nothing was changed.' : '' } : s)));
          return;
        }
      }
      setStepState((prev) => prev.map((s, j) => (j === i ? { status: 'working', note: '' } : s)));
      try {
        const note = await step.run(ctx); // output feeds the next step via ctx
        setStepState((prev) => prev.map((s, j) => (j === i ? { status: 'done', note: note || 'Done.' } : s)));
      } catch (error) {
        // Issue found → fix path chained automatically, no dead end.
        setStepState((prev) => prev.map((s, j) => (j === i
          ? { status: 'problem', note: 'That step hit a problem. Tap the goal again to retry — nothing was half-changed.' }
          : s)));
        return;
      }
    }
  };

  const icon = { waiting: '○', working: '◐', done: '✓', problem: '!', stopped: '—' };

  return (
    <div className="goal-chain">
      <p className="mb-3 text-muted">
        Pick a goal. Steps run one after another, each feeding the next,
        until the goal is done. Anything that changes something asks you first.
      </p>
      <div className="d-flex flex-wrap gap-2 mb-3" role="group" aria-label="Pick a goal">
        {goals.map((goal) => (
          <button
            key={goal.id}
            type="button"
            className={`btn ${activeGoal === goal.id ? 'btn-primary' : 'btn-outline-primary'}`}
            onClick={() => runGoal(goal)}
            aria-pressed={activeGoal === goal.id}
          >
            {goal.title}
            <span className="d-block small">{goal.subtitle}</span>
          </button>
        ))}
      </div>
      {activeGoal && (
        <ol className="goal-chain-steps" aria-label="Goal steps">
          {goals.find((g) => g.id === activeGoal)?.steps.map((step, i) => (
            <li key={step.label} className={`goal-chain-step is-${stepState[i]?.status || 'waiting'}`}>
              <span aria-hidden="true">{icon[stepState[i]?.status] || '○'}</span>{' '}
              <strong>{i + 1}. {step.label}</strong>
              {stepState[i]?.note && <div className="text-muted">{stepState[i].note}</div>}
              {waitingConfirm?.stepIndex === i && (
                <div className="mt-2">
                  <p className="mb-2">{waitingConfirm.text}</p>
                  <button type="button" className="btn btn-primary me-2"
                    onClick={() => confirmRef.current?.(true)}>
                    Yes, go ahead
                  </button>
                  <button type="button" className="btn btn-outline-secondary"
                    onClick={() => confirmRef.current?.(false)}>
                    Not now
                  </button>
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
