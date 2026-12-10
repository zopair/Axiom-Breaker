"""Mechanical leakage and validity audits run before any experiment starts.

Every check is a pure function over exported artifacts (JSON), so an audit can
be re-run by a third party from the committed raw data without executing the
search engine. A single failed check blocks the experiment: the runner refuses
to write results when :func:`audit_all` reports ``ok: false``.

Check ids follow the specification's B1-B6 and E1-E2 requirements, collapsed
into the eight concrete checks below (the mapping is recorded in the cycle
report).
"""
import hashlib
import json


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def target_reachable_within_budget(grammar, target_ast, budget):
    """L1: the target must not appear in the enumerated grammar inside the budget."""
    target = _canonical(target_ast)
    for index, expr in enumerate(grammar):
        if _canonical(expr) == target:
            return {
                "id": "L1",
                "name": "target_reachable_within_budget",
                "passed": index >= int(budget),
                "evidence": {"target_index": index, "budget": int(budget),
                             "note": "index is 0-based enumeration order"},
            }
    return {"id": "L1", "name": "target_reachable_within_budget", "passed": True,
            "evidence": {"target_index": None, "budget": int(budget)}}


def macro_gap_present(grammar, target_ast):
    """L2: without memory the target must be absent from the full grammar."""
    target = _canonical(target_ast)
    present = any(_canonical(e) == target for e in grammar)
    return {"id": "L2", "name": "macro_gap_present", "passed": not present,
            "evidence": {"present_without_macro": present}}


def verifier_independence(paths, forbidden="axiom"):
    """L3: no verifier source may import the search code."""
    hits = []
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, 1):
                stripped = line.strip()
                if stripped.startswith(("import ", "from ")) and forbidden in stripped:
                    hits.append({"path": path, "line": lineno, "text": stripped})
    return {"id": "L3", "name": "verifier_independence", "passed": not hits,
            "evidence": {"violations": hits, "forbidden": forbidden}}


def split_disjoint(named_splits):
    """L4: train, validation and test point sets must not share a point."""
    seen = {}
    clashes = []
    for name, points in named_splits.items():
        for point in points:
            key = _canonical(point)
            if key in seen:
                clashes.append({"point": point, "splits": [seen[key], name]})
            else:
                seen[key] = name
    return {"id": "L4", "name": "split_disjoint", "passed": not clashes,
            "evidence": {"clashes": clashes[:20], "n_clashes": len(clashes)}}


def tolerance_uniform(tolerances, expected=1e-9):
    """L5: one absolute tolerance everywhere; the extension must not be looser."""
    bad = [t for t in tolerances if abs(float(t) - float(expected)) > 0]
    return {"id": "L5", "name": "tolerance_uniform", "passed": not bad,
            "evidence": {"expected": expected, "offending": bad}}


def determinism(runs):
    """L6: identical parameters must produce identical recorded output hashes."""
    by_params = {}
    clashes = []
    for run in runs:
        params = _canonical({k: run[k] for k in sorted(run) if k.startswith("param_")})
        digest = hashlib.sha256(_canonical(run.get("output", {}))).hexdigest()
        if params in by_params and by_params[params] != digest:
            clashes.append({"params": params.decode(), "hashes": [by_params[params], digest]})
        by_params[params] = digest
    return {"id": "L6", "name": "determinism", "passed": not clashes,
            "evidence": {"clashes": clashes[:20], "n_distinct_parameter_sets": len(by_params)}}


def budget_respected(runs):
    """L7: no run may consume more evaluations than its declared budget."""
    over = [{"dataset_seed": r.get("dataset_seed"), "used": r.get("evaluations_used"),
             "budget": r.get("budget")} for r in runs
            if int(r.get("evaluations_used") or 0) > int(r.get("budget") or 0)]
    return {"id": "L7", "name": "budget_respected", "passed": not over,
            "evidence": {"violations": over}}


def positive_control_excluded(pooled_arms, control_arm="positive_control"):
    """L8: the positive control is reported alone and excluded from pooling."""
    ok = control_arm not in set(pooled_arms)
    return {"id": "L8", "name": "positive_control_excluded", "passed": ok,
            "evidence": {"pooled_arms": sorted(pooled_arms), "control_arm": control_arm}}


def audit_all(payload):
    """Run every audit that the payload supplies inputs for."""
    checks = []
    if "grammar" in payload and "target_ast" in payload and "budget" in payload:
        checks.append(target_reachable_within_budget(payload["grammar"], payload["target_ast"],
                                                     payload["budget"]))
        checks.append(macro_gap_present(payload["grammar"], payload["target_ast"]))
    if "verifier_paths" in payload:
        checks.append(verifier_independence(payload["verifier_paths"]))
    if "splits" in payload:
        checks.append(split_disjoint(payload["splits"]))
    if "tolerances" in payload:
        checks.append(tolerance_uniform(payload["tolerances"]))
    if "runs" in payload:
        checks.append(determinism(payload["runs"]))
        checks.append(budget_respected(payload["runs"]))
    if "pooled_arms" in payload:
        checks.append(positive_control_excluded(payload["pooled_arms"]))
    failed = [c["id"] for c in checks if not c["passed"]]
    return {"ok": not failed, "failed": failed, "checks": checks}
