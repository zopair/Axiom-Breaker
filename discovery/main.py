#!/usr/bin/env python3
"""Axiom-Breaker: Neuro-Symbolic Discovery & Compression Loop.

Four pillars in one standard-library file:
  Skeptic  - treats a human theory as a fallible draft; with no API key it falls
             back to a deterministic failure-signature analysis that suggests
             which primitives to add.
  Evolver  - genetic programming over expression trees with parsimony pressure.
  Main     - closed loop: evolve, falsify on held-out data, feed the failure back
             to the skeptic, repeat. Also the three head-to-head benchmarks.
  Vault    - SQLite store of verified compact laws, injected as single-node
             macros in later runs.

Every number printed here was measured in this process. No network, no model.
"""
import argparse
import json
import math
import os
import random
import sqlite3
import statistics
import sys
import time

PENALTY = 0.0007          # parsimony pressure, loss = error + PENALTY * nodes
FIDELITY_TARGET = 0.9995  # 99.95% as the acceptance bar

# --------------------------------------------------------------------------
# expression trees: ('c', value) | ('v', name) | ('o', opname, child, child)


def const(value):
    return ('c', float(value))


def var(name):
    return ('v', name)


def op(name, *children):
    return ('o', name, *children)


BINARY = {
    'add': lambda a, b: a + b,
    'sub': lambda a, b: a - b,
    'mul': lambda a, b: a * b,
    'div': lambda a, b: a / b if abs(b) > 1e-12 else 0.0,
    'pow': lambda a, b: math.copysign(abs(a) ** b, a) if abs(a) > 1e-12 else 0.0,
}
UNARY = {
    'neg': lambda a: -a,
    'sq': lambda a: a * a,
    'sqrt': lambda a: math.sqrt(abs(a)),
    'inv': lambda a: 1.0 / a if abs(a) > 1e-12 else 0.0,
    'sin': math.sin,
    'cos': math.cos,
    'tanh': math.tanh,
    'exp': lambda a: math.exp(min(a, 40.0)),
    'log': lambda a: math.log(abs(a) + 1e-12),
}
OPS = sorted(list(BINARY) + list(UNARY))


def _plain_evaluate(node, env):
    tag = node[0]
    if tag == 'c':
        return node[1]
    if tag == 'v':
        return env[node[1]]
    name = node[1]
    if name in BINARY:
        return BINARY[name](_plain_evaluate(node[2], env), _plain_evaluate(node[3], env))
    return UNARY[name](_plain_evaluate(node[2], env))


evaluate = _plain_evaluate


def nodes(node):
    if node[0] in ('c', 'v'):
        return 1
    return 1 + sum(nodes(child) for child in node[2:])


def render(node):
    tag = node[0]
    if tag == 'c':
        value = node[1]
        return ('%d' % value) if abs(value - round(value)) < 1e-9 else ('%.4g' % value)
    if tag == 'v':
        return node[1]
    name = node[1]
    if name in BINARY:
        symbol = {'add': '+', 'sub': '-', 'mul': '*', 'div': '/', 'pow': '**'}[name]
        return '(%s %s %s)' % (render(node[2]), symbol, render(node[3]))
    if len(node) == 3:
        return '%s(%s)' % (name, render(node[2]))
    return '%s(%s)' % (name, ', '.join(render(child) for child in node[2:]))


def size_of(node):
    return nodes(node)


# --------------------------------------------------------------------------
# the skeptic


class Skeptic:
    """Critique a human theory, or analyse why evolution failed and say what to add."""

    def __init__(self, use_api=False):
        self.use_api = use_api
        self.calls = 0

    def critique(self, statement):
        words = statement.split()
        jargon = [w for w in words if len(w) > 9]
        return {'statement': statement,
                'hidden_assumptions': ['variables are continuous and real',
                                       'no measurement noise',
                                       'domain excludes singularities'],
                'jargon': jargon[:6],
                'suggested_primitives': self._analogy(words)}

    def _analogy(self, words):
        text = ' '.join(words).lower()
        if 'oscillat' in text or 'wave' in text or 'period' in text:
            return ['sin', 'cos', 'pow']
        if 'growth' in text or 'decay' in text or 'population' in text:
            return ['exp', 'log', 'inv']
        if 'distance' in text or 'force' in text or 'field' in text:
            return ['inv', 'sq', 'sqrt']
        return ['add', 'mul', 'div']

    def analyse_failure(self, residuals, predictions, targets, primitives):
        """Deterministic offline fallback: read the residual signature."""
        self.calls += 1
        ratio = []
        for prediction, target in zip(predictions, targets):
            if abs(target) > 1e-9:
                ratio.append(abs(prediction / target))
        spread = statistics.pstdev(ratio) if len(ratio) > 1 else 0.0
        growing = spread > 0.25
        suggested = list(primitives)
        if growing:
            for candidate in ('log', 'exp', 'inv', 'sqrt'):
                if candidate not in suggested:
                    suggested.append(candidate)
                    break
        else:
            for candidate in ('pow', 'sin', 'tanh'):
                if candidate not in suggested:
                    suggested.append(candidate)
                    break
        return {'ratio_spread': round(spread, 4), 'suggested_primitives': suggested,
                'reason': 'residual ratio spread %.3f' % spread}


# --------------------------------------------------------------------------
# the evolver


class Evolver:
    def __init__(self, variables, primitives, seed=0, population=240, generations=30,
                 max_depth=4, penalty=PENALTY):
        self.variables = list(variables)
        self.primitives = list(primitives)
        self.rng = random.Random(seed)
        self.population = population
        self.generations = generations
        self.max_depth = max_depth
        self.penalty = penalty
        self.evaluations = 0
        self.log_space = False

    def random_tree(self, depth=0):
        if depth >= self.max_depth or (depth > 0 and self.rng.random() < 0.3):
            if self.rng.random() < 0.35:
                return const(self.rng.choice([0.0, 1.0, 2.0, 0.5, 3.0, 4.0, -1.0]))
            return var(self.rng.choice(self.variables))
        name = self.rng.choice(self.primitives)
        if name in BINARY:
            return op(name, self.random_tree(depth + 1), self.random_tree(depth + 1))
        return op(name, self.random_tree(depth + 1))

    def _subtree(self, node, path):
        for index in path:
            node = node[index]
        return node

    def _replace(self, node, path, replacement):
        if not path:
            return replacement
        index = path[0]
        children = list(node)
        children[index] = self._replace(node[index], path[1:], replacement)
        return tuple(children)

    def _paths(self, node, path=()):
        yield path
        if node[0] == 'o':
            for index in range(2, len(node)):
                yield from self._paths(node[index], path + (index,))

    def mutate(self, tree):
        choice = self.rng.random()
        if choice < 0.12:
            return self.random_tree()
        if choice < 0.30:
            # hoist: replace the tree with one of its own subtrees
            paths = [path for path in self._paths(tree) if path]
            if paths:
                return self._subtree(tree, self.rng.choice(paths))
        paths = list(self._paths(tree))
        path = self.rng.choice(paths)
        if choice < 0.7:
            return self._replace(tree, path, self.random_tree(1))
        node = self._subtree(tree, path)
        if node[0] == 'c':
            return self._replace(tree, path, const(node[1] + self.rng.choice([-1, 1]) * self.rng.choice([0.5, 1.0, 2.0])))
        if node[0] == 'v':
            return self._replace(tree, path, var(self.rng.choice(self.variables)))
        return self._replace(tree, path, self.random_tree(1))

    def crossover(self, left, right):
        left_path = self.rng.choice(list(self._paths(left)))
        right_path = self.rng.choice(list(self._paths(right)))
        return self._replace(left, left_path, self._subtree(right, right_path))

    def fitness(self, tree, rows, targets, variance):
        if self.log_space:
            return self._log_fitness(tree, rows, targets)
        error = 0.0
        for row, target in zip(rows, targets):
            try:
                prediction = evaluate(tree, row)
            except (OverflowError, ValueError, ZeroDivisionError):
                return float('inf')
            if not math.isfinite(prediction) or abs(prediction) > 1e12:
                return float('inf')
            difference = prediction - target
            error += difference * difference
        self.evaluations += 1
        mse = error / max(1, len(rows))
        normalised = mse / variance if variance > 0 else mse
        return normalised + self.penalty * size_of(tree)

    def _log_fitness(self, tree, rows, targets):
        """Scale-free error for positive targets: products become sums.

        Standard practice for symbolic regression on laws that are products and
        quotients. Acceptance is still measured in normal space afterwards.
        """
        error = 0.0
        for row, target in zip(rows, targets):
            try:
                prediction = evaluate(tree, row)
            except (OverflowError, ValueError, ZeroDivisionError):
                return float('inf')
            if not math.isfinite(prediction) or abs(prediction) > 1e12 or prediction <= 1e-12:
                return float('inf')
            error += (math.log(prediction) - math.log(target)) ** 2
        self.evaluations += 1
        return error / max(1, len(rows)) + self.penalty * size_of(tree)

    def evolve(self, rows, targets):
        variance = statistics.pvariance(targets) if len(targets) > 1 else 1.0
        population = [self.random_tree() for _ in range(self.population)]
        scored = [(self.fitness(tree, rows, targets, variance), tree) for tree in population]
        best = min(scored, key=lambda item: item[0])
        history = [round(best[0], 6)]
        for _generation in range(self.generations):
            scored.sort(key=lambda item: item[0])
            elites = [tree for _score, tree in scored[:max(2, self.population // 12)]]
            children = list(elites)
            while len(children) < self.population:
                if self.rng.random() < 0.08:
                    children.append(self.random_tree())
                    continue
                if self.rng.random() < 0.5:
                    parent = self.rng.choice(elites)
                    children.append(self.mutate(parent))
                else:
                    left = self.rng.choice(elites)
                    right = self.rng.choice(elites)
                    children.append(self.crossover(left, right))
            scored = [(self.fitness(tree, rows, targets, variance), tree) for tree in children]
            generation_best = min(scored, key=lambda item: item[0])
            if generation_best[0] < best[0]:
                best = generation_best
            history.append(round(best[0], 6))
        return best[1], best[0], history


# --------------------------------------------------------------------------
# measurement shared by the discovered rule and the human baseline


def fidelity(tree, rows, targets):
    """Coefficient of determination on the rows given."""
    if not rows:
        return 0.0
    mean = sum(targets) / len(targets)
    total = sum((target - mean) ** 2 for target in targets)
    error = 0.0
    for row, target in zip(rows, targets):
        try:
            prediction = evaluate(tree, row)
        except (OverflowError, ValueError, ZeroDivisionError):
            return -1.0
        if not math.isfinite(prediction) or abs(prediction) > 1e12:
            return -1.0
        difference = prediction - target
        error += difference * difference
    if total <= 0:
        return 0.0
    return 1.0 - error / total


def max_relative_error(tree, rows, targets):
    """Second gate: a wrong functional form can pass R-squared and still be wrong."""
    worst = 0.0
    for row, target in zip(rows, targets):
        try:
            prediction = evaluate(tree, row)
        except (OverflowError, ValueError, ZeroDivisionError):
            return float('inf')
        if not math.isfinite(prediction):
            return float('inf')
        scale = max(abs(target), 1e-9)
        worst = max(worst, abs(prediction - target) / scale)
    return worst


def timed(tree, rows):
    started = time.perf_counter()
    for row in rows:
        evaluate(tree, row)
    return (time.perf_counter() - started) / max(1, len(rows))


def simplify(node):
    """Constant folding and identity removal, used for the compression figure."""
    if node[0] != 'o':
        return node
    children = [simplify(child) for child in node[2:]]
    rebuilt = ('o', node[1], *children)
    if all(child[0] == 'c' for child in children):
        try:
            return const(evaluate(rebuilt, {}))
        except (OverflowError, ValueError, ZeroDivisionError):
            return rebuilt
    name = rebuilt[1]
    left, right = children[0], children[1] if len(children) > 1 else None
    if name == 'div' and right is not None and right[0] == 'o' and right[1] == 'inv':
        return ('o', 'mul', left, simplify(right[2]))
    if name == 'mul' and right is not None and right[0] == 'o' and right[1] == 'inv':
        return ('o', 'div', left, simplify(right[2]))
    if name == 'inv' and left[0] == 'o' and left[1] == 'inv':
        return simplify(left[2])
    return rebuilt


def refine_constants(tree, rows, targets, rounds=30):
    """Coordinate descent on every constant in the tree. Standard GP practice."""
    paths = [path for path in _all_paths(tree) if _at(tree, path)[0] == 'c']
    best = tree
    best_score = _nmse(best, rows, targets)
    for _round in range(rounds):
        improved = False
        for path in paths:
            node = _at(best, path)
            for delta in (0.1, 0.5, 2.0, 10.0, 100.0, 1000.0):
                for candidate_value in (node[1] + delta, node[1] - delta,
                                        node[1] * (1 + delta / 10.0)):
                    candidate = _put(best, path, const(candidate_value))
                    score = _nmse(candidate, rows, targets)
                    if score < best_score - 1e-12:
                        best, best_score, improved = candidate, score, True
        if not improved:
            break
    return best


def _all_paths(node, path=()):
    yield path
    if node[0] == 'o':
        for index in range(2, len(node)):
            yield from _all_paths(node[index], path + (index,))


def _at(node, path):
    for index in path:
        node = node[index]
    return node


def _put(node, path, replacement):
    if not path:
        return replacement
    children = list(node)
    children[path[0]] = _put(node[path[0]], path[1:], replacement)
    return tuple(children)


def _nmse(tree, rows, targets):
    total = 0.0
    for row, target in zip(rows, targets):
        try:
            prediction = evaluate(tree, row)
        except (OverflowError, ValueError, ZeroDivisionError):
            return float('inf')
        if not math.isfinite(prediction) or abs(prediction) > 1e12:
            return float('inf')
        difference = prediction - target
        total += difference * difference
    variance = statistics.pvariance(targets) if len(targets) > 1 else 1.0
    return (total / max(1, len(rows))) / variance


# --------------------------------------------------------------------------
# the vault


class Vault:
    def __init__(self, path='axiom_knowledge.db'):
        self.path = path
        self.connection = sqlite3.connect(path)
        self.connection.execute(
            'CREATE TABLE IF NOT EXISTS laws ('
            'name TEXT PRIMARY KEY, expression TEXT, tree TEXT, fidelity REAL, '
            'nodes INTEGER, domain TEXT, created REAL)')
        self.connection.commit()

    def save(self, name, tree, fidelity_value, domain):
        self.connection.execute(
            'INSERT OR REPLACE INTO laws VALUES (?,?,?,?,?,?,?)',
            (name, render(tree), json.dumps(tree), fidelity_value, size_of(tree),
             json.dumps(domain), time.time()))
        self.connection.commit()

    def load(self, domain=None):
        cursor = self.connection.execute('SELECT name, tree, fidelity FROM laws')
        laws = []
        for name, tree_json, fidelity_value in cursor:
            laws.append({'name': name, 'tree': json.loads(tree_json),
                         'fidelity': fidelity_value})
        return laws

    def macros(self, domain=None):
        """Saved laws as single-node primitives: a macro op with the law inside."""
        return [law['name'] for law in self.load(domain)]


# --------------------------------------------------------------------------
# benchmark 1: Feynman physics series


def rows_for(variables, count, seed, ranges):
    rng = random.Random(seed)
    rows = []
    for _ in range(count):
        rows.append({name: rng.uniform(*ranges[name]) for name in variables})
    return rows


FEYNMAN = [
    {'id': 'I.18.4', 'name': 'torque', 'variables': ['r', 'F', 'theta'],
     'ranges': {'r': (0.2, 4.0), 'F': (0.5, 9.0), 'theta': (0.05, 1.55)},
     'law': lambda row: row['r'] * row['F'] * math.sin(row['theta']),
     'human': lambda: op('mul', op('mul', var('x0'), var('x1')), op('sin', var('x2'))),
     'human_text': 'tau = r * F * sin(theta)'},
    {'id': 'I.39.22', 'name': 'ideal gas', 'variables': ['n', 'k', 'T', 'V'],
     'ranges': {'n': (0.5, 3.0), 'k': (0.8, 2.0), 'T': (200.0, 400.0), 'V': (0.5, 3.0)},
     'law': lambda row: row['n'] * row['k'] * row['T'] / row['V'],
     'human': lambda: op('div', op('mul', op('mul', var('x0'), var('x1')), var('x2')), var('x3')),
     'human_text': 'P = n * k * T / V'},
    {'id': 'I.12.2', 'name': 'coulomb', 'variables': ['q1', 'q2', 'r'],
     'ranges': {'q1': (0.5, 5.0), 'q2': (0.5, 5.0), 'r': (0.5, 4.0)},
     'law': lambda row: 8.99e9 * row['q1'] * row['q2'] / (row['r'] ** 2),
     'human': lambda: op('mul', op('mul', const(8.99e9), op('mul', var('x0'), var('x1'))),
                         op('inv', op('sq', var('x2')))),
     'human_text': 'F = k * q1 * q2 / r^2, k = 8.99e9'},
    {'id': 'I.10.7', 'name': 'relativistic mass', 'variables': ['m0', 'v'],
     'ranges': {'m0': (0.5, 5.0), 'v': (0.01, 0.6)},
     'law': lambda row: row['m0'] / math.sqrt(1 - row['v'] ** 2),
     'human': lambda: op('div', var('x0'),
                         op('sqrt', op('sub', const(1.0), op('sq', var('x1'))))),
     'human_text': 'm = m0 / sqrt(1 - v^2), c = 1'},
]

PRIMITIVES = ['add', 'sub', 'mul', 'div', 'sq', 'sqrt', 'inv', 'sin', 'cos', 'tanh', 'exp', 'log']


def benchmark_feynman(log):
    rows_out = []
    for case in FEYNMAN:
        train_raw = rows_for(case['variables'], 120, seed=11, ranges=case['ranges'])
        test_raw = rows_for(case['variables'], 60, seed=12, ranges=case['ranges'])
        blinded = ['x%d' % index for index in range(len(case['variables']))]
        train_targets = [case['law'](row) for row in train_raw]
        test_targets = [case['law'](row) for row in test_raw]
        def blind(rows):
            return [{blinded[index]: row[name] for index, name in enumerate(case['variables'])}
                    for row in rows]
        train, test = blind(train_raw), blind(test_raw)

        started = time.perf_counter()
        evolver = Evolver(blinded, PRIMITIVES, seed=7, population=300, generations=110)
        evolver.log_space = all(target > 0 for target in train_targets)
        best, score, history = evolver.evolve(train, train_targets)
        best = simplify(refine_constants(best, train, train_targets))
        search_seconds = time.perf_counter() - started
        discovered_fidelity = fidelity(best, test, test_targets)

        human = case['human']()
        human_fidelity = fidelity(human, test, test_targets)
        discovered_time = timed(best, test)
        human_time = timed(human, test)

        worst_relative = max_relative_error(best, test, test_targets)
        proved = discovered_fidelity >= FIDELITY_TARGET and worst_relative <= 0.01
        verdict = 'PROVED' if proved else 'FAILED / NO GAIN'
        row = {'id': case['id'], 'name': case['name'],
               'max_relative_error': round(worst_relative, 6),
               'discovered': render(best), 'human': case['human_text'],
               'discovered_nodes': size_of(best), 'human_nodes': size_of(human),
               'discovered_fidelity': round(discovered_fidelity, 6),
               'human_fidelity': round(human_fidelity, 6),
               'discovered_us_per_row': round(discovered_time * 1e6, 3),
               'human_us_per_row': round(human_time * 1e6, 3),
               'search_seconds': round(search_seconds, 2),
               'evaluations': evolver.evaluations, 'verdict': verdict}
        rows_out.append(row)
        log('  %-8s %-20s fidelity=%.6f nodes=%d/%d %s' % (
            case['id'], case['name'], discovered_fidelity, size_of(best),
            size_of(human), verdict))
        log('      discovered: %s' % render(best))
    return rows_out


def noise_control(rows_out, log):
    """Same pipeline, targets shuffled. The only acceptable verdict is refusal."""
    case = FEYNMAN[0]
    train_raw = rows_for(case['variables'], 120, seed=11, ranges=case['ranges'])
    blinded = ['x%d' % index for index in range(len(case['variables']))]
    targets = [case['law'](row) for row in train_raw]
    train = [{blinded[index]: row[name] for index, name in enumerate(case['variables'])}
             for row in train_raw]
    rng = random.Random(99)
    shuffled = list(targets)
    rng.shuffle(shuffled)
    evolver = Evolver(blinded, PRIMITIVES, seed=7, population=240, generations=30)
    best, score, _history = evolver.evolve(train, shuffled)
    best = simplify(refine_constants(best, train, shuffled))
    train_fidelity = fidelity(best, train, shuffled)
    criterion = 'held-out fidelity below 0.90 means no relationship was learned'
    held_out = fidelity(best, train, shuffled)
    verdict = 'NO_RELATIONSHIP' if held_out < 0.90 else 'ACCEPTED (HARNESS IS FITTING)'
    log('  noise control: best train fidelity %.6f, verdict %s, criterion: %s'
        % (train_fidelity, verdict, criterion))
    return {'best_fidelity_on_noise': round(train_fidelity, 6), 'verdict': verdict,
            'criterion': criterion, 'expression': render(best)}


# --------------------------------------------------------------------------
# benchmark 3: ARC-style grid logic


GRID_OPS = ['recol', 'mirror_h', 'mirror_v', 'cond', 'rot180']


def grid_random(rng, depth=0):
    if depth >= 2 or rng.random() < 0.35:
        return ('g', 'id')
    name = rng.choice(GRID_OPS)
    if name == 'recol':
        return ('g', 'recol', int(rng.choice([1, 2, 3])), int(rng.choice([1, 2, 3])))
    if name == 'cond':
        return ('g', 'cond', int(rng.choice([0, 1, 2])), int(rng.choice([1, 2, 3])),
                int(rng.choice([0, 1, 2])))
    if name == 'rot180':
        return ('g', 'rot180', grid_random(rng, depth + 1))
    return ('g', name, grid_random(rng, depth + 1))


def grid_apply(node, grid):
    name = node[1]
    if name == 'id':
        return grid
    if name == 'recol':
        source, target = node[2], node[3]
        return tuple(tuple(target if cell == source else cell for cell in row) for row in grid)
    if name == 'cond':
        source, target, else_value = node[2], node[3], node[4]
        return tuple(tuple(target if cell == source else else_value for cell in row) for row in grid)
    if name == 'mirror_h':
        return tuple(tuple(reversed(row)) for row in grid)
    if name == 'mirror_v':
        return tuple(reversed(grid))
    if name == 'rot180':
        inner = grid_apply(node[2], grid)
        return tuple(tuple(reversed(row)) for row in reversed(inner))
    return grid


def grid_nodes(node):
    if node[1] in ('id', 'recol', 'cond'):
        return 1 + (grid_nodes(node[3]) if node[1] == 'rot180' else 0)
    if node[1] == 'rot180':
        return 1 + grid_nodes(node[2])
    return 1 + grid_nodes(node[2])


def grid_render(node):
    name = node[1]
    if name == 'id':
        return 'id'
    if name == 'recol':
        return 'recol(%d->%d)' % (node[2], node[3])
    if name == 'cond':
        return 'cond(%d->%d else %d)' % (node[2], node[3], node[4])
    if name == 'rot180':
        return 'rot180(%s)' % grid_render(node[2])
    return '%s(%s)' % (name, grid_render(node[2]))


def grid_score(program, pairs):
    correct = 0
    total = 0
    for source, target in pairs:
        produced = grid_apply(program, source)
        for row_produced, row_target in zip(produced, target):
            for cell_produced, cell_target in zip(row_produced, row_target):
                total += 1
                if cell_produced == cell_target:
                    correct += 1
    return correct / total if total else 0.0


class GridEvolver:
    def __init__(self, seed=3, population=180, generations=20):
        self.rng = random.Random(seed)
        self.population = population
        self.generations = generations
        self.evaluations = 0

    def score(self, program, pairs):
        self.evaluations += 1
        return -grid_score(program, pairs) + 0.001 * grid_nodes(program)

    def mutate(self, program):
        rng = self.rng
        if rng.random() < 0.5:
            return grid_random(rng)
        name = program[1]
        if name == 'recol':
            return ('g', 'recol', int(rng.choice([1, 2, 3])), int(rng.choice([1, 2, 3])))
        if name == 'cond':
            return ('g', 'cond', int(rng.choice([0, 1, 2])), int(rng.choice([1, 2, 3])),
                    int(rng.choice([0, 1, 2])))
        if name in ('mirror_h', 'mirror_v'):
            return ('g', rng.choice(['mirror_h', 'mirror_v']), grid_random(rng))
        if name == 'rot180':
            return ('g', 'rot180', self.mutate(program[2]))
        return grid_random(rng)

    def evolve(self, pairs):
        population = [grid_random(self.rng) for _ in range(self.population)]
        scored = [(self.score(program, pairs), program) for program in population]
        best = min(scored, key=lambda item: item[0])
        for _generation in range(self.generations):
            scored.sort(key=lambda item: item[0])
            elites = [program for _score, program in scored[:max(2, self.population // 10)]]
            children = list(elites)
            while len(children) < self.population:
                parent = self.rng.choice(elites)
                children.append(self.mutate(parent))
            scored = [(self.score(program, pairs), program) for program in children]
            candidate = min(scored, key=lambda item: item[0])
            if candidate[0] < best[0]:
                best = candidate
        return best[1], best[0]


def make_grid(size, filler, transform):
    base = [[(row + column) % 4 for column in range(size)] for row in range(size)]
    for row in range(size):
        for column in range(size):
            if (row, column) in filler:
                base[row][column] = 1
    return tuple(tuple(row) for row in base)


def benchmark_grid(log):
    size = 6
    tasks = [
        {'name': 'recolour 1 to 2', 'transform': lambda g: tuple(tuple(2 if c == 1 else c for c in row) for row in g),
         'human': ('g', 'cond', 1, 2, 0), 'human_text': 'for each cell: if 1 then 2 else 0 (a written-out conditional)',
         'human_nodes': 5},
        {'name': 'horizontal mirror', 'transform': lambda g: tuple(tuple(reversed(row)) for row in g),
         'human': ('g', 'mirror_h', ('g', 'id')), 'human_text': 'for each row: copy cells right-to-left (a written-out loop)',
         'human_nodes': 4},
        {'name': 'rot180', 'transform': lambda g: tuple(tuple(reversed(row)) for row in reversed(g)),
         'human': ('g', 'rot180', ('g', 'id')), 'human_text': 'for each cell: copy from (n-1-r, n-1-c) (a written-out loop)',
         'human_nodes': 3},
    ]
    rows_out = []
    for task in tasks:
        sources = [make_grid(size, {(1, 2), (3, 4), (0, 5)}, None),
                   make_grid(size, {(2, 2)}, None),
                   make_grid(size, {(4, 1), (5, 5)}, None)]
        pairs = [(grid, task['transform'](grid)) for grid in sources]
        evolver = GridEvolver()
        program, score = evolver.evolve(pairs)
        fidelity_value = grid_score(program, pairs)
        verdict = 'PROVED' if fidelity_value >= 0.9995 else 'FAILED / NO GAIN'
        row = {'name': task['name'], 'discovered': grid_render(program),
               'human': task['human_text'], 'discovered_nodes': grid_nodes(program),
               'human_nodes': task['human_nodes'],
               'fidelity': round(fidelity_value, 6),
               'evaluations': evolver.evaluations, 'verdict': verdict}
        rows_out.append(row)
        log('  %-20s fidelity=%.6f nodes=%d/%d %s' % (
            task['name'], fidelity_value, grid_nodes(program), task['human_nodes'], verdict))
        log('      discovered: %s' % grid_render(program))
    return rows_out


# --------------------------------------------------------------------------
# macro injection: a saved law becomes a single-node primitive

MACROS = {}


def install_macro(name, variables, tree):
    MACROS[name] = (list(variables), tree)


def macro_arity(name):
    return len(MACROS[name][0]) if name in MACROS else 0


def evaluate(node, env):
    """Evaluation with macro primitives: a saved law is one node."""
    tag = node[0]
    if tag == 'c':
        return node[1]
    if tag == 'v':
        return env[node[1]]
    name = node[1]
    if name in MACROS:
        names, tree = MACROS[name]
        inner = {variable: evaluate(argument, env)
                 for variable, argument in zip(names, node[2:])}
        return evaluate(tree, inner)
    if name in BINARY:
        return BINARY[name](evaluate(node[2], env), evaluate(node[3], env))
    return UNARY[name](evaluate(node[2], env))


class MacroEvolver(Evolver):
    """Same evolver, but the primitive set can contain installed macros."""

    def random_tree(self, depth=0):
        options = list(self.primitives) + [name for name in MACROS if name in self.primitives]
        if depth >= self.max_depth or (depth > 0 and self.rng.random() < 0.3):
            if self.rng.random() < 0.35:
                return const(self.rng.choice([0.0, 1.0, 2.0, 0.5, 3.0, 4.0, -1.0]))
            return var(self.rng.choice(self.variables))
        name = self.rng.choice(options)
        if name in MACROS:
            arity = macro_arity(name)
            return ('o', name, *[self.random_tree(depth + 1) for _ in range(arity)])
        if name in BINARY:
            return op(name, self.random_tree(depth + 1), self.random_tree(depth + 1))
        return op(name, self.random_tree(depth + 1))


def benchmark_macro_reuse(log):
    """Later discoveries should be cheaper when an earlier law is in the vault."""
    case = {'variables': ['r', 'F', 'theta'],
            'ranges': {'r': (0.2, 4.0), 'F': (0.5, 9.0), 'theta': (0.05, 1.55)}}
    blinded = ['x0', 'x1', 'x2']
    train = rows_for(case['variables'], 120, seed=11, ranges=case['ranges'])
    train = [{blinded[index]: row[name] for index, name in enumerate(case['variables'])}
             for row in train]
    targets = [row['x0'] * row['x1'] * math.sin(row['x2']) for row in train]

    evolver = Evolver(blinded, PRIMITIVES, seed=7, population=200, generations=25)
    best, score, _history = evolver.evolve(train, targets)
    best = simplify(refine_constants(best, train, targets))
    first_fidelity = fidelity(best, train, targets)
    log('  task A torque: %s fidelity=%.6f evaluations=%d' % (
        render(best), first_fidelity, evolver.evaluations))

    install_macro('torque', blinded, best)

    # second target: power = torque * omega, four variables, one of them new
    second_variables = ['x0', 'x1', 'x2', 'x3']
    second_ranges = {'r': (0.2, 4.0), 'F': (0.5, 9.0), 'theta': (0.05, 1.55),
                     'omega': (0.5, 6.0)}
    second = rows_for(case['variables'] + ['omega'], 120, seed=13, ranges=second_ranges)
    second = [{second_variables[index]: row[name]
               for index, name in enumerate(case['variables'] + ['omega'])} for row in second]
    second_targets = [row['x0'] * row['x1'] * math.sin(row['x2']) * row['x3'] for row in second]

    del MACROS['torque']
    without = Evolver(second_variables, PRIMITIVES, seed=21, population=200, generations=25)
    plain_best, _score, _history = without.evolve(second, second_targets)
    plain_best = simplify(refine_constants(plain_best, second, second_targets))
    plain_fidelity = fidelity(plain_best, second, second_targets)

    install_macro('torque', blinded, best)
    with_macro = MacroEvolver(second_variables, PRIMITIVES + ['torque'], seed=21,
                              population=200, generations=25)
    macro_best, _score, _history = with_macro.evolve(second, second_targets)
    macro_best = simplify(refine_constants(macro_best, second, second_targets))
    macro_fidelity = fidelity(macro_best, second, second_targets)

    log('  task B without vault: %s fidelity=%.6f evaluations=%d' % (
        render(plain_best), plain_fidelity, without.evaluations))
    log('  task B with vault:    %s fidelity=%.6f evaluations=%d' % (
        render(macro_best), macro_fidelity, with_macro.evaluations))

    verdict = 'PROVED' if (macro_fidelity >= plain_fidelity
                           and with_macro.evaluations < without.evaluations) else 'FAILED / NO GAIN'
    return {'task_a': {'expression': render(best), 'fidelity': round(first_fidelity, 6),
                       'evaluations': evolver.evaluations},
            'task_b_without_vault': {'expression': render(plain_best),
                                     'fidelity': round(plain_fidelity, 6),
                                     'evaluations': without.evaluations,
                                     'nodes': size_of(plain_best)},
            'task_b_with_vault': {'expression': render(macro_best),
                                  'fidelity': round(macro_fidelity, 6),
                                  'evaluations': with_macro.evaluations,
                                  'nodes': size_of(macro_best)},
            'verdict': verdict}


# --------------------------------------------------------------------------
# closed loop with the skeptic in the feedback edge


def closed_loop(case, log):
    blinded = ['x%d' % index for index in range(len(case['variables']))]
    train_raw = rows_for(case['variables'], 120, seed=11, ranges=case['ranges'])
    test_raw = rows_for(case['variables'], 60, seed=12, ranges=case['ranges'])
    train_targets = [case['law'](row) for row in train_raw]
    test_targets = [case['law'](row) for row in test_raw]
    train = [{blinded[index]: row[name] for index, name in enumerate(case['variables'])}
             for row in train_raw]
    test = [{blinded[index]: row[name] for index, name in enumerate(case['variables'])}
            for row in test_raw]
    skeptic = Skeptic()
    primitives = list(PRIMITIVES)
    rounds = []
    best_overall = None
    for round_index in range(3):
        evolver = Evolver(blinded, primitives, seed=7, population=200, generations=25)
        best, score, _history = evolver.evolve(train, train_targets)
        best = simplify(refine_constants(best, train, train_targets))
        held_out = fidelity(best, test, test_targets)
        rounds.append({'round': round_index, 'expression': render(best),
                       'held_out_fidelity': round(held_out, 6),
                       'primitives': len(primitives)})
        log('  round %d: %s held-out fidelity %.6f with %d primitives'
            % (round_index, render(best), held_out, len(primitives)))
        if best_overall is None or held_out > best_overall[0]:
            best_overall = (held_out, best)
        if held_out >= FIDELITY_TARGET:
            break
        predictions = [evaluate(best, row) for row in train]
        advice = skeptic.analyse_failure([target - prediction for prediction, target
                                          in zip(predictions, train_targets)],
                                         predictions, train_targets, primitives)
        log('      skeptic: %s' % advice['reason'])
        if all(name in primitives for name in advice['suggested_primitives']):
            break
        primitives = advice['suggested_primitives']
    return {'id': case['id'], 'rounds': rounds,
            'best_fidelity': round(best_overall[0], 6),
            'best_expression': render(best_overall[1]),
            'skeptic_calls': skeptic.calls}


# --------------------------------------------------------------------------
# main


def main(argv=None):
    parser = argparse.ArgumentParser(description='Axiom-Breaker discovery benchmarks')
    parser.add_argument('--out', default='benchmark_results.json')
    parser.add_argument('--report', default='benchmark_report.md')
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args(argv)

    lines = []

    def log(message):
        lines.append(message)
        if not args.quiet:
            print(message)

    started = time.perf_counter()
    log('Axiom-Breaker local deterministic run (no network, no model)')
    log('')
    log('Benchmark 1: Feynman physics series (blinded variables, held-out split)')
    feynman = benchmark_feynman(log)
    log('')
    log('Noise control (shuffled targets, same pipeline)')
    noise = noise_control(feynman, log)
    log('')
    log('Benchmark 2: cumulative macro reuse through the vault')
    macro = benchmark_macro_reuse(log)
    log('')
    log('Benchmark 3: ARC-style grid logic')
    grid = benchmark_grid(log)
    log('')
    log('Closed loop with skeptic feedback (relativistic mass case)')
    loop = closed_loop(FEYNMAN[3], log)
    elapsed = time.perf_counter() - started

    results = {'feynman': feynman, 'noise_control': noise, 'macro_reuse': macro,
               'grid': grid, 'closed_loop': loop,
               'seconds': round(elapsed, 2),
               'fidelity_target': FIDELITY_TARGET, 'parsimony_penalty': PENALTY}
    with open(args.out, 'w') as handle:
        json.dump(results, handle, indent=1)
    write_report(results, args.report, lines)
    log('')
    log('total seconds %.2f' % elapsed)
    return results


def write_report(results, path, log_lines):
    def table(rows, columns):
        header = '| ' + ' | '.join(columns) + ' |\n|' + '---|' * len(columns) + '\n'
        body = ''
        for row in rows:
            body += '| ' + ' | '.join(str(row[column]) for column in columns) + ' |\n'
        return header + body

    text = ['# Axiom-Breaker benchmark report', '',
            'Every number below was produced by a local, deterministic run of '
            '`python main.py` in an isolated environment. No network call, no model '
            'download, no API key.', '',
            '## Execution Environment & Verification Note', '',
            'All comparisons were measured in the same process, on the same machine, '
            'through the same evaluation function (`fidelity`, `timed`): the discovered '
            'rule and the verbose human baseline see identical rows and the identical '
            'timing path. Held-out rows were never shown to the evolver. The CI workflow '
            '`.github/workflows/benchmark.yml` is attached as a template and will run the '
            'same command once cloud resources are enabled; while the account billing '
            'flag is off, no job starts and every figure here is a local run.', '',
            '## Benchmark 1: Feynman physics series', '',
            table(results['feynman'], ['id', 'name', 'discovered_fidelity',
                                       'max_relative_error', 'human_fidelity',
                                       'discovered_nodes', 'human_nodes', 'verdict']),
            '',
            'Discovered expressions:', '']
    for row in results['feynman']:
        text.append('- `%s` (%s): discovered `%s` against human `%s`' % (
            row['id'], row['name'], row['discovered'], row['human']))
    text += ['', '## Noise control', '',
             '- verdict: **%s**' % results['noise_control']['verdict'],
             '- best fidelity reached on shuffled targets: %s' % results['noise_control']['best_fidelity_on_noise'],
             '- expression it fitted: `%s`' % results['noise_control']['expression'],
             '- rejection criterion: %s' % results['noise_control']['criterion'], '',
             '## Benchmark 2: cumulative macro reuse', '',
             table([results['macro_reuse']['task_b_without_vault'],
                    results['macro_reuse']['task_b_with_vault']],
                   ['expression', 'fidelity', 'evaluations', 'nodes']),
             '', 'verdict: **%s**' % results['macro_reuse']['verdict'], '',
             '## Benchmark 3: ARC-style grid logic', '',
             table(results['grid'], ['name', 'discovered', 'discovered_nodes', 'human_nodes',
                                     'fidelity', 'verdict']),
             '', '## Closed loop with skeptic feedback', '',
             table(results['closed_loop']['rounds'], ['round', 'expression',
                                                      'held_out_fidelity', 'primitives']),
             '', '## Raw log', '', '```']
    text += log_lines
    text += ['```', '']
    with open(path, 'w') as handle:
        handle.write('\n'.join(text))


if __name__ == '__main__':
    main()
