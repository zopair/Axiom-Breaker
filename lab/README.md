# Axiom-Breaker lab: an inventive-agent loop

A small, dependency-free research loop for one question: can an engine produce a
result that is verified automatically, is not a one-step derivation from the
axioms it was given, and compresses more than the reference route.

Everything here runs on the Python standard library. No network, no models, no
paid services.

## What is in the box

| file | what it does |
| --- | --- |
| `lab/terms.py` | the term language, evaluation with domain failure, the sample grid |
| `lab/rules.py` | 17 rewrite axioms with side conditions, first-order matching, generalisation |
| `lab/proof.py` | step checking: every step is recomputed, side conditions must follow from the assumptions |
| `lab/critic.py` | five defect classes: illegal step, dropped side condition, counterexample, undefined in domain, circularity |
| `lab/corpus.py` | 13 statements with the step count of their reference proof, plus 5 flawed theories |
| `lab/engine.py` | bidirectional search, a bridge poser for when it is stuck, structural distance |
| `lab/learn.py` | turns a proved statement into a generalised lemma after replaying it under substitutions |
| `lab/widen.py` | proposes weaker side conditions and keeps only what survives the critic |
| `lab/harness.py` | one config in, one raw artifact out, with the protocol hash |
| `lab/iterate.py` | the whole ladder: baseline, lemma reuse, widening, learned side condition |
| `lab/tests/test_lab.py` | nine invariants the loop depends on |

## Run it

```
python3 lab/tests/test_lab.py
python3 -m lab.iterate
```

Artifacts land in `artifacts/raw/`, one JSON per iteration plus `summary.json`.

## Iteration 1: baseline

Search only, no reuse. Study 7/8 verified at 20 steps against 22 in the
references; held-out 3/5 at 6 steps against 6. Critic 5/5. A search over axioms
reproduces the reference route; it does not beat it.

## Iteration 2: lemmas from its own proofs

Six lemmas, generalised over their variables, each replayed under three
substitutions before admission, and none learned from the held-out group. Study
8/8 at 24 steps against 32; held-out 3/5 at 3 steps against 6, all through a
lemma learned from a different statement. `(x+1)^2` went from not found to 5
steps against 10.

A lemma may never prove the statement it was learned from; without that guard
the first run of this iteration reported seven one-step proofs that were the
vault proving each statement with its own lemma.

## Iteration 3: widening

Ten proposals to weaken a side condition. Nine refuted with a concrete point,
one true but not re-derivable.

## Iteration 4: a learned side condition

The survivor of iteration 3 asked for one missing inference, "a nonzero square
is positive". It was checked on 8 nonzero samples, not proved, and added to the
assumption closure. The widening then proves in one step. Nine still refuted.

## Iteration 5: reach, and where it stops

Two attempts to reach the two-variable binomials, both negative:

* canonical-form dedupe under commutativity and associativity explores the same
  node count in twice the time and prunes the node the route needs; `(x+1)^2`
  went from 5 steps to not found. Kept as a switch, off by default.
* bridge posing, which invents an intermediate statement between the two search
  frontiers, found no bridge after 6 attempts and 480k nodes.

The limit is the branching factor, about a hundred legal steps per term, not
depth and not knowledge. Reordering stays a paid step: making it free would
shorten proofs and break the like-for-like comparison with the reference step
counts.

## What this does not show

The corpus is a rewrite system for algebraic identities, and the loop's wins are
compression and reuse inside it. It has not produced a statement that was not
already in the corpus, and nothing here is a new theorem. Generalisation of a
lemma is justified by the axioms being universally quantified and by replaying
the derivation under substitutions; that is evidence, not a proof of the
metatheorem. Every numeric check is a sample over a fixed grid, never a proof.
