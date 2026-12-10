"""Step checking and proof verification.

A proof is a list of steps. Each step names a rule, a direction and the term it
produces. The checker does not trust the step: it recomputes every legal
application of that rule to the current term and requires the produced term to
be one of them, at one position, with the rule's side conditions implied by the
assumptions in force. That is the whole of "verified automatically" here.
"""
from . import rules, terms

TOLERANCE = 1e-9


CONDITION_RULES = []


def register_condition_rule(rule):
    """Add a learned side-condition inference, e.g. a nonzero square is positive."""
    CONDITION_RULES.append(rule)


def clear_condition_rules():
    del CONDITION_RULES[:]


def _apply_condition_rules(closed):
    from . import rules as _rules
    added = set()
    for rule in CONDITION_RULES:
        for kind, term in list(closed):
            if kind != rule["premise"]:
                continue
            bindings = _rules.match(rule["pattern"], term)
            if bindings is None:
                continue
            added.add((rule["conclusion"], _rules.instantiate(rule["result"], bindings)))
    closed |= added
    return closed


def assumption_closure(assumptions):
    """Close a set of (kind, term) assumptions one bounded level deep.

    Deliberately not a fixed point: closing under products repeatedly would
    generate unbounded families of terms. One level is enough for every
    statement in the corpus, and a condition that needs more is reported as
    unjustified rather than invented.
    """
    closed = set(assumptions)
    positives = [term for kind, term in closed if kind == "pos"]
    for term in positives:
        closed.add(("nz", term))
    for left in positives:
        for right in positives:
            product = terms.op("*", left, right)
            closed.add(("pos", product))
            closed.add(("nz", product))
    nonzeros = [term for kind, term in closed if kind == "nz"]
    for left in nonzeros:
        for right in nonzeros:
            closed.add(("nz", terms.op("*", left, right)))
    if CONDITION_RULES:
        closed = _apply_condition_rules(closed)
    return closed


def _always_positive(term):
    if term[0] == "exp":
        return True
    if term[0] == "n":
        return term[1] > 0
    return False


def implies(assumptions, condition):
    kind, term = condition
    if kind in ("pos", "nz") and _always_positive(term):
        return True
    return (kind, term) in assumption_closure(assumptions)


def check_step(term, step, axioms):
    """Check one step. Returns (new_term, defect_or_None, position)."""
    rule = axioms.get(step["rule"])
    if rule is None:
        return None, {"type": "unknown_rule", "rule": step["rule"]}, None
    for position, candidate, bindings in rules.apply_rule(rule, term, step.get("direction", "forward")):
        if candidate != step["to"]:
            continue
        for condition in rules.instantiate_conditions(rule, bindings):
            if not implies(step.get("assumptions", ()), condition):
                return None, {"type": "side_condition", "rule": rule["name"],
                              "condition": [condition[0], terms.show(condition[1])],
                              "position": list(position)}, position
        return candidate, None, position
    return None, {"type": "unjustified_step", "rule": rule["name"],
                  "to": terms.show(step["to"])}, None


def verify_proof(theory, axioms):
    """Verify a theory's proof from its start term to its claim."""
    term = theory["start"]
    checked = []
    for index, step in enumerate(theory["proof"]):
        step = dict(step)
        step.setdefault("assumptions", theory.get("assumptions", ()))
        new_term, defect, position = check_step(term, step, axioms)
        if defect is not None:
            defect["step_index"] = index
            return {"ok": False, "steps_checked": index, "defect": defect,
                    "steps": checked, "end_term": terms.show(term)}
        checked.append({"index": index, "rule": step["rule"],
                        "position": list(position) if position is not None else [],
                        "from": terms.show(term), "to": terms.show(new_term)})
        term = new_term
    if term != theory["claim"]:
        return {"ok": False, "steps_checked": len(checked),
                "defect": {"type": "does_not_reach_claim", "type_expected": terms.show(theory["claim"]),
                           "got": terms.show(term)},
                "steps": checked, "end_term": terms.show(term)}
    return {"ok": True, "steps_checked": len(checked), "defect": None,
            "steps": checked, "end_term": terms.show(term)}
