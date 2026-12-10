"""The solver: induce one program from support pairs, apply it to query inputs.

The solver sees only grids. It receives the support inputs, the support outputs
and the query inputs, and returns one predicted grid per query input. It never
receives a rule name, a family label or a query answer, and it does not import
the evaluation generator, the benchmark package or the reference families.

Search: identity, then every single primitive, then every ordered pair of
primitives, in the fixed order of ``dsl.PRIMITIVES``. The first program that
reproduces every support output is the induced program. If none does, the solver
reports that it found no consistent program and predicts nothing.
"""
from . import dsl

MAX_DEPTH = 2


def programs(max_depth=MAX_DEPTH):
    """Every program up to ``max_depth``, in a fixed deterministic order."""
    yield ()
    depth_one = [(name,) for name in dsl.PRIMITIVES]
    for program in depth_one:
        yield program
    if max_depth >= 2:
        for first in dsl.PRIMITIVES:
            for second in dsl.PRIMITIVES:
                yield (first, second)


def induces(support_inputs, support_outputs, program):
    for given, expected in zip(support_inputs, support_outputs):
        if dsl.apply_program(program, given) != dsl.as_grid(expected):
            return False
    return True


def solve(support_inputs, support_outputs, query_inputs, max_depth=MAX_DEPTH):
    """Return {'program': [...], 'predictions': [...], 'consistent': bool}.

    ``program`` is reported for audit only. ``predictions`` is one grid per
    query input, or None when no program was consistent with the support pairs.
    """
    support_inputs = [dsl.as_grid(g) for g in support_inputs]
    support_outputs = [dsl.as_grid(g) for g in support_outputs]
    query_inputs = [dsl.as_grid(g) for g in query_inputs]
    chosen = None
    for program in programs(max_depth):
        if induces(support_inputs, support_outputs, program):
            chosen = program
            break
    if chosen is None:
        return {"program": None, "predictions": [None] * len(query_inputs),
                "consistent": False}
    predictions = [dsl.apply_program(chosen, grid) for grid in query_inputs]
    return {"program": list(chosen), "predictions": predictions, "consistent": True}
