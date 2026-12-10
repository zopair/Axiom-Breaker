# Benchmark protocol

Run `python -m unittest discover -s tests -v` then `python main.py`. Benchmark 1 searches for a radial-norm expression using generated data and reports finite-sample holdout checks and elapsed time. Benchmark 2 measures macro availability and candidate behavior without assuming a gain. Benchmark 3 reports exact accuracy for a synthetic 2x2 rotation task over train, validation, and holdout splits. Budgets are intentionally bounded. Only emitted measurements are reportable.
