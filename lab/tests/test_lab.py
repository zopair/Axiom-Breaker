"""Invariants the loop depends on. Run: python3 lab/tests/test_lab.py"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from lab import corpus, critic, engine, harness, learn, proof, rules, serde, terms, widen


def _pyth():
    x = terms.var("x")
    return terms.op("+", terms.op("^", terms.op("cos", x), terms.num(2)),
                    terms.op("^", terms.op("sin", x), terms.num(2)))


def test_legal_and_illegal_steps():
    theory = {"key": "t", "start": _pyth(), "claim": terms.num(1), "assumptions": (),
              "proof": [{"rule": "commutativity_add", "to": None}]}
    theory["proof"][0]["to"] = terms.op("+", terms.op("^", terms.op("sin", terms.var("x")), terms.num(2)),
                                        terms.op("^", terms.op("cos", terms.var("x")), terms.num(2)))
    theory["proof"].append({"rule": "pythagoras", "to": terms.num(1)})
    assert proof.verify_proof(theory, rules.AXIOMS)["ok"], "legal route must verify"
    bad = dict(theory, proof=[{"rule": "pythagoras", "to": terms.num(2)}])
    assert not proof.verify_proof(bad, rules.AXIOMS)["ok"], "wrong result must be rejected"


def test_side_condition_enforced():
    x, y = terms.var("x"), terms.var("y")
    start = terms.op("log", terms.op("*", x, y))
    claim = terms.op("+", terms.op("log", x), terms.op("log", y))
    ok = {"key": "t", "start": start, "claim": claim,
          "assumptions": (("pos", x), ("pos", y)),
          "proof": [{"rule": "log_product", "to": claim}]}
    assert proof.verify_proof(ok, rules.AXIOMS)["ok"]
    dropped = dict(ok, assumptions=(("pos", x),))
    result = proof.verify_proof(dropped, rules.AXIOMS)
    assert not result["ok"] and result["defect"]["type"] == "side_condition"


def test_counterexample_found():
    x = terms.var("x")
    bad = {"key": "t", "start": terms.op("sin", terms.op("*", terms.num(2), x)),
           "claim": terms.op("*", terms.num(2), terms.op("sin", x)),
           "assumptions": (), "proof": []}
    review = critic.review(bad, rules.AXIOMS, {})
    assert review["verdict"] == "rejected"
    assert "counterexample" in [d["type"] for d in review["defects"]]


def test_circularity_detected():
    theory = dict(corpus.flawed_theories()[4])
    review = critic.review(theory, rules.AXIOMS, corpus.flawed_library())
    assert "circularity" in [d["type"] for d in review["defects"]]


def test_numeric_check_respects_domain():
    x = terms.var("x")
    # log(x*x) = 2 log x is false below zero, so it must be refuted inside the
    # full domain and survive when the domain is restricted to positives.
    claim = terms.op("*", terms.num(2), terms.op("log", x))
    start = terms.op("log", terms.op("*", x, x))
    assert critic.numeric_check(start, claim, ())["refuted"]
    assert not critic.numeric_check(start, claim, (("pos", x),))["refuted"]


def test_serde_round_trip():
    lemma = {"name": "l", "key": "k", "start": _pyth(), "claim": terms.num(1),
             "assumptions": (("pos", terms.var("x")),),
             "lhs_pattern": rules.generalise("l", _pyth(), terms.num(1))["lhs"],
             "rhs_pattern": rules.generalise("l", _pyth(), terms.num(1))["rhs"],
             "conditions": (("pos", rules.pattern("x")),),
             "proof": [{"rule": "pythagoras", "direction": "forward", "to": terms.num(1)}],
             "schematic_checks": 1}
    assert serde.decode_lemma(serde.encode_lemma(lemma)) == lemma


def test_lemma_cannot_prove_itself():
    statement = {"key": "S", "start": _pyth(), "claim": terms.num(1)}
    lemma = {"name": "lemma_S", "key": "S", "lhs_pattern": rules.generalise("l", _pyth(), terms.num(1))["lhs"],
             "rhs_pattern": terms.num(1), "conditions": (), "proof": [{"rule": "pythagoras"}], "key_": "S"}
    pool = dict(rules.AXIOMS)
    pool[lemma["name"]] = rules.make_rule(lemma["name"], lemma["lhs_pattern"], lemma["rhs_pattern"])
    assert lemma["name"] not in harness.pool_for_statement(statement, pool, {"lemma_S": "S"})
    assert lemma["name"] in harness.pool_for_statement({"key": "other"}, pool, {"lemma_S": "S"})


def test_widening_keeps_true_and_rejects_false():
    x = terms.var("x")
    statement = {"key": "W", "start": terms.op("exp", terms.op("log", terms.op("*", x, x))),
                 "claim": terms.op("*", x, x), "assumptions": (("pos", x),),
                 "proof": [{"rule": "exp_of_log", "to": terms.op("*", x, x)}]}
    proposals = widen.proposals(statement)
    kinds = {p["change"] for p in proposals}
    assert kinds == {"drop", "weaken_pos_to_nonzero"}
    config = {"depth_forward": 2, "depth_backward": 2, "node_budget": 5000}
    proof.clear_condition_rules()
    before = {row["change"]: row for row in
              [widen.evaluate(statement, p, dict(rules.AXIOMS), config) for p in proposals]}
    assert before["drop"]["verdict"] == "refuted", "zero must break the unrestricted form"
    assert before["weaken_pos_to_nonzero"]["verdict"] == "true_but_not_reproved"
    rule, check = learn.learn_condition_rule()
    assert check["ok"]
    proof.register_condition_rule(rule)
    after = widen.evaluate(statement, [p for p in proposals if p["change"] == "weaken_pos_to_nonzero"][0],
                           dict(rules.AXIOMS), config)
    proof.clear_condition_rules()
    assert after["verdict"] == "accepted", after


def run_all():
    failures = 0
    for name, function in sorted(globals().items()):
        if name.startswith("test_") and callable(function):
            try:
                function()
                print("ok   %s" % name)
            except AssertionError as error:
                failures += 1
                print("FAIL %s: %s" % (name, error))
    print("%d failing" % failures)
    return failures


if __name__ == "__main__":
    sys.exit(1 if run_all() else 0)
