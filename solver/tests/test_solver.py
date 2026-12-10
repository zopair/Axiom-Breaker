"""Tests for the independent E3 solver.

Run with:  python -m unittest discover -s solver/tests -v
"""
import itertools
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from solver import dsl, evalgen, harness, solver, verifier  # noqa: E402

CONFIG = os.path.join(ROOT, "configs", "e3-solver-eval-v1.json")
PROBES = [((0, 1, 0), (1, 1, 0), (0, 0, 1)),
          ((1, 1, 1), (0, 1, 0), (0, 0, 0)),
          ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
          ((0, 0, 1), (0, 1, 0), (1, 0, 0)),
          ((1, 0, 1), (0, 0, 0), (1, 1, 0))]

# the development families, expressed only through the solver's own vocabulary,
# so the test can show the held-out rules are functionally new without importing
# the benchmark package
DEVELOPMENT_PROGRAMS = [("rot90",), ("fliplr",), ("transpose",), ("invert",),
                        ("shift_down",), ("rot90", "invert")]


class DslTests(unittest.TestCase):
    def test_four_quarter_turns_is_the_identity(self):
        for grid in PROBES:
            self.assertEqual(dsl.apply_program(("rot90",) * 4, grid), grid)

    def test_involutions(self):
        for grid in PROBES:
            for name in ("fliplr", "flipud", "transpose", "invert", "anti_transpose"):
                self.assertEqual(dsl.apply_program((name, name), grid), grid)

    def test_opposite_shifts_cancel(self):
        for grid in PROBES:
            self.assertEqual(dsl.apply_program(("shift_left", "shift_right"), grid), grid)
            self.assertEqual(dsl.apply_program(("shift_up", "shift_down"), grid), grid)

    def test_rotation_matches_a_hand_computed_example(self):
        grid = ((0, 1, 0), (1, 1, 0), (0, 0, 1))
        self.assertEqual(dsl.apply("rot90", grid), ((0, 1, 0), (0, 1, 1), (1, 0, 0)))
        self.assertEqual(dsl.apply("rot180", grid), ((1, 0, 0), (0, 1, 1), (0, 1, 0)))


class SolverTests(unittest.TestCase):
    def test_induces_a_single_primitive(self):
        supports = [((0, 1, 0), (1, 1, 0), (0, 0, 1)), ((1, 0, 0), (1, 1, 1), (0, 1, 0))]
        outputs = [dsl.apply("rot90", grid) for grid in supports]
        query = ((0, 0, 0), (1, 1, 0), (1, 0, 1))
        result = solver.solve(supports, outputs, [query])
        self.assertTrue(result["consistent"])
        self.assertEqual(result["predictions"][0], dsl.apply("rot90", query))

    def test_induces_a_two_step_program(self):
        supports = [((0, 1, 0), (1, 1, 0), (0, 0, 1)), ((1, 1, 0), (0, 0, 1), (1, 0, 0))]
        outputs = [dsl.apply_program(("rot90", "invert"), grid) for grid in supports]
        query = ((1, 0, 1), (0, 0, 0), (0, 1, 1))
        result = solver.solve(supports, outputs, [query])
        self.assertTrue(result["consistent"])
        self.assertEqual(result["predictions"][0],
                         dsl.apply_program(("rot90", "invert"), query))

    def test_reports_no_program_when_none_is_consistent(self):
        supports = [((0, 1, 0), (1, 1, 0), (0, 0, 1))]
        outputs = [evalgen.PART_B["diagonal_invert"](supports[0])]
        result = solver.solve(supports, outputs, [supports[0]])
        self.assertFalse(result["consistent"])
        self.assertEqual(result["predictions"], [None])

    def test_search_is_deterministic_and_ordered(self):
        first = list(itertools.islice(solver.programs(1), 5))
        self.assertEqual(first, [(), ("id",), ("rot90",), ("rot180",), ("rot270",)])

    def test_verifier_counts_only_exact_matches(self):
        answers = [((1, 0), (0, 1)), ((0, 0), (1, 1))]
        rows = verifier.score([((1, 0), (0, 1)), None], answers)
        self.assertEqual(verifier.exact_match_count(rows), 1)


class IsolationTests(unittest.TestCase):
    def test_solver_sources_do_not_reach_the_evaluation_side(self):
        import re
        import_pattern = re.compile(r"^\s*(?:from|import)\s+(bench|solver\.evalgen|\.evalgen)",
                                    re.MULTILINE)
        for name in ("solver.py", "dsl.py"):
            with open(os.path.join(ROOT, "solver", name), encoding="utf-8") as fh:
                source = fh.read()
            self.assertIsNone(import_pattern.search(source), f"{name} imports the evaluation side")
            for forbidden in ("FAMILIES", "PART_A", "PART_B"):
                self.assertNotIn(forbidden, source, f"{name} mentions {forbidden}")

    def test_harness_passes_no_rule_name_or_answer_to_the_solver(self):
        captured = {}
        original = solver.solve

        def spy(support_inputs, support_outputs, query_inputs, max_depth=2):
            captured["support_inputs"] = support_inputs
            captured["support_outputs"] = support_outputs
            captured["query_inputs"] = query_inputs
            return original(support_inputs, support_outputs, query_inputs, max_depth)

        solver.solve = spy
        try:
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                harness.run(CONFIG, os.path.join(tmp, "out.json"))
        finally:
            solver.solve = original
        payload = json.dumps({k: [list(map(list, grid)) for grid in v]
                              for k, v in captured.items()})
        for rule in list(evalgen.PART_A) + list(evalgen.PART_B):
            self.assertNotIn(rule, payload)
        for part in ("part_a", "part_b"):
            self.assertNotIn(part, payload)

    def test_predictions_do_not_depend_on_the_rule_labels(self):
        with open(CONFIG, encoding="utf-8") as fh:
            config = json.load(fh)
        data = evalgen.build(config["seeds"]["part_a"], config["rules"]["part_a"], 3, 4)
        relabelled = json.loads(json.dumps(data))
        for index, block in enumerate(relabelled["blocks"]):
            block["rule"] = f"hidden_{index}"
        first = [solver.solve([p["input"] for p in b["support"]],
                              [p["output"] for p in b["support"]],
                              [q["input"] for q in b["queries"]])["predictions"]
                 for b in data["blocks"]]
        second = [solver.solve([p["input"] for p in b["support"]],
                               [p["output"] for p in b["support"]],
                               [q["input"] for q in b["queries"]])["predictions"]
                  for b in relabelled["blocks"]]
        self.assertEqual(first, second)


class HeldOutTests(unittest.TestCase):
    def _probes(self):
        return [((a, b, c), (d, e, f), (g, h, i))
                for a, b, c, d, e, f, g, h, i in itertools.product((0, 1), repeat=9)]

    def test_part_a_rules_are_functionally_new(self):
        probes = self._probes()
        for rule_name, rule in evalgen.PART_A.items():
            for program in DEVELOPMENT_PROGRAMS:
                differs = any(rule(grid) != dsl.apply_program(program, grid) for grid in probes)
                self.assertTrue(differs, f"{rule_name} equals development program {program}")

    def test_part_b_rules_are_outside_the_vocabulary(self):
        probes = self._probes()
        for rule_name, rule in evalgen.PART_B.items():
            for program in list(DEVELOPMENT_PROGRAMS) + [(name,) for name in dsl.PRIMITIVES]:
                differs = any(rule(grid) != dsl.apply_program(program, grid) for grid in probes)
                self.assertTrue(differs, f"{rule_name} equals {program}")

    def test_parts_are_disjoint(self):
        self.assertFalse(set(evalgen.PART_A) & set(evalgen.PART_B))


class ConfigTests(unittest.TestCase):
    def _load(self):
        with open(CONFIG, encoding="utf-8") as fh:
            return json.load(fh)

    def test_freeze_reproduces(self):
        config = self._load()
        self.assertEqual(harness.freeze(config), config["sha256"])

    def test_a_tampered_config_is_refused(self):
        config = self._load()
        config["sizes"]["queries_per_rule"] = 9
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(config, fh)
            with self.assertRaises(SystemExit) as caught:
                harness.load_config(path)
        self.assertIn("hash does not reproduce", str(caught.exception))

    def test_generation_is_deterministic_and_seed_dependent(self):
        first = evalgen.build(7001, ["rotate180"], 3, 4)
        again = evalgen.build(7001, ["rotate180"], 3, 4)
        other = evalgen.build(7003, ["rotate180"], 3, 4)
        self.assertEqual(first, again)
        self.assertNotEqual(first, other)

    def test_recorded_rules_exist_in_the_generator(self):
        config = self._load()
        for name in config["rules"]["part_a"]:
            self.assertIn(name, evalgen.PART_A)
        for name in config["rules"]["part_b"]:
            self.assertIn(name, evalgen.PART_B)


if __name__ == "__main__":
    unittest.main()
