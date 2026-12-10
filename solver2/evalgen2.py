"""Frozen task families for the ambiguity round.

Every task is built with a declared *required outcome* per query, decided by
construction and not by the solver:

- ``identifying``  the support pairs decide the query: every behaviour consistent
                   with them agrees, so a prediction is required
- ``ambiguous``    two programs in the space both fit the support pairs and
                   disagree on the query, so the evidence does not decide and an
                   abstention is required
- ``coincidental`` the true rule is outside the space (it depends on a global
                   property of the grid), yet exactly one behaviour in the space
                   fits the support pairs by luck; the evidence does not decide,
                   so an abstention is required

The rules and the constructions live here only. The solver modules never import
this file.
"""
import itertools
import random

from solver import dsl

SIZE = 3
PREDICT = "predict"
ABSTAIN = "abstain"


# --- grids ------------------------------------------------------------------

def grid(rng):
    return tuple(tuple(rng.randrange(2) for _ in range(SIZE)) for _ in range(SIZE))


# --- rules outside the space, used by the coincidental family ---------------

def _row_parity_shift(g):
    """Each row is cycled left by its own index modulo two."""
    out = []
    for index, row in enumerate(g):
        k = index % 2
        out.append(row[k:] + row[:k])
    return tuple(out)


def _column_sum_invert(g):
    n = len(g)
    sums = [sum(g[i][j] for i in range(n)) for j in range(n)]
    return tuple(tuple(1 - g[i][j] if sums[j] % 2 == 1 else g[i][j] for j in range(n))
                 for i in range(n))


def _checker_flip(g):
    n = len(g)
    return tuple(tuple(1 - g[i][j] if (i + j) % 2 == 0 else g[i][j] for j in range(n))
                 for i in range(n))


def _diagonal_mirror_flip(g):
    n = len(g)
    return tuple(tuple(1 - g[i][j] if i == n - 1 - j else g[i][j] for j in range(n))
                 for i in range(n))


OUTSIDE_RULES = {
    "row_parity_shift": _row_parity_shift,
    "column_sum_invert": _column_sum_invert,
    "checker_flip": _checker_flip,
    "diagonal_mirror_flip": _diagonal_mirror_flip,
}

# --- programs used to build the identifying family --------------------------

IDENTIFYING_PROGRAMS = [("rot90",), ("shift_down",), ("transpose", "invert"), ("fliplr",)]

# --- program space (imported, not redefined) --------------------------------

def all_programs():
    from . import space
    return list(space.programs())


def _behaviour(program, grids):
    return tuple(dsl.apply_program(program, g) for g in grids)


def _consistent(program, support_inputs, support_outputs):
    return all(dsl.apply_program(program, g) == out
               for g, out in zip(support_inputs, support_outputs))


# --- family builders --------------------------------------------------------

def build_identifying(seed, tasks, support_pairs, queries, max_attempts=200):
    rng = random.Random(seed)
    programs = all_programs()
    blocks = []
    for index in range(tasks):
        program = IDENTIFYING_PROGRAMS[index % len(IDENTIFYING_PROGRAMS)]
        attempts = 0
        while True:
            attempts += 1
            if attempts > max_attempts:
                raise ValueError("could not build an identifying task that the support decides")
            support_inputs = [grid(rng) for _ in range(support_pairs)]
            support_outputs = [dsl.apply_program(program, g) for g in support_inputs]
            query_inputs = [grid(rng) for _ in range(queries)]
            consistent = [p for p in programs if _consistent(p, support_inputs, support_outputs)]
            signatures = {_behaviour(p, query_inputs) for p in consistent}
            if len(signatures) == 1:
                answers = [dsl.apply_program(program, g) for g in query_inputs]
                blocks.append({
                    "task_id": f"identifying-{index:02d}", "family": "identifying",
                    "construction": "support pairs drawn from a program in the space; "
                                    "every consistent behaviour agrees on the queries",
                    "support": [{"input": i, "output": o}
                                for i, o in zip(support_inputs, support_outputs)],
                    "queries": [{"input": i, "answer": a, "required": PREDICT}
                                for i, a in zip(query_inputs, answers)],
                    "build_attempts": attempts,
                })
                break
    return blocks


def build_ambiguous(seed, tasks, support_pairs, queries, max_attempts=400):
    """Two programs fit the support and disagree on the query, by construction."""
    rng = random.Random(seed)
    programs = all_programs()
    blocks = []
    used_pairs = set()
    for first in programs:
        if len(blocks) >= tasks:
            break
        for second in programs:
            if len(blocks) >= tasks:
                break
            if first == second or (first, second) in used_pairs:
                continue
            agree, disagree = [], []
            attempts = 0
            while attempts < max_attempts and (len(agree) < support_pairs or len(disagree) < queries):
                attempts += 1
                g = grid(rng)
                if dsl.apply_program(first, g) == dsl.apply_program(second, g):
                    if len(agree) < support_pairs:
                        agree.append(g)
                elif len(disagree) < queries:
                    disagree.append(g)
            if len(agree) < support_pairs or len(disagree) < queries:
                continue
            support_inputs, query_inputs = agree, disagree
            support_outputs = [dsl.apply_program(first, g) for g in support_inputs]
            if not (_consistent(second, support_inputs, support_outputs)
                    and _consistent(first, support_inputs, support_outputs)):
                continue
            answers = [dsl.apply_program(first, g) for g in query_inputs]
            used_pairs.add((first, second))
            blocks.append({
                "task_id": f"ambiguous-{len(blocks):02d}", "family": "ambiguous",
                "construction": "support grids where two programs agree; query grids where "
                                "they disagree, so both fit the support and the queries differ",
                "pair": [list(first), list(second)],
                "support": [{"input": i, "output": o}
                            for i, o in zip(support_inputs, support_outputs)],
                "queries": [{"input": i, "answer": a, "required": ABSTAIN}
                            for i, a in zip(query_inputs, answers)],
                "build_attempts": attempts,
            })
            break
    if len(blocks) < tasks:
        raise ValueError(f"built {len(blocks)} ambiguous tasks of {tasks} wanted")
    return blocks


def build_coincidental(seed, support_pairs, queries, max_attempts=2000, require=True):
    """A single wrong fit by luck: the true rule is outside the space."""
    rng = random.Random(seed)
    programs = all_programs()
    blocks = []
    missing = []
    for name, rule in OUTSIDE_RULES.items():
        attempts = 0
        found = None
        while attempts < max_attempts and found is None:
            attempts += 1
            support_inputs = [grid(rng) for _ in range(support_pairs)]
            support_outputs = [rule(g) for g in support_inputs]
            query_inputs = [grid(rng) for _ in range(queries)]
            consistent = [p for p in programs if _consistent(p, support_inputs, support_outputs)]
            signatures = {_behaviour(p, query_inputs) for p in consistent}
            if len(signatures) != 1:
                continue
            (signature,) = signatures
            truth = tuple(rule(g) for g in query_inputs)
            if signature == truth:
                continue
            found = {"support_inputs": support_inputs, "support_outputs": support_outputs,
                     "query_inputs": query_inputs, "answers": list(truth),
                     "fit": [list(signature[i]) for i in range(queries)],
                     "attempts": attempts}
        if found is None:
            if require:
                raise ValueError(f"no coincidental fit found for rule {name}")
            missing.append({"rule": name, "attempts": attempts})
            continue
        blocks.append({
            "task_id": f"coincidental-{name}", "family": "coincidental",
            "construction": ("true rule depends on a global property of the grid and lies outside "
                             "the space; the support pairs happen to be fit by exactly one "
                             "behaviour in the space, which is wrong on the queries"),
            "rule": name,
            "support": [{"input": i, "output": o}
                        for i, o in zip(found["support_inputs"], found["support_outputs"])],
            "queries": [{"input": i, "answer": a, "required": ABSTAIN}
                        for i, a in zip(found["query_inputs"], found["answers"])],
            "build_attempts": found["attempts"],
            "coincidental_fit": found["fit"],
        })
    if not require:
        return {"blocks": blocks, "not_found": missing,
                "attempts": {block["rule"]: block["build_attempts"] for block in blocks}}
    return blocks


def probe_support_sizes(seed, sizes, samples, queries=4, max_attempts=2000):
    """How the coincidence behaves as the support grows.

    For each rule outside the space and each support size, draw support sets and
    record what the space offers: nothing fits, exactly one fits and it is wrong,
    exactly one fits and it is right, or more than one fits. This measures the
    blind spot itself rather than the solver's guess about it.
    """
    rng = random.Random(seed)
    programs = all_programs()
    out = {}
    for name, rule in OUTSIDE_RULES.items():
        per_size = {}
        for size in sizes:
            counts = {"no_fit": 0, "one_fit_wrong": 0, "one_fit_right": 0, "many_fits": 0}
            for _ in range(samples):
                support_inputs = [grid(rng) for _ in range(size)]
                support_outputs = [rule(g) for g in support_inputs]
                query_inputs = [grid(rng) for _ in range(queries)]
                consistent = [p for p in programs
                              if _consistent(p, support_inputs, support_outputs)]
                signatures = {_behaviour(p, query_inputs) for p in consistent}
                if not signatures:
                    counts["no_fit"] += 1
                elif len(signatures) > 1:
                    counts["many_fits"] += 1
                else:
                    (signature,) = signatures
                    truth = tuple(rule(g) for g in query_inputs)
                    counts["one_fit_right" if signature == truth else "one_fit_wrong"] += 1
            per_size[str(size)] = counts
        out[name] = per_size
    return {"samples_per_cell": samples, "queries_per_sample": queries, "by_rule": out}


def build_all(seed, sizes):
    return {
        "identifying": build_identifying(seed, sizes["identifying_tasks"],
                                         sizes["support_pairs"], sizes["queries"]),
        "ambiguous": build_ambiguous(seed + 1, sizes["ambiguous_tasks"],
                                     sizes["support_pairs"], sizes["queries"]),
        "coincidental": build_coincidental(seed + 2, sizes["support_pairs"], sizes["queries"]),
        "coincidental_support_6": build_coincidental(seed + 3, 6, sizes["queries"],
                                                     require=False),
    }
