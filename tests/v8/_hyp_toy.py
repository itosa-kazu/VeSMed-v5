"""Toy problems for the search, posterior and audit tests (arbitrary numbers, no medical content, no cases).

``LinearToy``: every hypothesis is linear-Gaussian, ys = b0 + M v + Σ_k (b_k + E_k e_k), so each evidence and
posterior has a closed form and effects add (the superposition is exact).  Each toy disease's event prior is
log m_k + log N(e_k; μ_k, Σ_k): a density of total mass m_k, as the onset priors are.

``WalkToy``: two toy diseases as onsets on the 4-cell linear system of test_integrate, walked by integrate_sens.
"""
from __future__ import annotations

import itertools
import math

import numpy as np
from scipy.stats import multivariate_normal

from test_integrate import compiled, linear_system, start
from test_integrate_sens import act
from v8 import hypotheses as hy, integrate_sens as isens, laplace as lp


class Gaussian:
    """Gaussian readings of chosen cells at chosen times."""

    def __init__(self, times, cells, z, sigma):
        self.times, self.cells, self.z, self.sigma = tuple(times), list(cells), np.asarray(z, float), float(sigma)

    def __call__(self, ys, present):
        n = ys.shape[1]
        r = (self.z - ys[:, self.cells]) / self.sigma
        grad = np.zeros_like(ys)
        grad[:, self.cells] = r / self.sigma
        rows = np.zeros((len(self.cells), n))
        rows[np.arange(len(self.cells)), self.cells] = 1.0 / self.sigma
        logp = float(-0.5 * np.sum(r ** 2) - r.size * math.log(self.sigma * math.sqrt(2 * math.pi)))
        return lp.Reading(logp, grad, [rows] * len(self.times))


class Masked(Gaussian):
    """Gaussian readings with some (time, cell) entries left out; a ``posterior.Split``."""

    def __init__(self, times, cells, z, sigma, keep=None):
        super().__init__(times, cells, z, sigma)
        self.pairs = [(k, j) for k in range(len(self.times)) for j in range(len(self.cells))]
        self.labels = [f"t{self.times[k]:g}/c{self.cells[j]}" for k, j in self.pairs]
        self.keep = list(range(len(self.pairs))) if keep is None else list(keep)
        self.mask = np.zeros((len(self.times), len(self.cells)), bool)
        for i in self.keep:
            self.mask[self.pairs[i]] = True

    def subset(self, keep):
        return Masked(self.times, self.cells, self.z, self.sigma, keep)

    def each(self, ys, present):
        r = (self.z - ys[:, self.cells]) / self.sigma
        return [float(-0.5 * r[k, j] ** 2 - math.log(self.sigma * math.sqrt(2 * math.pi))) for k, j in self.pairs]

    def __call__(self, ys, present):
        n = ys.shape[1]
        r = np.where(self.mask, (self.z - ys[:, self.cells]) / self.sigma, 0.0)
        grad = np.zeros_like(ys)
        grad[:, self.cells] = r / self.sigma
        info = []
        for k in range(len(self.times)):
            on = [j for j in range(len(self.cells)) if self.mask[k, j]]
            rows = np.zeros((len(on), n))
            rows[np.arange(len(on)), [self.cells[j] for j in on]] = 1.0 / self.sigma
            info.append(rows)
        logp = float(-0.5 * np.sum(r ** 2) - self.mask.sum() * math.log(self.sigma * math.sqrt(2 * math.pi)))
        return lp.Reading(logp, grad, info)


class ToyHyp:
    """A tuple of toy diseases: names, and a Gaussian event prior of mass m per instance."""

    def __init__(self, key, mus, covs, log_masses, make_onset=None):
        self.key = tuple(key)
        self.names = tuple(f"{d}#{k}" for k, d in enumerate(self.key))
        self.priors = [lp.gaussian(mus[d], covs[d]) for d in self.key]
        self.log_masses = [log_masses[d] for d in self.key]
        self.make_onset = make_onset

    def onsets(self, events):
        return tuple(self.make_onset(d, float(events[2 * k]), float(events[2 * k + 1])) for k, d in enumerate(self.key))

    def log_prior(self, events):
        K = len(self.key)
        g, I, total = np.zeros(2 * K), np.zeros((2 * K, 2 * K)), 0.0
        for k, (pr, lm) in enumerate(zip(self.priors, self.log_masses)):
            v, gk, Ik = pr(events[2 * k:2 * k + 2])
            total += v + lm
            g[2 * k:2 * k + 2], I[2 * k:2 * k + 2, 2 * k:2 * k + 2] = gk, Ik
        return total, g, I


class LinearToy:
    def __init__(self, seed=0, n_d=5, T=3, n=4, d=2, sigma=0.3, truth=("d1",), masses=None, v_starts=1):
        rng = np.random.default_rng(seed)
        self.names = [f"d{k}" for k in range(n_d)]
        self.T, self.n, self.d, self.sigma = T, n, d, sigma
        self.b0, self.M = rng.normal(size=(T, n)), rng.normal(size=(T, n, d)) * 0.5
        self.b = {k: rng.normal(size=(T, n)) * 1.5 for k in self.names}
        self.E = {k: rng.normal(size=(T, n, 2)) * 0.7 for k in self.names}
        self.mu = {k: rng.normal(size=2) for k in self.names}
        self.cov = {}
        for k in self.names:
            L = rng.normal(size=(2, 2)) * 0.5
            self.cov[k] = L @ L.T + 0.3 * np.eye(2)
        self.log_mass = {k: math.log(masses[k]) if masses else math.log(0.05) for k in self.names}
        self.v_mean, self.v_cov = np.zeros(d), np.eye(d)
        self.v_prior = lp.gaussian(self.v_mean, self.v_cov)
        self.v_starts = [rng.normal(size=d) * 0.5 for _ in range(v_starts)]
        # findings: the truth's mean course plus noise
        ys = self.b0 + np.einsum("tnp,p->tn", self.M, rng.normal(size=d))
        for k in truth:
            ys = ys + self.b[k] + np.einsum("tnp,p->tn", self.E[k], self.mu[k])
        self.z = ys + rng.normal(size=ys.shape) * sigma
        self.likelihood = Masked(tuple(float(t) for t in range(T)), range(n), self.z, sigma)
        self.broken: set = set()          # keys whose walk "stops"

    # --- Problem ---
    def design(self, key, v_fixed):
        b = self.b0 + sum((self.b[k] for k in key), np.zeros((self.T, self.n)))
        cols = [self.E[k] for k in key]
        if v_fixed is not None:
            b = b + np.einsum("tnp,p->tn", self.M, v_fixed)
        else:
            cols = [self.M] + cols
        M = np.concatenate(cols, axis=2) if cols else np.zeros((self.T, self.n, 0))
        return M, b

    def forward(self, hypothesis, v_fixed):
        key = hypothesis.key if hypothesis is not None else ()
        M, b = self.design(key, v_fixed)
        broken = key in self.broken

        def forward(theta):
            if broken:
                return lp.Course(np.zeros_like(b), np.zeros(M.shape), np.zeros(b.shape, bool), ["(玩具：走不下去)"])
            return lp.Course(np.einsum("tnp,p->tn", M, theta) + b, M.copy(), np.ones(b.shape, bool))
        return forward

    def forward_at(self, hypothesis, times, sens=True):
        key = hypothesis.key if hypothesis is not None else ()
        M, b = self.design(key, None)
        rows = [int(t) for t in times]
        M, b = M[rows], b[rows]
        return lambda theta: lp.Course(np.einsum("tnp,p->tn", M, theta) + b, M.copy(), np.ones(b.shape, bool))

    def candidate(self, key):
        if not key:
            return hy.Candidate((), None)
        h = ToyHyp(key, self.mu, self.cov, self.log_mass)
        seeds = [[self.mu[k], self.mu[k] + 1.0] for k in key]
        starts = tuple(np.concatenate(c) for c in itertools.product(*seeds))
        return hy.Candidate(tuple(key), h, starts, sum(self.log_mass[k] for k in key))

    # --- closed forms ---
    def analytic(self, key):
        """(log evidence, posterior mean, posterior cov) over θ = (v, events)."""
        M, b = self.design(key, None)
        mu = np.concatenate([self.v_mean] + [self.mu[k] for k in key])
        blocks = [self.v_cov] + [self.cov[k] for k in key]
        C = np.zeros((len(mu), len(mu)))
        o = 0
        for B in blocks:
            C[o:o + len(B), o:o + len(B)] = B
            o += len(B)
        Mf, bf, zf = M.reshape(-1, M.shape[2]), b.reshape(-1), self.z.reshape(-1)
        logZ = multivariate_normal(Mf @ mu + bf, Mf @ C @ Mf.T + self.sigma ** 2 * np.eye(len(zf))).logpdf(zf)
        logZ += sum(self.log_mass[k] for k in key)
        A = Mf.T @ Mf / self.sigma ** 2 + np.linalg.inv(C)
        cov = np.linalg.inv(A)
        mean = cov @ (Mf.T @ (zf - bf) / self.sigma ** 2 + np.linalg.solve(C, mu))
        return float(logZ), mean, cov

    def all_keys(self):
        return [()] + [(k,) for k in self.names] + list(itertools.combinations_with_replacement(self.names, 2))


# ------------------------------------------------------------------ walk toy ---

A_FAST, B_SLOW = "d.s0", "d.s2"          # the two toy diseases kick different cells of the linear system


def walk_onset(name, t, xi):
    cell = {"ta": A_FAST, "tb": B_SLOW, "tc": "d.s3"}[name]
    return isens.Onset(t, xi, (act(cell, "add", 1.0, "add", 1.0),))


class WalkToy:
    """Two (or three) toy diseases on the 4-cell linear system; Gaussian readings of all cells."""

    def __init__(self, truth, names=("ta", "tb"), times=(1.0, 2.0, 3.0), sigma=0.05, truth_events=None,
                 walk=(("rtol", 1e-5), ("atol", 1e-7), ("linear", "lu")), seeds=((0.3, 0.0),)):
        _, m = linear_system()
        self.c = c = compiled(m)
        self.centre = np.array([1.0, 2.0, 3.0, 4.0])
        self.y0, self.present = start(c, {f"d.s{i}": self.centre[i] for i in range(4)})
        self.basis = np.array([[0.3], [0.0], [0.2], [0.1]])
        self.names = list(names)
        self.mu = {k: np.array([1.0, 0.0]) for k in self.names}
        self.cov = {k: np.diag([1.0, 1.0]) for k in self.names}
        self.log_mass = {k: math.log(0.05) for k in self.names}
        self.times = tuple(times)
        events = truth_events or {k: np.array([0.5, 0.3]) for k in truth}
        hyp = ToyHyp(tuple(truth), self.mu, self.cov, self.log_mass, walk_onset)
        clean = lp.walk(c, self.y0, self.basis, self.present, 0.0, self.times, hyp if truth else None,
                        rtol=1e-7, atol=1e-9)(np.concatenate([[0.0]] + [events[k] for k in truth]))
        assert clean.stopped == [], clean.stopped
        self.likelihood = Gaussian(self.times, range(4), clean.ys, sigma)
        self.problem = hy.WalkProblem(
            c, self.y0, self.basis, self.present, 0.0, self.likelihood, np.zeros(1), np.eye(1),
            hypothesis_for=lambda key: (ToyHyp(key, self.mu, self.cov, self.log_mass, walk_onset), []),
            starts_for=lambda d: list(seeds), log_mass_for=self.log_mass.get, **dict(walk))


class EarlyToy:
    """One toy disease whose onset (-1 h) is before the problem's given start (0 h): the people start at -3 h (``ORIGIN``)
    and ``state_at(t)`` walks them to t with their sensitivity to v (the same v coordinates at every t)."""
    ORIGIN = -3.0

    def __init__(self, name="ta", times=(1.0, 2.0, 3.0), sigma=0.05):
        _, m = linear_system()
        self.c = c = compiled(m)
        self.y, self.present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
        self.basis = np.array([[0.3], [0.0], [0.2], [0.1]])
        self.name, self.times, self.calls = name, tuple(times), []
        self.mu, self.cov, self.log_mass = {name: np.array([-1.0, 0.0])}, {name: np.eye(2)}, {name: math.log(0.05)}
        clean = lp.walk(c, self.y, self.basis, self.present, self.ORIGIN, self.times, self.hyp((name,)),
                        rtol=1e-9, atol=1e-11)(np.array([0.0, -1.0, 0.3]))
        assert clean.stopped == [], clean.stopped
        self.likelihood = Gaussian(self.times, range(4), clean.ys, sigma)

    def hyp(self, key):
        return ToyHyp(key, self.mu, self.cov, self.log_mass, walk_onset)

    def walked(self, t):
        """(centre, basis, present) at t."""
        r = isens.run(self.c, self.y, self.present, self.ORIGIN, t, S0=self.basis, t_out=[t], rtol=1e-10, atol=1e-12,
                      linear="lu")
        return r.y[-1], r.S[-1], r.present[-1]

    def state_at(self, t):
        self.calls.append(t)
        if t < self.ORIGIN:
            return hy.Start(problems=[f"早于这团人的起点 {self.ORIGIN:g} h"])
        return hy.Start(*self.walked(t))

    def problem(self, t0, **kw):
        centre, basis, present = self.walked(t0)
        return hy.WalkProblem(self.c, centre, basis, present, t0, self.likelihood, np.zeros(1), np.eye(1),
                              hypothesis_for=lambda key: (self.hyp(key), []), starts_for=lambda d: [(0.3, 0.0)],
                              log_mass_for=self.log_mass.get, rtol=1e-5, atol=1e-7, linear="lu", **kw)
