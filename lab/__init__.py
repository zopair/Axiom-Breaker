"""Inventive loop: critique, alternative, shortcut, and reuse, on a small formal corpus.

The pieces:

- ``terms``   a small term language with exact printing and numeric evaluation
- ``rules``   the axiom library as named rewrite rules with side conditions
- ``proof``   one-step verification: a step is legal only if it is one rule
              application at one position, with its side conditions implied by
              the assumptions in force
- ``critic``  the refuter: a counterexample, an unjustified step, a dropped side
              condition or a circular use of the claim itself
- ``corpus``  frozen prior knowledge: identities with reference proofs, and
              flawed theories that must be refuted
- ``engine``  the invention loop: prove a claim from the axioms, reuse proved
              lemmas, and try to widen the domain
- ``harness`` one frozen protocol in, one raw artifact out
"""
