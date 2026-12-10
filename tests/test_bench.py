"""Tests for the new bench package. Standard library only.

Run with:  python -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from bench import claims, leak_audit, protocol, stats, verify  # noqa: E402

try:  # the runner imports the engine, which is present in the repository tree
    from bench import runner  # noqa: E402
    HAVE_RUNNER = True
except Exception:  # pragma: no cover - only when axiom/ is not importable
    runner = None
    HAVE_RUNNER = False

BENCH_DIR = os.path.join(ROOT, "bench")


class StatsTests(unittest.TestCase):
    def test_student_t(self):
        self.assertAlmostEqual(stats.student_t_cdf(1.8125, 10), 0.95, places=4)
        self.assertAlmostEqual(stats.student_t_ppf(0.95, 10), 1.8125, places=4)
        self.assertAlmostEqual(stats.student_t_ppf(0.975, 30), 2.0423, places=4)

    def test_noncentral_t_matches_reference(self):
        # Reference values computed independently with SciPy's nct.cdf.
        self.assertAlmostEqual(stats.noncentral_t_cdf(-1.0, 10, 2.0), 0.0018, places=4)
        self.assertAlmostEqual(stats.noncentral_t_cdf(2.0, 20, 1.0), 0.8239, places=3)

    def test_tost_power_and_sample_size(self):
        self.assertAlmostEqual(stats.tost_power(70, 0.5, 0.2), 0.9048, places=4)
        self.assertLess(stats.tost_power(69, 0.5, 0.2), 0.90)
        self.assertEqual(stats.tost_sample_size(0.5, 0.2), 70)
        self.assertEqual(stats.tost_sample_size(0.3, 0.2), 26)
        self.assertEqual(stats.tost_sample_size(0.2, 0.2), 13)

    def test_kaplan_meier_and_rmst_hand_example(self):
        records = [(1.0, True), (2.0, True), (3.0, False)]
        km = stats.kaplan_meier(records)
        self.assertEqual(km["events"], 2)
        self.assertEqual(km["censored"], 1)
        self.assertAlmostEqual(km["curve"][0]["survival"], 2.0 / 3.0)
        self.assertAlmostEqual(km["curve"][1]["survival"], 1.0 / 3.0)
        # area: 1*1 + 1*(2/3) + 1*(1/3)
        self.assertAlmostEqual(stats.rmst(records, 3.0)["rmst"], 2.0, places=9)

    def test_censored_run_contributes_only_its_time(self):
        records = [(5.0, False), (5.0, False)]
        out = stats.rmst(records, 5.0)
        self.assertAlmostEqual(out["rmst"], 5.0, places=9)
        self.assertEqual(out["events"], 0)
        self.assertEqual(out["censored"], 2)

    def test_rmst_ratio_bootstrap_is_deterministic(self):
        a = [(1.0, True), (2.0, True), (2.0, False)]
        b = [(3.0, True), (4.0, True), (4.0, False)]
        first = stats.rmst_ratio(a, b, 4.0, n_boot=200, seed=7)
        second = stats.rmst_ratio(a, b, 4.0, n_boot=200, seed=7)
        self.assertEqual(first["ci95"], second["ci95"])
        self.assertLess(first["ratio"], 1.0)

    def test_tost_paired(self):
        equivalent = stats.tost_paired([0.01, -0.02, 0.0, 0.03, -0.01], 0.2)
        self.assertTrue(equivalent["equivalent"])
        different = stats.tost_paired([0.5, 0.52, 0.48, 0.51, 0.49], 0.2)
        self.assertFalse(different["equivalent"])

    def test_tost_from_se(self):
        near = stats.tost_from_se(0.02, 0.05, 40, 0.2)
        self.assertTrue(near["equivalent"])
        far = stats.tost_from_se(0.35, 0.05, 40, 0.2)
        self.assertFalse(far["equivalent"])
        self.assertEqual(far["df"], 39)

    def test_one_sided_power(self):
        # a one-sided test needs far fewer pairs than the TOST equivalence test
        self.assertGreater(stats.one_sided_power(10, 0.693, 0.5), 0.90)
        self.assertLess(stats.one_sided_power(4, 0.693, 0.5), 0.90)

    def test_mcnemar_exact(self):
        self.assertAlmostEqual(stats.mcnemar_exact(0, 10)["p"], 2.0 / 1024.0, places=12)
        self.assertAlmostEqual(stats.mcnemar_exact(5, 5)["p"], 1.0, places=12)


def _run(arm, seed, solved, solved_at, budget=250, predicted=5.0, expected=5.0):
    return {
        "schema": verify.SCHEMA, "experiment": "E2", "arm": arm,
        "dataset_seed": seed, "budget": budget, "tau": budget, "tolerance": 1e-9,
        "solved": solved, "solved_at": solved_at if solved else None,
        "evaluations_used": solved_at if solved else budget,
        "predictions": [{"point_id": "p1", "expected": expected, "predicted": predicted}],
    }


class VerifierTests(unittest.TestCase):
    def test_clean_run_passes(self):
        self.assertEqual(verify.check_run(_run("memory", 1, True, 100))["mismatches"], [])

    def test_false_claim_of_success_is_caught(self):
        rec = _run("memory", 1, True, 100, predicted=9.0)
        bad = verify.check_run(rec)["mismatches"]
        self.assertEqual(bad[0]["field"], "solved")
        self.assertFalse(bad[0]["recomputed"])

    def test_claim_of_censoring_when_solved_is_caught(self):
        rec = _run("memory", 1, False, None)
        self.assertTrue(verify.check_run(rec)["mismatches"])

    def test_censored_run_without_a_prediction_uses_the_cap(self):
        rec = _run("no_memory", 3, False, None, predicted=None)
        self.assertEqual(verify.check_run(rec)["mismatches"], [])
        self.assertEqual(verify.run_times([rec]), [(250.0, False)])

    def test_inconsistent_record_is_refused_by_the_analysis(self):
        rec = _run("memory", 1, True, None)
        with self.assertRaises(ValueError):
            verify.run_times([rec])

    def test_budget_overrun_and_loose_tolerance_are_caught(self):
        rec = _run("memory", 1, True, 100)
        rec["evaluations_used"] = 400
        rec["tolerance"] = 1e-6
        fields = {m["field"] for m in verify.check_run(rec)["mismatches"]}
        self.assertEqual(fields, {"evaluations_used", "tolerance"})

    def test_metric_tampering_is_caught(self):
        arms = {
            "memory": [_run("memory", s, True, 90 + 10 * s) for s in (1, 2, 3, 4)],
            "no_memory": [_run("no_memory", s, False, None, predicted=None) for s in (1, 2, 3, 4)],
        }
        honest = verify.recompute_experiment(arms, 250, 0.2, n_boot=200)
        self.assertTrue(verify.verify_experiment(arms, honest, 250, 0.2, n_boot=200)["ok"])
        tampered = json.loads(json.dumps(honest))
        tampered["rmst_ratio"] = tampered["rmst_ratio"] * 1.5
        result = verify.verify_experiment(arms, tampered, 250, 0.2, n_boot=200)
        self.assertFalse(result["ok"])
        self.assertTrue(result["metric_mismatches"])

    def test_arms_must_be_paired_on_seed(self):
        arms = {"memory": [_run("memory", 1, True, 10)],
                "no_memory": [_run("no_memory", 2, True, 10)]}
        with self.assertRaises(ValueError):
            verify.recompute_experiment(arms, 250, 0.2, n_boot=50)


class LeakAuditTests(unittest.TestCase):
    def test_target_inside_budget_fails(self):
        grammar = [{"op": "sq", "args": ["x1"]}] * 184 + [{"op": "target", "args": []}]
        out = leak_audit.target_reachable_within_budget(grammar, {"op": "target", "args": []}, 250)
        self.assertFalse(out["passed"])
        self.assertEqual(out["evidence"]["target_index"], 184)

    def test_target_outside_budget_passes(self):
        grammar = [{"op": "sq", "args": ["x1"]}] * 300 + [{"op": "target", "args": []}]
        out = leak_audit.target_reachable_within_budget(grammar, {"op": "target", "args": []}, 250)
        self.assertTrue(out["passed"])

    def test_macro_gap(self):
        target = {"op": "add1", "args": []}
        # the gap exists (passes) when the target is absent from the grammar
        self.assertTrue(leak_audit.macro_gap_present([{"op": "sq", "args": ["x1"]}], target)["passed"])
        # and is closed (fails) when the target is already reachable without memory
        self.assertFalse(leak_audit.macro_gap_present([target], target)["passed"])

    def test_verifier_sources_never_import_the_search_code(self):
        paths = [os.path.join(BENCH_DIR, name) for name in
                 ("stats.py", "verify.py", "leak_audit.py", "protocol.py")]
        out = leak_audit.verifier_independence(paths)
        self.assertTrue(out["passed"], out["evidence"])

    def test_split_disjoint(self):
        self.assertTrue(leak_audit.split_disjoint({"train": [{"x": 1}], "test": [{"x": 2}]})["passed"])
        self.assertFalse(leak_audit.split_disjoint({"train": [{"x": 1}], "test": [{"x": 1}]})["passed"])

    def test_tolerance_uniform(self):
        self.assertTrue(leak_audit.tolerance_uniform([1e-9, 1e-9])["passed"])
        self.assertFalse(leak_audit.tolerance_uniform([1e-9, 1e-6])["passed"])

    def test_determinism_and_budget(self):
        same = [{"param_seed": 1, "output": {"ast": "a"}, "evaluations_used": 10, "budget": 250},
                {"param_seed": 1, "output": {"ast": "a"}, "evaluations_used": 10, "budget": 250}]
        self.assertTrue(leak_audit.determinism(same)["passed"])
        differs = [same[0], {"param_seed": 1, "output": {"ast": "b"},
                             "evaluations_used": 10, "budget": 250}]
        self.assertFalse(leak_audit.determinism(differs)["passed"])
        self.assertFalse(leak_audit.budget_respected(
            [{"dataset_seed": 1, "evaluations_used": 300, "budget": 250}])["passed"])

    def test_positive_control_excluded(self):
        self.assertTrue(leak_audit.positive_control_excluded(["memory", "no_memory"])["passed"])
        self.assertFalse(leak_audit.positive_control_excluded(["memory", "positive_control"])["passed"])

    def test_audit_all_reports_failed_ids(self):
        payload = {"grammar": [{"op": "target", "args": []}], "target_ast": {"op": "target", "args": []},
                   "budget": 250, "tolerances": [1e-9, 1e-6]}
        out = leak_audit.audit_all(payload)
        self.assertFalse(out["ok"])
        self.assertIn("L1", out["failed"])
        self.assertIn("L5", out["failed"])


def _rec(arm, seed, at, solved=True, budget=250):
    return {
        "schema": verify.SCHEMA, "experiment": "E2", "arm": arm, "dataset_seed": seed,
        "budget": budget, "tau": budget, "tolerance": 1e-9,
        "solved": solved, "solved_at": at if solved else None,
        "evaluations_used": at if solved else budget,
        "predictions": [{"point_id": "p1", "expected": 5.0,
                         "predicted": 5.0 if solved else None}],
    }


class DirectionAndCensoringTests(unittest.TestCase):
    """The direction convention and the censoring behaviour, on synthetic data."""

    def test_rmst_matches_a_naive_integration_of_the_km_curve(self):
        records = [(1.0, True), (2.0, False), (3.0, True), (6.0, True), (8.0, False)]
        tau = 7.0
        km = stats.kaplan_meier(records)
        # independent check: step through [0, tau] on a fine grid and sum S(t)*dt
        steps = 7000
        dt = tau / steps
        area = 0.0
        for i in range(steps):
            t = (i + 0.5) * dt
            surv = 1.0
            for pt in km["curve"]:
                if pt["time"] <= t:
                    surv = pt["survival"]
            area += surv * dt
        self.assertAlmostEqual(stats.rmst(records, tau)["rmst"], area, places=4)

    def test_fully_censored_arm_reaches_the_cap(self):
        arm = [_rec("no_memory", s, None, False) for s in (1, 2, 3)]
        out = verify.recompute_experiment({"no_memory": arm}, 250, 0.2, n_boot=50)
        self.assertAlmostEqual(out["arms"]["no_memory"]["rmst"], 250.0, places=9)
        self.assertEqual(out["arms"]["no_memory"]["events"], 0)

    def test_partial_censoring_is_between_the_extremes(self):
        solved = [(10.0, True)] * 4
        censored = [(250.0, False)] * 4
        mixed = solved[:2] + censored[:2]
        r_solved = stats.rmst(solved, 250)["rmst"]
        r_mixed = stats.rmst(mixed, 250)["rmst"]
        r_censored = stats.rmst(censored, 250)["rmst"]
        self.assertLess(r_solved, r_mixed)
        self.assertLess(r_mixed, r_censored)

    def test_direction_memory_faster_gives_ratio_above_one(self):
        arms = {"memory": [_rec("memory", s, 5 + s) for s in (1, 2, 3, 4, 5)],
                "no_memory": [_rec("no_memory", s, None, False) for s in (1, 2, 3, 4, 5)]}
        out = verify.recompute_experiment(arms, 250, 0.2, n_boot=300)
        self.assertGreater(out["rmst_ratio"], 1.0)
        self.assertGreater(out["rmst_difference"], 0.0)
        self.assertTrue(out["success"]["all_three_required"])

    def test_reversed_direction_fails_every_success_condition(self):
        # memory is slower here: it solves late, the baseline solves early
        arms = {"memory": [_rec("memory", s, 200 + s) for s in (1, 2, 3, 4, 5)],
                "no_memory": [_rec("no_memory", s, 10 + s) for s in (1, 2, 3, 4, 5)]}
        out = verify.recompute_experiment(arms, 250, 0.2, n_boot=300)
        self.assertLess(out["rmst_ratio"], 1.0)
        self.assertLess(out["rmst_difference"], 0.0)
        self.assertFalse(out["success"]["ratio_at_least_min"])
        self.assertFalse(out["success"]["ratio_ci_lower_above_1"])
        self.assertFalse(out["success"]["difference_positive_ci_above_zero"])
        self.assertFalse(out["success"]["all_three_required"])

    def test_ratio_and_difference_always_agree_in_sign(self):
        for memory_at in (5, 50, 200):
            arms = {"memory": [_rec("memory", s, memory_at) for s in (1, 2, 3)],
                    "no_memory": [_rec("no_memory", s, 100) for s in (1, 2, 3)]}
            out = verify.recompute_experiment(arms, 250, 0.2, n_boot=100)
            self.assertEqual(out["rmst_ratio"] > 1.0, out["rmst_difference"] > 0.0)

    def test_distractor_equivalence(self):
        base = [_rec("no_memory", s, 120 + s) for s in (1, 2, 3, 4, 5, 6)]
        same = [_rec("distractor", s, 120 + s) for s in (1, 2, 3, 4, 5, 6)]
        better = [_rec("distractor", s, 5 + s) for s in (1, 2, 3, 4, 5, 6)]
        equal = verify.recompute_experiment(
            {"no_memory": base, "distractor": same}, 250, 0.2, n_boot=300)
        self.assertAlmostEqual(equal["distractor_ratio"], 1.0, places=6)
        self.assertTrue(equal["distractor_equivalence"]["equivalent"])
        unequal = verify.recompute_experiment(
            {"no_memory": base, "distractor": better}, 250, 0.2, n_boot=300)
        self.assertFalse(unequal["distractor_equivalence"]["equivalent"])

    def test_equivalence_rule_bounds(self):
        self.assertTrue(stats.equivalence_from_interval([0.95, 1.05], 0.2)["equivalent"])
        self.assertFalse(stats.equivalence_from_interval([0.70, 1.40], 0.2)["equivalent"])
        self.assertFalse(stats.equivalence_from_interval([0.80, 1.05], 0.2)["equivalent"])

    def test_censored_time_tost_is_refused(self):
        with self.assertRaises(RuntimeError):
            verify.tost_on_censored_times([0.1, 0.2], 0.2)

    def test_verifier_imports_no_search_code_at_runtime(self):
        import subprocess
        code = ("import sys; import bench.verify; "
                "bad=[m for m in sys.modules if m=='axiom' or m.startswith('axiom.')]; "
                "sys.exit(1 if bad else 0)")
        proc = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


class ProtocolTests(unittest.TestCase):
    CONFIG = {"experiment": "E2", "seeds": [11, 12, 13], "budget": 250,
              "arms": ["memory", "no_memory"], "success_criteria": {"min_rmst_ratio": 2.0},
              "tolerance": 1e-9, "tau": 250}

    def test_freeze_is_stable_and_sensitive(self):
        a = protocol.freeze(self.CONFIG)
        b = protocol.freeze(dict(self.CONFIG))
        self.assertEqual(a["sha256"], b["sha256"])
        self.assertTrue(protocol.verify_freeze(a))
        changed = dict(self.CONFIG, budget=251)
        self.assertNotEqual(a["sha256"], protocol.freeze(changed)["sha256"])

    def test_validate_config(self):
        self.assertEqual(protocol.validate_config(self.CONFIG), [])
        self.assertIn("tolerance must be exactly 1e-9",
                      protocol.validate_config(dict(self.CONFIG, tolerance=1e-6)))
        self.assertTrue(protocol.validate_config({"experiment": "E1"}))

    def test_macro_rule_is_deterministic(self):
        runs = [{"solved": True, "ast": {"op": "a", "args": []}, "ast_nodes": 1, "dataset_seed": 9},
                {"solved": True, "ast": {"op": "b", "args": []}, "ast_nodes": 1, "dataset_seed": 4},
                {"solved": False, "ast": None, "ast_nodes": None, "dataset_seed": 1}]
        first = protocol.select_macro(runs)
        self.assertEqual(first["dataset_seed"], 4)
        self.assertEqual(first["n_eligible"], 2)
        self.assertEqual(protocol.select_macro(runs)["selected"], first["selected"])
        self.assertIsNone(protocol.select_macro([{"solved": False}])["selected"])

    def test_description_length(self):
        expr = {"op": "sqrt", "args": [{"op": "+", "args": [
            {"op": "sq", "args": ["x1"]}, {"op": "sq", "args": ["x2"]}]}]}
        # 4 nodes with 1+2+1+1 argument slots at 8 bits, plus 2 variable leaves
        self.assertEqual(protocol.description_length(expr), 8 * (2 + 3 + 2 + 2) + 2 * 8)
        self.assertEqual(protocol.description_length(1.5), 64)
        self.assertGreater(protocol.description_length(expr, residuals=200, range_width=10),
                           protocol.description_length(expr))

    def test_grid_families_are_deterministic_and_split_by_rule(self):
        a = protocol.grid_families(seed=505, families=["rotate90", "flip_h"])
        b = protocol.grid_families(seed=505, families=["rotate90", "flip_h"])
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        for parts in a["families"].values():
            self.assertEqual(len(parts["train"]), 20)
            self.assertEqual(len(parts["validation"]), 10)
            self.assertEqual(len(parts["test"]), 10)
            ids = [t["task_id"] for t in parts["train"] + parts["validation"] + parts["test"]]
            self.assertEqual(len(ids), len(set(ids)))
        split = protocol.grid_splits_by_rule(a, ["flip_h"])
        self.assertEqual(split["test_rules"], ["flip_h"])
        self.assertEqual(split["train_rules"], ["rotate90"])

    def test_grid_generator_refuses_an_exhausted_space(self):
        with self.assertRaises(ValueError):
            protocol.grid_families(seed=1, families=["rotate90"], tasks_per_split=(20, 10, 10), size=1)


class ClaimsTests(unittest.TestCase):
    """The gate must refuse what the experiments cannot support, and must not be
    unlockable by a forged context, a negated sentence or an obfuscated word."""

    CFG = os.path.join(ROOT, "configs", "descriptive-protocol-v1.json")

    def setUp(self):
        self.ctx = claims.derive_context(self.CFG)
        self.tmp = tempfile.mkdtemp()
        with open(self.CFG, encoding="utf-8") as fh:
            self.base_config = json.load(fh)

    def _config_with(self, **changes):
        cfg = json.loads(json.dumps(self.base_config))
        for path, value in changes.items():
            target = cfg
            keys = path.split("__")
            for key in keys[:-1]:
                target = target.setdefault(key, {})
            target[keys[-1]] = value
        path = os.path.join(self.tmp, f"cfg-{len(os.listdir(self.tmp))}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh)
        return path

    def test_forged_context_is_refused(self):
        with self.assertRaises(ValueError):
            claims.evaluate({"kind": "accuracy", "experiment": "E3", "text": "x"},
                            {"independent_solver": True, "inferential_design": True})
        with self.assertRaises(ValueError):
            claims.check_document({"claims": []}, {"independent_solver": True})

    def test_accuracy_refused_under_the_frozen_config(self):
        out = claims.evaluate({"kind": "accuracy", "experiment": "E3",
                               "text": "task accuracy of 1.00"}, self.ctx)
        self.assertFalse(out["allowed"])
        self.assertTrue(any("independent solver" in r for r in out["reasons"]))

    def test_accuracy_allowed_only_when_the_config_registers_a_solver(self):
        cfg = self._config_with(solvers=["bench/solver.py"])
        ctx = claims.derive_context(cfg)
        out = claims.evaluate({"kind": "accuracy", "experiment": "E3",
                               "text": "task accuracy of 0.90"}, ctx)
        self.assertTrue(out["allowed"], out["reasons"])

    def test_discovery_needs_both_a_solver_and_a_target_outside_the_grammar(self):
        half = claims.derive_context(self._config_with(solvers=["s.py"]))
        out = claims.evaluate({"kind": "discovery", "experiment": "E1",
                               "text": "target reached"}, half)
        self.assertFalse(out["allowed"])
        full = claims.derive_context(
            self._config_with(solvers=["s.py"], audits__target_absent_from_grammar=True))
        out = claims.evaluate({"kind": "discovery", "experiment": "E1",
                               "text": "target reached"}, full)
        self.assertTrue(out["allowed"], out["reasons"])

    def test_memory_improvement_needs_an_inferential_design(self):
        with_solver = claims.derive_context(self._config_with(solvers=["s.py"]))
        self.assertFalse(claims.evaluate(
            {"kind": "memory_improvement", "experiment": "E2", "text": "faster"}, with_solver)["allowed"])
        designed = claims.derive_context(
            self._config_with(solvers=["s.py"], claim_policy__statistical_inference=True))
        self.assertTrue(claims.evaluate(
            {"kind": "memory_improvement", "experiment": "E2", "text": "faster"}, designed)["allowed"])

    def test_equivalence_needs_verified_interval_coverage(self):
        self.assertFalse(claims.evaluate(
            {"kind": "equivalence", "experiment": "E2", "text": "x"}, self.ctx)["allowed"])
        covered = claims.derive_context(
            self._config_with(claim_policy__verified_interval_coverage=True))
        self.assertTrue(claims.evaluate(
            {"kind": "equivalence", "experiment": "E2", "text": "x"}, covered)["allowed"])

    def test_negated_prose_is_allowed(self):
        for text in ("No accuracy claim is made here.",
                     "The run makes no claim of improvement.",
                     "لا دقة ولا تحسّن ولا اكتشاف في هذا التقرير.",
                     "هذا التقرير بلا ادعاء تفوّق."):
            self.assertTrue(claims.scan_text(text)["allowed"], text)

    def test_double_negation_is_blocked(self):
        for text in ("It is not true that no accuracy was measured.",
                     "ليس صحيحًا أن لا دقة هنا."):
            self.assertFalse(claims.scan_text(text)["allowed"], text)

    def test_obfuscated_claim_words_are_blocked(self):
        for text in ("acc\u200burac\u200by is 1.0",
                     "a c c u r a c y of 1.0",
                     "\u0430ccuracy of 1.0",  # Cyrillic a
                     "accu.racy of 1.0"):
            self.assertFalse(claims.scan_text(text)["allowed"], text)

    def test_claim_language_is_blocked_even_when_negation_is_absent(self):
        for text in ("the engine proves the law", "superior to the baseline",
                     "دقة 100% على المهام", "p < 0.05"):
            self.assertFalse(claims.scan_text(text)["allowed"], text)

    def test_numbers_must_trace_to_recorded_evidence(self):
        evidence = os.path.join(self.tmp, "evidence.json")
        with open(evidence, "w", encoding="utf-8") as fh:
            json.dump({"solve_index": 185, "solved": 20}, fh)
        ctx = claims.derive_context(self.CFG, [evidence])
        good = claims.evaluate({"kind": "descriptive", "experiment": "E1",
                                "text": "solve index per seed", "evidence": evidence,
                                "numbers": {"solve_index": 185}}, ctx)
        self.assertTrue(good["allowed"], good["reasons"])
        bad = claims.evaluate({"kind": "descriptive", "experiment": "E1",
                               "text": "solve index per seed", "evidence": evidence,
                               "numbers": {"solve_index": 3}}, ctx)
        self.assertFalse(bad["allowed"])
        self.assertTrue(any("not traceable" in r for r in bad["reasons"]))

    def test_descriptive_claim_needs_its_evidence_field(self):
        ok = claims.evaluate({"kind": "descriptive", "experiment": "E2",
                              "text": "solve index 2 with memory, censored at 250 without",
                              "evidence": "artifacts/raw/descriptive-runs-v1.json"}, self.ctx)
        self.assertTrue(ok["allowed"], ok["reasons"])
        self.assertFalse(claims.evaluate({"kind": "descriptive", "experiment": "E2",
                                          "text": "solve index 2"}, self.ctx)["allowed"])

    def test_unknown_and_malformed_kinds_are_refused(self):
        self.assertFalse(claims.evaluate({"kind": "victory", "experiment": "E1",
                                          "text": "x"}, self.ctx)["allowed"])
        self.assertFalse(claims.evaluate({"kind": ["accuracy"], "experiment": "E1",
                                          "text": "x"}, self.ctx)["allowed"])
        self.assertFalse(claims.evaluate("not an object", self.ctx)["allowed"])

    def test_verdict_is_bound_to_the_document_it_judged(self):
        document = {"claims": [{"kind": "descriptive", "experiment": "E1",
                                "text": "solve index per seed", "evidence": "x"}],
                    "prose": "descriptive run log"}
        verdict = claims.gate_document(document, self.ctx)
        self.assertTrue(verdict["ok"])
        self.assertTrue(claims.verify_verdict(verdict, document, self.ctx))
        tampered = json.loads(json.dumps(document))
        tampered["prose"] = "the engine proves an accuracy of 1.0"
        self.assertFalse(claims.verify_verdict(verdict, tampered, self.ctx))

    def test_document_check_aggregates(self):
        document = {"claims": [{"kind": "accuracy", "experiment": "E3", "text": "accuracy 1.0"},
                               {"kind": "descriptive", "experiment": "E1",
                                "text": "index 184", "evidence": "config.json"}],
                    "prose": "descriptive run log"}
        out = claims.check_document(document, self.ctx)
        self.assertFalse(out["ok"])
        self.assertEqual(len(out["blocked_claims"]), 1)


class FrozenProtocolFileTests(unittest.TestCase):
    """The committed descriptive protocol must stay reproducible and free of the
    statistical conditions that were withdrawn."""

    PATH = os.path.join(ROOT, "configs", "descriptive-protocol-v1.json")

    def _load(self):
        with open(self.PATH, encoding="utf-8") as fh:
            return json.load(fh)

    def test_hash_reproduces(self):
        data = self._load()
        self.assertTrue(protocol.verify_freeze({"config": {k: v for k, v in data.items()
                                                           if k != "sha256"},
                                                "sha256": data["sha256"]}))

    def test_no_statistical_success_conditions_remain(self):
        data = self._load()
        for name, exp in data["experiments"].items():
            self.assertNotIn("success_criteria", exp, name)
            self.assertNotIn("pilot", exp, name)
        for key, value in data["claim_policy"].items():
            if isinstance(value, bool):
                self.assertFalse(value, key)

    def test_statuses_are_descriptive(self):
        data = self._load()
        self.assertEqual(data["experiments"]["E1"]["status"], "descriptive")
        self.assertEqual(data["experiments"]["E2"]["status"], "descriptive")
        self.assertEqual(data["experiments"]["E3"]["status"], "task_set_only")
        self.assertEqual(data["status"], "descriptive_only")

    def test_every_experiment_states_what_may_not_be_inferred(self):
        data = self._load()
        for name, exp in data["experiments"].items():
            self.assertTrue(exp["may_not_infer"], name)
            self.assertTrue(exp["reported_quantities"], name)


class GenerationConfigTests(unittest.TestCase):
    """Cycle 6: the data-generation rules are recorded in their own frozen file
    with its own hash, and the runner refuses to run when either document is
    altered or when the two disagree."""

    GEN_PATH = os.path.join(ROOT, "configs", "descriptive-generation-v1.json")
    PROTOCOL_PATH = os.path.join(ROOT, "configs", "descriptive-protocol-v1.json")
    GEN_SHA = "167836fd1121cfb7c567748c4d998768247cd02324a8a9dcae382aef810fdd3b"
    PROTOCOL_SHA = "a570bba48680f7a2e797adeeb159973579c8caddb7f785dababb6d525311ed93"

    def _load(self, path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def _refreeze(self, data):
        body = {k: v for k, v in data.items() if k != "sha256"}
        return protocol.freeze(body)["sha256"]

    def test_generation_hash_reproduces(self):
        data = self._load(self.GEN_PATH)
        self.assertEqual(self._refreeze(data), data["sha256"])
        self.assertEqual(data["sha256"], self.GEN_SHA)

    def test_protocol_hash_is_unchanged_by_this_cycle(self):
        data = self._load(self.PROTOCOL_PATH)
        self.assertEqual(self._refreeze(data), data["sha256"])
        self.assertEqual(data["sha256"], self.PROTOCOL_SHA)

    def test_generation_records_the_sampler_algorithm(self):
        gen = self._load(self.GEN_PATH)
        sampler = gen["sampler"]
        self.assertIn("random.Random(seed)", sampler["algorithm"])
        self.assertIn("uniform", sampler["algorithm"])
        self.assertEqual(sampler["constants"]["x1_high"], 10.0)
        self.assertEqual(sampler["filtering"], "none; every draw is kept in order")

    def test_generation_records_sample_sizes_and_seed_derivation(self):
        gen = self._load(self.GEN_PATH)
        self.assertEqual(gen["E1"]["sample_sizes"], {"train": 80, "holdout": 120})
        self.assertEqual(gen["E2"]["sample_sizes"], {"train": 60, "holdout": 100})
        for experiment in ("E1", "E2"):
            derivation = gen[experiment]["seed_derivation"]
            self.assertEqual(derivation["train_seed"], "dataset_seed")
            self.assertEqual(derivation["offset"], 10000)
            self.assertIn("dataset_seed + 10000", derivation["holdout_seed"])

    def test_generation_records_the_grid_algorithm_and_constants(self):
        gen = self._load(self.GEN_PATH)
        grid = gen["E3"]["grid_generator"]
        self.assertEqual(grid["constants"]["multiplier"], 1103515245)
        self.assertEqual(grid["constants"]["increment"], 12345)
        self.assertEqual(grid["constants"]["modulus"], 2 ** 31)
        self.assertEqual(grid["size"], 3)
        self.assertEqual(grid["counter_start"], 505)
        self.assertEqual(gen["E3"]["family_order"],
                         ["rotate90", "flip_h", "transpose", "invert", "shift_down",
                          "rotate90_invert"])

    def test_generation_agrees_with_the_frozen_protocol(self):
        self.assertTrue(HAVE_RUNNER, "runner must be importable for this check")
        gen = self._load(self.GEN_PATH)
        config = self._load(self.PROTOCOL_PATH)
        self.assertEqual(runner.check_generation(gen, config), [])

    def test_a_seed_disagreement_is_reported(self):
        gen = self._load(self.GEN_PATH)
        config = self._load(self.PROTOCOL_PATH)
        gen["E1"]["dataset_seeds"] = gen["E1"]["dataset_seeds"][:-1]
        problems = runner.check_generation(gen, config)
        self.assertTrue(any("E1 dataset seeds" in p for p in problems), problems)

    def test_the_e3_split_is_inside_each_family(self):
        gen = self._load(self.GEN_PATH)
        split = gen["E3"]["split"]
        self.assertEqual(split["actual_method"], "within_family_stratified")
        self.assertEqual(split["per_family"], {"train": 20, "validation": 10, "test": 10})
        self.assertIn("no rule is held out", split["consequence"])

    def test_the_generated_split_matches_the_recorded_method(self):
        config = self._load(self.PROTOCOL_PATH)
        exp = config["experiments"]["E3"]
        generated = protocol.grid_families(
            seed=exp["generator_seed"], families=exp["families"],
            tasks_per_split=(exp["tasks_per_split"]["train"],
                             exp["tasks_per_split"]["validation"],
                             exp["tasks_per_split"]["test"]),
            size=exp["grid_size"])
        for name, parts in generated["families"].items():
            self.assertEqual(len(parts["train"]), 20, name)
            self.assertEqual(len(parts["validation"]), 10, name)
            self.assertEqual(len(parts["test"]), 10, name)
            # every family reaches the test split: no rule is held out
            for task in parts["test"]:
                self.assertTrue(task["task_id"].startswith(name + "-"), task["task_id"])

    def test_runner_does_not_use_the_rule_level_split(self):
        source = open(os.path.join(ROOT, "bench", "runner.py"), encoding="utf-8").read()
        self.assertNotIn("grid_splits_by_rule", source)

    def test_split_label_correction_is_recorded(self):
        gen = self._load(self.GEN_PATH)
        config = self._load(self.PROTOCOL_PATH)
        correction = gen["corrections"]["E3_split_unit"]
        self.assertEqual(correction["frozen_protocol_says"],
                         "experiments.E3.split_unit = 'rule_family'")
        self.assertTrue(correction["actual_behaviour"].startswith("within_family_stratified"))
        # the frozen field is left verbatim, which is why the hash still reproduces
        self.assertEqual(config["experiments"]["E3"]["split_unit"], "rule_family")

    @unittest.skipUnless(HAVE_RUNNER, "runner must be importable for this check")
    def test_runner_refuses_a_tampered_generation_config(self):
        gen = self._load(self.GEN_PATH)
        gen["E3"]["tasks_per_family"] = 41  # body changed, recorded hash kept
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "generation.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(gen, fh)
            with self.assertRaises(SystemExit) as caught:
                runner.main(["--config", self.PROTOCOL_PATH,
                             "--generation-config", path,
                             "--out", os.path.join(tmp, "out.json")])
        self.assertIn("generation config hash does not reproduce", str(caught.exception))

    @unittest.skipUnless(HAVE_RUNNER, "runner must be importable for this check")
    def test_runner_refuses_disagreeing_documents(self):
        gen = self._load(self.GEN_PATH)
        gen["E2"]["budget_evaluations"] = 251  # internally consistent, but disagrees
        gen["sha256"] = self._refreeze(gen)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "generation.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(gen, fh)
            with self.assertRaises(SystemExit) as caught:
                runner.main(["--config", self.PROTOCOL_PATH,
                             "--generation-config", path,
                             "--out", os.path.join(tmp, "out.json")])
        self.assertIn("E2 budget disagrees", str(caught.exception))

    @unittest.skipUnless(HAVE_RUNNER, "runner must be importable for this check")
    def test_runner_reads_sample_sizes_from_the_generation_config(self):
        gen = self._load(self.GEN_PATH)
        self.assertEqual(runner._sampling(gen, "E1"), (80, 120, 10000))
        self.assertEqual(runner._sampling(gen, "E2"), (60, 100, 10000))


if __name__ == "__main__":
    unittest.main()
