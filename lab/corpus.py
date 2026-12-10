"""The frozen corpus: statements to prove, and theories that must be refuted.

Each statement carries the step count its reference proof needs. That number is
the bar: a route that needs the same number of steps is the answer key, not an
invention. The held-out group exists only to measure whether something learned
on the study group transfers.
"""
from . import terms

x, y, a, b = (terms.var(n) for n in ("x", "y", "a", "b"))


def _op(*args):
    return terms.op(*args)


def sin(t):
    return terms.op("sin", t)


def cos(t):
    return terms.op("cos", t)


def log(t):
    return terms.op("log", t)


def exp(t):
    return terms.op("exp", t)


def sq(t):
    return terms.op("^", t, terms.num(2))


def plus(*args):
    out = args[0]
    for arg in args[1:]:
        out = terms.op("+", out, arg)
    return out


def times(*args):
    out = args[0]
    for arg in args[1:]:
        out = terms.op("*", out, arg)
    return out


def statement(key, start, claim, assumptions, reference_steps, group, note=""):
    return {"key": key, "start": start, "claim": claim,
            "assumptions": tuple(assumptions),
            "reference_steps": reference_steps, "group": group, "note": note}


POS = lambda name: ("pos", terms.var(name))

STUDY = [
    statement("S1_pythagoras_swapped",
              plus(sq(cos(x)), sq(sin(x))), terms.num(1), (), 2, "study",
              "the same identity the axioms state, written the other way round"),
    statement("S2_double_angle_with_zero",
              plus(sin(times(terms.num(2), x)), terms.num(0)),
              times(terms.num(2), times(sin(x), cos(x))), (), 2, "study"),
    statement("S3_log_product_swapped",
              log(times(x, y)), plus(log(y), log(x)), (POS("x"), POS("y")), 2, "study"),
    statement("S4_exp_of_log_of_square",
              exp(log(times(x, x))), times(x, x), (POS("x"),), 2, "study"),
    statement("S5_nested_log_exp",
              log(exp(log(exp(x)))), x, (), 3, "study"),
    statement("S7_expand_square_general",
              times(plus(x, y), plus(x, y)),
              terms.op("+", plus(times(x, x), times(x, y)),
                       plus(times(y, x), times(y, y))), (), 5, "study",
              "the shape of a square of a sum, before any collecting"),
    statement("S8_expand_square_one",
              times(plus(x, terms.num(1)), plus(x, terms.num(1))),
              plus(times(x, x), x, x, terms.num(1)), (), 6, "study",
              "the same for a unit shift"),
    statement("S6_square_binomial_one",
              sq(plus(x, terms.num(1))), plus(sq(x), times(terms.num(2), x), terms.num(1)),
              (), 10, "study",
              "the reference route needs ten steps; this is the hard one"),
]

HELD_OUT = [
    statement("H1_pythagoras_swapped_y",
              plus(sq(cos(y)), sq(sin(y))), terms.num(1), (), 2, "held_out"),
    statement("H2_double_angle_with_zero_y",
              plus(sin(times(terms.num(2), y)), terms.num(0)),
              times(terms.num(2), times(sin(y), cos(y))), (), 2, "held_out"),
    statement("H3_log_product_swapped_ab",
              log(times(a, b)), plus(log(b), log(a)), (POS("a"), POS("b")), 2, "held_out"),
    statement("H4_square_binomial_xy",
              sq(plus(x, y)), plus(sq(x), times(terms.num(2), x, y), sq(y)), (), 10,
              "held_out", "same shape as S6 with two variables"),
    statement("H5_square_binomial_ab",
              sq(plus(a, b)), plus(sq(a), times(terms.num(2), a, b), sq(b)), (), 10,
              "held_out"),
]

ALL = STUDY + HELD_OUT


def flawed_library():
    """A lemma that a flawed theory leans on, to exercise the circularity check."""
    return {"lemma_self": {"name": "lemma_self",
                           "start": plus(sq(sin(x)), sq(cos(x))),
                           "claim": terms.num(1),
                           "proof": [{"rule": "lemma_self", "to": terms.num(1)}]}}


def flawed_theories():
    """Theories a critic has to reject, one per defect class."""
    return [
        {"key": "F1_illegal_step", "start": sin(times(terms.num(2), x)),
         "claim": times(terms.num(2), sin(x)), "assumptions": (),
         "proof": [{"rule": "double_angle_sin",
                    "to": times(terms.num(2), sin(x))}],
         "expected_defect": "unjustified_step",
         "note": "drops the cos factor and calls it the same rule"},
        {"key": "F2_dropped_side_condition", "start": log(times(x, y)),
         "claim": plus(log(x), log(y)), "assumptions": (POS("x"),),
         "proof": [{"rule": "log_product", "to": plus(log(x), log(y))}],
         "expected_defect": "side_condition",
         "note": "assumes only one of the two positive factors"},
        {"key": "F3_false_claim", "start": sin(times(terms.num(2), x)),
         "claim": times(terms.num(2), sin(x)), "assumptions": (),
         "proof": [], "expected_defect": "counterexample",
         "note": "asserted with no proof and false at x = 0.5"},
        {"key": "F4_domain_overreach", "start": exp(log(x)), "claim": x,
         "assumptions": (), "proof": [], "expected_defect": "undefined_domain",
         "note": "stated for every real x, but log is undefined below zero"},
        {"key": "F5_circular", "start": plus(sq(sin(x)), sq(cos(x))), "claim": terms.num(1),
         "assumptions": (), "proof": [{"rule": "lemma_self", "to": terms.num(1)}],
         "expected_defect": "circularity",
         "note": "uses a lemma whose own proof is the statement itself"},
    ]
