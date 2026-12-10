"""Turn the engine's own proofs into reusable rules.

Two things happen here, and they are different claims:
  * generalisation: the variables of a proved statement become pattern variables,
    so the rule applies to any term. Justified by the fact that every axiom is
    universally quantified and the derivation only ever treats those variables
    as opaque terms.
  * the schematic check: before a lemma is admitted, its own derivation is
    replayed after substituting other terms for its variables. If the replay
    verifies, the proof did not secretly depend on the variable being a plain
    variable. This is evidence, not a proof of the metatheorem.
"""
from . import proof, rules, terms


def substitute(term, mapping):
    if term[0] == "v":
        return mapping.get(term[1], term)
    if term[0] == "n":
        return term
    return (term[0],) + tuple(substitute(arg, mapping) for arg in term[1:])


def substitute_theory(theory, mapping):
    return {"key": theory["key"] + "@sigma",
            "start": substitute(theory["start"], mapping),
            "claim": substitute(theory["claim"], mapping),
            "assumptions": tuple((kind, substitute(term, mapping))
                                 for kind, term in theory["assumptions"]),
            "proof": [{"rule": step["rule"], "direction": step["direction"],
                       "to": substitute(step["to"], mapping)}
                      for step in theory["proof"]]}


def schematic_checks(theory, axioms, trials=3):
    """Replay the derivation under substitutions; count the ones that verify."""
    names = terms.variables(theory["start"])
    if not names:
        return 0, 0
    y = terms.var("y")
    stand_ins = [terms.op("sin", y), terms.op("exp", y),
                 terms.op("+", y, terms.num(1))]
    passed = 0
    for stand_in in stand_ins[:trials]:
        mapping = {names[0]: stand_in}
        for other in names[1:]:
            mapping[other] = terms.op("*", terms.num(3), y)
        if proof.verify_proof(substitute_theory(theory, mapping), axioms)["ok"]:
            passed += 1
    return passed, min(trials, len(stand_ins))


def learn_from(theory, axioms, min_steps=2):
    """Build one generalised lemma from a verified study proof, or None."""
    if len(theory["proof"]) < min_steps:
        return None
    passed, tried = schematic_checks(theory, axioms)
    if passed < tried:
        return None
    rule = rules.generalise("lemma_" + theory["key"], theory["start"], theory["claim"],
                            theory["assumptions"])
    return {"name": rule["name"], "key": theory["key"],
            "start": theory["start"], "claim": theory["claim"],
            "assumptions": tuple(theory["assumptions"]),
            "lhs_pattern": rule["lhs"], "rhs_pattern": rule["rhs"],
            "conditions": rule["conditions"], "proof": theory["proof"],
            "schematic_checks": passed}


def build_vault(proved, axioms, min_steps=2, only=None):
    """Build the vault. ``only`` restricts it to a set of statement keys, so a
    held-out group never contributes to what is learned."""
    vault = []
    for key in sorted(proved):
        if only is not None and key not in only:
            continue
        lemma = learn_from(proved[key], axioms, min_steps)
        if lemma is not None:
            vault.append(lemma)
    return vault


def lemma_cost(steps, pool, vault):
    """Total steps including the derivations of every lemma the proof used."""
    by_name = {lemma["name"]: lemma for lemma in vault}
    seen = set()
    total = steps
    stack = [step["rule"] for step in steps] if not isinstance(steps, int) else []
    for step in (steps if not isinstance(steps, int) else []):
        stack.append(step["rule"])
    while stack:
        name = stack.pop()
        if name in seen or name not in by_name:
            continue
        seen.add(name)
        lemma = by_name[name]
        total += len(lemma["proof"])
        stack.extend(step["rule"] for step in lemma["proof"])
    return total


def learn_condition_rule(premise="nz", conclusion="pos", samples=None):
    """Propose and check the rule "a nonzero square is positive".

    The rule is proposed because a widening needs it, then checked on every
    sampled nonzero value. It is a sampled check, not a proof.
    """
    t = rules.pattern("t")
    rule = {"premise": premise, "conclusion": conclusion,
            "pattern": t, "result": terms.op("*", t, t),
            "name": "nonzero_square_is_positive"}
    values = [value for value in terms.SPECIAL_POINTS if value != 0]
    checked = 0
    for value in values:
        point = {"t": value}
        product = terms.evaluate(terms.op("*", terms.var("t"), terms.var("t")), point)
        if product is None or product <= 0:
            return rule, {"ok": False, "checked": checked, "failed_at": value}
        checked += 1
    return rule, {"ok": True, "checked": checked, "failed_at": None}
