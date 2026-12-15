"""Importance-sampling check of a hypothesis' Laplace evidence (DESIGN §6: "挑几例同时跑重要性采样核 Laplace").

Proposal q = the Laplace answer itself: Σ_k π_k N(θ_k, Σ_k) over the hypothesis' distinct peaks, π_k ∝ their
evidences.  Weights w = p(findings, θ) / q(θ) (p from laplace.evaluate: the same likelihood and prior the fit used);
Z_IS = mean w, its standard error sd(w)/√N, on the log scale se = sd(w) / (mean w √N); effective sample size
(Σw)² / Σw².  The result is never changed: the audit only reports.

How many: batches double (2, 4, 8, ... samples) until one of
  - the gap is significant: |log Z_Laplace − log Z_IS| − OBJ_TOL > z · se, z the two-sided normal point at level
    ``tol`` split over the looks the budget allows (Bonferroni), ``tol`` the search's own error budget;
    OBJ_TOL is laplace's convergence tolerance: the Laplace number's own numerical error bar;
  - the IS error bar z · se is already below OBJ_TOL (nothing finer can be told);
  - the caller's ``budget`` of walks is spent (then: "not told apart within ± z·se").
A sampled θ whose walk stops (or whose density is not finite) is counted and named; it is left out of the mean
(the estimate is then of the evidence over where the model can be walked, said so).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np
from scipy.stats import norm

from . import laplace
from .hypotheses import TOL, Key, Search

SEED = 0        # DESIGN §10: fixed seed, printed with the result


@dataclass
class Audit:
    key: Key
    log_laplace: float
    log_is: float | None
    se: float | None               # standard error of log_is
    ess: float
    n: int                         # samples used (walks)
    failed: int                    # samples whose walk stopped / density not finite
    z: float                       # the significance point used
    verdict: str                   # "对不上" | "在误差条内" | "预算内分不清" | "没有可用样本"
    seed: int = SEED
    notes: list[str] = field(default_factory=list)

    @property
    def gap(self) -> float | None:
        return None if self.log_is is None else self.log_laplace - self.log_is


def proposal(peaks: Sequence[laplace.Peak]):
    ev = np.array([pk.log_evidence for pk in peaks])
    pi = np.exp(ev - ev.max())
    total = pi.sum()
    pi /= total
    # ln pi as written where pi is a normal float; a peak whose evidence is far (~745 nats) below the top has pi = 0
    # (math.log raised ValueError) or a subnormal: there ln pi = ev - max - ln(sum) (run9 12-15)
    tiny = float(np.finfo(float).tiny)
    log_pi = [math.log(x) if x >= tiny else float(ev[k] - ev.max()) - math.log(total) for k, x in enumerate(pi)]
    chol = [np.linalg.cholesky(pk.cov) for pk in peaks]
    prec = [np.linalg.inv(pk.cov) for pk in peaks]
    logdet = [float(np.linalg.slogdet(pk.cov)[1]) for pk in peaks]
    p = len(peaks[0].theta)

    def draw(rng: np.random.Generator) -> np.ndarray:
        k = int(rng.choice(len(peaks), p=pi))
        return peaks[k].theta + chol[k] @ rng.standard_normal(p)

    def logq(theta: np.ndarray) -> float:
        terms = []
        for k, pk in enumerate(peaks):
            d = theta - pk.theta
            terms.append(log_pi[k] - 0.5 * (float(d @ prec[k] @ d) + logdet[k] + p * math.log(2 * math.pi)))
        top = max(terms)
        return top + math.log(sum(math.exp(t - top) for t in terms))
    return draw, logq


def audit(peaks: Sequence[laplace.Peak], log_laplace: float, forward, likelihood, prior, budget: int,
          key: Key = (), seed: int = SEED, tol: float = TOL, many=None) -> Audit:
    """``many(thetas) -> [L or None]``: a batch's samples walked elsewhere, in the order given (``ask_pool``); the
    samples are drawn first, in the same order, so every number is the one walked here."""
    peaks = [pk for pk in peaks if pk.cov is not None and pk.log_evidence is not None]
    looks = max(1, math.ceil(math.log2(max(budget, 2))))
    z = float(norm.isf(tol / (2 * looks)))
    if not peaks:
        return Audit(key, log_laplace, None, None, 0.0, 0, 0, z, "没有可用样本", seed, ["没有带协方差的峰，无从取样"])
    draw, logq = proposal(peaks)
    rng = np.random.default_rng(seed)
    logw: list[float] = []
    failed, n, size, notes = 0, 0, 2, []
    verdict, log_is, se, ess = "预算内分不清", None, None, 0.0
    while n < budget:
        thetas = [draw(rng) for _ in range(min(size, budget) - n)]
        values = many(thetas) if many is not None else None
        for j, theta in enumerate(thetas):
            n += 1
            value = values[j] if values is not None else laplace.log_joint(theta, forward, likelihood, prior)
            if value is None:
                failed += 1
                continue
            logw.append(value - logq(theta))
        if len(logw) < 2:
            size *= 2
            continue
        lw = np.array(logw)
        top = lw.max()
        w = np.exp(lw - top)
        mean = float(w.mean())
        log_is = top + math.log(mean)
        se = float(w.std(ddof=1)) / (mean * math.sqrt(len(w)))
        ess = float(w.sum() ** 2 / np.sum(w ** 2))
        excess = abs(log_laplace - log_is) - laplace.OBJ_TOL
        if excess > z * se:
            verdict = "对不上"
            break
        if z * se <= laplace.OBJ_TOL:
            verdict = "在误差条内"
            break
        size *= 2
    if log_is is None:
        verdict = "没有可用样本"
    if failed:
        notes.append(f"{failed} / {n} 个样本前推走不下去或密度不是有限值，没进平均：估的是能走通那部分的证据")
    if verdict == "预算内分不清":
        notes.append(f"{n} 次前推内差 {log_laplace - log_is:+.3g} ± {z * se:.3g} nats，分不清")
    return Audit(key, log_laplace, log_is, se, ess, n, failed, z, verdict, seed, notes)


def audit_hypothesis(problem, search: Search, key: Key, budget: int, seed: int = SEED, tol: float = TOL,
                     pool=None) -> Audit:
    """The audit on one fitted hypothesis of a search (its distinct peaks as the proposal).  ``pool``
    (``ask_pool.Pool``): each batch's walks on its workers."""
    r = search.records[key]
    hyp = problem.candidate(key).hypothesis
    forward = problem.forward_at(hyp, problem.likelihood.times, sens=False)     # L only: values-only walks
    prior = laplace.joint(problem.v_prior, problem.d, hyp)
    many = (lambda thetas: pool.log_joints(key, thetas)) if pool is not None else None
    return audit(r.peaks, r.log_evidence, forward, problem.likelihood, prior, budget, key, seed, tol, many)
