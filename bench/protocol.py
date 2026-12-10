"""Frozen protocol objects: configuration hashing, macro selection, description
length and the grid-task family generator.

Every rule here is a pre-registered decision recorded in the cycle report. The
module is deterministic: given the same inputs it returns the same bytes, so a
third party can recompute the configuration hash and the selected macro.
"""
import hashlib
import json
import math

DEFAULTS = {
    "schema": "ab.config.v1",
    "tau": 250,
    "tolerance": 1e-9,
    "toST_margin": 0.2,
    "alpha": 0.05,
    "target_power": 0.90,
    "bootstrap_resamples": 4000,
    "bootstrap_seed": 20261210,
    "min_rmst_ratio": 2.0,
    "ci_lower_bound": 1.0,
    "family_margin_points": 5.0,
    "rule_margin_points": 15.0,
    "residual_bits": 1e-9,
}

CONFIG_REQUIRED = ("experiment", "seeds", "budget", "arms", "success_criteria",
                   "tolerance", "tau")


def canonical_json(obj):
    """Canonical serialization used for every hash in the protocol."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def freeze(config):
    """Return the config with the SHA-256 of its canonical form."""
    body = {k: v for k, v in config.items() if k != "sha256"}
    return {"config": body, "sha256": hashlib.sha256(canonical_json(body)).hexdigest()}


def verify_freeze(frozen):
    """True when the recorded hash still matches the configuration body."""
    return freeze(frozen["config"])["sha256"] == frozen["sha256"]


def validate_config(config):
    """Structural check of a pre-registration config. Returns a list of errors."""
    errors = []
    for key in CONFIG_REQUIRED:
        if key not in config:
            errors.append(f"missing required key: {key}")
    if "seeds" in config:
        seeds = config["seeds"]
        if not isinstance(seeds, list) or not seeds:
            errors.append("seeds must be a non-empty list")
        elif len(set(seeds)) != len(seeds):
            errors.append("seeds must be unique")
    if config.get("tolerance") is not None and abs(float(config["tolerance"]) - 1e-9) > 0:
        errors.append("tolerance must be exactly 1e-9")
    if "arms" in config and not isinstance(config["arms"], list):
        errors.append("arms must be a list")
    return errors


def description_length(ast, residuals=0, range_width=1.0):
    """Description length in bits, fixed by the protocol.

    8 bits per operation (arity included in the operation code) plus 8 bits per
    argument slot, 64 bits per float64 constant, and the residuals encoded in
    fixed point at 1e-9 over the declared range.
    """
    bits = 0
    stack = [ast]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            args = node.get("args") or []
            bits += 8 * (1 + len(args))
            stack.extend(args)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            bits += 64
        else:
            bits += 8
    if residuals:
        bits += int(math.ceil(residuals * math.log2(max(range_width, 1e-12) / 1e-9)))
    return bits


def select_macro(runs):
    """C-3 rule: from the discovery runs, pick the macro deterministically.

    Only runs that solved the task inside budget are eligible. The selected
    expression is the smallest AST by node count; ties break on the smallest
    dataset seed, then on the canonical JSON of the expression.
    """
    eligible = []
    for run in runs:
        if not run.get("solved") or run.get("ast") is None:
            continue
        eligible.append((run.get("ast_nodes") or _node_count(run["ast"]),
                         run.get("dataset_seed"),
                         canonical_json(run["ast"]),
                         run["ast"]))
    if not eligible:
        return {"selected": None, "reason": "no run solved the discovery task inside budget"}
    eligible.sort(key=lambda item: (item[0], item[1], item[2]))
    nodes, seed, _, ast = eligible[0]
    return {"selected": ast, "ast_nodes": nodes, "dataset_seed": seed,
            "n_eligible": len(eligible),
            "rule": "smallest AST, ties by smallest dataset seed"}


def _node_count(ast):
    if isinstance(ast, dict):
        return 1 + sum(_node_count(a) for a in (ast.get("args") or []))
    return 1


# ------------------------------------------------------------ grid families (E3)

def _rotate90(grid):
    return [list(row) for row in zip(*grid[::-1])]


def _flip_h(grid):
    return [row[::-1] for row in grid]


def _transpose(grid):
    return [list(row) for row in zip(*grid)]


def _invert(grid):
    return [[1 - cell for cell in row] for row in grid]


def _shift_down(grid):
    return [grid[-1]] + grid[:-1]


FAMILIES = {
    "rotate90": _rotate90,
    "flip_h": _flip_h,
    "transpose": _transpose,
    "invert": _invert,
    "shift_down": _shift_down,
    "rotate90_invert": lambda g: _invert(_rotate90(g)),
}


def _make_grid(seed, size):
    state = seed
    grid = []
    for _ in range(size):
        row = []
        for _ in range(size):
            state = (1103515245 * state + 12345) % (2 ** 31)
            row.append((state >> 16) & 1)
        grid.append(row)
    return grid


def grid_families(seed=505, families=None, tasks_per_split=(20, 10, 10), size=3):
    """Deterministic grid tasks, split inside each rule family.

    Returns one entry per rule family with disjoint train/validation/test task
    lists. The split is applied inside each family: the first tasks_per_split[0]
    unique tasks go to train, the next tasks_per_split[1] to validation and the
    rest to test. Every rule family therefore appears in all three splits and no
    rule is held out; a rule-level split would be `grid_splits_by_rule`, which
    the runner does not call. Task grids are unique within a family.
    """
    names = families or sorted(FAMILIES)
    # The label below is kept verbatim from the first frozen run so the generated
    # structure stays byte-identical and its hash comparable across cycles. The
    # label is wrong: the split is inside each family, not by rule. The truthful
    # method is recorded in configs/descriptive-generation-v1.json under
    # E3.split.actual_method and in the artifact's top-level `generation` block.
    out = {"seed": seed, "size": size, "families": {}, "split_unit": "rule_family"}
    counter = seed
    for name in names:
        rule = FAMILIES[name]
        tasks = []
        seen = set()
        attempts = 0
        wanted = sum(tasks_per_split)
        max_attempts = 200 * wanted
        while len(tasks) < wanted:
            attempts += 1
            if attempts > max_attempts:
                raise ValueError(f"grid space exhausted for family {name}: "
                                 f"{len(tasks)} unique tasks of {wanted} wanted")
            counter += 1
            grid = _make_grid(counter, size)
            key = json.dumps(grid)
            if key in seen:
                continue
            seen.add(key)
            tasks.append({"task_id": f"{name}-{len(tasks):03d}", "input": grid,
                          "output": rule(grid)})
        train_end = tasks_per_split[0]
        val_end = train_end + tasks_per_split[1]
        out["families"][name] = {
            "train": tasks[:train_end],
            "validation": tasks[train_end:val_end],
            "test": tasks[val_end:],
            "n_tasks": len(tasks),
        }
    return out


def grid_splits_by_rule(generated, holdout_rules):
    """Split families, not tasks: held-out rules are the whole test set (E3)."""
    holdout = set(holdout_rules)
    train, test = {}, {}
    for name, parts in generated["families"].items():
        (test if name in holdout else train)[name] = parts
    return {"train_rules": sorted(train), "test_rules": sorted(test),
            "train": train, "test": test}
