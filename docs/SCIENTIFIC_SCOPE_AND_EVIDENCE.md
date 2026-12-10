# Scientific scope, evidence, and limitations

**Project:** Axiom Breaker  
**Evidence cut-off:** 2026-12-10  
**Status:** exploratory research proof of concept; not independently validated as a scientific-discovery system.

## 1. Scope of the claim

Axiom Breaker is a research software prototype that explores bounded symbolic-expression search, restricted AST evaluation, finite-sample checking, and structured reuse of previously checked expressions.

The defensible claim is narrow:

> The repository implements an inspectable, resource-bounded symbolic-search workflow and includes small synthetic experiments that expose specific strengths and failure modes of finite-support program inference.

This is not equivalent to claiming that the system discovers new scientific laws, learns arbitrary transformations, reasons generally, or produces formally verified results.

## 2. Evidence map

| Evidence | What it supports | What it does not support |
|---|---|---|
| Core engine and its tests | The implemented code paths satisfy the assertions covered by those tests. | Scientific validity, correctness outside tested cases, or superiority to other systems. |
| Radial-norm synthetic search | A target expression was found within the configured finite grammar and search budget; numerical checks were recorded on finite generated samples. | Discovery of a previously unknown law, exhaustive search, or symbolic equivalence. |
| Macro-availability experiment | The recorded macro and search behavior under the tested setup. | A general memory benefit or causal improvement over a fair, independently matched baseline. |
| Descriptive E3 dataset | A reproducible synthetic task collection and its recorded structural properties. | Solver accuracy, learning, or generalization to unseen rule families. The six families appear across all splits. |
| Independent solver pilot | The enumerative solver's behavior on the exact constructed 3×3 binary-grid tasks and vocabulary recorded in its report. | Broad generalization, an ARC-AGI result, or performance on unrestricted program synthesis. |
| Ambiguity/abstention experiment | The behavior of two decision rules on the exact identifying, ambiguous, and coincidental-fit tasks constructed for that experiment. | A general guarantee that unanimity implies correctness or that coincidental fits can be detected. |

Detailed source reports:
- [Final descriptive benchmark report](https://github.com/zopair/Axiom-Breaker/blob/research/benchmark-execution-v1/reports/final-descriptive-report-ar.md)
- [Independent solver pilot report](https://github.com/zopair/Axiom-Breaker/blob/research/e3-independent-solver-v1/reports/e3-solver-pilot-report-ar.md)
- [Ambiguity experiment report](https://github.com/zopair/Axiom-Breaker/blob/research/e3-solver-ambiguity-v1/reports/e3-ambiguity-report-ar.md)

The solver and ambiguity harnesses are separate research artifacts. Their results must not be described as results of the core `axiom/*` engine.

## 3. Exact interpretation of the solver pilot

The pilot enumerated a finite program space consisting of identity, 13 primitive operations, and ordered pairs of operations, with maximum program depth two. It used 3×3 binary grids and three support pairs per task.

Reported outcomes:
- In-vocabulary group: 48/48 query predictions correct across six constructed rules.
- Out-of-vocabulary group: 3/32 query predictions correct across four constructed rules; three rules had no support-consistent program, while one rule yielded a wrong but support-consistent program.

The in-vocabulary result shows that this particular enumerator recovered the intended programs on these tasks. It does not demonstrate out-of-vocabulary learning: the vocabulary was deliberately limited, and the task authors knew the operation families.

The out-of-vocabulary failure is scientifically important. A program that agrees with a small support set is only consistent with those observations. It is not thereby established as the true generating rule.

## 4. Exact interpretation of the ambiguity experiment

The `unanimous` decision rule predicts only when all distinct behaviors represented by support-consistent programs agree on the evaluated query inputs; otherwise it abstains.

On the constructed tasks:
- Identifying: 16/16 correct predictions.
- Ambiguous: 24/24 correct abstentions.
- Coincidental-fit: 16/16 wrong predictions.

The result supports a narrow conclusion: checking disagreement among the available support-consistent behaviors can detect the particular ambiguity constructed in this experiment.

It does not solve the case where only one incorrect behavior remains consistent with the observed support. Agreement inside a limited hypothesis space does not establish that the true rule is represented in that space. This is a structural limitation, not a minor implementation caveat.

## 5. Reproducibility and audit requirements

For any future result intended to support a scientific claim, record at minimum:
1. The research question and the exact claim being tested.
2. A protocol fixed before observing evaluation outcomes.
3. Dataset generation rules, provenance, version, and cryptographic hashes.
4. Train/validation/test split logic and the unit of separation (for example, task, rule, or rule family).
5. Seeds, budgets, software versions, environment, and hardware where relevant.
6. Raw outputs, failure cases, abstentions, exclusions, and all deviations from protocol.
7. Independent verification logic and the boundary between solver-visible inputs and verifier-only answers.
8. Appropriate baselines and a fair comparison design before claiming improvement or superiority.
9. Uncertainty analysis and a justified sample-size strategy before making population-level or statistical claims.
10. A clear statement of what the experiment cannot establish.

A hash demonstrates byte-level identity of the hashed artifact; it does not by itself prove that a protocol was chosen before outcomes were seen, that the data are unbiased, or that the experiment is scientifically valid.

## 6. Terminology policy

Use:
- "candidate" or "hypothesis" until independently established;
- "finite-sample agreement" rather than "proof";
- "constructed task set" rather than "benchmark performance" where appropriate;
- "in-vocabulary task" and "out-of-vocabulary task" with the vocabulary defined;
- "abstention" only when the system explicitly declines to predict;
- "descriptive result" when the design does not support inferential statistics.

Do not claim, based on the current evidence:
- discovery of new scientific laws;
- formal proof or symbolic equivalence;
- general intelligence, autonomous scientific reasoning, or universal learning;
- generalization to unseen rule families;
- ARC-AGI performance or score;
- statistically significant improvement, superiority, or general memory benefit;
- production readiness or independently validated scientific utility.

## 7. Current research status

The descriptive benchmark, independent solver pilot, and ambiguity experiment are documented as bounded research stages. Their reports should be preserved as historical evidence. Re-running them without a new, justified research question adds no scientific value and risks confusing exploratory results with confirmatory evidence.

A future research stage should be opened only with a new protocol that addresses a specific unresolved limitation, uses independently designed tasks or data where feasible, and defines the claim and falsification conditions in advance.
