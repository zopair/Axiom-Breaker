"""A small term language.

Terms are nested tuples so they print canonically, compare exactly and hash.
Numbers are kept exact when they are integers, and everything is evaluated in
floating point for counterexample search only, never for verification.
"""
import math

UNARY = ("sin", "cos", "exp", "log", "sqrt", "neg")
BINARY = ("+", "-", "*", "/", "^")

SPECIAL_POINTS = (-2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0, 3.0, 10.0)


def var(name):
    return ("v", name)


def num(value):
    return ("n", value)


def op(symbol, *args):
    return (symbol,) + tuple(args)


def is_atom(term):
    return term[0] in ("v", "n")


def variables(term, acc=None):
    acc = set() if acc is None else acc
    if term[0] == "v":
        acc.add(term[1])
    elif term[0] != "n":
        for arg in term[1:]:
            variables(arg, acc)
    return acc


def positions(term, prefix=()):
    yield prefix
    if is_atom(term):
        return
    for index, arg in enumerate(term[1:]):
        yield from positions(arg, prefix + (index,))


def subterm(term, position):
    for index in position:
        term = term[index + 1]
    return term


def replace(term, position, new):
    if not position:
        return new
    index = position[0]
    args = list(term[1:])
    args[index] = replace(args[index], position[1:], new)
    return (term[0],) + tuple(args)


def evaluate(term, env):
    """Float value, or None when the term leaves its domain."""
    tag = term[0]
    if tag == "n":
        return float(term[1])
    if tag == "v":
        return env.get(term[1])
    if tag == "neg":
        value = evaluate(term[1], env)
        return None if value is None else -value
    if tag == "sin":
        value = evaluate(term[1], env)
        return None if value is None else math.sin(value)
    if tag == "cos":
        value = evaluate(term[1], env)
        return None if value is None else math.cos(value)
    if tag == "exp":
        value = evaluate(term[1], env)
        if value is None or value > 700:
            return None
        return math.exp(value)
    if tag == "log":
        value = evaluate(term[1], env)
        if value is None or value <= 0:
            return None
        return math.log(value)
    if tag == "sqrt":
        value = evaluate(term[1], env)
        if value is None or value < 0:
            return None
        return math.sqrt(value)
    left = evaluate(term[1], env)
    right = evaluate(term[2], env)
    if left is None or right is None:
        return None
    if tag == "+":
        return left + right
    if tag == "-":
        return left - right
    if tag == "*":
        return left * right
    if tag == "/":
        return None if right == 0 else left / right
    if tag == "^":
        try:
            value = left ** right
        except (OverflowError, ZeroDivisionError, ValueError):
            return None
        return None if isinstance(value, complex) else value
    return None


def render(term):
    tag = term[0]
    if tag == "n":
        value = term[1]
        return str(value) if isinstance(value, int) else repr(value)
    if tag == "v":
        return term[1]
    if tag in ("neg",):
        return "(-%s)" % render(term[1])
    if tag in ("sin", "cos", "exp", "log", "sqrt"):
        return "%s(%s)" % (tag, render(term[1]))
    return "(%s %s %s)" % (render(term[1]), tag, render(term[2]))


def show(term):
    return render(term)


def grid(names, points=SPECIAL_POINTS):
    """Deterministic sample points over the given variable names."""
    import itertools
    return [dict(zip(names, values)) for values in itertools.product(points, repeat=len(names))]


def variables(term):
    """Sorted variable names occurring in a term."""
    names = set()

    def walk(node):
        if node[0] == "v":
            names.add(node[1])
        elif node[0] not in ("n",):
            for arg in node[1:]:
                walk(arg)

    walk(term)
    return sorted(names)


def size(term):
    if term[0] in ("v", "n"):
        return 1
    return 1 + sum(size(arg) for arg in term[1:])
