"""The solver's own grid primitives.

Written from scratch for this phase: nothing here imports the benchmark package
or its transform families, so a prediction produced from these primitives is not
a call to the reference transform functions.
"""

PRIMITIVES = (
    "id",
    "rot90",
    "rot180",
    "rot270",
    "fliplr",
    "flipud",
    "transpose",
    "anti_transpose",
    "invert",
    "shift_up",
    "shift_down",
    "shift_left",
    "shift_right",
)


def as_grid(value):
    """A grid as a tuple of tuples of ints, so it is hashable and comparable."""
    return tuple(tuple(int(cell) for cell in row) for row in value)


def _n(grid):
    return len(grid), len(grid[0])


def _id(grid):
    return grid


def _rot90(grid):
    """One clockwise quarter turn: result[i][j] = grid[n-1-j][i]."""
    n, m = _n(grid)
    return tuple(tuple(grid[n - 1 - j][i] for j in range(n)) for i in range(m))


def _rot180(grid):
    return _rot90(_rot90(grid))


def _rot270(grid):
    return _rot90(_rot90(_rot90(grid)))


def _fliplr(grid):
    return tuple(tuple(reversed(row)) for row in grid)


def _flipud(grid):
    return tuple(reversed(grid))


def _transpose(grid):
    n, m = _n(grid)
    return tuple(tuple(grid[j][i] for j in range(n)) for i in range(m))


def _anti_transpose(grid):
    """Reflection across the anti-diagonal: result[i][j] = grid[m-1-j][n-1-i]."""
    n, m = _n(grid)
    return tuple(tuple(grid[m - 1 - j][n - 1 - i] for j in range(n)) for i in range(m))


def _invert(grid):
    return tuple(tuple(1 - cell for cell in row) for row in grid)


def _shift_up(grid):
    return tuple(grid[1:]) + (grid[0],)


def _shift_down(grid):
    return (grid[-1],) + tuple(grid[:-1])


def _shift_left(grid):
    return tuple(row[1:] + row[:1] for row in grid)


def _shift_right(grid):
    return tuple(row[-1:] + row[:-1] for row in grid)


FUNCTIONS = {
    "id": _id,
    "rot90": _rot90,
    "rot180": _rot180,
    "rot270": _rot270,
    "fliplr": _fliplr,
    "flipud": _flipud,
    "transpose": _transpose,
    "anti_transpose": _anti_transpose,
    "invert": _invert,
    "shift_up": _shift_up,
    "shift_down": _shift_down,
    "shift_left": _shift_left,
    "shift_right": _shift_right,
}


def apply(name, grid):
    return FUNCTIONS[name](as_grid(grid))


def apply_program(program, grid):
    """Apply a program (a sequence of primitive names) left to right."""
    out = as_grid(grid)
    for name in program:
        out = FUNCTIONS[name](out)
    return out
