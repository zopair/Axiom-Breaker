"""The critic: decide whether a proposed theorem survives.

Four checks, in this order:
  1. circularity - does the proof lean on a lemma that leans back on the claim?
  2. step legality - every step recomputed, side conditions implied by assumptions
  3. claim vs proof - does the checked derivation end where the theory says it does
  4. numeric search - evaluate both sides on the grid; a difference refutes, an
     undefined side at a point the statement covers also refutes
"""
from . import proof, terms

TOLERANCE = 1e-9


def _dependencies(theory, library):
    """Rules used by a theory, expanded through the lemma library."""
    seen = set()
    stack = [step["rule"] for step in theory.get("proof", [])]
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        lemma = library.get(name)
        if lemma is not None:
            stack.extend(step["rule"] for step in lemma.get("proof", []))
    return seen


def check_circularity(theory, library):
    used = _dependencies(theory, library)
    own = library.get(theory.get("lemma_name"), None)
    if own is not None and theory.get("lemma_name") in _dependencies(own, library):
        return {"type": "circularity", "detail": "the lemma depends on itself"}
    for name in used:
        lemma = library.get(name)
        if lemma is None:
            continue
        if lemma.get("start") == theory["start"] and lemma.get("claim") == theory["claim"]:
            return {"type": "circularity", "detail": "uses a lemma that states the same thing"}
    return None


def holds(assumptions, point):
    """Whether a point satisfies every side condition of a statement."""
    for kind, term in assumptions:
        value = terms.evaluate(term, point)
        if value is None:
            return False
        if kind == "pos" and value <= 0:
            return False
        if kind == "nz" and value == 0:
            return False
    return True


def numeric_check(start, claim, assumptions, grid_size=9):
    """Evaluate both sides on the grid, inside the statement's own domain.

    Reports refutations, never proofs. Points outside the stated domain are not
    evidence either way; points inside it where a side is undefined are.
    """
    names = terms.variables(start) or terms.variables(claim)
    points = terms.grid(names, terms.SPECIAL_POINTS[:grid_size])
    checked = 0
    undefined = 0
    skipped = 0
    for point in points:
        if not holds(assumptions, point):
            skipped += 1
            continue
        left = terms.evaluate(start, point)
        right = terms.evaluate(claim, point)
        if left is None or right is None:
            undefined += 1
            return {"refuted": True, "kind": "undefined_in_domain", "point": point,
                    "left": left, "right": right, "checked": checked,
                    "undefined": undefined, "skipped": skipped}
        checked += 1
        if abs(left - right) > TOLERANCE * max(1.0, abs(left), abs(right)):
            return {"refuted": True, "kind": "difference", "point": point,
                    "left": left, "right": right,
                    "checked": checked, "undefined": undefined, "skipped": skipped}
    return {"refuted": False, "kind": "no_difference_found", "point": None,
            "left": None, "right": None, "checked": checked, "undefined": undefined,
            "skipped": skipped}


def review(theory, axioms, library=None, grid_size=9):
    """Full review of one theory. Returns a verdict with its defects."""
    library = library or {}
    defects = []

    circular = check_circularity(theory, library)
    if circular is not None:
        defects.append(circular)

    if theory.get("proof"):
        result = proof.verify_proof(theory, axioms)
        if not result["ok"]:
            defects.append(result["defect"])
        else:
            theory["_checked_steps"] = result["steps"]
    else:
        theory["_checked_steps"] = []

    numeric = numeric_check(theory["start"], theory["claim"],
                            theory.get("assumptions", ()), grid_size)
    if numeric["refuted"] and numeric["kind"] == "undefined_in_domain":
        defects.append({"type": "undefined_domain",
                        "detail": "a side is undefined at a point the statement covers",
                        "point": {k: v for k, v in (numeric["point"] or {}).items()}})
    elif numeric["refuted"]:
        defects.append({"type": "counterexample",
                        "point": {k: v for k, v in numeric["point"].items()},
                        "left": numeric["left"], "right": numeric["right"]})

    verdict = "verified" if not defects else "rejected"
    return {"key": theory["key"], "verdict": verdict, "defects": defects,
            "steps": len(theory.get("proof", [])),
            "numeric": {k: numeric[k] for k in ("refuted", "kind", "checked", "undefined")}}
