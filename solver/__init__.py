"""Independent E3 solver package.

Three separated pieces, deliberately not sharing code:

- ``dsl``      the solver's own primitive vocabulary, written from scratch
- ``solver``   search over that vocabulary, given support pairs only
- ``verifier`` scoring of predictions against answers it alone holds
- ``evalgen``  the held-out evaluation generator (its rules never reach the solver)
- ``harness``  the only place that touches all of them, and the only place that
               can see query answers
"""
