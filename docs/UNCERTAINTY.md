# Measured uncertainty — research and honest leverage

Search run 2026-12-22, quantified by source (Google Search is the
catch-all, open-by-hand with these exact queries — never scraped):
- "Heisenberg uncertainty principle recent breakthrough 2025 2026 solutions" — 5 results returned
- "prime number mapping recent discovery 2025 prime patterns" — 5 results returned
- "regression breakthrough machine learning 2025 uncertainty calibration conformal" — 4 results returned

## Heisenberg solutions, recent
- Modular position/momentum (Sydney/UK, *Science Advances* 2025):
  commuting modular operators redistribute uncertainty into a sensing
  range that does not matter; Heisenberg is not broken, uncertainty is
  moved. Leverage here: the conformal-style set moves uncertainty into
  set width instead of pretending one set is certain.
  https://physicsworld.com/a/precision-sensing-experiment-manipulates-heisenbergs-uncertainty-principle/
- Correlation–disturbance bound (2026) and tight qubit uncertainty
  (2025): see research write-up. Leverage: tuning lift vs real lift,
  both numbers shown.

## Regression breakthroughs, recent
- ICLR 2025 full conformal prediction for neural regression
  (Gauss-Newton influence): locally adaptive intervals, coverage
  guarantee under exchangeability, often tighter than split conformal.
  https://proceedings.iclr.cc/paper_files/paper/2025/file/f8cd7eb180deb5c6ec876de2b442fa72-Paper-Conference.pdf
- 2025 distribution-free calibrated regression (recalibration +
  conformal): post-hoc calibration wins; finite-sample coverage.
  https://orbi.umons.ac.be/handle/20.500.12907/54123
- Honest limit in this app: our set is conformal-STYLE (coverage of
  past picks), not a coverage guarantee for the next draw — labelled so.

## Prime number mapping, recent discovery
- Ono/Craig/van Ittersum (*PNAS* Sep 2024, reported 2025): integer
  partitions detect primes via infinitely many Diophantine equations —
  a new exact prime criterion, not a draw predictor.
  https://www.scientificAmerican.com/article/mathematicians-hunting-prime-numbers-discover-infinite-new-pattern-for/
- Non-peer-reviewed prime-spiral/symbolic-mapping preprints (2025)
  claim structure; treated as unproven here, never as signal.
- Leverage: prime-mapping readout (pick prime share vs pool prime
  share), descriptive only. A draw does not favour primes.

## No-edge verdict
None of this gives an edge in classical lottery draws. Accuracy is
measured, not an edge; picks never change the odds of a draw.

## Reverse regression set vs current forward regression (measured)

Definition used, plainly: current = forward logistic regression,
P(number hits | pre-draw features). Reverse = regression of the pre-draw
features conditional on hit vs miss, inverted with a ridge-shrunk diagonal
discriminant. Same leak-free features, same 360-draw training window, both
graded only against the following real Take 5 draw. Official NY Open Data
history fetched 2026-12-22: 1,440 draws, 2025-01-01 midday through
2026-12-21 evening.

Walk-forward result, most recent 240 following draws
(2026-08-24 midday through 2026-12-21 evening):

- Agreement: mean overlap 3.27 of 5 numbers; exact same set 11/240
  (4.6%); overlap distribution 0:0, 1:5, 2:33, 3:105, 4:86, 5:11;
  mean Jaccard 0.509; mean score Spearman 0.738. They mostly agree
  because both read the same history — agreement is not independent proof.
- Reality: forward 163 hits (0.679/draw, exact p vs chance 0.214),
  reverse 160 hits (0.667/draw, p 0.301), chance 0.641/draw.
  Forward better on 36 draws, reverse better on 34, tied on 170;
  paired sign p 0.905. No measured winner.
- Where they agree/disagree: agreed slots hit 118/785 (15.0%),
  forward-only slots 45/415 (10.8%), reverse-only slots 42/415 (10.1%),
  chance slot rate 12.8%. Slots inside a draw are not independent, so the
  agreed-slot rate is a diagnostic to keep grading, not an edge claim and
  not a reason to change picks.
- Most recent 120-draw subset: overlap 3.65/5, exact set 10/120;
  forward 0.725/draw (p 0.109), reverse 0.633/draw (p 0.568);
  forward better 20, reverse better 10, tied 90 (sign p 0.099).
  The shorter window disagrees with the 240-draw verdict on which is
  ahead — exactly why neither is promoted.

Useful addition: the reverse set is kept as a measured disagreement
diagnostic (`backend/prediction/chain/reverse_regression.py`), not as a
replacement pick set. It does not get around the accuracy cap.

## Following-draw proof rule

Every suggestion must have a following-draw real-world comparison — that
is the proof. Past-suggestion accuracy and experiment clicks show:
suggestion, next available draw date/session, reality drawn, matched
numbers, hits vs chance — or plainly pending when that draw is not in the
record yet. Critical distinction, shown in the UI: a training/backtest
accuracy score is simulated and is not proof; reality is the suggestion
beside the following real draw. Experiment identity is preserved through
ledger dedupe so clicking an experiment finds its one canonical proof row.
