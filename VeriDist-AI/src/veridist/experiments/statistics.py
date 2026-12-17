"""Statistical methods for comparing strategies.

Implemented directly (NumPy / SciPy) so that every formula is visible and
testable:

* Wilson score interval for a single proportion.
* Newcombe (method 10) interval for a difference of two proportions.
* Fisher's exact test for pairwise success-rate comparisons, with
  Holm-Bonferroni correction across all pairs.
* Cohen's h effect size for proportions.
* Kaplan-Meier estimator for "attempts until verified", treating runs that
  exhaust the budget as right-censored, and the log-rank test.
* Percentile bootstrap intervals for means (tokens, cost, runtime).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations
from typing import Iterable, Sequence

import numpy as np
from scipy import stats


# ------------------------------------------------------------- proportions
def wilson_ci(successes: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    z = stats.norm.ppf(1 - (1 - confidence) / 2)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def newcombe_diff_ci(s1: int, n1: int, s2: int, n2: int,
                     confidence: float = 0.95) -> tuple[float, float, float]:
    """Difference p1 - p2 with Newcombe's hybrid score interval."""
    p1, p2 = s1 / n1, s2 / n2
    l1, u1 = wilson_ci(s1, n1, confidence)
    l2, u2 = wilson_ci(s2, n2, confidence)
    d = p1 - p2
    lower = d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    upper = d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return d, max(-1.0, lower), min(1.0, upper)


def cohens_h(p1: float, p2: float) -> float:
    return 2 * math.asin(math.sqrt(p1)) - 2 * math.asin(math.sqrt(p2))


def holm(pvalues: Sequence[float]) -> list[float]:
    m = len(pvalues)
    order = np.argsort(pvalues)
    adjusted = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * pvalues[idx])
        running = max(running, val)
        adjusted[idx] = running
    return adjusted


@dataclass
class PairwiseResult:
    a: str
    b: str
    successes_a: int
    n_a: int
    successes_b: int
    n_b: int
    difference: float
    diff_ci_low: float
    diff_ci_high: float
    cohens_h: float
    odds_ratio: float
    p_value: float
    p_holm: float


def pairwise_fisher(groups: dict[str, tuple[int, int]], confidence: float = 0.95) -> list[PairwiseResult]:
    """groups: name -> (successes, n). Two-sided Fisher exact test per pair."""
    pairs = list(combinations(sorted(groups), 2))
    raw: list[tuple] = []
    for a, b in pairs:
        sa, na = groups[a]
        sb, nb = groups[b]
        if na == 0 or nb == 0:
            continue
        table = [[sa, na - sa], [sb, nb - sb]]
        res = stats.fisher_exact(table, alternative="two-sided")
        d, lo, hi = newcombe_diff_ci(sa, na, sb, nb, confidence)
        raw.append((a, b, sa, na, sb, nb, d, lo, hi, cohens_h(sa / na, sb / nb),
                    float(res.statistic), float(res.pvalue)))
    adj = holm([r[-1] for r in raw]) if raw else []
    return [PairwiseResult(*r, p_holm=p) for r, p in zip(raw, adj)]


# ---------------------------------------------------------------- survival
@dataclass
class KMCurve:
    times: np.ndarray        # distinct event times (attempt numbers)
    survival: np.ndarray     # S(t) = P(not yet verified after t attempts)
    ci_low: np.ndarray
    ci_high: np.ndarray
    at_risk: np.ndarray
    events: np.ndarray

    def median(self) -> float:
        below = np.where(self.survival <= 0.5)[0]
        return float(self.times[below[0]]) if len(below) else float("inf")


def kaplan_meier(durations: Iterable[float], observed: Iterable[bool],
                 confidence: float = 0.95) -> KMCurve:
    """durations: attempts used; observed: True if the run was verified
    (event), False if it exhausted its budget (right-censored).
    Confidence band: log(-log) transformed Greenwood interval."""
    d = np.asarray(list(durations), dtype=float)
    e = np.asarray(list(observed), dtype=bool)
    times = np.unique(d[e]) if e.any() else np.array([])
    z = stats.norm.ppf(1 - (1 - confidence) / 2)
    s, var_sum = 1.0, 0.0
    surv, lo, hi, risk, ev = [], [], [], [], []
    for t in times:
        n_t = int(np.sum(d >= t))
        d_t = int(np.sum((d == t) & e))
        s *= (1 - d_t / n_t)
        if n_t > d_t:
            var_sum += d_t / (n_t * (n_t - d_t))
        surv.append(s)
        risk.append(n_t)
        ev.append(d_t)
        if 0 < s < 1:
            se = math.sqrt(var_sum) / abs(math.log(s))
            lo.append(s ** math.exp(z * se))
            hi.append(s ** math.exp(-z * se))
        else:
            lo.append(s)
            hi.append(s)
    return KMCurve(times, np.array(surv), np.array(lo), np.array(hi), np.array(risk), np.array(ev))


def logrank_test(d1: Sequence[float], e1: Sequence[bool], d2: Sequence[float],
                 e2: Sequence[bool]) -> tuple[float, float]:
    """Two-sample log-rank test. Returns (chi2 statistic, p-value)."""
    d1, d2 = np.asarray(d1, float), np.asarray(d2, float)
    e1, e2 = np.asarray(e1, bool), np.asarray(e2, bool)
    times = np.unique(np.concatenate([d1[e1], d2[e2]]))
    o_minus_e, var = 0.0, 0.0
    for t in times:
        n1, n2 = np.sum(d1 >= t), np.sum(d2 >= t)
        o1 = np.sum((d1 == t) & e1)
        o = o1 + np.sum((d2 == t) & e2)
        n = n1 + n2
        if n == 0:
            continue
        exp1 = o * n1 / n
        o_minus_e += o1 - exp1
        if n > 1:
            var += o * (n1 / n) * (1 - n1 / n) * (n - o) / (n - 1)
    if var <= 0:
        return 0.0, 1.0
    chi2 = o_minus_e ** 2 / var
    return float(chi2), float(stats.chi2.sf(chi2, 1))


# --------------------------------------------------------------- bootstrap
def bootstrap_mean_ci(values: Sequence[float], confidence: float = 0.95, n_boot: int = 5000,
                      seed: int = 0) -> tuple[float, float, float]:
    x = np.asarray([v for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))],
                   dtype=float)
    if len(x) == 0:
        return (float("nan"),) * 3
    rng = np.random.default_rng(seed)
    means = rng.choice(x, size=(n_boot, len(x)), replace=True).mean(axis=1)
    a = (1 - confidence) / 2
    return float(x.mean()), float(np.quantile(means, a)), float(np.quantile(means, 1 - a))


# ------------------------------------------------------------ paired tests
def mcnemar_exact(b: int, c: int) -> float:
    """Exact (binomial) two-sided McNemar test on discordant pairs:
    b = pairs where only the first condition holds, c = only the second."""
    n = b + c
    if n == 0:
        return 1.0
    return float(min(1.0, 2 * stats.binom.cdf(min(b, c), n, 0.5)))
