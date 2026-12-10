"""Ambiguity detection for the E3 solver.

Separated pieces:

- ``space``    the program space and behaviour grouping (imports the primitives
               from ``solver.dsl``; it does not reimplement them)
- ``detect``   the two decision rules: first consistent program, and unanimous
               agreement with abstention when the evidence does not decide
- ``evalgen2`` the frozen task families: identifying, ambiguous, coincidental
- ``verifier2`` four-way scoring against the protocol's required outcome
- ``harness2`` the only place that touches all of them and writes the artifact
"""
