"""The search's evidences as a posterior, and the quantities the entry prints (DESIGN §6 step 5, §7).

- ``posterior``: P(H | findings) ∝ evidence over the hypotheses with a full Laplace evidence (§6 step 4: the onset
  priors already carry how common each disease is; no other weight).  What the search left outstanding (``omitted``,
  under its tolerance) and what got no evidence (``unassessed``, mass unknown) are carried along, never folded in.
- ``by_disease``: P(this disease is present) = Σ over hypotheses that contain it (singles, pairs, the same disease
  twice).  ``by_group(groups)``: the optional post-hoc groups of 约定 7.4 (``model/disease_groups.yaml``, read and
  checked by ``disease_groups.read``; group_id -> members, a disease in no group, one or several), P(g) = Σ over
  hypotheses that meet the group.  No file = no groups, only the per-disease posteriors.
- ``catchall``: P(some hypothesis containing the is_unlisted_catchall disease), None when none was in the search
  (then the entry says it cannot give 「都不像」 and prints ``fit_per_finding`` of the best hypothesis instead).
- ``mixture``: the posterior as Gaussian components (each distinct peak of each hypothesis, weight P(H) × the peak's
  share of its hypothesis' evidence, covariance the Laplace one); the smallest are dropped while their sum stays below
  ``tol`` (reported).
- ``marginals``: per cell (or per readout) at given times, the mixture's quantiles; each component's spread is the
  delta method S Σ Sᵀ through one walk at its maximum.  No measurement noise: the value itself, not the reading.
- ``baseline``: the pre-onset cells y0 = centre + B v under the posterior against the person's own group (prior),
  the shift in prior standard deviations; and posterior means of the group's sample-person labels by self-normalised
  importance weights p(v_s | findings) / p(v_s), with their effective sample size.
- ``per_finding``: each finding's log-likelihood at two hypotheses' maxima, as odds (§7.4); ``drop_one``: refit from
  the maxima without one finding (warm start) and the new odds.
- ``information``: expected information (bits) a probe at a time would give about which hypothesis holds; by default
  v7's reading (§7.8): the top two at ½ each, so 1 bit = one reading tells them apart.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Mapping, Protocol, Sequence

import numpy as np
from scipy.stats import norm

from . import laplace
from .hypotheses import TOL, Counted, Key, Problem, Search, logsumexp, multistart, nonfinite_note


# ------------------------------------------------------------------ over hypotheses ---

@dataclass
class Posterior:
    probs: dict[Key, float]
    log_evidence: dict[Key, float]
    omitted: float
    unassessed: list[Key]
    catchall: float | None
    notes: list[str] = field(default_factory=list)

    def ranked(self) -> list[tuple[Key, float]]:
        return sorted(self.probs.items(), key=lambda kv: (-kv[1], kv[0]))


def posterior(search: Search) -> Posterior:
    ev = search.full()
    total = logsumexp(list(ev.values()))
    probs = {k: math.exp(v - total) for k, v in ev.items()} if ev else {}
    has_catchall = any(r.catchall for r in search.records.values())
    catch = sum(p for k, p in probs.items() if search.records[k].catchall) if has_catchall else None
    notes = []
    if search.omitted > 0:
        notes.append(f"搜索停下时还有估计 {search.omitted:.3g} 的质量没细算（容差 {search.tol:g}），不在这些概率里")
    if search.unassessed:
        notes.append("没有证据、质量不知道的假设：" + "、".join("+".join(k) or "（无急性病）" for k in search.unassessed))
    hits = [f"{'+'.join(k)}：{'、'.join(search.records[k].boundary)}" for k in ev if search.records[k].boundary]
    if hits:
        notes.append("onset_boundary_hit（起病时刻停在走的起点上，证据按截断边界近似，约定 7.1）：" + "；".join(hits))
    if not has_catchall:
        notes.append("名单外的病因过程不在搜索里：这一版算不出「都不像」，只报最好假设对每条所见的拟合")
    return Posterior(probs, ev, search.omitted, list(search.unassessed), catch, notes)


def by_disease(post: Posterior) -> dict[str, float]:
    out: dict[str, float] = {}
    for key, p in post.probs.items():
        for did in set(key):
            out[did] = out.get(did, 0.0) + p
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def by_group(post: Posterior, groups: Mapping[str, Sequence[str]]) -> dict[str, float]:
    """约定 7.4: P(g | data) = Σ over hypotheses H with H ∩ g ≠ ∅ of P(H | data), for every group of the table
    (``disease_groups.read(...).table()``: group_id -> members; a disease may be in no group, one or several).
    An empty table (no file) gives {}: the per-disease posteriors stand alone."""
    out = {g: sum(p for key, p in post.probs.items() if set(key) & set(members)) for g, members in groups.items()}
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


# ------------------------------------------------------------------ the mixture ---

class Walks(Protocol):
    """What the posterior quantities need from the problem besides ``hypotheses.Problem``."""
    def forward_at(self, hypothesis, times: Sequence[float], sens: bool = True) -> laplace.Forward: ...
    # θ = (v, events); sens=False: values only (per-finding values, the audit)


@dataclass
class Component:
    key: Key
    weight: float
    theta: np.ndarray
    cov: np.ndarray


def mixture(search: Search, post: Posterior, tol: float = TOL) -> tuple[list[Component], float]:
    comps = []
    for key, p in post.probs.items():
        peaks = search.records[key].peaks
        ev = np.array([pk.log_evidence for pk in peaks])
        share = np.exp(ev - ev.max())
        share /= share.sum()
        comps += [Component(key, p * float(s), pk.theta, pk.cov) for pk, s in zip(peaks, share)]
    comps.sort(key=lambda c: (-c.weight, c.key))
    dropped, keep = 0.0, list(comps)
    while keep and dropped + keep[-1].weight < tol:
        dropped += keep.pop().weight
    return keep, dropped


def walk_components(problem, comps: Sequence[Component], times: Sequence[float], walker=None) -> list[laplace.Course]:
    """One walk per component at its θ.  ``walker``: walks (key, times, sens, θ) elsewhere and gives the Courses in the
    order asked (``ask_pool.Pool.walks``: the same problem built in each worker, the same numbers)."""
    if walker is not None:
        return walker([(comp.key, tuple(times), True, comp.theta) for comp in comps])
    out = []
    for comp in comps:
        hyp = problem.candidate(comp.key).hypothesis
        out.append(problem.forward_at(hyp, tuple(times))(comp.theta))
    return out


def quantile(cdf: Callable[[float], float], q: float, lo: float, hi: float) -> float:
    """Bisection to floating-point resolution (the bracket is widened until it holds q)."""
    width = max(hi - lo, abs(lo), abs(hi), 1.0)
    while cdf(lo) > q:
        lo -= width
        width *= 2
    while cdf(hi) < q:
        hi += width
        width *= 2
    while True:
        mid = 0.5 * (lo + hi)
        if mid in (lo, hi):
            return mid
        lo, hi = (mid, hi) if cdf(mid) < q else (lo, mid)


def mixture_quantiles(w: np.ndarray, m: np.ndarray, s: np.ndarray, probs: Sequence[float]) -> list[float]:
    w = np.asarray(w, float) / np.sum(w)

    def cdf(x: float) -> float:
        out = 0.0
        for wi, mi, si in zip(w, m, s):
            out += wi * (float(norm.cdf((x - mi) / si)) if si > 0 else float(x >= mi))
        return out
    lo, hi = float(np.min(m - s)), float(np.max(m + s))
    return [quantile(cdf, q, lo, hi) for q in probs]


@dataclass
class Marginal:
    name: str
    time: float
    present: float                 # posterior probability that the cell is present (absent cells have no value)
    quantiles: list[float]         # of the value where present (storage space: log cells are ln of the quantity)


def marginals(problem, comps: Sequence[Component], times: Sequence[float], probs: Sequence[float],
              readout: Callable[[float, np.ndarray, np.ndarray], tuple[list[str], np.ndarray, np.ndarray]] | None = None,
              courses: Sequence[laplace.Course] | None = None, walker=None) -> list[Marginal]:
    """Per cell (or per readout: (names, values (m,), d values / d y (m, n))) at each time."""
    courses = courses if courses is not None else walk_components(problem, comps, times, walker)
    out = []
    for k, t in enumerate(times):
        rows = []
        for comp, course in zip(comps, courses):
            y, pres, S = course.ys[k], course.present[k], course.S[k]
            if readout is None:
                names, vals, J = [str(i) for i in range(len(y))], y, None
            else:
                names, vals, J = readout(t, y, pres)
            JS = S if J is None else np.asarray(J) @ S
            var = np.einsum("ip,pq,iq->i", JS, comp.cov, JS)
            ok = pres if J is None else np.ones(len(vals), bool)
            rows.append((comp.weight, np.asarray(vals, float), np.sqrt(np.maximum(var, 0.0)), ok))
        for i, name in enumerate(names):
            w = np.array([r[0] for r in rows if r[3][i]])
            total = sum(r[0] for r in rows)
            q = (mixture_quantiles(w, np.array([r[1][i] for r in rows if r[3][i]]),
                                   np.array([r[2][i] for r in rows if r[3][i]]), probs) if len(w) else [])
            out.append(Marginal(name, float(t), float(w.sum() / total) if total else 0.0, q))
    return out


# ------------------------------------------------------------------ the person before onset ---

@dataclass
class Shift:
    cell: int
    prior_median: float
    prior_sd: float
    quantiles: list[float]
    shift_sd: float                # (posterior median − prior median) / prior sd


def baseline(comps: Sequence[Component], d: int, centre: np.ndarray, basis: np.ndarray, v_mean: np.ndarray,
             v_cov: np.ndarray, probs: Sequence[float]) -> list[Shift]:
    """Pre-onset cells y0 = centre + B v: posterior (mixture over components) against the group, largest shift first."""
    B = np.asarray(basis, float).reshape(len(centre), d)
    prior_m, prior_sd = centre + B @ v_mean, np.sqrt(np.maximum(np.einsum("ip,pq,iq->i", B, v_cov, B), 0.0))
    w = np.array([c.weight for c in comps])
    means = np.stack([centre + B @ c.theta[:d] for c in comps])
    sds = np.stack([np.sqrt(np.maximum(np.einsum("ip,pq,iq->i", B, c.cov[:d, :d], B), 0.0)) for c in comps])
    out = []
    for i in range(len(centre)):
        if prior_sd[i] == 0:
            continue                                   # the group does not vary in this cell along v
        q = mixture_quantiles(w, means[:, i], sds[:, i], probs)
        med = mixture_quantiles(w, means[:, i], sds[:, i], [0.5])[0]
        out.append(Shift(i, float(prior_m[i]), float(prior_sd[i]), q, (med - float(prior_m[i])) / float(prior_sd[i])))
    return sorted(out, key=lambda s: (-abs(s.shift_sd), s.cell))


@dataclass
class Labels:
    means: dict[str, float]        # posterior mean of each label over the group's sample people
    prior_means: dict[str, float]
    ess: float                     # effective sample size of the weights (the sample error's measure)
    n: int


def labels(comps: Sequence[Component], d: int, v_samples: np.ndarray, values: Mapping[str, Sequence[float]],
           v_prior: laplace.Prior) -> Labels:
    """Self-normalised importance weights w_s = Σ_c weight_c N(v_s; μ_c, Σ_c) / p(v_s) on the group's sample people
    (draws from the person's prior), so E[label | findings] ≈ Σ w_s label_s / Σ w_s; 0/1 labels give probabilities."""
    V = np.asarray(v_samples, float).reshape(-1, d)
    logw = np.full(len(V), -np.inf)
    for c in comps:
        mu, cov = c.theta[:d], c.cov[:d, :d]
        sign, logdet = np.linalg.slogdet(cov)
        P = np.linalg.inv(cov)
        diff = V - mu
        lp = math.log(c.weight) - 0.5 * (np.einsum("si,ij,sj->s", diff, P, diff) + logdet + d * math.log(2 * math.pi))
        logw = np.logaddexp(logw, lp)
    logw -= np.array([v_prior(v)[0] for v in V])
    w = np.exp(logw - logw.max())
    w /= w.sum()
    means = {k: float(np.dot(w, np.asarray(x, float))) for k, x in values.items()}
    prior = {k: float(np.mean(np.asarray(x, float))) for k, x in values.items()}
    return Labels(means, prior, float(1.0 / np.sum(w ** 2)), len(V))


# ------------------------------------------------------------------ why (§7.4) ---

class Split(Protocol):
    """A likelihood that can be restricted to some of its findings, keeping its times, and that gives every finding's
    own log-likelihood at one course in one call (values only)."""
    times: tuple[float, ...]
    labels: list[str]
    def __call__(self, ys: np.ndarray, present: np.ndarray) -> laplace.Reading: ...
    def each(self, ys: np.ndarray, present: np.ndarray) -> Sequence[float]: ...
    def subset(self, keep: Sequence[int]) -> laplace.Likelihood: ...


def FindingsSplit(c, readings: Sequence[tuple], inputs_at=None):
    """laplace_glue.Findings is a ``Split`` itself (labels, each, subset); this name is kept for callers."""
    from .laplace_glue import Findings, WEIGHT_MODE_OLD
    return Findings(c, readings, inputs_at, weight_mode=WEIGHT_MODE_OLD)


@dataclass
class Odds:
    label: str
    loglik: tuple[float, float]    # at the first and the second hypothesis' best peak
    log_odds: float                # first − second (×e^x for the first)


def best_peak(search: Search, key: Key) -> laplace.Peak:
    return max(search.records[key].peaks, key=lambda pk: pk.log_evidence)


def per_finding(problem, search: Search, split: Split, first: Key, second: Key, walker=None) -> list[Odds]:
    """Each finding's log-likelihood at the two hypotheses' maxima (one walk each), largest |log odds| first."""
    lls = []
    walked = walker([(key, tuple(split.times), False, best_peak(search, key).theta) for key in (first, second)]) \
        if walker is not None else None
    for j, key in enumerate((first, second)):
        if walked is not None:
            course = walked[j]
        else:
            hyp = problem.candidate(key).hypothesis
            course = problem.forward_at(hyp, split.times, sens=False)(best_peak(search, key).theta)
        lls.append([float(x) for x in split.each(course.ys, course.present)])
    out = [Odds(lab, (a, b), a - b) for lab, a, b in zip(split.labels, *lls)]
    return sorted(out, key=lambda o: (-abs(o.log_odds), o.label))


def fit_per_finding(problem, search: Search, split: Split, key: Key) -> list[tuple[str, float]]:
    """Without a catchall: each finding's log-likelihood at the best hypothesis' maximum (worst first)."""
    course = problem.forward_at(problem.candidate(key).hypothesis, split.times, sens=False)(best_peak(search, key).theta)
    out = [(lab, float(x)) for lab, x in zip(split.labels, split.each(course.ys, course.present))]
    return sorted(out, key=lambda x: (x[1], x[0]))


@dataclass
class Dropped:
    label: str
    log_odds: float | None         # first − second without this finding (None: a refit got no evidence)
    log_odds_all: float
    walks: int
    notes: list[str]


def drop_one(problem, search: Search, split: Split, i: int, first: Key, second: Key, tol: float = TOL) -> Dropped:
    """Refit both hypotheses without finding i, from their peaks (warm start), full Laplace; the new odds."""
    keep = [j for j in range(len(split.labels)) if j != i]
    like = split.subset(keep)
    ev, walks, notes = [], 0, []
    for key in (first, second):
        hyp = problem.candidate(key).hypothesis
        counted = Counted(problem.forward_at(hyp, split.times))
        prior = laplace.joint(problem.v_prior, problem.d, hyp)
        names = laplace.names_of(problem.d, hyp)
        z, _, n, _, why = multistart([pk.theta for pk in search.records[key].peaks], counted, like, prior, names,
                                     problem.d, key, tol)
        ev.append(z)
        walks += counted.n
        notes.append(f"{'+'.join(key) or '（无急性病）'}：{why}" + ("；" + "；".join(n) if n else "")
                     + nonfinite_note(counted.tally))
    all_ = search.records[first].log_evidence - search.records[second].log_evidence
    new = None if None in ev else ev[0] - ev[1]
    return Dropped(split.labels[i], new, all_, walks, notes)


# ------------------------------------------------------------------ what to check next (§7.8) ---

@dataclass
class Probe:
    """A check that could be done at ``time``: its value μ from the state (``readout`` -> (μ, dμ/dy) or None when it
    cannot be computed), and how the reading scatters around μ: ``noise_sd(μ)`` for a continuous reading on μ's own
    scale, or ``levels(μ)`` the probabilities of each level for a binary / ordinal one."""
    name: str
    time: float
    readout: Callable[[np.ndarray, np.ndarray], tuple[float, np.ndarray] | None]
    noise_sd: Callable[[float], float] | None = None
    levels: Callable[[float], np.ndarray] | None = None


def hermite(f: Callable[[np.ndarray], np.ndarray], m: float, s: float, tol: float) -> np.ndarray:
    """E[f(μ)] for μ ~ N(m, s²) by Gauss–Hermite, nodes doubled until the result moves less than ``tol``."""
    if s == 0:
        return np.asarray(f(np.array([m])), float)[0]
    k, last = 8, None
    while True:
        x, w = np.polynomial.hermite.hermgauss(k)
        val = np.tensordot(w / math.sqrt(math.pi), np.asarray(f(m + math.sqrt(2.0) * s * x), float), axes=1)
        if last is not None and np.max(np.abs(val - last)) < tol:
            return val
        last, k = val, 2 * k


def _entropy_bits_continuous(parts: Sequence[tuple[float, float, float]], tol: float) -> float:
    """Differential entropy (bits) of Σ w N(m, s²), each term's expectation by Gauss–Hermite on its own component."""
    w = np.array([p[0] for p in parts])
    m = np.array([p[1] for p in parts])
    s = np.array([p[2] for p in parts])

    def neg_log_p(y: np.ndarray) -> np.ndarray:
        dens = np.sum(w[:, None] * norm.pdf((y[None, :] - m[:, None]) / s[:, None]) / s[:, None], axis=0)
        return -np.log2(np.maximum(dens, np.finfo(float).tiny))
    return float(sum(wi * hermite(neg_log_p, mi, si, tol) for wi, mi, si in zip(w, m, s)))


def _entropy_bits_discrete(p: np.ndarray) -> float:
    p = p[p > 0]
    return float(-np.sum(p * np.log2(p)))


@dataclass
class Information:
    name: str
    bits: float
    per_hypothesis: dict[Key, tuple]   # continuous: (mean, sd) of the reading; discrete: level probabilities
    notes: list[str]


def information(problem, search: Search, post: Posterior, comps: Sequence[Component], probes: Sequence[Probe],
                among: Sequence[Key] | None = None, weights: str = "even", tol: float = TOL, walker=None
                ) -> list[Information]:
    """Mutual information (bits) between the hypothesis and each probe's reading, best first.
    ``among`` defaults to the top two hypotheses; ``weights`` "even" (½ each, v7's reading) or "posterior"."""
    ranked = [k for k, _ in post.ranked()]
    among = list(among) if among is not None else ranked[:2]
    if len(among) < 2:
        return []
    pi = (np.full(len(among), 1.0 / len(among)) if weights == "even"
          else np.array([post.probs[k] for k in among]) / sum(post.probs[k] for k in among))
    times = sorted({p.time for p in probes})
    by_key = {k: [c for c in comps if c.key == k] for k in among}
    flat = walk_components(problem, [c for k in among for c in by_key[k]], times, walker)
    walked, at = {}, 0
    for k in among:
        walked[k], at = flat[at:at + len(by_key[k])], at + len(by_key[k])
    out = []
    for probe in probes:
        ti = times.index(probe.time)
        per, notes, preds = {}, [], {}
        for k in among:
            rows = []
            for c, course in zip(by_key[k], walked[k]):
                r = probe.readout(course.ys[ti], course.present[ti])
                if r is None:
                    continue
                mu, dmu = r
                JS = np.asarray(dmu) @ course.S[ti]
                rows.append((c.weight, float(mu), math.sqrt(max(float(JS @ c.cov @ JS), 0.0))))
            if not rows:
                notes.append(f"{'+'.join(k) or '（无急性病）'} 下这项算不出")
            preds[k] = rows
        if notes:
            out.append(Information(probe.name, math.nan, {}, notes))
            continue
        if probe.levels is not None:
            dist = {}
            for k in among:
                tw = sum(w for w, _, _ in preds[k])
                dist[k] = sum(w / tw * hermite(lambda x: np.stack([probe.levels(v) for v in x]), m, s, tol)
                              for w, m, s in preds[k])
            mix = sum(p * dist[k] for p, k in zip(pi, among))
            bits = _entropy_bits_discrete(mix) - sum(p * _entropy_bits_discrete(dist[k]) for p, k in zip(pi, among))
            per = {k: tuple(float(x) for x in dist[k]) for k in among}
        else:
            parts_by = {}
            for k in among:
                tw = sum(w for w, _, _ in preds[k])
                parts_by[k] = [(w / tw, m, math.sqrt(s * s + probe.noise_sd(m) ** 2)) for w, m, s in preds[k]]
            mix = [(p * w, m, s) for p, k in zip(pi, among) for w, m, s in parts_by[k]]
            bits = _entropy_bits_continuous(mix, tol) - sum(p * _entropy_bits_continuous(parts_by[k], tol)
                                                            for p, k in zip(pi, among))
            for k in among:
                mean = sum(w * m for w, m, _ in parts_by[k])
                var = sum(w * (s * s + m * m) for w, m, s in parts_by[k]) - mean * mean
                per[k] = (mean, math.sqrt(max(var, 0.0)))
        out.append(Information(probe.name, max(bits, 0.0), per, notes))
    return sorted(out, key=lambda x: (-(x.bits if np.isfinite(x.bits) else -1.0), x.name))
