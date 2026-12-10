"""Benchmark tooling for the Axiom-Breaker protocol.

New package, added on the execution branch only. Nothing here modifies or
imports the search engine's decision logic: ``axiom/`` is untouched and only
the runner (added in a later cycle) is allowed to import it. The statistics,
verification, leakage auditing and protocol modules are standard library only,
which is the repository's stated dependency policy (requirements.txt).
"""
__version__ = "0.1.0"
__all__ = ["stats", "verify", "leak_audit", "protocol"]
