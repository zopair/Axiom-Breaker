"""Independent statistics for the Axiom-Breaker benchmark protocol.

Standard library only. This module must never import the search code; the
independence audit in ``bench.leak_audit`` enforces that mechanically.

Contents
--------
* Student-t distribution (CDF, quantile) built on the regularized incomplete
  beta function.
* Noncentral-t CDF by numerical integration, used for exact TOST power.
* Kaplan-Meier curve and restricted mean survival time (RMST) with Greenwood
  standard error, for runs censored at the evaluation cap.
* Paired TOST on log ratios, exact McNemar, and a paired bootstrap interval.
"""
import math
import random
from statistics import NormalDist

# ---------------------------------------------------------------- incomplete beta

def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    tiny = 1e-30
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-16:
            break
    return h


def betainc(a, b, x):
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


# ---------------------------------------------------------------- student t

def student_t_cdf(t, df):
    """CDF of Student's t with ``df`` degrees of freedom."""
    if df <= 0:
        raise ValueError("df must be positive")
    if t == 0:
        return 0.5
    x = df / (df + t * t)
    tail = 0.5 * betainc(df / 2.0, 0.5, x)
    return 1.0 - tail if t > 0 else tail


def student_t_ppf(p, df, tol=1e-12):
    """Quantile of Student's t by bisection on :func:`student_t_cdf`."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must be in (0, 1)")
    if df <= 0:
        raise ValueError("df must be positive")
    lo, hi = -1e4, 1e4
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if student_t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return 0.5 * (lo + hi)


# ---------------------------------------------------------------- noncentral t

def _chi2_pdf(v, df):
    if v <= 0:
        return 0.0
    return math.exp((df / 2.0 - 1.0) * math.log(v) - v / 2.0
                    - (df / 2.0) * math.log(2.0) - math.lgamma(df / 2.0))


def noncentral_t_cdf(t, df, ncp, points=2000):
    """CDF of the noncentral t distribution.

    Uses P(T <= t) = E_V[Phi(t*sqrt(V/df) - ncp)] with V ~ chi2(df), integrated
    over V by Simpson's rule under the substitution V = y**2, which removes the
    integrable singularity of the chi-square density at zero for df < 2.
    """
    if df <= 0:
        raise ValueError("df must be positive")
    norm = NormalDist()
    y_hi = math.sqrt(df + 12.0 * math.sqrt(2.0 * df) + 10.0)
    if points % 2:
        points += 1
    h = y_hi / points
    total = 0.0
    for i in range(points + 1):
        y = i * h
        w = 1.0 if i in (0, points) else (4.0 if i % 2 else 2.0)
        weight = _chi2_pdf(y * y, df) * 2.0 * y
        total += w * norm.cdf(t * y / math.sqrt(df) - ncp) * weight
    return total * h / 3.0


def tost_power(n, sigma, margin, alpha=0.05):
    """Exact power of the two one-sided t tests at a true difference of zero.

    ``n`` paired observations, ``sigma`` the standard deviation of the paired
    log differences, ``margin`` the equivalence margin in log units.
    """
    if n < 2:
        raise ValueError("n must be at least 2")
    df = n - 1
    t_crit = student_t_ppf(1.0 - alpha, df)
    ncp = margin * math.sqrt(n) / sigma
    return noncentral_t_cdf(-t_crit, df, -ncp) - noncentral_t_cdf(t_crit, df, ncp)


def tost_sample_size(sigma, margin, alpha=0.05, power=0.90, max_n=2000):
    """Smallest number of pairs reaching ``power`` for a TOST at ``margin``.

    Assumes the true difference is zero (the conservative planning case) and
    computes power with :func:`tost_power`, so no normal approximation is used.
    """
    if sigma <= 0 or margin <= 0:
        raise ValueError("sigma and margin must be positive")
    for n in range(2, max_n + 1):
        if tost_power(n, sigma, margin, alpha) >= power:
            return n
    return None


# ---------------------------------------------------------------- survival

def kaplan_meier(records):
    """Kaplan-Meier curve from ``[(time, solved_bool), ...]``.

    ``time`` is the evaluation index at which the run solved the task, or the
    censoring cap for runs that did not solve it. Returns a list of step points
    with survival, at-risk count, events at that time and the Greenwood
    standard error, plus the number of runs and censored runs.
    """
    data = sorted((float(t), bool(e)) for t, e in records)
    if not data:
        raise ValueError("no records")
    n_at_risk = len(data)
    surv = 1.0
    greenwood = 0.0
    curve = []
    i = 0
    while i < len(data):
        t = data[i][0]
        d = 0
        c = 0
        while i < len(data) and data[i][0] == t:
            if data[i][1]:
                d += 1
            else:
                c += 1
            i += 1
        if d:
            surv *= (1.0 - d / float(n_at_risk))
            if n_at_risk - d > 0:
                greenwood += d / float(n_at_risk * (n_at_risk - d))
        curve.append({
            "time": t,
            "survival": surv,
            "at_risk": n_at_risk,
            "events": d,
            "censored": c,
            "greenwood_se": surv * math.sqrt(greenwood),
        })
        n_at_risk -= d + c
    return {
        "curve": curve,
        "n": len(data),
        "events": sum(1 for _, e in data if e),
        "censored": sum(1 for _, e in data if not e),
    }


def rmst(records, tau):
    """Restricted mean survival time up to ``tau`` with its standard error.

    Integrates the Kaplan-Meier step function over [0, tau]; runs still
    unsolved at ``tau`` are censored and contribute their censoring time only.
    No value is imputed for a censored run.
    """
    km = kaplan_meier(records)
    if tau <= 0:
        raise ValueError("tau must be positive")
    area = 0.0
    var = 0.0
    prev_t = 0.0
    prev_s = 1.0
    prev_g = 0.0
    for pt in km["curve"]:
        t = min(pt["time"], tau)
        if t > prev_t:
            area += prev_s * (t - prev_t)
            var += (t - prev_t) ** 2 * prev_g
            prev_t = t
        prev_s = pt["survival"]
        prev_g = pt["greenwood_se"] ** 2
        if pt["time"] >= tau:
            break
    if prev_t < tau:
        area += prev_s * (tau - prev_t)
        var += (tau - prev_t) ** 2 * prev_g
    return {
        "rmst": area,
        "se": math.sqrt(max(var, 0.0)),
        "tau": tau,
        "n": km["n"],
        "events": km["events"],
        "censored": km["censored"],
    }


def rmst_contrast(records_a, records_b, tau, n_boot=4000, seed=20261210):
    """RMST ratio and difference between two arms, with paired bootstrap intervals.

    ``records_a`` and ``records_b`` must be aligned by seed: index i of each
    list is the same dataset seed, so the bootstrap resamples seeds jointly and
    the two arms stay paired.

    Both statistics are reported with the direction convention fixed by the
    protocol, so a reader never has to guess which way is better:

    * ``ratio = RMST(a) / RMST(b)``
    * ``difference = RMST(a) - RMST(b)``

    In the memory experiment ``a`` is the no-memory arm and ``b`` is the memory
    arm, so a ratio above 1 and a positive difference both mean memory reaches
    the target sooner. Censoring is handled inside :func:`rmst`; no run is
    imputed or dropped.
    """
    if len(records_a) != len(records_b):
        raise ValueError("arms must be paired by seed")
    ra = rmst(records_a, tau)
    rb = rmst(records_b, tau)
    if rb["rmst"] <= 0 or ra["rmst"] <= 0:
        raise ValueError("an arm has zero RMST; ratio undefined")
    ratio = ra["rmst"] / rb["rmst"]
    difference = ra["rmst"] - rb["rmst"]
    rng = random.Random(seed)
    n = len(records_a)
    ratios = []
    diffs = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        a = rmst([records_a[i] for i in idx], tau)["rmst"]
        b = rmst([records_b[i] for i in idx], tau)["rmst"]
        if a > 0 and b > 0:
            ratios.append(a / b)
            diffs.append(a - b)
    if not ratios:
        raise ValueError("bootstrap produced no usable resamples")
    ratios.sort()
    diffs.sort()

    def pct(sorted_vals, q):
        return sorted_vals[int(q * (len(sorted_vals) - 1))]

    return {
        "ratio": ratio,
        "ratio_ci95": [pct(ratios, 0.025), pct(ratios, 0.975)],
        "ratio_ci90": [pct(ratios, 0.05), pct(ratios, 0.95)],
        "difference": difference,
        "difference_ci95": [pct(diffs, 0.025), pct(diffs, 0.975)],
        "arm_a": ra,
        "arm_b": rb,
        "bootstrap_resamples": len(ratios),
        "bootstrap_seed": seed,
    }


def equivalence_from_interval(ratio_ci, margin):
    """CI-within-margin equivalence rule on a ratio, at the protocol margin.

    This is the two one-sided tests at ``alpha`` per side expressed as an
    interval rule: equivalence is declared when the ``1 - 2*alpha`` interval of
    the ratio lies entirely inside ``[exp(-margin), exp(+margin)]``. The
    interval here is the paired-seed bootstrap interval of the RMST ratio, so
    censoring is handled by the estimator rather than by discarding runs.

    The rule is only as good as the interval's coverage. Coverage of the
    percentile bootstrap at these sample sizes has not been verified, so a
    positive result is supportive evidence, not a confirmatory equivalence
    claim.
    """
    lo, hi = float(ratio_ci[0]), float(ratio_ci[1])
    if lo <= 0 or hi <= 0:
        raise ValueError("ratio interval must be positive")
    lo_l, hi_l = math.log(lo), math.log(hi)
    return {
        "equivalent": bool(lo_l > -margin and hi_l < margin),
        "log_ci": [lo_l, hi_l],
        "margin": margin,
        "ratio_bounds": [math.exp(-margin), math.exp(margin)],
    }


def rmst_ratio(records_a, records_b, tau, n_boot=4000, seed=20261210):
    """Deprecated alias kept for the cycle 2 call sites; use :func:`rmst_contrast`."""
    out = rmst_contrast(records_a, records_b, tau, n_boot, seed)
    return {
        "ratio": out["ratio"],
        "ci95": out["ratio_ci95"],
        "arm_a": out["arm_a"],
        "arm_b": out["arm_b"],
        "bootstrap_resamples": out["bootstrap_resamples"],
        "bootstrap_seed": out["bootstrap_seed"],
    }


# ---------------------------------------------------------------- paired tests

def tost_paired(diffs, margin, alpha=0.05):
    """Two one-sided t tests on paired differences against +/- ``margin``.

    Valid only for paired observations that are all observed. It must not be
    applied to censored run times: a censoring cap is a lower bound on the
    solve time, not a solve time, and using it as one biases the comparison.
    :func:`bench.verify.tost_on_censored_times` raises for that case on
    purpose; equivalence with censored runs uses
    :func:`equivalence_from_interval` on the RMST ratio instead.
    """
    n = len(diffs)
    if n < 2:
        raise ValueError("need at least two pairs")
    mean = sum(diffs) / n
    var = sum((d - mean) ** 2 for d in diffs) / (n - 1)
    se = math.sqrt(var / n)
    if se == 0:
        raise ValueError("zero variance; TOST undefined")
    t1 = (mean + margin) / se
    t2 = (mean - margin) / se
    t_crit = student_t_ppf(1.0 - alpha, n - 1)
    p1 = 1.0 - student_t_cdf(t1, n - 1)
    p2 = student_t_cdf(t2, n - 1)
    return {
        "n": n,
        "mean": mean,
        "se": se,
        "t1": t1,
        "t2": t2,
        "t_crit": t_crit,
        "p1": p1,
        "p2": p2,
        "p_max": max(p1, p2),
        "equivalent": bool(p1 < alpha and p2 < alpha),
        "margin": margin,
        "alpha": alpha,
    }


def tost_from_se(estimate, se, n_units, margin, alpha=0.05):
    """TOST on a single estimate with an externally estimated standard error.

    Used for the RMST ratio: the estimate is ``log(R_RMST)``, the standard
    error comes from the paired-seed bootstrap, and the degrees of freedom are
    the number of independent units (dataset seeds), not the number of
    bootstrap resamples. Censoring is handled inside the RMST, so no run is
    imputed or excluded.
    """
    if se <= 0:
        raise ValueError("standard error must be positive")
    df = max(int(n_units) - 1, 1)
    t1 = (estimate + margin) / se
    t2 = (estimate - margin) / se
    t_crit = student_t_ppf(1.0 - alpha, df)
    p1 = 1.0 - student_t_cdf(t1, df)
    p2 = student_t_cdf(t2, df)
    return {
        "estimate": estimate,
        "se": se,
        "df": df,
        "t1": t1,
        "t2": t2,
        "t_crit": t_crit,
        "p1": p1,
        "p2": p2,
        "p_max": max(p1, p2),
        "equivalent": bool(p1 < alpha and p2 < alpha),
        "margin": margin,
        "alpha": alpha,
    }


def one_sided_power(n, effect, sigma, alpha=0.05):
    """Power of a one-sided t test for a positive effect in log units."""
    df = n - 1
    t_crit = student_t_ppf(1.0 - alpha, df)
    ncp = effect * math.sqrt(n) / sigma
    return 1.0 - noncentral_t_cdf(t_crit, df, ncp)


def mcnemar_exact(discordant_a, discordant_b):
    """Exact two-sided McNemar test on the discordant counts."""
    b, c = int(discordant_a), int(discordant_b)
    n = b + c
    if n == 0:
        return {"b": b, "c": c, "p": 1.0}
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / float(2 ** n)
    return {"b": b, "c": c, "p": min(1.0, 2.0 * tail)}
