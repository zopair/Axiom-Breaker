"""The axiom library: named rewrite rules with side conditions.

A rule is a pair of patterns plus the conditions its variables must satisfy.
Patterns use ``("?", name)`` for a variable that matches any subterm, so one
rule covers a family of steps. Nothing here knows about any particular claim.
"""
from . import terms

PATTERN_VAR = "?"


def pattern(name):
    return (PATTERN_VAR, name)


def match(pattern_term, term, bindings=None):
    """First-order match of a pattern against a term. Returns bindings or None."""
    bindings = {} if bindings is None else bindings
    if pattern_term[0] == PATTERN_VAR:
        name = pattern_term[1]
        if name in bindings:
            return bindings if bindings[name] == term else None
        bindings[name] = term
        return bindings
    if pattern_term[0] != term[0]:
        return None
    if pattern_term[0] in ("v", "n"):
        return bindings if pattern_term == term else None
    if len(pattern_term) != len(term):
        return None
    for left, right in zip(pattern_term[1:], term[1:]):
        bindings = match(left, right, bindings)
        if bindings is None:
            return None
    return bindings


def instantiate(pattern_term, bindings):
    if pattern_term[0] == PATTERN_VAR:
        return bindings[pattern_term[1]]
    if pattern_term[0] in ("v", "n"):
        return pattern_term
    return (pattern_term[0],) + tuple(instantiate(arg, bindings)
                                      for arg in pattern_term[1:])


def make_rule(name, lhs, rhs, conditions=(), note=""):
    return {"name": name, "lhs": lhs, "rhs": rhs,
            "conditions": tuple(conditions), "note": note}


def pattern_variables(pattern_term):
    names = set()
    stack = [pattern_term]
    while stack:
        node = stack.pop()
        if node[0] == PATTERN_VAR:
            names.add(node[1])
        elif node[0] not in ("v", "n"):
            stack.extend(node[1:])
    return names


def invertible(rule):
    """A rule runs backwards only when its right side binds every left variable."""
    return pattern_variables(rule["lhs"]) <= pattern_variables(rule["rhs"])


def apply_rule(rule, term, direction="forward"):
    """Every legal one-step application of the rule, as (position, new_term, bindings)."""
    if direction == "reverse" and not invertible(rule):
        return []
    source = rule["lhs"] if direction == "forward" else rule["rhs"]
    target = rule["rhs"] if direction == "forward" else rule["lhs"]
    found = []
    for position in terms.positions(term):
        candidate = terms.subterm(term, position)
        bindings = match(source, candidate)
        if bindings is None:
            continue
        found.append((position, terms.replace(term, position,
                                              instantiate(target, bindings)), bindings))
    return found


def instantiate_conditions(rule, bindings):
    return [(kind, instantiate(arg, bindings)) for kind, arg in rule["conditions"]]


# ---------------------------------------------------------------- the axioms

def _axioms():
    a, b, c = pattern("a"), pattern("b"), pattern("c")
    x = pattern("x")
    rules = [
        make_rule("pythagoras",
                  terms.op("+", terms.op("^", terms.op("sin", a), terms.num(2)),
                           terms.op("^", terms.op("cos", a), terms.num(2))),
                  terms.num(1),
                  note="sin^2 + cos^2 = 1"),
        make_rule("double_angle_sin",
                  terms.op("sin", terms.op("*", terms.num(2), a)),
                  terms.op("*", terms.num(2),
                           terms.op("*", terms.op("sin", a), terms.op("cos", a))),
                  note="sin(2a) = 2 sin a cos a"),
        make_rule("double_angle_cos",
                  terms.op("cos", terms.op("*", terms.num(2), a)),
                  terms.op("-", terms.op("^", terms.op("cos", a), terms.num(2)),
                           terms.op("^", terms.op("sin", a), terms.num(2))),
                  note="cos(2a) = cos^2 a - sin^2 a"),
        make_rule("log_product",
                  terms.op("log", terms.op("*", a, b)),
                  terms.op("+", terms.op("log", a), terms.op("log", b)),
                  conditions=(("pos", a), ("pos", b)),
                  note="log(ab) = log a + log b, for a,b > 0"),
        make_rule("exp_of_log",
                  terms.op("exp", terms.op("log", a)),
                  a, conditions=(("pos", a),),
                  note="exp(log a) = a, for a > 0"),
        make_rule("log_of_exp",
                  terms.op("log", terms.op("exp", a)),
                  a, note="log(exp a) = a, for every a"),
        make_rule("commutativity_add", terms.op("+", a, b), terms.op("+", b, a)),
        make_rule("commutativity_mul", terms.op("*", a, b), terms.op("*", b, a)),
        make_rule("associativity_add",
                  terms.op("+", terms.op("+", a, b), c),
                  terms.op("+", a, terms.op("+", b, c))),
        make_rule("associativity_mul",
                  terms.op("*", terms.op("*", a, b), c),
                  terms.op("*", a, terms.op("*", b, c))),
        make_rule("distributivity",
                  terms.op("*", a, terms.op("+", b, c)),
                  terms.op("+", terms.op("*", a, b), terms.op("*", a, c))),
        make_rule("square_is_product", terms.op("^", a, terms.num(2)),
                  terms.op("*", a, a)),
        make_rule("times_one", terms.op("*", terms.num(1), a), a),
        make_rule("times_one_right", terms.op("*", a, terms.num(1)), a),
        make_rule("plus_zero", terms.op("+", a, terms.num(0)), a),
        make_rule("times_zero", terms.op("*", a, terms.num(0)), terms.num(0)),
        make_rule("double_is_two_times", terms.op("+", a, a),
                  terms.op("*", terms.num(2), a)),
    ]
    return {rule["name"]: rule for rule in rules}


AXIOMS = _axioms()


def as_rule(name, lhs, rhs, conditions=()):
    """Turn a proved equation into a rule usable by the engine."""
    return make_rule(name, lhs, rhs, conditions)


def generalise(name, lhs, rhs, conditions=()):
    """Replace every free variable by a pattern variable of the same name.

    Universal generalisation over the variables of a proved statement. The
    result is still checked numerically by the critic before it is used.
    """
    def lift(term):
        if term[0] == "v":
            return pattern(term[1])
        if term[0] == "n":
            return term
        return (term[0],) + tuple(lift(arg) for arg in term[1:])
    lifted_conditions = []
    for kind, term in conditions:
        if term[0] == "v":
            lifted_conditions.append((kind, pattern(term[1])))
        else:
            lifted_conditions.append((kind, term))
    return make_rule(name, lift(lhs), lift(rhs), tuple(lifted_conditions))
