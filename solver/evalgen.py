"""Held-out evaluation generator.

The rules below are defined here and nowhere else. The solver never imports this
module, and the harness passes the solver grids only, so neither the rule names
nor the rule definitions travel down the evaluation path.

Two parts, fixed before any run:

- part A: rules that are compositions of the solver's own primitive vocabulary
  but were never present in the development task set
- part B: rules outside that vocabulary, included so that a failure is visible
  rather than hidden by a friendly task set
"""
import random

SIZE = 3


def _rows(grid):
    return tuple(tuple(row) for row in grid)


def _rotate180(grid):
    return _rows([row[::-1] for row in grid[::-1]])


def _flip_vertical(grid):
    return _rows(grid[::-1])


def _shift_left(grid):
    return _rows([row[1:] + row[:1] for row in grid])


def _shift_right(grid):
    return _rows([row[-1:] + row[:-1] for row in grid])


def _transpose_then_invert(grid):
    n = len(grid)
    transposed = [[grid[j][i] for j in range(n)] for i in range(n)]
    return _rows([[1 - cell for cell in row] for row in transposed])


def _rotate270(grid):
    n = len(grid)
    return _rows([[grid[j][n - 1 - i] for j in range(n)] for i in range(n)])


# --- part B: outside the solver's vocabulary --------------------------------

def _border_invert(grid):
    n = len(grid)
    return _rows([[1 - grid[i][j] if (i in (0, n - 1) or j in (0, n - 1)) else grid[i][j]
                   for j in range(n)] for i in range(n)])


def _parity_conditional(grid):
    """Data-dependent: rotate180 when the number of ones is even, flipud when odd.

    No fixed program over the solver's vocabulary can produce this on every grid,
    because the output depends on a global count of the input.
    """
    ones = sum(cell for row in grid for cell in row)
    if ones % 2 == 0:
        return _rotate180(grid)
    return _flip_vertical(grid)


def _diagonal_invert(grid):
    n = len(grid)
    return _rows([[1 - grid[i][j] if i == j else grid[i][j] for j in range(n)]
                  for i in range(n)])


def _add_row_parity(grid):
    n = len(grid)
    return _rows([[(grid[i][j] + i) % 2 for j in range(n)] for i in range(n)])


PART_A = {
    "rotate180": _rotate180,
    "flip_vertical": _flip_vertical,
    "shift_left": _shift_left,
    "shift_right": _shift_right,
    "transpose_then_invert": _transpose_then_invert,
    "rotate270": _rotate270,
}

PART_B = {
    "border_invert": _border_invert,
    "parity_conditional": _parity_conditional,
    "diagonal_invert": _diagonal_invert,
    "add_row_parity": _add_row_parity,
}


def make_grid(rng, size=SIZE):
    return tuple(tuple(rng.randrange(2) for _ in range(size)) for _ in range(size))


def build(seed, rules, support_pairs, queries, size=SIZE):
    """One block per rule: support pairs plus queries with their answers.

    The answers are produced here and are held by the harness. Nothing in the
    returned structure is passed to the solver except the grids, and the harness
    is the only caller that can see the answers.
    """
    rng = random.Random(seed)
    blocks = []
    for rule_name in rules:
        rule = PART_A.get(rule_name) or PART_B[rule_name]
        support = []
        for _ in range(support_pairs):
            grid = make_grid(rng, size)
            support.append({"input": grid, "output": rule(grid)})
        block_queries = []
        for _ in range(queries):
            grid = make_grid(rng, size)
            block_queries.append({"input": grid, "answer": rule(grid)})
        blocks.append({"rule": rule_name, "support": support, "queries": block_queries})
    return {"seed": seed, "size": size, "support_pairs": support_pairs,
            "queries": queries, "blocks": blocks}
