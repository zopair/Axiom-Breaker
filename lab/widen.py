"""Domain widening: propose weaker side conditions, keep only what survives.

For every proved statement and every side condition it carries, propose the
statement with that condition dropped, and with it weakened from "positive" to
"nonzero". Each proposal is then judged twice: does it survive a counterexample
search inside its own domain, and can the engine re-derive it under the weaker
condition. Only a proposal that passes both joins the theory.
"""
from . import critic, engine


def proposals(statement):
    out = []
    for index, (kind, term) in enumerate(statement["assumptions"]):
        rest = tuple(item for position, item in enumerate(statement["assumptions"])
                     if position != index)
        out.append({"change": "drop", "index": index, "kind": kind,
                    "assumptions": rest})
        if kind == "pos":
            out.append({"change": "weaken_pos_to_nonzero", "index": index, "kind": kind,
                        "assumptions": ((("nz", term),) + rest)})
    return out


def evaluate(statement, proposal, pool, config):
    theory = {"key": statement["key"], "start": statement["start"],
              "claim": statement["claim"], "assumptions": proposal["assumptions"],
              "proof": []}
    numeric = critic.numeric_check(statement["start"], statement["claim"],
                                   proposal["assumptions"])
    row = {"key": statement["key"], "change": proposal["change"],
           "index": proposal["index"],
           "assumptions_before": [[k, __import__("lab.terms", fromlist=["show"]).show(t)]
                                  for k, t in statement["assumptions"]],
           "assumptions_after": [[k, __import__("lab.terms", fromlist=["show"]).show(t)]
                                 for k, t in proposal["assumptions"]],
           "numeric_refuted": numeric["refuted"], "numeric_kind": numeric["kind"],
           "counterexample": ({k: v for k, v in numeric["point"].items()}
                              if numeric["point"] else None),
           "checked_points": numeric["checked"], "skipped_points": numeric["skipped"]}
    if numeric["refuted"]:
        row["verdict"] = "refuted"
        return row
    result = engine.search(statement["start"], statement["claim"], pool,
                           proposal["assumptions"],
                           depth_forward=config.get("depth_forward", 3),
                           depth_backward=config.get("depth_backward", 3),
                           node_budget=config.get("node_budget", 120000))
    if not result["found"]:
        row["verdict"] = "true_but_not_reproved"
        row["nodes"] = result["nodes"]
        return row
    theory["proof"] = result["steps"]
    review = critic.review(theory, pool, {})
    row["verdict"] = "accepted" if review["verdict"] == "verified" else "reproved_but_rejected"
    row["steps"] = len(result["steps"])
    row["nodes"] = result["nodes"]
    row["proof"] = [{"rule": step["rule"], "direction": step["direction"],
                     "to": __import__("lab.terms", fromlist=["show"]).show(step["to"])}
                    for step in result["steps"]]
    return row


def run(proved, pool, config):
    rows = []
    for key in sorted(proved):
        statement = proved[key]
        if not statement["assumptions"]:
            continue
        for proposal in proposals(statement):
            rows.append(evaluate(statement, proposal, pool, config))
    summary = {"proposals": len(rows),
               "refuted": len([r for r in rows if r["verdict"] == "refuted"]),
               "true_but_not_reproved": len([r for r in rows
                                             if r["verdict"] == "true_but_not_reproved"]),
               "accepted": len([r for r in rows if r["verdict"] == "accepted"]),
               "reproved_but_rejected": len([r for r in rows
                                             if r["verdict"] == "reproved_but_rejected"])}
    return {"summary": summary, "rows": rows}
