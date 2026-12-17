import React, { useEffect, useMemo, useRef, useState } from 'react';
import SimpleIcon from './SimpleIcon';
import {
  WORKFLOWS,
  QUESTIONS,
  ALL_GAMES_VALUE,
  workflowById,
  prettyGame,
  pathLength,
  applicableCards,
  followUps,
} from './guidedConfig';

export { prettyGame };

/**
 * GuidedPath — one plain question at a time, driven by data.
 * Questions, answers, and workflows live in guidedConfig.js;
 * this component only walks that data. New games, workflows, or
 * questions slot in as config rows — no new screens, and step
 * counts are counted from the path taken, never hardcoded.
 * For a 48-year-old trying to figure it out: big tap answers,
 * plain words only, Back always there, and the conversation
 * never ends — after Done it asks "What next?" and loops.
 * Topic cards fade in when they apply and fade out when the
 * topic changes (no animation with prefers-reduced-motion).
 * Cards below stay for direct access.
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

  // Topic cards fade out when the topic changes: keep the old row
  // briefly (plain divs, hidden from taps and screen readers) while
  // the new row fades in. Reduced motion: no wait, no animation.
  const cards = workflow ? applicableCards(workflow, workflows) : [];
  const cardsKey = cards.map((w) => w.id).join(',');
  const prevCardsRef = useRef([]);
  const [leavingCards, setLeavingCards] = useState([]);
  useEffect(() => {
    const prev = prevCardsRef.current;
    const prevKey = prev.map((w) => w.id).join(',');
    if (prev.length && prevKey !== cardsKey) {
      const reduced = typeof window !== 'undefined'
        && window.matchMedia
        && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      if (!reduced) {
        setLeavingCards(prev);
        const t = setTimeout(() => setLeavingCards([]), 320);
        prevCardsRef.current = cards;
        return () => clearTimeout(t);
      }
    }
    prevCardsRef.current = cards;
    return undefined;
  }, [cardsKey]);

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
  const goToWorkflow = (target, keepGame = true) => {
    setOpened(false);
    setAnswers(target.primary
      ? [target.id, ...(keepGame && target.askGame && gameAnswer ? [gameAnswer] : [])]
      : ['more', target.id, ...(keepGame && target.askGame && gameAnswer ? [gameAnswer] : [])]);
  };
  const anotherGame = () => {
    // Same workflow, back to "Which game?" — conversation loops.
    setOpened(false);
    setAnswers((prev) => prev.slice(0, workflow.primary ? 1 : 2));
  };
  const followUpAction = (f) => {
    if (f.kind === 'next' || f.kind === 'ask') return () => goToWorkflow(f.workflow);
    if (f.kind === 'another-game') return anotherGame;
    return startOver;
  };
  const followUpIcon = (f) => {
    if (f.workflow) return f.workflow.icon;
    if (f.kind === 'another-game') return 'ticket';
    return 'search';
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
    // The conversation doesn't end: Done, then "What next?" loops.
    body = (
      <>
        <h2 className="guided-question">{QUESTIONS.whatNext}</h2>
        <p className="guided-done-text">
          {QUESTIONS.done}{' '}
          {workflow.doneText.replace('{game}', prettyGame(gameAnswer))}
        </p>
        <div className="guided-answers">
          {followUps(workflow, workflows).map((f, i) => answerButton(
            f.kind, followUpIcon(f), f.label, f.hint || null,
            followUpAction(f), i === 0,
          ))}
        </div>
      </>
    );
  }

  const screenKey = opened
    ? `what-next-${workflow ? workflow.id : ''}-${gameAnswer || ''}`
    : answers.join('/') || 'start';

  return (
    <section className="guided-path" aria-label="Step by step guide">
      <div className="guided-top">
        <span className="guided-progress">
          {opened ? 'Keep going' : `Step ${step} of ${totalSteps}`}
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
      <div key={screenKey} className="guided-screen">{body}</div>
      {workflow && (
        <div className="guided-applicable" aria-label="Cards that fit this">
          <p className="guided-applicable-title">Cards that fit this:</p>
          <div className="guided-applicable-row">
            {cards.map((w, i) => (
              <button
                key={`${workflow.id}-${w.id}`}
                type="button"
                className="guided-applicable-card"
                style={{ animationDelay: `${i * 70}ms` }}
                onClick={() => onOpenSection && onOpenSection(w.section)}
              >
                <SimpleIcon name={w.icon} size={26} />
                <span>{w.label}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      {leavingCards.length > 0 && (
        <div className="guided-applicable guided-applicable-leaving" aria-hidden="true">
          <div className="guided-applicable-row">
            {leavingCards.map((w) => (
              <span key={`leaving-${w.id}`} className="guided-applicable-card">
                <SimpleIcon name={w.icon} size={26} />
                <span>{w.label}</span>
              </span>
            ))}
          </div>
        </div>
      )}
      <p className="guided-note">You can also tap any card below to go straight there.</p>
    </section>
  );
}
