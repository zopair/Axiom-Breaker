"""Run the whole ladder: baseline, lemma reuse, widening, learned side condition.

Each stage writes its own raw artifact. Nothing here decides anything by
threshold; every number in the summary comes from a run recorded beside it.
"""
import json
import os
import sys

from . import corpus, harness, learn, proof, rules, serde, widen

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(HERE, "artifacts", "raw")
BASE = {"depth_forward": 3, "depth_backward": 3, "node_budget": 120000, "pool": "all_axioms"}


def _write(name, payload):
    os.makedirs(RAW, exist_ok=True)
    with open(os.path.join(RAW, name), "w") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)


def ladder(verbose=True):
    proof.clear_condition_rules()
    study_keys = {s["key"] for s in corpus.STUDY}
    summary = {}

    art1, proved1 = harness.run(dict(BASE, name="iter1-baseline", lemmas=[]),
                                os.path.join(RAW, "iter1-baseline.json"), verbose=verbose)
    summary["iter1"] = {"study": art1["summary"]["study"], "held_out": art1["summary"]["held_out"],
                        "criterion": art1["criterion"], "critic": art1["critic"]["caught"],
                        "seconds": art1["seconds"]}

    vault = learn.build_vault(proved1, rules.AXIOMS, only=study_keys)
    _write("lemmas-iter2.json", [serde.encode_lemma(lemma) for lemma in vault])
    encoded = [serde.encode_lemma(lemma) for lemma in vault]
    lemmas = [serde.decode_lemma(item) for item in encoded]
    summary["vault"] = {"lemmas": len(lemmas),
                        "names": [lemma["name"] for lemma in lemmas],
                        "derivation_steps": sum(len(lemma["proof"]) for lemma in lemmas)}

    cfg2 = dict(BASE, name="iter2-lemma-reuse", lemmas=lemmas)
    art2, proved2 = harness.run(cfg2, os.path.join(RAW, "iter2-lemma-reuse.json"), verbose=verbose)
    summary["iter2"] = {"study": art2["summary"]["study"], "held_out": art2["summary"]["held_out"],
                        "criterion": art2["criterion"], "critic": art2["critic"]["caught"],
                        "seconds": art2["seconds"]}

    pool = harness.build_pool(cfg2)
    widening3 = widen.run(proved2, pool, BASE)
    _write("iter3-widening.json", widening3)
    summary["iter3"] = widening3["summary"]

    rule, check = learn.learn_condition_rule()
    summary["iter4"] = {"condition_rule": {"name": rule["name"], "premise": rule["premise"],
                                          "conclusion": rule["conclusion"], "check": check}}
    if not check["ok"]:
        raise SystemExit("condition rule failed its own check")
    proof.register_condition_rule(rule)
    widening4 = widen.run(proved2, pool, BASE)
    _write("iter4-widening.json", widening4)
    summary["iter4"]["widening"] = widening4["summary"]
    summary["iter4"]["accepted"] = [{"key": row["key"], "change": row["change"],
                                     "assumptions_after": row["assumptions_after"],
                                     "steps": row.get("steps")}
                                    for row in widening4["rows"] if row["verdict"] == "accepted"]
    art4, _ = harness.run(dict(cfg2, name="iter4-condition-rule"),
                          os.path.join(RAW, "iter4-condition-rule.json"), verbose=verbose)
    summary["iter4"]["corpus"] = {"study": art4["summary"]["study"],
                                  "held_out": art4["summary"]["held_out"],
                                  "critic": art4["critic"]["caught"], "of": art4["critic"]["of"]}
    proof.clear_condition_rules()
    _write("summary.json", summary)
    return summary


if __name__ == "__main__":
    result = ladder(verbose="-q" not in sys.argv)
    print(json.dumps(result, indent=1))
