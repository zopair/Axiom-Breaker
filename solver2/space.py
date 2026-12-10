"""The program space, and behaviours rather than programs.

Two different programs can produce the same grid on every task we look at. For
deciding whether the evidence is sufficient, what matters is the set of distinct
behaviours consistent with the support pairs, not the number of programs.
"""
import itertools

from solver import dsl

MAX_DEPTH = 2
PRIMITIVES = dsl.PRIMITIVES


def programs(max_depth=MAX_DEPTH):
    yield ()
    for name in dsl.PRIMITIVES:
        yield (name,)
    if max_depth >= 2:
        for first in dsl.PRIMITIVES:
            for second in dsl.PRIMITIVES:
                yield (first, second)


def behaviour(program, grids):
    return tuple(dsl.apply_program(program, grid) for grid in grids)


def consistent(program, support_inputs, support_outputs):
    for grid, expected in zip(support_inputs, support_outputs):
        if dsl.apply_program(program, grid) != expected:
            return False
    return True


def consistent_behaviours(support_inputs, support_outputs, query_inputs, max_depth=MAX_DEPTH):
    """Distinct behaviours on the query inputs, among programs fitting the support.

    Returns a list of tuples; each tuple is the program's predictions for the
    query inputs, so two entries differ exactly where the programs disagree.
    """
    seen = []
    for program in programs(max_depth):
        if not consistent(program, support_inputs, support_outputs):
            continue
        signature = tuple(dsl.apply_program(program, grid) for grid in query_inputs)
        if signature not in seen:
            seen.append(signature)
    return seen


def count_consistent_programs(support_inputs, support_outputs, max_depth=MAX_DEPTH):
    return sum(1 for program in programs(max_depth)
               if consistent(program, support_inputs, support_outputs))
