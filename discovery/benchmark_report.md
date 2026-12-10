# Axiom-Breaker benchmark report

Every number below was produced by a local, deterministic run of `python main.py` in an isolated environment. No network call, no model download, no API key.

## Execution Environment & Verification Note

All comparisons were measured in the same process, on the same machine, through the same evaluation function (`fidelity`, `timed`): the discovered rule and the verbose human baseline see identical rows and the identical timing path. Held-out rows were never shown to the evolver. The CI workflow `.github/workflows/benchmark.yml` is attached as a template and will run the same command once cloud resources are enabled; while the account billing flag is off, no job starts and every figure here is a local run.

## Benchmark 1: Feynman physics series

| id | name | discovered_fidelity | max_relative_error | human_fidelity | discovered_nodes | human_nodes | verdict |
|---|---|---|---|---|---|---|---|
| I.18.4 | torque | 1.0 | 0.0 | 1.0 | 6 | 6 | PROVED |
| I.39.22 | ideal gas | 1.0 | 0.0 | 1.0 | 7 | 7 | PROVED |
| I.12.2 | coulomb | 0.760252 | 2.467138 | 1.0 | 30 | 9 | FAILED / NO GAIN |
| I.10.7 | relativistic mass | 0.999104 | 0.03048 | 1.0 | 4 | 7 | FAILED / NO GAIN |


Discovered expressions:

- `I.18.4` (torque): discovered `(sin(x2) * (x1 * x0))` against human `tau = r * F * sin(theta)`
- `I.39.22` (ideal gas): discovered `(x2 / ((x3 / x0) / x1))` against human `P = n * k * T / V`
- `I.12.2` (coulomb): discovered `sq(((((exp(exp(tanh(sq(x1)))) * 1) + (sq((6.686 / x2)) * 1618)) + (sq((7.538 / x2)) * 1618)) + (sq((sqrt(x1) * x0)) * 2191)))` against human `F = k * q1 * q2 / r^2, k = 8.99e9`
- `I.10.7` (relativistic mass): discovered `(x0 / cos(x1))` against human `m = m0 / sqrt(1 - v^2), c = 1`

## Noise control

- verdict: **NO_RELATIONSHIP**
- best fidelity reached on shuffled targets: -6e-06
- expression it fitted: `7`
- rejection criterion: held-out fidelity below 0.90 means no relationship was learned

## Benchmark 2: cumulative macro reuse

| expression | fidelity | evaluations | nodes |
|---|---|---|---|
| ((((x0 * x2) * sqrt(x3)) + (x0 / sqrt((4.343 / sqrt((sq((x3 * -1.26)) - x0)))))) * x1) | 0.956437 | 5136 | 21 |
| (exp(sqrt((torque(x0, (x3 + log(torque(x1, 0.5, log(((x3 / 0.5) + tanh(x2)))))), x2) + (x1 - x0)))) + log(torque(torque(x0, x3, x2), x0, x2))) | 0.95569 | 5135 | 31 |


verdict: **FAILED / NO GAIN**

## Benchmark 3: ARC-style grid logic

| name | discovered | discovered_nodes | human_nodes | fidelity | verdict |
|---|---|---|---|---|---|
| recolour 1 to 2 | recol(1->2) | 1 | 5 | 1.0 | PROVED |
| horizontal mirror | mirror_h(id) | 2 | 4 | 1.0 | PROVED |
| rot180 | rot180(id) | 2 | 3 | 1.0 | PROVED |


## Closed loop with skeptic feedback

| round | expression | held_out_fidelity | primitives |
|---|---|---|---|
| 0 | (x0 + x1) | 0.974888 | 12 |
| 1 | (x0 + x1) | 0.974888 | 13 |


## Raw log

```
Axiom-Breaker local deterministic run (no network, no model)

Benchmark 1: Feynman physics series (blinded variables, held-out split)
  I.18.4   torque               fidelity=1.000000 nodes=6/6 PROVED
      discovered: (sin(x2) * (x1 * x0))
  I.39.22  ideal gas            fidelity=1.000000 nodes=7/7 PROVED
      discovered: (x2 / ((x3 / x0) / x1))
  I.12.2   coulomb              fidelity=0.760252 nodes=30/9 FAILED / NO GAIN
      discovered: sq(((((exp(exp(tanh(sq(x1)))) * 1) + (sq((6.686 / x2)) * 1618)) + (sq((7.538 / x2)) * 1618)) + (sq((sqrt(x1) * x0)) * 2191)))
  I.10.7   relativistic mass    fidelity=0.999104 nodes=4/7 FAILED / NO GAIN
      discovered: (x0 / cos(x1))

Noise control (shuffled targets, same pipeline)
  noise control: best train fidelity -0.000006, verdict NO_RELATIONSHIP, criterion: held-out fidelity below 0.90 means no relationship was learned

Benchmark 2: cumulative macro reuse through the vault
  task A torque: (x1 * (x0 * sin(x2))) fidelity=1.000000 evaluations=5187
  task B without vault: ((((x0 * x2) * sqrt(x3)) + (x0 / sqrt((4.343 / sqrt((sq((x3 * -1.26)) - x0)))))) * x1) fidelity=0.956437 evaluations=5136
  task B with vault:    (exp(sqrt((torque(x0, (x3 + log(torque(x1, 0.5, log(((x3 / 0.5) + tanh(x2)))))), x2) + (x1 - x0)))) + log(torque(torque(x0, x3, x2), x0, x2))) fidelity=0.955690 evaluations=5135

Benchmark 3: ARC-style grid logic
  recolour 1 to 2      fidelity=1.000000 nodes=1/5 PROVED
      discovered: recol(1->2)
  horizontal mirror    fidelity=1.000000 nodes=2/4 PROVED
      discovered: mirror_h(id)
  rot180               fidelity=1.000000 nodes=2/3 PROVED
      discovered: rot180(id)

Closed loop with skeptic feedback (relativistic mass case)
  round 0: (x0 + x1) held-out fidelity 0.974888 with 12 primitives
      skeptic: residual ratio spread 0.131
  round 1: (x0 + x1) held-out fidelity 0.974888 with 13 primitives
      skeptic: residual ratio spread 0.131
```
