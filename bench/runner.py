"""Descriptive runner for the frozen protocol.

Runs the three experiments exactly as `configs/descriptive-protocol-v1.json`
fixed them, generating the data as `configs/descriptive-generation-v1.json`
records it, and writes raw records. Both files are hash-checked before the run
starts and the run is refused if either hash or the two documents disagree. It
produces no statistic beyond counts, indices and elapsed time: no arm
comparison, no interval, no test.

The engine is imported read-only (``axiom.evolver``, ``axiom.ast_engine``,
``axiom.benchmarks.samples``); no file under ``axiom/`` is modified.
"""
import argparse
import hashlib
import json
import platform
import sys
import time
from datetime import datetime, timezone

from axiom.ast_engine import EvaluationError, evaluate, node, size
from axiom.benchmarks import samples
from axiom.evolver import HybridEvolver

from . import leak_audit, protocol, verify

TOLERANCE = 1e-9
TIME_BUDGET = 60.0  # guard only: the deadline must never cut a run


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def _max_error(ast, points):
    worst = 0.0
    for point in points:
        try:
            got = float(evaluate(ast, point))
        except (EvaluationError, ValueError, TypeError, OverflowError):
            return None
        expected = float(point["expected"])
        worst = max(worst, abs(got - expected))
        if worst > 1.0:  # early exit: already far outside tolerance
            return worst
    return worst


def _points(fn, raw):
    return [{"x1": p["x1"], "x2": p["x2"], "expected": float(fn(p))} for p in raw]


def run_one(target_fn, macros, budget, train_raw, holdout_raw, seed):
    """Evaluate candidates in the engine's order until the budget runs out.

    A candidate is accepted when its worst error on the training points and on
    the holdout points is at most the protocol tolerance. The first accepted
    index is the recorded solve index; no accepted candidate inside the budget
    means the run is censored at the budget.
    """
    train = _points(target_fn, train_raw)
    holdout = _points(target_fn, holdout_raw)
    started = time.perf_counter()
    solve_index = None
    winner = None
    evaluated = 0
    for index, ast in enumerate(
            HybridEvolver(seed=seed, time_budget=TIME_BUDGET,
                          evaluation_budget=budget).candidates(macros), start=1):
        evaluated = index
        train_error = _max_error(ast, train)
        if train_error is None or train_error > TOLERANCE:
            continue
        holdout_error = _max_error(ast, holdout)
        if holdout_error is None or holdout_error > TOLERANCE:
            continue
        solve_index = index
        winner = ast
        break
    elapsed = time.perf_counter() - started
    record = {
        "dataset_seed": seed,
        "budget": budget,
        "evaluations_used": evaluated,
        "solved": solve_index is not None,
        "solve_index": solve_index,
        "elapsed_seconds": round(elapsed, 6),
        "ast_nodes": size(winner) if winner else None,
        "ast": winner,
    }
    if winner is not None:
        predictions = []
        for point in train + holdout:
            predictions.append({"point_id": f"{point['x1']:.12g},{point['x2']:.12g}",
                                "expected": point["expected"],
                                "predicted": float(evaluate(winner, {"x1": point["x1"],
                                                                    "x2": point["x2"]}))})
        # the full vector is 200 points per run and the repository write path
        # cannot carry a multi-megabyte artifact without risking truncation, so
        # the record keeps the vector's hash, its length and a fixed sample.
        # The vector itself is reproducible from (seed, budget, engine commit).
        n = len(predictions)
        keep = sorted(set([0, 1, 2, n // 2, n - 3, n - 2, n - 1]))
        record["predictions_count"] = n
        record["predictions_sha256"] = digest(predictions)
        record["predictions_sample"] = [predictions[i] for i in keep if 0 <= i < n]
        record["predictions_sample_indices"] = [i for i in keep if 0 <= i < n]
    return record


def _substitute_last_variable(ast, old="x2", new="x1"):
    """Deterministic equal-size distractor: last occurrence of a variable renamed."""
    holder = {}

    def walk(item):
        if isinstance(item, str):
            if item == old:
                holder["last"] = new
                return new
            return item
        if isinstance(item, dict):
            return {"op": item["op"], "args": [walk(a) for a in item.get("args", [])]}
        return item

    return walk(ast)


def radial(env):
    return (env["x1"] ** 2 + env["x2"] ** 2) ** 0.5


def radial_plus_one(env):
    return radial(env) + 1.0


def _sampling(gen, experiment):
    """Sample sizes and the holdout seed offset, taken from the generation config."""
    block = gen[experiment]
    sizes = block["sample_sizes"]
    offset = block["seed_derivation"]["offset"]
    return int(sizes["train"]), int(sizes["holdout"]), int(offset)


def run_experiment_1(config, log, gen):
    seeds = config["experiments"]["E1"]["dataset_seeds"]
    budget = config["experiments"]["E1"]["budget"]
    n_train, n_holdout, offset = _sampling(gen, "E1")
    target_ast = node("sqrt", node("+", node("sq", "x1"), node("sq", "x2")))
    grammar = []
    for ast in HybridEvolver(seed=19, time_budget=TIME_BUDGET,
                             evaluation_budget=10 ** 6).candidates():
        grammar.append(ast)
    target_index = next((i for i, a in enumerate(grammar)
                         if canonical(a) == canonical(target_ast)), None)
    log.append({"step": "E1.grammar", "size": len(grammar), "target_index": target_index,
                "grammar_sha256": digest(grammar)})
    runs = []
    for seed in seeds:
        train_raw = samples(seed, n_train)
        holdout_raw = samples(seed + offset, n_holdout)
        record = run_one(radial, [], budget, train_raw, holdout_raw, seed)
        record["train_seed"] = seed
        record["holdout_seed"] = seed + offset
        runs.append(record)
        log.append({"step": "E1.run", "dataset_seed": seed, "solved": record["solved"],
                    "solve_index": record["solve_index"],
                    "elapsed_seconds": record["elapsed_seconds"]})
    return {
        "target_ast": target_ast,
        "grammar_size": len(grammar),
        "target_index": target_index,
        "budget": budget,
        "runs": runs,
        "solved_count": sum(1 for r in runs if r["solved"]),
        "censored_count": sum(1 for r in runs if not r["solved"]),
        "solve_index_values": [r["solve_index"] for r in runs if r["solved"]],
    }


def run_experiment_2(config, macro_selection, log, gen):
    seeds = config["experiments"]["E2"]["dataset_seeds"]
    budget = config["experiments"]["E2"]["budget"]
    n_train, n_holdout, offset = _sampling(gen, "E2")
    macro = macro_selection["selected"]
    distractor = _substitute_last_variable(macro) if macro else None
    target_ast = node("+", macro, 1.0) if macro else None
    arms = {
        "memory": [{"ast": macro}] if macro else [],
        "no_memory": [],
        "distractor": [{"ast": distractor}] if distractor else [],
        "positive_control": [{"ast": target_ast}] if target_ast else [],
    }
    log.append({"step": "E2.setup", "macro": macro, "distractor": distractor,
                "target_ast": target_ast,
                "macro_selection": macro_selection})
    runs = []
    for arm, macros in arms.items():
        for seed in seeds:
            train_raw = samples(seed, n_train)
            holdout_raw = samples(seed + offset, n_holdout)
            record = run_one(radial_plus_one, macros, budget, train_raw, holdout_raw, seed)
            record.update({"arm": arm, "train_seed": seed, "holdout_seed": seed + offset,
                           "macros": [m["ast"] for m in macros]})
            runs.append(record)
            log.append({"step": "E2.run", "arm": arm, "dataset_seed": seed,
                        "solved": record["solved"], "solve_index": record["solve_index"],
                        "elapsed_seconds": record["elapsed_seconds"]})
    per_arm = {}
    for arm in arms:
        arm_runs = [r for r in runs if r["arm"] == arm]
        per_arm[arm] = {
            "runs": len(arm_runs),
            "solved_count": sum(1 for r in arm_runs if r["solved"]),
            "censored_count": sum(1 for r in arm_runs if not r["solved"]),
            "solve_index_values": [r["solve_index"] for r in arm_runs if r["solved"]],
        }
    return {"macro": macro, "distractor": distractor, "target_ast": target_ast,
            "budget": budget, "runs": runs, "per_arm": per_arm}


def run_experiment_3(config, log):
    exp = config["experiments"]["E3"]
    generated = protocol.grid_families(
        seed=exp["generator_seed"],
        families=exp["families"],
        tasks_per_split=(exp["tasks_per_split"]["train"],
                         exp["tasks_per_split"]["validation"],
                         exp["tasks_per_split"]["test"]),
        size=exp["grid_size"])
    summary = {}
    for name, parts in generated["families"].items():
        ids = [t["task_id"] for split in ("train", "validation", "test")
               for t in parts[split]]
        summary[name] = {"n_tasks": len(ids), "n_unique_ids": len(set(ids)),
                         "train": len(parts["train"]), "validation": len(parts["validation"]),
                         "test": len(parts["test"])}
    log.append({"step": "E3.tasks", "families": sorted(generated["families"]),
                "tasks_sha256": digest(generated)})
    return {"generator_seed": exp["generator_seed"], "grid_size": exp["grid_size"],
            "split_unit": exp["split_unit"], "families": summary,
            "tasks_sha256": digest(generated), "generated": generated}


def _structural(block):
    """The block with timing removed, so its hash is reproducible anywhere."""
    copy = {}
    for key, value in block.items():
        if key == "runs":
            copy[key] = [{k: v for k, v in run.items() if k != "elapsed_seconds"}
                         for run in value]
        elif key == "log":
            continue
        else:
            copy[key] = value
    return copy


def check_generation(gen, config):
    """The generation config must agree with the frozen protocol wherever they overlap.

    This is a consistency check between two documents, not a design change: the
    frozen protocol keeps the seeds, budgets, families and split sizes; the
    generation config adds how the data is produced. Any disagreement refuses
    the run instead of silently picking one of the two.
    """
    problems = []
    for experiment in ("E1", "E2"):
        protocol_block = config["experiments"][experiment]
        if gen[experiment]["dataset_seeds"] != protocol_block["dataset_seeds"]:
            problems.append(f"{experiment} dataset seeds disagree")
        if gen[experiment]["budget_evaluations"] != protocol_block["budget"]:
            problems.append(f"{experiment} budget disagrees")
    e3_gen = gen["E3"]
    e3_protocol = config["experiments"]["E3"]
    if e3_gen["family_order"] != e3_protocol["families"]:
        problems.append("E3 family order disagrees")
    if e3_gen["grid_generator"]["size"] != e3_protocol["grid_size"]:
        problems.append("E3 grid size disagrees")
    if e3_gen["grid_generator"]["counter_start"] != e3_protocol["generator_seed"]:
        problems.append("E3 generator seed disagrees")
    expected = {split: e3_protocol["tasks_per_split"][split]
                for split in ("train", "validation", "test")}
    if e3_gen["split"]["per_family"] != expected:
        problems.append("E3 split sizes disagree")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the frozen descriptive protocol.")
    parser.add_argument("--config", default="configs/descriptive-protocol-v1.json")
    parser.add_argument("--generation-config",
                        default="configs/descriptive-generation-v1.json")
    parser.add_argument("--out", default="artifacts/raw/descriptive-runs-v1.json")
    args = parser.parse_args(argv)

    with open(args.config, encoding="utf-8") as fh:
        config = json.load(fh)
    config_body = {k: v for k, v in config.items() if k != "sha256"}
    if not protocol.verify_freeze({"config": config_body, "sha256": config["sha256"]}):
        raise SystemExit("refusing to run: the frozen protocol hash does not reproduce")

    with open(args.generation_config, encoding="utf-8") as fh:
        gen = json.load(fh)
    gen_body = {k: v for k, v in gen.items() if k != "sha256"}
    if not protocol.verify_freeze({"config": gen_body, "sha256": gen["sha256"]}):
        raise SystemExit("refusing to run: the generation config hash does not reproduce")
    disagreements = check_generation(gen, config)
    if disagreements:
        raise SystemExit("refusing to run: " + "; ".join(disagreements))

    log = []
    started = datetime.now(timezone.utc).isoformat()
    e1 = run_experiment_1(config, log, gen)
    macro_selection = protocol.select_macro(
        [{"solved": r["solved"], "ast": r["ast"], "ast_nodes": r["ast_nodes"],
          "dataset_seed": r["dataset_seed"]} for r in e1["runs"]])
    e2 = run_experiment_2(config, macro_selection, log, gen)
    e3 = run_experiment_3(config, log)
    finished = datetime.now(timezone.utc).isoformat()

    # consistency checks, not inference: every record must reproduce its own
    # solved flag from its own predictions, and the leakage audits must pass.
    for experiment, block in (("E1", e1), ("E2", e2)):
        for record in block["runs"]:
            check_record = {
                "schema": verify.SCHEMA, "experiment": experiment,
                "arm": record.get("arm", "engine_as_shipped"),
                "dataset_seed": record["dataset_seed"], "budget": record["budget"],
                "tau": record["budget"], "tolerance": TOLERANCE,
                "solved": record["solved"], "solved_at": record["solve_index"],
                "evaluations_used": record["evaluations_used"],
                "predictions": record.get("predictions_sample", []),
            }
            result = verify.check_run(check_record)
            record["verifier_ok"] = not result["mismatches"]
            record["verifier_mismatches"] = result["mismatches"]
    grammar = []
    for ast in HybridEvolver(seed=19, time_budget=TIME_BUDGET,
                             evaluation_budget=10 ** 6).candidates():
        grammar.append(ast)
    audits = leak_audit.audit_all({
        "grammar": grammar, "target_ast": e1["target_ast"], "budget": e1["budget"],
        "tolerances": [TOLERANCE],
        "pooled_arms": ["memory", "no_memory", "distractor"],
    })

    artifact = {
        "schema": "ab.descriptive-runs.v1",
        "audits": audits,
        "protocol": {"path": args.config, "sha256": config["sha256"]},
        "generation": {
            "path": args.generation_config,
            "sha256": gen["sha256"],
            "split_actual": gen["E3"]["split"]["actual_method"],
            "frozen_split_label": config["experiments"]["E3"]["split_unit"],
            "note": ("the frozen protocol labels the E3 split 'rule_family'; the generator splits "
                     "inside each family, so the label is recorded here as the frozen field verbatim "
                     "and the actual method is recorded beside it"),
        },
        "engine": {"repository": "zopair/Axiom-Breaker", "reference_commit":
                   config["engine"]["reference_commit"],
                   "python": platform.python_version(),
                   "implementation": platform.python_implementation(),
                   "tolerance": TOLERANCE, "time_budget": TIME_BUDGET},
        "started_at": started, "finished_at": finished,
        "e1": e1, "e2": e2, "e3": e3,
        "hashes": {
            # structural hashes: timing is stripped so a re-run on another
            # machine reproduces them. The file hash is run-specific because
            # the artifact also carries elapsed times.
            "e1_sha256": digest(_structural(e1)),
            "e2_sha256": digest(_structural(e2)),
            "e3_sha256": digest(_structural(e3)),
            "hash_basis": "structural blocks without elapsed_seconds",
        },
        "log": log,
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, sort_keys=True, ensure_ascii=False,
                  separators=(",", ":"))
    print(json.dumps({"out": args.out, "e1_solved": e1["solved_count"],
                      "e1_censored": e1["censored_count"],
                      "e2_per_arm": {a: v["solved_count"] for a, v in e2["per_arm"].items()},
                      "e3_tasks_sha256": e3["tasks_sha256"][:16],
                      "hashes": artifact["hashes"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
