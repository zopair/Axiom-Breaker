"""The evaluation harness: the only component that touches all the others.

Order of work:

1. load the frozen evaluation config and verify its hash
2. build the held-out tasks from the config's seeds, rules and sizes
3. hand the solver support pairs and query inputs, and nothing else
4. hand the solver's predictions and the withheld answers to the verifier
5. write one raw artifact with the counts and the hashes

The harness never passes a rule name, a family label or a query answer to the
solver, and it records what it did pass so the claim can be checked afterwards.
"""
import argparse
import hashlib
import json
import os
import platform

from . import dsl, evalgen, solver, verifier

SCHEMA = "ab.e3.solver.pilot.v1"


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def file_sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def freeze(body):
    body = {k: v for k, v in body.items() if k != "sha256"}
    return hashlib.sha256(canonical(body)).hexdigest()


def load_config(path):
    with open(path, encoding="utf-8") as fh:
        config = json.load(fh)
    expected = freeze(config)
    if expected != config.get("sha256"):
        raise SystemExit("refusing to run: the evaluation config hash does not reproduce")
    return config


def run_block(block, size):
    """One rule block: solver in, predictions out, verifier scores them."""
    support_inputs = [pair["input"] for pair in block["support"]]
    support_outputs = [pair["output"] for pair in block["support"]]
    query_inputs = [query["input"] for query in block["queries"]]
    answers = [query["answer"] for query in block["queries"]]
    result = solver.solve(support_inputs, support_outputs, query_inputs)
    rows = verifier.score(result["predictions"], answers)
    return {
        "rule": block["rule"],
        "support_pairs": len(support_inputs),
        "queries": len(query_inputs),
        "induced_program": result["program"],
        "consistent": result["consistent"],
        "correct": verifier.exact_match_count(rows),
        "incorrect": len(rows) - verifier.exact_match_count(rows),
        "rows": rows,
    }


def run(config_path, out_path):
    config = load_config(config_path)
    size = config["generator"]["grid_size"]
    seeds = config["seeds"]
    sizes = config["sizes"]
    part_a = evalgen.build(seeds["part_a"], config["rules"]["part_a"],
                           sizes["support_pairs"], sizes["queries_per_rule"], size)
    part_b = evalgen.build(seeds["part_b"], config["rules"]["part_b"],
                           sizes["support_pairs"], sizes["queries_per_rule"], size)

    blocks_a = [run_block(block, size) for block in part_a["blocks"]]
    blocks_b = [run_block(block, size) for block in part_b["blocks"]]

    def totals(blocks):
        queries = sum(block["queries"] for block in blocks)
        correct = sum(block["correct"] for block in blocks)
        return {"rules": len(blocks), "queries": queries, "correct": correct,
                "incorrect": queries - correct,
                "rules_fully_correct": sum(1 for block in blocks
                                           if block["correct"] == block["queries"]),
                "rules_with_no_consistent_program": sum(1 for block in blocks
                                                        if not block["consistent"])}

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    artifact = {
        "schema": SCHEMA,
        "solver": {
            "module": config["solver"]["module"],
            "max_depth": config["solver"]["max_depth"],
            "primitives": list(dsl.PRIMITIVES),
            "search_order": config["solver"]["search_order"],
            "solver_sha256": file_sha256(os.path.join(here, "solver", "solver.py")),
            "dsl_sha256": file_sha256(os.path.join(here, "solver", "dsl.py")),
        },
        "evaluation": {
            "config_path": config_path,
            "config_sha256": file_sha256(config_path),
            "config_freeze": config["sha256"],
            "generator_module": config["generator"]["module"],
            "generator_sha256": file_sha256(os.path.join(here, "solver", "evalgen.py")),
            "grid_size": size,
            "seeds": seeds,
            "sizes": sizes,
            "rules": config["rules"],
            "tasks_sha256": digest({"part_a": part_a, "part_b": part_b}),
        },
        "isolation": {
            "passed_to_solver": ["support_inputs", "support_outputs", "query_inputs"],
            "withheld_from_solver": ["rule names", "rule definitions",
                                     "query answers", "part labels"],
            "answers_held_by": "solver/verifier.py via solver/harness.py",
        },
        "part_a": {"blocks": blocks_a, "totals": totals(blocks_a)},
        "part_b": {"blocks": blocks_b, "totals": totals(blocks_b)},
        "runtime": {"python": platform.python_version(),
                    "implementation": platform.python_implementation()},
    }
    artifact["hashes"] = {"artifact_body_sha256": digest(artifact)}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, sort_keys=True, ensure_ascii=False,
                  separators=(",", ":"))
    return artifact


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the independent E3 solver pilot.")
    parser.add_argument("--config", default="configs/e3-solver-eval-v1.json")
    parser.add_argument("--out", default="artifacts/raw/e3-solver-pilot-v1.json")
    args = parser.parse_args(argv)
    artifact = run(args.config, args.out)
    print(json.dumps({"out": args.out,
                      "part_a": artifact["part_a"]["totals"],
                      "part_b": artifact["part_b"]["totals"],
                      "tasks_sha256": artifact["evaluation"]["tasks_sha256"][:16],
                      "solver_sha256": artifact["solver"]["solver_sha256"][:16]},
                     indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
