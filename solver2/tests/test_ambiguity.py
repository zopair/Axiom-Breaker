"""Tests for the ambiguity round.

Run with:  python -m unittest discover -s solver2/tests -v
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PARENT = os.path.dirname(ROOT)
for path in (ROOT, PARENT):
    if path not in sys.path:
        sys.path.insert(0, path)

from solver import dsl  # noqa: E402
from solver2 import detect, evalgen2, harness2, space, verifier2  # noqa: E402

CONFIG = os.path.join(ROOT, "configs", "e3-ambiguity-protocol-v1.json")
SIZES = {"identifying_tasks": 2, "ambiguous_tasks": 2, "support_pairs": 3, "queries": 4}


class SpaceTests(unittest.TestCase):
    def test_program_count(self):
        self.assertEqual(sum(1 for _ in space.programs()), 1 + len(dsl.PRIMITIVES)
                         + len(dsl.PRIMITIVES) ** 2)

    def test_identity_and_rotation_are_distinguishable(self):
        grid = ((0, 1, 0), (1, 1, 0), (0, 0, 1))
        self.assertNotEqual(dsl.apply_program((), grid), dsl.apply_program(("rot90",), grid))


class DetectTests(unittest.TestCase):
    def test_unanimous_abstains_when_two_programs_fit_and_disagree(self):
        symmetric = ((0, 1, 0), (1, 0, 1), (0, 1, 0))  # unchanged by a quarter turn
        support_inputs = [symmetric, symmetric]
        support_outputs = [dsl.apply_program((), symmetric)] * 2
        query = ((0, 1, 0), (1, 1, 0), (0, 0, 1))
        result = detect.unanimous(support_inputs, support_outputs, [query])
        self.assertTrue(result["abstained"][0])
        self.assertGreater(result["consistent_behaviours"], 1)

    def test_first_consistent_cannot_abstain(self):
        symmetric = ((0, 1, 0), (1, 0, 1), (0, 1, 0))
        query = ((0, 1, 0), (1, 1, 0), (0, 0, 1))
        result = detect.first_consistent([symmetric], [symmetric], [query])
        self.assertFalse(result["abstained"][0])

    def test_unanimous_predicts_when_the_support_decides(self):
        supports = [((0, 1, 0), (1, 1, 0), (0, 0, 1)), ((1, 1, 1), (0, 1, 0), (0, 0, 0))]
        outputs = [dsl.apply("rot90", g) for g in supports]
        query = ((1, 0, 0), (0, 1, 0), (1, 1, 1))
        result = detect.unanimous(supports, outputs, [query])
        self.assertFalse(result["abstained"][0])
        self.assertEqual(result["predictions"][0], dsl.apply("rot90", query))


class VerifierTests(unittest.TestCase):
    def test_four_outcomes_are_kept_apart(self):
        answer = ((0, 0), (1, 1))
        self.assertEqual(verifier2.classify(answer, False, answer, "predict"),
                         verifier2.CORRECT_PREDICTION)
        self.assertEqual(verifier2.classify(answer, False, answer, "abstain"),
                         verifier2.WRONG_PREDICTION)
        self.assertEqual(verifier2.classify(None, True, answer, "abstain"),
                         verifier2.CORRECT_ABSTENTION)
        self.assertEqual(verifier2.classify(None, True, answer, "predict"),
                         verifier2.MISSED)

    def test_a_lucky_prediction_is_still_wrong_when_abstention_was_required(self):
        answer = ((0, 0), (1, 1))
        self.assertEqual(verifier2.classify(answer, False, answer, "abstain"),
                         verifier2.WRONG_PREDICTION)


class FamilyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.families = evalgen2.build_all(9101, SIZES)

    def test_identifying_tasks_have_a_single_consistent_behaviour(self):
        for task in self.families["identifying"]:
            support_inputs = [p["input"] for p in task["support"]]
            support_outputs = [p["output"] for p in task["support"]]
            query_inputs = [q["input"] for q in task["queries"]]
            behaviours = space.consistent_behaviours(support_inputs, support_outputs, query_inputs)
            self.assertEqual(len(behaviours), 1, task["task_id"])

    def test_ambiguous_tasks_really_are_ambiguous(self):
        for task in self.families["ambiguous"]:
            support_inputs = [p["input"] for p in task["support"]]
            support_outputs = [p["output"] for p in task["support"]]
            query_inputs = [q["input"] for q in task["queries"]]
            behaviours = space.consistent_behaviours(support_inputs, support_outputs, query_inputs)
            self.assertGreater(len(behaviours), 1, task["task_id"])
            first, second = task["pair"]
            for grid, out in zip(support_inputs, support_outputs):
                self.assertEqual(dsl.apply_program(first, grid), out)
                self.assertEqual(dsl.apply_program(second, grid), out)

    def test_coincidental_tasks_have_one_wrong_fit(self):
        for task in self.families["coincidental"]:
            support_inputs = [p["input"] for p in task["support"]]
            support_outputs = [p["output"] for p in task["support"]]
            query_inputs = [q["input"] for q in task["queries"]]
            behaviours = space.consistent_behaviours(support_inputs, support_outputs, query_inputs)
            self.assertEqual(len(behaviours), 1, task["task_id"])
            truth = tuple(q["answer"] for q in task["queries"])
            self.assertNotEqual(behaviours[0], truth, task["task_id"])

    def test_outside_rules_are_outside_the_space(self):
        probes = [((a, b, c), (d, e, f), (g, h, i))
                  for a in (0, 1) for b in (0, 1) for c in (0, 1)
                  for d in (0, 1) for e in (0, 1) for f in (0, 1)
                  for g in (0, 1) for h in (0, 1) for i in (0, 1)]
        for name, rule in evalgen2.OUTSIDE_RULES.items():
            for program in space.programs():
                differs = any(rule(grid) != dsl.apply_program(program, grid) for grid in probes)
                self.assertTrue(differs, f"{name} equals {program}")

    def test_building_is_deterministic(self):
        again = evalgen2.build_all(9101, SIZES)
        self.assertEqual(json.dumps(self.families["identifying"], sort_keys=True),
                         json.dumps(again["identifying"], sort_keys=True))
        self.assertEqual(json.dumps(self.families["ambiguous"], sort_keys=True),
                         json.dumps(again["ambiguous"], sort_keys=True))

    def test_unanimous_abstains_on_every_ambiguous_query(self):
        for task in self.families["ambiguous"]:
            support_inputs = [p["input"] for p in task["support"]]
            support_outputs = [p["output"] for p in task["support"]]
            query_inputs = [q["input"] for q in task["queries"]]
            result = detect.unanimous(support_inputs, support_outputs, query_inputs)
            self.assertTrue(all(result["abstained"]), task["task_id"])

    def test_unanimous_cannot_abstain_on_a_unique_wrong_fit(self):
        # the documented blind spot: one behaviour fits the support, so unanimity
        # holds and the rule predicts, although the evidence does not decide
        for task in self.families["coincidental"]:
            support_inputs = [p["input"] for p in task["support"]]
            support_outputs = [p["output"] for p in task["support"]]
            query_inputs = [q["input"] for q in task["queries"]]
            result = detect.unanimous(support_inputs, support_outputs, query_inputs)
            self.assertEqual(result["consistent_behaviours"], 1, task["task_id"])
            self.assertFalse(any(result["abstained"]), task["task_id"])


class IsolationTests(unittest.TestCase):
    def test_solver_side_does_not_import_the_generator(self):
        for name in ("space.py", "detect.py"):
            with open(os.path.join(ROOT, "solver2", name), encoding="utf-8") as fh:
                source = fh.read()
            self.assertNotIn("evalgen2", source, name)

    def test_generator_is_not_used_by_the_decision_rules(self):
        with open(os.path.join(ROOT, "solver2", "detect.py"), encoding="utf-8") as fh:
            source = fh.read()
        for forbidden in ("OUTSIDE_RULES", "IDENTIFYING_PROGRAMS", "required"):
            self.assertNotIn(forbidden, source, forbidden)


class ProtocolTests(unittest.TestCase):
    def _load(self):
        with open(CONFIG, encoding="utf-8") as fh:
            return json.load(fh)

    def test_freeze_reproduces(self):
        config = self._load()
        self.assertEqual(harness2.freeze(config), config["sha256"])

    def test_tampered_protocol_is_refused(self):
        config = self._load()
        config["sizes"]["queries"] = 5
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(config, fh)
            with self.assertRaises(SystemExit) as caught:
                harness2.load_config(path)
        self.assertIn("hash does not reproduce", str(caught.exception))

    def test_protocol_records_the_previous_evaluation_is_not_re_run(self):
        config = self._load()
        self.assertIn("not re-run", config["not_re_run"])


if __name__ == "__main__":
    unittest.main()
