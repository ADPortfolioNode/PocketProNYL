import React, { useMemo, useState } from 'react';
import SimpleIcon from './SimpleIcon';
import {
  WORKFLOWS,
  QUESTIONS,
  ALL_GAMES_VALUE,
  workflowById,
  prettyGame,
  pathLength,
  applicableCards,
} from './guidedConfig';

export { prettyGame };

/**
 * GuidedPath — one plain question at a time, driven by data.
 * Questions, answers, and workflows live in guidedConfig.js;
 * this component only walks that data. New games, workflows, or
 * questions slot in as config rows — no new screens, and step
 * counts are counted from the path taken, never hardcoded.
 * For a 48-year-old trying to figure it out: big tap answers,
 * plain words only, Back always there, a clear Done screen,
 * and no dead ends. Cards below stay for direct access.
 */
export default function GuidedPath({
  games = [],
  workflows = WORKFLOWS,
  onOpenSection,
  onPickGame,
}) {
  // answers so far, e.g. ['picks'] -> ['picks','take5'] -> opened
  const [answers, setAnswers] = useState([]);
  const [opened, setOpened] = useState(false);

  const primary = workflows.filter((w) => w.primary);
  const rest = workflows.filter((w) => !w.primary);
  const hasMore = rest.length > 0;

  const first = answers[0];
  const workflow = first && first !== 'more'
    ? workflowById(first, workflows)
    : first === 'more' && answers[1]
      ? workflowById(answers[1], workflows)
      : null;
  const gameAnswer = workflow && workflow.askGame
    ? answers[workflow.primary ? 1 : 2]
    : null;

  const totalSteps = workflow
    ? pathLength(workflow)
    : Math.min(...workflows.map(pathLength));
  const step = Math.min(answers.length + 1, totalSteps);

  const gameOptions = useMemo(() => {
    const list = (games || []).filter(Boolean);
    return list.length ? list : [];
  }, [games]);

  const choose = (id) => {
    setOpened(false);
    setAnswers((prev) => [...prev, id]);
  };
  const back = () => {
    setOpened(false);
    setAnswers((prev) => prev.slice(0, -1));
  };
  const startOver = () => {
    setOpened(false);
    setAnswers([]);
  };
  const openWorkflow = () => {
    if (gameAnswer && onPickGame) onPickGame(gameAnswer);
    if (onOpenSection) onOpenSection(workflow.section);
    setOpened(true);
  };
  const goNext = () => {
    const next = workflowById(workflow.next, workflows);
    if (!next) return startOver();
    setOpened(false);
    setAnswers(next.primary
      ? [next.id, ...(next.askGame && gameAnswer ? [gameAnswer] : [])]
      : ['more', next.id, ...(next.askGame && gameAnswer ? [gameAnswer] : [])]);
  };

  const answerButton = (key, icon, label, hint, onClick, main = false) => (
    <button
      key={key}
      type="button"
      className={`guided-answer${main ? ' guided-answer-main' : ''}`}
      onClick={onClick}
    >
      <SimpleIcon name={icon} size={34} />
      <span className="guided-answer-label">{label}</span>
      {hint && <span className="guided-answer-hint">{hint}</span>}
    </button>
  );

  let body = null;
  if (!first) {
    body = (
      <>
        <h2 className="guided-question">{QUESTIONS.start}</h2>
        <div className="guided-answers">
          {primary.map((w) => answerButton(w.id, w.icon, w.label, w.hint, () => choose(w.id)))}
          {hasMore && answerButton('more', 'list', 'More choices', 'Load results, teach the app, and more', () => choose('more'))}
        </div>
      </>
    );
  } else if (first === 'more' && !workflow) {
    body = (
      <>
        <h2 className="guided-question">{QUESTIONS.more}</h2>
        <div className="guided-answers">
          {rest.map((w) => answerButton(w.id, w.icon, w.label, w.hint, () => choose(w.id)))}
        </div>
      </>
    );
  } else if (workflow && workflow.askGame && !gameAnswer) {
    body = (
      <>
        <h2 className="guided-question">{QUESTIONS.game}</h2>
        <div className="guided-answers guided-answers-games">
          {gameOptions.map((g) => answerButton(g, 'ticket', prettyGame(g), null, () => choose(g)))}
          {answerButton(ALL_GAMES_VALUE, 'list', 'All games', 'Not sure? Start here', () => choose(ALL_GAMES_VALUE))}
        </div>
      </>
    );
  } else if (workflow && !opened) {
    body = (
      <>
        <h2 className="guided-question">{QUESTIONS.ready}</h2>
        <p className="guided-done-text">
          {workflow.doneText.replace('{game}', prettyGame(gameAnswer))}
        </p>
        <div className="guided-answers">
          {answerButton('open', 'check', workflow.openLabel, null, openWorkflow, true)}
        </div>
      </>
    );
  } else if (workflow && opened) {
    const next = workflow.next ? workflowById(workflow.next, workflows) : null;
    body = (
      <>
        <h2 className="guided-question">{QUESTIONS.done}</h2>
        <p className="guided-done-text">
          {workflow.doneText.replace('{game}', prettyGame(gameAnswer))}
        </p>
        <div className="guided-answers">
          {next && answerButton('next', next.icon, workflow.nextLabel || next.label, null, goNext)}
          {answerButton('again', 'search', 'Do something else', null, startOver)}
        </div>
      </>
    );
  }

  return (
    <section className="guided-path" aria-label="Step by step guide">
      <div className="guided-top">
        <span className="guided-progress">
          {opened ? 'Done' : `Step ${step} of ${totalSteps}`}
        </span>
        <button
          type="button"
          className="guided-back"
          onClick={back}
          disabled={answers.length === 0 && !opened}
        >
          ← Back
        </button>
        {(answers.length > 0 || opened) && (
          <button type="button" className="guided-back" onClick={startOver}>
            Start over
          </button>
        )}
      </div>
      {body}
      {workflow && (
        <div className="guided-applicable" aria-label="Cards that fit this">
          <p className="guided-applicable-title">Cards that fit this:</p>
          <div className="guided-applicable-row">
            {applicableCards(workflow, workflows).map((w) => (
              <button
                key={w.id}
                type="button"
                className="guided-applicable-card"
                onClick={() => onOpenSection && onOpenSection(w.section)}
              >
                <SimpleIcon name={w.icon} size={26} />
                <span>{w.label}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      <p className="guided-note">You can also tap any card below to go straight there.</p>
    </section>
  );
}
