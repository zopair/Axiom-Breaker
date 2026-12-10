"""The ambiguity harness: frozen config in, one raw artifact out.

It runs two decision rules over the same frozen tasks and scores each query
against the outcome the protocol requires, so a prediction made where the
evidence does not decide is recorded as a wrong prediction even when it happens
to match the answer.
"""
import argparse
import hashlib
import json
import os
import platform

from . import detect, evalgen2, space, verifier2

SCHEMA = "ab.e3.solver.ambiguity.v1"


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
    if freeze(config) != config.get("sha256"):
        raise SystemExit("refusing to run: the protocol hash does not reproduce")
    return config


def score_task(task, rule_name):
    support_inputs = [pair["input"] for pair in task["support"]]
    support_outputs = [pair["output"] for pair in task["support"]]
    query_inputs = [query["input"] for query in task["queries"]]
    rule = detect.first_consistent if rule_name == "first_consistent" else detect.unanimous
    result = rule(support_inputs, support_outputs, query_inputs)
    rows = []
    for index, query in enumerate(task["queries"]):
        prediction = result["predictions"][index]
        abstained = result["abstained"][index]
        rows.append({
            "query_index": index,
            "required": query["required"],
            "abstained": abstained,
            "prediction_matches_answer": (not abstained and prediction == query["answer"]),
            "outcome": verifier2.classify(prediction, abstained, query["answer"],
                                          query["required"]),
        })
    return {"task_id": task["task_id"], "family": task["family"],
            "consistent_behaviours": result["consistent_behaviours"],
            "rows": rows}


def run(config_path, out_path):
    config = load_config(config_path)
    families = evalgen2.build_all(config["seeds"]["tasks"], config["sizes"])
    probe = evalgen2.probe_support_sizes(config["seeds"]["probe"],
                                         config["probe"]["support_sizes"],
                                         config["probe"]["samples"],
                                         config["sizes"]["queries"])

    blocks = {name: value for name, value in families.items()
              if isinstance(value, list)}
    results = {}
    for rule_name in config["rules_under_test"]:
        results[rule_name] = {}
        for family, tasks in blocks.items():
            rows = []
            per_task = []
            for task in tasks:
                scored = score_task(task, rule_name)
                per_task.append(scored)
                rows.extend(scored["rows"])
            results[rule_name][family] = {"tasks": len(tasks),
                                          "summary": verifier2.summarize(rows),
                                          "per_task": per_task}

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    artifact = {
        "schema": SCHEMA,
        "protocol": {"path": config_path, "file_sha256": file_sha256(config_path),
                     "freeze_sha256": config["sha256"]},
        "space": {"module": "solver2.space", "max_depth": space.MAX_DEPTH,
                  "primitives": list(space.PRIMITIVES),
                  "programs_enumerated": sum(1 for _ in space.programs())},
        "modules": {name: file_sha256(os.path.join(here, "solver2", name))
                    for name in ("space.py", "detect.py", "evalgen2.py",
                                 "verifier2.py", "harness2.py")},
        "tasks": {"seeds": config["seeds"], "sizes": config["sizes"],
                  "families": {name: len(tasks) for name, tasks in blocks.items()},
                  "tasks_sha256": digest(families["identifying"] + families["ambiguous"]
                                         + families["coincidental"]),
                  "support_6": {"blocks": len(families["coincidental_support_6"]["blocks"]),
                                "not_found": families["coincidental_support_6"]["not_found"],
                                "attempts": families["coincidental_support_6"]["attempts"]}},
        "results": results,
        "support_size_probe": probe,
        "runtime": {"python": platform.python_version(),
                    "implementation": platform.python_implementation()},
    }
    artifact["hashes"] = {"artifact_body_sha256": digest(artifact)}
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, sort_keys=True, ensure_ascii=False,
                  separators=(",", ":"))
    return artifact


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the E3 ambiguity pilot.")
    parser.add_argument("--config", default="configs/e3-ambiguity-protocol-v1.json")
    parser.add_argument("--out", default="artifacts/raw/e3-ambiguity-pilot-v1.json")
    args = parser.parse_args(argv)
    artifact = run(args.config, args.out)
    summary = {}
    for rule_name, per_family in artifact["results"].items():
        summary[rule_name] = {family: block["summary"]
                              for family, block in per_family.items()}
    print(json.dumps({"out": args.out, "summary": summary,
                      "tasks_sha256": artifact["tasks"]["tasks_sha256"][:16]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
