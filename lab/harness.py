"""Frozen protocol: one config in, one raw artifact out."""
import hashlib
import json
import os
import time

from . import corpus, critic, engine, proof, rules, terms

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def protocol_hash():
    """Hash of the code and corpus that decide what a run can and cannot do."""
    parts = {}
    for name in ("terms", "rules", "proof", "critic", "corpus", "engine", "harness"):
        parts["lab/%s.py" % name] = _sha(os.path.join(HERE, "lab", "%s.py" % name))
    digest = hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()
    return digest, parts


def build_pool(config):
    pool = {}
    names = config.get("pool", "all_axioms")
    if names == "all_axioms":
        names = list(rules.AXIOMS)
    for name in names:
        pool[name] = rules.AXIOMS[name]
    for lemma in config.get("lemmas", []):
        pool[lemma["name"]] = rules.make_rule(
            lemma["name"], lemma["lhs_pattern"], lemma["rhs_pattern"],
            tuple((kind, term) for kind, term in lemma["conditions"]))
    return pool


def pool_for_statement(statement, pool, owners):
    """A lemma may never prove the statement it was learned from."""
    return {name: rule for name, rule in pool.items()
            if owners.get(name) != statement["key"]}


def run_statement(statement, config, pool, owners=None):
    owners = owners or {}
    pool = pool_for_statement(statement, pool, owners)
    started = time.time()
    result = engine.search(statement["start"], statement["claim"], pool,
                           statement["assumptions"],
                           depth_forward=config.get("depth_forward", 3),
                           depth_backward=config.get("depth_backward", 3),
                           node_budget=config.get("node_budget", 120000))
    elapsed = time.time() - started
    record = {"key": statement["key"], "group": statement["group"],
              "reference_steps": statement["reference_steps"],
              "found": result["found"], "steps": len(result["steps"]),
              "nodes": result["nodes"], "seconds": round(elapsed, 3),
              "budget_exhausted": result["budget_exhausted"],
              "start": terms.show(statement["start"]),
              "claim": terms.show(statement["claim"]),
              "assumptions": [[kind, terms.show(term)] for kind, term in statement["assumptions"]]}
    if not result["found"]:
        record["verdict"] = "not_found"
        return record, None
    theory = {"key": statement["key"], "start": statement["start"],
              "claim": statement["claim"], "assumptions": statement["assumptions"],
              "proof": result["steps"]}
    review = critic.review(theory, pool, config.get("library", {}))
    record["verdict"] = review["verdict"]
    record["defects"] = review["defects"]
    record["proof"] = [{"rule": step["rule"], "direction": step["direction"],
                        "to": terms.show(step["to"])} for step in result["steps"]]
    record["rules_used"] = sorted({step["rule"] for step in result["steps"]})
    record["lemmas_used"] = sorted({step["rule"] for step in result["steps"]
                                    if step["rule"].startswith("lemma_")})
    if review["verdict"] != "verified":
        record["found"] = False
    return record, theory if review["verdict"] == "verified" else None


def run(config, out_path=None, verbose=True):
    digest, parts = protocol_hash()
    pool = build_pool(config)
    owners = {lemma["name"]: lemma.get("key") for lemma in config.get("lemmas", [])}
    started = time.time()
    records = []
    proved = {}
    for statement in corpus.ALL:
        record, theory = run_statement(statement, config, pool, owners)
        records.append(record)
        if theory is not None:
            proved[statement["key"]] = theory
        if verbose:
            print("%-28s %-10s steps=%-2s ref=%-2s nodes=%-6s %ss %s" % (
                record["key"], record["verdict"], record["steps"],
                record["reference_steps"], record["nodes"], record["seconds"],
                "" if record["verdict"] == "verified" else
                [d["type"] for d in record.get("defects", [])]))
    elapsed = time.time() - started

    def inventive_stats(group):
        rows = [r for r in records if r["group"] == group and r["verdict"] == "verified"]
        return {"shorter_than_reference": len([r for r in rows if r["steps"] < r["reference_steps"]]),
                "equal_to_reference": len([r for r in rows if r["steps"] == r["reference_steps"]]),
                "longer_than_reference": len([r for r in rows if r["steps"] > r["reference_steps"]]),
                "uses_transferred_lemma": len([r for r in rows if r.get("lemmas_used")]),
                "shorter_and_transferred": len([r for r in rows
                                                if r.get("lemmas_used") and r["steps"] < r["reference_steps"]])}

    def group_stats(group):
        rows = [r for r in records if r["group"] == group]
        found = [r for r in rows if r["verdict"] == "verified"]
        inventive = [r for r in found if r["steps"] > 1]
        return {"statements": len(rows), "verified": len(found),
                "not_found": len([r for r in rows if r["verdict"] == "not_found"]),
                "rejected": len([r for r in rows if r["verdict"] == "rejected"]),
                "one_step_only": len(found) - len(inventive),
                "multi_step": len(inventive),
                "total_steps": sum(r["steps"] for r in found),
                "total_reference_steps": sum(r["reference_steps"] for r in found)}

    flawed = []
    for theory in corpus.flawed_theories():
        library = dict(config.get("library", {}))
        library.update(corpus.flawed_library())
        review = critic.review(dict(theory), rules.AXIOMS, library)
        types = [d["type"] for d in review["defects"]]
        flawed.append({"key": theory["key"], "expected": theory["expected_defect"],
                       "got": types, "caught": theory["expected_defect"] in types,
                       "verdict": review["verdict"]})

    artifact = {
        "config": {k: v for k, v in config.items() if k != "library"},
        "protocol_sha256": digest, "protocol_files": parts,
        "corpus_sha256": _sha(os.path.join(HERE, "lab", "corpus.py")),
        "rules_sha256": _sha(os.path.join(HERE, "lab", "rules.py")),
        "seconds": round(elapsed, 2),
        "summary": {"study": group_stats("study"), "held_out": group_stats("held_out")},
        "criterion": {"study": inventive_stats("study"),
                      "held_out": inventive_stats("held_out")},
        "critic": {"caught": sum(1 for f in flawed if f["caught"]),
                   "of": len(flawed), "rows": flawed},
        "records": records,
    }
    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w") as handle:
            json.dump(artifact, handle, indent=1, sort_keys=True)
    return artifact, proved
