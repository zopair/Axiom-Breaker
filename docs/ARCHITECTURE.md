# Architecture

```mermaid
flowchart TD
 S[Skeptic hypotheses] --> E[Bounded AST Evolver]
 K[SQLite Knowledge Vault] --> E
 E --> V[Independent Verifier]
 V -->|verified evidence| K
 E --> B[Benchmark reports]
```

The interpreter supports a small explicit AST vocabulary and never evaluates arbitrary Python. SQLite persists JSON ASTs, domain limits, fidelity, compression, usage, and evidence. The optional Ollama adapter is disabled by default and suggestion-only.
