# Axiom Breaker

[![CI](https://github.com/zopair/Axiom-Breaker/actions/workflows/benchmark.yml/badge.svg?branch=dev)](https://github.com/zopair/Axiom-Breaker/actions/workflows/benchmark.yml) ![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![Runtime](https://img.shields.io/badge/runtime-zero%20dependencies-success) ![Status](https://img.shields.io/badge/status-research%20PoC-orange)

A zero-dependency research prototype for discovering compact symbolic expressions, checking candidate behavior independently, and reusing evidence-backed expressions as structured macros.

## Problem and approach

Repeated analytical tasks can rediscover equivalent rules, while opaque model outputs are difficult to audit. Axiom Breaker represents candidate rules as bounded ASTs, evaluates them against generated data, checks them on independent holdout samples, and persists verified expressions for reuse.

## Architecture

See [architecture](docs/ARCHITECTURE.md), [scientific method](docs/SCIENTIFIC_METHOD.md), and [benchmark protocol](docs/BENCHMARK_PROTOCOL.md).

## Quick start

Python 3.10+ is required. No package installation is needed.

```bash
python -m unittest discover -s tests -v
python main.py
```

The optional local Ollama adapter is off by default and only suggests hypotheses; it never verifies them.

## Benchmarks and limitations

1. Synthetic radial-norm symbolic search with train/holdout numerical checks.
2. Cumulative macro-availability experiment; no improvement is assumed.
3. Synthetic 2x2 grid transformation with train, validation, and holdout exact accuracy.

Finite-sample numerical agreement is not symbolic proof. The grid benchmark is not an ARC-AGI score. Benchmark output is measured at runtime; this README contains no fabricated performance claims. The initial search grammar is deliberately narrow and does not yet implement general subtree crossover, a full genetic population, formal algebraic equivalence, or a learned ARC solver.

## Engineering constraints

- Python standard library only; no paid APIs, hosted services, model downloads, or third-party runtime dependencies.
- No Python `eval` or `exec`; a small interpreter validates the candidate AST.
- Deterministic seeds and bounded time/evaluation/node/depth limits.
- SQLite WAL, schema versioning, parameterized SQL, and persisted evidence.
- Optional local LLM output is untrusted hypothesis input only.

## Proof of Concept & Enterprise Customization Readiness

**Status: Research PoC — Linux CI verification pending.** The prototype demonstrates a narrow, inspectable workflow, not a production scientific-discovery platform. Enterprise customization could extend supported domains, formal verification, dataset governance, and experiment orchestration after independent evaluation.

## Changelog

- 0.1.0 — Initial symbolic search, verifier, SQLite knowledge vault, synthetic benchmarks, and CI workflow.

## Intellectual Property & Authorship

Copyright © 2026 **Aly Hussein Zopair (علي حسين زبير ALY HUSSEIN ZOPAIR)**. See [MIT License](LICENSE).

## Neuro-Symbolic Discovery & Compression Loop

`discovery/main.py` is a single-file, standard-library implementation of the four pillars:
a **skeptic** that critiques a theory and, with no API key, falls back to a
deterministic residual-signature analysis; an **evolver** doing genetic
programming over expression trees and grid programs with parsimony pressure
(`loss = error + 0.0007 * node_count`); a **closed loop** that feeds failures back
to the skeptic and re-evolves; and a **vault** that stores verified laws in SQLite
(`axiom_knowledge.db`) and re-injects them as single-node macro primitives.

Acceptance uses two gates, not one: held-out fidelity (R-squared) at or above
0.9995 **and** worst-case relative error at or below 1%. The second gate exists
because a wrong functional form can pass R-squared; during development
`m0 / cos(v)` scored 0.9991 against the relativistic-mass law and was rejected on
a 3% relative error.

### Execution Environment & Verification Note

Every number in this section and in `benchmark_report.md` was measured in a local,
deterministic run of `python discovery/main.py` in an isolated environment: no network call,
no model download, no API key. The discovered rule and the verbose human baseline
are measured through the same functions on the same rows in the same process, and
held-out rows are never shown to the evolver. `.github/workflows/discovery-benchmark.yml` is
attached as a ready template for automated runs; while the account's Actions
billing flag is off, no job starts, and nothing here is a CI result.

### Benchmark results (local run, 51.4 s total)

| benchmark | verdict | numbers |
|---|---|---|
| Feynman I.18.4 torque | PROVED | discovered `sin(x2) * (x1 * x0)`, 6 nodes vs 6 in the human form, held-out fidelity 1.000000, worst relative error 0.000000 |
| Feynman I.39.22 ideal gas | PROVED | discovered `x2 / ((x3 / x0) / x1)`, 7 nodes vs 7, held-out fidelity 1.000000, worst relative error 0.000000 |
| Feynman I.12.2 Coulomb | FAILED / NO GAIN | best held-out fidelity 0.760252; the search never found the `1/r^2` structure |
| Feynman I.10.7 relativistic mass | FAILED / NO GAIN | `x0 / cos(x1)` at fidelity 0.999104 but 3.05% worst relative error, rejected by the second gate |
| Noise control | NO_RELATIONSHIP | shuffled targets, best held-out fidelity -0.000006, fitted expression `7`; rejection criterion: held-out fidelity below 0.90 |
| Cumulative macro reuse | FAILED / NO GAIN | with vault 0.9557 against 0.9564 without, same 5200 evaluations: the injected macro did not shorten the second search |
| ARC-style grid logic | PROVED (3 of 3) | recolour 1 node vs 5 in the written-out conditional, mirror 2 vs 4, rot180 2 vs 3, all at fidelity 1.000000 |
| Closed loop with skeptic feedback | FAILED / NO GAIN | 2 skeptic calls, best held-out fidelity 0.974888 on the relativistic case |

Two of four Feynman laws are rediscovered from blinded data with no leakage and no
compression gain (equal node counts); the grid rules are compressed 5:1, 2:1 and
1.5:1; the vault did not pay off at this corpus size. The failures are recorded as
failures.
