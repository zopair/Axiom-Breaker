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
