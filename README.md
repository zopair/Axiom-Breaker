# Axiom Breaker

[![CI](https://github.com/zopair/Axiom-Breaker/actions/workflows/benchmark.yml/badge.svg?branch=dev)](https://github.com/zopair/Axiom-Breaker/actions/workflows/benchmark.yml) ![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![Runtime](https://img.shields.io/badge/runtime-zero%20dependencies-success) ![Status](https://img.shields.io/badge/status-research%20PoC-orange)

A zero-dependency research prototype for bounded symbolic program search, finite-sample candidate checking, and evidence-backed expression reuse. The repository also contains isolated research harnesses used to examine benchmark validity and the limits of small-support program inference.

**Scientific status:** an exploratory proof of concept. The available experiments do not establish general scientific discovery, reliable out-of-vocabulary generalization, formal equivalence, or superiority over established methods.

## Research question and approach

The core engine represents candidate expressions as bounded abstract syntax trees (ASTs), evaluates them with a restricted interpreter, checks candidate behavior on generated holdout samples, and stores verified expressions as structured macros. The research harnesses separately test what finite observations can and cannot establish about candidate programs.

A candidate that fits observed examples is a hypothesis. It is not a proven law: finite-sample agreement does not establish symbolic equivalence or correctness on all possible inputs.

## Architecture and methods

- [Architecture](docs/ARCHITECTURE.md)
- [Scientific method](docs/SCIENTIFIC_METHOD.md)
- [Benchmark protocol](docs/BENCHMARK_PROTOCOL.md)
- [Scientific scope, evidence and limitations](docs/SCIENTIFIC_SCOPE_AND_EVIDENCE.md)
- [Research governance, authorship and licensing](docs/RESEARCH_GOVERNANCE.md)

## Research evidence

The following reports are descriptive results from separate research branches. They are not evidence that the core `axiom/*` engine has solved the grid tasks.

- [Final descriptive benchmark report](https://github.com/zopair/Axiom-Breaker/blob/research/benchmark-execution-v1/reports/final-descriptive-report-ar.md)
- [Independent solver pilot](https://github.com/zopair/Axiom-Breaker/blob/research/e3-independent-solver-v1/reports/e3-solver-pilot-report-ar.md)
- [Ambiguity and abstention experiment](https://github.com/zopair/Axiom-Breaker/blob/research/e3-solver-ambiguity-v1/reports/e3-ambiguity-report-ar.md)

### What the reported experiments show

- The descriptive benchmark phase records reproducible synthetic artifacts, but its E3 dataset uses splits within each of six rule families; the same families occur in train, validation, and test. It therefore does **not** test generalization to unseen rule families.
- In a separate, deliberately small 3×3 binary-grid solver pilot, the independent enumerative solver solved 48/48 queries for six rules inside its 13-primitive vocabulary, but only 3/32 queries across four rules outside that vocabulary. One out-of-vocabulary rule produced a wrong but support-consistent hypothesis.
- In the ambiguity experiment, unanimous agreement among support-consistent behaviors led to 24/24 correct abstentions on constructed ambiguous queries, with 16/16 correct predictions on identifying queries. It still made 16/16 wrong predictions on deliberately constructed coincidental-fit queries, where only one incorrect behavior matched the small support set.

These are outcomes on small, constructed, single-seed task sets—not population estimates, benchmark scores, or evidence of broad capability. The solver experiments are separate from the core engine and must not be attributed to it.

## Limitations and non-claims

- Finite-sample numerical agreement is not a formal proof of symbolic equivalence.
- A single support-consistent program can still be wrong; agreement within a limited hypothesis space does not prove that the space contains the true rule.
- The symbolic grammar and solver vocabulary are narrow and bounded.
- The solver pilot used 3×3 binary grids, programs of depth at most two, 13 primitive operations, three support pairs, and small constructed task sets.
- The descriptive E3 split is within rule families, not by held-out rule family.
- No official ARC-AGI evaluation was conducted; no ARC-AGI score is claimed.
- No statistically powered comparison, external baseline comparison, or generalization claim is established by these experiments.
- The current evidence does not establish autonomous scientific discovery or production readiness.

## Quick start

Python 3.10+ is required. No package installation is needed for the core project.

```bash
python -m unittest discover -s tests -v
python main.py
```

The optional local Ollama adapter is disabled by default and only suggests hypotheses; it does not verify them.

## Engineering constraints

- Core runtime uses the Python standard library; no paid APIs or hosted services are required.
- No Python `eval` or `exec`; a restricted interpreter evaluates candidate ASTs.
- Deterministic seeds and bounded time/evaluation/node/depth limits.
- SQLite WAL, schema versioning, parameterized SQL, and persisted evidence.
- Optional local LLM output is untrusted hypothesis input only.

## Proof of Concept & Enterprise Customization Readiness

**Status: Research PoC — not production validated.** The repository demonstrates a narrow, inspectable workflow and a set of research controls. It is not a validated scientific-discovery platform. Any enterprise adaptation would require domain-specific datasets, independent evaluation, suitable formal or statistical validation, and operational review.

## Changelog

- 0.1.0 — Initial symbolic search, verifier, SQLite knowledge vault, synthetic benchmarks, and CI workflow.
- Research governance v1 — Added explicit scientific claim boundaries, citation metadata, authorship and licensing guidance.

## Intellectual Property & Authorship

Copyright © 2026 **Aly Hussein Zopair (علي حسين زبير ALY HUSSEIN ZOPAIR)** for original project materials authored by the named author, subject to the terms of the [MIT License](LICENSE) and third-party rights described in [Research Governance](docs/RESEARCH_GOVERNANCE.md). Copyright attribution does not claim ownership of third-party materials, public-domain material, or general scientific ideas and methods.
