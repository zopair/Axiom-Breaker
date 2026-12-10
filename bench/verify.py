"""Independent verifier for benchmark runs.

The verifier recomputes every reported number from raw primitives: the
predicted and expected value of each evaluation point, the solve index and the
censoring cap. It imports nothing from ``axiom/`` and no search or scoring code
other than :mod:`bench.stats`, which is itself independent. If a claimed metric
disagrees with the recomputation, verification fails and the run is not usable
as evidence.

Raw run schema ``ab.raw.run.v1``::

    {
      "schema": "ab.raw.run.v1",
      "experiment": "E1" | "E2" | "E3",
      "arm": "memory" | "no_memory" | "distractor" | "baseline" | "positive_control",
      "dataset_seed": <int>,
      "budget": <int>,          # evaluation budget for this run
      "tau": <int>,             # censoring cap, in evaluations
      "tolerance": <float>,     # absolute tolerance, fixed at 1e-9 by the protocol
      "solved": <bool>,
      "solved_at": <int|null>,  # 1-based evaluation index, null when censored
      "evaluations_used": <int>,
      "predictions": [{"point_id": <str>, "expected": <float>, "predicted": <float|null>}]
    }
"""
import argparse
import json
import math
import sys

from . import stats

SCHEMA = "ab.raw.run.v1"


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _abs_error(pred):
    if pred.get("predicted") is None or pred.get("expected") is None:
        return None
    return abs(float(pred["predicted"]) - float(pred["expected"]))


def recompute_run(rec, tolerance=None):
    """Recompute the pass decision, the solve index and the budget use."""
    tol = float(tolerance if tolerance is not None else rec.get("tolerance", 1e-9))
    preds = rec.get("predictions") or []
    errors = [_abs_error(p) for p in preds]
    failures = [i for i, e in enumerate(errors) if e is None or not (e <= tol)]
    solved = not failures and bool(preds)
    solved_at = rec.get("solved_at")
    return {
        "schema": rec.get("schema"),
        "experiment": rec.get("experiment"),
        "arm": rec.get("arm"),
        "dataset_seed": rec.get("dataset_seed"),
        "budget": rec.get("budget"),
        "tau": rec.get("tau"),
        "tolerance": tol,
        "n_predictions": len(preds),
        "max_abs_error": max([e for e in errors if e is not None], default=None),
        "failing_points": failures,
        "solved": solved,
        "solved_at": solved_at if solved else None,
        "evaluations_used": rec.get("evaluations_used"),
    }


def check_run(rec, tolerance=None):
    """Compare a run's own claims with the recomputation. Returns mismatches."""
    got = recompute_run(rec, tolerance)
    bad = []
    if got["schema"] != SCHEMA:
        bad.append({"field": "schema", "claimed": rec.get("schema"), "expected": SCHEMA})
    if bool(rec.get("solved")) != got["solved"]:
        bad.append({"field": "solved", "claimed": rec.get("solved"), "recomputed": got["solved"]})
    if got["solved"] and rec.get("solved_at") is None:
        bad.append({"field": "solved_at", "claimed": None, "recomputed": "required"})
    if got["solved"] and rec.get("solved_at") is not None:
        if not 1 <= int(rec["solved_at"]) <= int(rec.get("budget") or 0):
            bad.append({"field": "solved_at", "claimed": rec.get("solved_at"),
                        "recomputed": "outside 1..budget"})
    used = rec.get("evaluations_used")
    if used is not None and int(used) > int(rec.get("budget") or 0):
        bad.append({"field": "evaluations_used", "claimed": used, "recomputed": "exceeds budget"})
    if abs(float(rec.get("tolerance", 1e-9)) - 1e-9) > 0:
        bad.append({"field": "tolerance", "claimed": rec.get("tolerance"), "expected": 1e-9})
    return {"run": got, "mismatches": bad}


def run_times(records):
    """Per-run survival record: solve index, or the censoring cap."""
    out = []
    for rec in records:
        checked = recompute_run(rec)
        if checked["solved"]:
            if checked["solved_at"] is None:
                raise ValueError(
                    "run predicts every point correctly but records no solve index "
                    f"(arm={rec.get('arm')}, dataset_seed={rec.get('dataset_seed')}); "
                    "run check_run() and fix the record before analysis")
            out.append((float(checked["solved_at"]), True))
        else:
            out.append((float(checked["tau"]), False))
    return out


def recompute_experiment(runs_by_arm, tau, margin, alpha=0.05,
                         n_boot=4000, seed=20261210, min_ratio=2.0,
                         distractor_arm="distractor", baseline_arm="no_memory",
                         treatment_arm="memory"):
    """Recompute every arm statistic and the pre-registered success criteria.

    Direction convention (fixed by the protocol, and reported in the output so
    it cannot be read backwards):

    * ``rmst_ratio = RMST(no_memory) / RMST(memory)``; above 1 means memory
      reaches the target sooner, and the success condition is ``>= 2``.
    * ``rmst_difference = RMST(no_memory) - RMST(memory)``; positive means
      memory is faster, and the success condition is a positive difference
      whose whole 95% interval is above zero.
    * distractor equivalence uses ``RMST(distractor) / RMST(no_memory)``, which
      should sit near 1 when the distractor macro is worthless.
    """
    arms = sorted(runs_by_arm)
    result = {
        "tau": tau,
        "margin": margin,
        "alpha": alpha,
        "direction": {
            "rmst_ratio": "RMST(no_memory)/RMST(memory); >1 means memory is faster",
            "rmst_difference": "RMST(no_memory)-RMST(memory); >0 means memory is faster",
            "distractor_ratio": "RMST(distractor)/RMST(no_memory); ~1 means no effect",
        },
        "arms": {},
    }
    for arm in arms:
        recs = runs_by_arm[arm]
        times = run_times(recs)
        result["arms"][arm] = stats.rmst(times, tau)
        result["arms"][arm]["n_runs"] = len(recs)

    def paired(a_name, b_name):
        a = sorted(runs_by_arm[a_name], key=lambda r: r["dataset_seed"])
        b = sorted(runs_by_arm[b_name], key=lambda r: r["dataset_seed"])
        if [r["dataset_seed"] for r in a] != [r["dataset_seed"] for r in b]:
            raise ValueError(f"arms {a_name} and {b_name} are not paired on dataset_seed")
        return run_times(a), run_times(b)

    if treatment_arm in runs_by_arm and baseline_arm in runs_by_arm:
        baseline_times, treatment_times = paired(baseline_arm, treatment_arm)
        contrast = stats.rmst_contrast(baseline_times, treatment_times, tau, n_boot, seed)
        result["rmst_ratio"] = contrast["ratio"]
        result["rmst_ratio_ci95"] = contrast["ratio_ci95"]
        result["rmst_ratio_ci90"] = contrast["ratio_ci90"]
        result["rmst_difference"] = contrast["difference"]
        result["rmst_difference_ci95"] = contrast["difference_ci95"]
        result["bootstrap_resamples"] = contrast["bootstrap_resamples"]
        result["bootstrap_seed"] = contrast["bootstrap_seed"]
        result["success"] = {
            "ratio_at_least_min": bool(contrast["ratio"] >= min_ratio),
            "ratio_ci_lower_above_1": bool(contrast["ratio_ci95"][0] > 1.0),
            "difference_positive_ci_above_zero": bool(
                contrast["difference"] > 0 and contrast["difference_ci95"][0] > 0),
            "all_three_required": bool(
                contrast["ratio"] >= min_ratio
                and contrast["ratio_ci95"][0] > 1.0
                and contrast["difference"] > 0
                and contrast["difference_ci95"][0] > 0),
        }
    if distractor_arm in runs_by_arm and baseline_arm in runs_by_arm:
        distractor_times, baseline_times = paired(distractor_arm, baseline_arm)
        d_contrast = stats.rmst_contrast(distractor_times, baseline_times, tau, n_boot, seed)
        result["distractor_ratio"] = d_contrast["ratio"]
        result["distractor_ratio_ci90"] = d_contrast["ratio_ci90"]
        result["distractor_equivalence"] = stats.equivalence_from_interval(
            d_contrast["ratio_ci90"], margin)
    return result


def tost_on_censored_times(*_args, **_kwargs):
    """Refused on purpose.

    Cycle 2 computed TOST on per-seed log run times, using the censoring cap as
    if it were a solve time. A censoring cap is a lower bound, not a
    measurement, so that comparison is invalid and is withdrawn. Equivalence
    with censored runs is tested on the RMST ratio instead, through
    :func:`bench.stats.equivalence_from_interval`.
    """
    raise RuntimeError(
        "invalid analysis: censoring times are not solve times; "
        "use equivalence_from_interval on the RMST ratio")


def _close(a, b, rel=1e-9, abs_=1e-12):
    if a is None or b is None:
        return a is b
    return math.isclose(float(a), float(b), rel_tol=rel, abs_tol=abs_)


def compare_claimed(claimed, recomputed, path="", out=None):
    """Walk a claimed metrics tree and collect every disagreement."""
    out = [] if out is None else out
    if isinstance(claimed, dict) and isinstance(recomputed, dict):
        for key, value in claimed.items():
            here = f"{path}.{key}" if path else key
            if key not in recomputed:
                out.append({"path": here, "claimed": value, "recomputed": "absent"})
            else:
                compare_claimed(value, recomputed[key], here, out)
    elif isinstance(claimed, list) and isinstance(recomputed, list):
        if len(claimed) != len(recomputed):
            out.append({"path": path, "claimed": len(claimed), "recomputed": len(recomputed)})
        for i, (c, r) in enumerate(zip(claimed, recomputed)):
            compare_claimed(c, r, f"{path}[{i}]", out)
    elif isinstance(claimed, bool) or isinstance(recomputed, bool):
        if bool(claimed) != bool(recomputed):
            out.append({"path": path, "claimed": claimed, "recomputed": recomputed})
    elif isinstance(claimed, (int, float)) and isinstance(recomputed, (int, float)):
        if not _close(claimed, recomputed):
            out.append({"path": path, "claimed": claimed, "recomputed": recomputed})
    elif claimed != recomputed:
        out.append({"path": path, "claimed": claimed, "recomputed": recomputed})
    return out


def verify_experiment(runs_by_arm, claimed, tau, margin, alpha=0.05,
                      n_boot=4000, seed=20261210):
    run_checks = []
    for arm, recs in sorted(runs_by_arm.items()):
        for rec in recs:
            check = check_run(rec)
            if check["mismatches"]:
                run_checks.append({"arm": arm, "dataset_seed": rec.get("dataset_seed"),
                                   "mismatches": check["mismatches"]})
    recomputed = recompute_experiment(runs_by_arm, tau, margin, alpha, n_boot, seed)
    metric_mismatches = compare_claimed(claimed, recomputed) if claimed else []
    ok = not run_checks and not metric_mismatches
    return {"ok": ok, "run_mismatches": run_checks,
            "metric_mismatches": metric_mismatches, "recomputed": recomputed}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Verify raw benchmark runs independently.")
    parser.add_argument("--raw", required=True, help="raw runs JSON")
    parser.add_argument("--claimed", help="claimed metrics JSON")
    parser.add_argument("--tau", type=int, required=True)
    parser.add_argument("--margin", type=float, default=0.2)
    parser.add_argument("--alpha", type=float, default=0.05)
    args = parser.parse_args(argv)
    with open(args.raw, encoding="utf-8") as fh:
        raw = json.load(fh)
    runs_by_arm = {}
    for rec in raw.get("runs", raw if isinstance(raw, list) else []):
        runs_by_arm.setdefault(rec["arm"], []).append(rec)
    claimed = None
    if args.claimed:
        with open(args.claimed, encoding="utf-8") as fh:
            claimed = json.load(fh)
    report = verify_experiment(runs_by_arm, claimed, args.tau, args.margin, args.alpha)
    json.dump(report, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
