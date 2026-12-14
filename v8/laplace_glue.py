"""Thin glue: the checkups (``likelihood``), the diseases (``disease``) and the background / treatment timetables
as what ``laplace`` takes.  No reading of the convention is made here; every number comes from those modules.

- ``Findings`` is a ``laplace.Likelihood``: the case's readings (observation, case hour, raw value, unit), the
  state asked for at t - delay_h (``likelihood.state_time``); logp and ∂logp/∂y from ``likelihood.loglik`` times
  ``Prediction.slope``; the curvature rows R = sqrt(Fisher information of the reading about the predicted value)
  × slope (binary: 1/(p(1-p)); ordinal: Σ_k P_k (d ln P_k/dη)²; a continuous value: the location-scale
  information of its noise family, (g'/s)² + 2 (s'/s)² for normal, (ν+1)/(ν+3) (g'/s)² + 2ν/(ν+3) (s'/s)² for
  student_t, g = ln on a log scale; a "<x" / ">x" reading: the information of the indicator Y < x,
  (f dz/dμ)² / (F (1 - F))).  A reading whose prediction cannot be computed makes logp -inf and is named in
  ``problems``.  A reading with ``resolution`` gets the information of the unrounded value.
- ``Onsets`` is a ``laplace.Hypothesis``: one onset per (disease, label); the onset's actions are the disease's
  on_onset, its local inputs (time since onset = 0 with slope 1, intensity = ξ) those the compiled system reads.
  The prior per onset: ln p(t | person) from ``disease.onset_log_density`` (its own derivative; the second by a
  central difference of that derivative) plus ln p(ξ) of the intensity distribution (closed form).  A disease with
  fluxes or neural blocks is refused by name: its fluxes join the system only at onset (``disease.compiled_for``),
  and ``integrate_sens`` walks one system.
- Background and treatment: ``laplace.walk(..., inputs0=treatment.after_presentation(c, sch, plan, t0),
  changes=plan.changes(c, t0, t_end))`` on the case clock (presentation = 0 h); ``Findings`` takes the same
  ``inputs_at(t)``.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Mapping, Sequence

import numpy as np

from . import disease as D, integrate_sens, laplace, likelihood as lk
from .integrate_sens import DIFF


def input_vector(c, given: Mapping[str, Any]) -> np.ndarray:
    """An inputs mapping (value, or (value, slope per hour) from now) as the value vector in ``c.inputs`` order."""
    out = np.zeros(len(c.inputs))
    for j, name in enumerate(c.inputs):
        v = given.get(name, 0.0)
        out[j] = v[0] if isinstance(v, tuple) else v
    return out


def fisher(o, pred: lk.Prediction, r: lk.Reading) -> float:
    """Fisher information of one reading about the predicted value (mu / p / eta)."""
    if o.kind == "binary":
        p = pred.value
        return 1.0 / (p * (1.0 - p))
    if o.kind == "ordinal":
        total = 0.0
        for k in range(len(o.levels)):
            lp, d = lk.level_loglik(o, pred.value, k)
            total += math.exp(lp) * d * d
        return total
    mu, dist = pred.value, lk._dist(o.noise)
    if r.kind in ("below", "above"):
        z, dz = lk._z(o, r.value, mu)
        F = float(dist.cdf(z))
        return float(dist.pdf(z) * dz) ** 2 / (F * (1.0 - F))
    s, ds = lk._sigma(o, mu)
    dg = 1.0 / mu if o.noise.on == "log" else 1.0
    if o.noise.family == "student_t":
        nu = o.noise.df
        return (nu + 1.0) / (nu + 3.0) * (dg / s) ** 2 + 2.0 * nu / (nu + 3.0) * (ds / s) ** 2
    return (dg / s) ** 2 + 2.0 * (ds / s) ** 2


class Findings:
    """``laplace.Likelihood`` from the checkup files and a case's readings."""

    def __init__(self, c, readings: Sequence[tuple[Any, float, Any, str | None]],
                 inputs_at: Callable[[float], Mapping[str, Any]] | None = None):
        self.c = c
        self.items = [(o, lk.state_time(o, t), lk.reading(o, raw, unit)) for o, t, raw, unit in readings]
        self.times = tuple(sorted({ts for _, ts, _ in self.items}))
        self.inputs_at = inputs_at or (lambda t: {})
        self.problems: list[str] = []

    def __call__(self, ys: np.ndarray, present: np.ndarray) -> laplace.Reading:
        n = self.c.n
        grad, rows, logp = np.zeros((len(self.times), n)), [[] for _ in self.times], 0.0
        self.problems = []
        for k, t in enumerate(self.times):
            st = lk.State(self.c, ys[k], present[k], input_vector(self.c, self.inputs_at(t)), slopes=True, t=t)
            for o, ts, r in self.items:
                if ts != t:
                    continue
                pred = lk.predict(o, st)
                if not pred.ok:
                    self.problems.append(f"{o.id} @ {t:g} h: {pred.problem}")
                    continue
                value, d = lk.loglik(o, pred, r)
                logp += value
                grad[k] += d * pred.slope
                rows[k].append(math.sqrt(fisher(o, pred, r)) * pred.slope)
        if self.problems:
            logp = -math.inf
        return laplace.Reading(logp, grad, [np.array(r, dtype=float).reshape(-1, n) for r in rows])


def onset_time_prior(hz: D.Hazard, tr: D.Trajectory, t_from: float | None = None, offset: float = 0.0
                     ) -> Callable[[float], tuple[float, float, float]]:
    """t (fit clock) -> (ln p(onset at t | person), d/dt, -d²/dt²); the trajectory's clock is t + offset.
    Outside the trajectory's samples: -inf (the fit counts the trial as failed)."""
    def prior(t: float) -> tuple[float, float, float]:
        s = t + offset
        lo, hi = float(tr.t[0]), float(tr.t[-1])
        if not lo <= s <= hi:
            return -math.inf, 0.0, 0.0
        value, d = D.onset_log_density(hz, tr, s, t_from)
        h = DIFF * max(1.0, abs(s))
        a, b = max(lo, s - h), min(hi, s + h)
        d2 = (D.onset_log_density(hz, tr, b, t_from)[1] - D.onset_log_density(hz, tr, a, t_from)[1]) / (b - a)
        return value, d, -d2
    return prior


def intensity_prior(d: D.Disease, xi: float) -> tuple[float, float, float]:
    """(ln p(ξ), d/dξ, -d²/dξ²) of the disease's intensity distribution (7.1: normal or student_t)."""
    it = d.intensity
    z = (xi - it.mean) / it.sd
    if it.family == "normal":
        return it.logpdf(xi), -z / it.sd, 1.0 / it.sd ** 2
    nu = it.df
    return it.logpdf(xi), -(nu + 1.0) * z / (it.sd * (nu + z * z)), (nu + 1.0) * (nu - z * z) / (it.sd ** 2 * (nu + z * z) ** 2)


class Onsets:
    """``laplace.Hypothesis``: onsets of listed disease instances, each with its own time prior."""

    def __init__(self, dm: D.DiseaseModel, c, instances: Sequence[tuple[str, str]],
                 time_priors: Sequence[Callable[[float], tuple[float, float, float]]]):
        self.dm, self.c = dm, c
        self.instances = tuple(instances)
        self.names = tuple(label or did for did, label in self.instances)
        self.time_priors = tuple(time_priors)
        self.problems: list[str] = []
        for did, _ in self.instances:
            d = dm.diseases.get(did)
            if d is None:
                self.problems.append(f"没有病 {did}")
            elif d.fluxes or d.has_blocks:
                self.problems.append(f"{did}（{d.place.text()}）：病有自己的通路或小网络，起病那一刻要换系统"
                                     "（disease.compiled_for），integrate_sens 一条路只走一个系统，这一层接不上")
            elif d.intensity.sd == 0:
                self.problems.append(f"{did}：强度分布 sd = 0，没有密度")

    def onsets(self, events: np.ndarray) -> tuple[integrate_sens.Onset, ...]:
        out = []
        for k, (did, label) in enumerate(self.instances):
            t, xi = float(events[2 * k]), float(events[2 * k + 1])
            name = label or did
            local = {D.local(D.LOCAL_TIME, name): (0.0, 1.0), D.local(D.LOCAL_INTENSITY, name): xi}
            inputs = {n: v for n, v in local.items() if n in self.c.inputs}
            d_inputs = {n: (1.0, 0.0) for n in inputs if n.startswith(D.LOCAL_INTENSITY)}
            out.append(integrate_sens.Onset(t, xi, self.dm.diseases[did].on_onset, inputs=inputs, d_inputs=d_inputs))
        return tuple(out)

    def log_prior(self, events: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
        K = len(self.instances)
        g, info, total = np.zeros(2 * K), np.zeros((2 * K, 2 * K)), 0.0
        for k, (did, _) in enumerate(self.instances):
            lt, dt, it = self.time_priors[k](float(events[2 * k]))
            lx, dx, ix = intensity_prior(self.dm.diseases[did], float(events[2 * k + 1]))
            total += lt + lx
            g[2 * k], g[2 * k + 1] = dt, dx
            info[2 * k, 2 * k], info[2 * k + 1, 2 * k + 1] = it, ix
        return total, g, info
