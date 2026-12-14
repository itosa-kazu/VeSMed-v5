"""One hypothesis: its maximum a posteriori point and its Laplace evidence (DESIGN §6, steps 2-3).

The unknowns θ = (v, t_1, ξ_1, ..., t_K, ξ_K): v the starting directions (y0 = centre + B v), then
each onset's time and intensity, in the column order of ``integrate_sens`` (v0.., t[k], xi[k]).

Maximised:  L(θ) = log p(findings | course(θ)) + log p(θ)
            (log p(θ) = log p(v) + Σ_k log p(t_k, ξ_k | person), all normalised densities)

Levenberg-Marquardt on L: gradient  g = Σ_times S_tᵀ ∂log p/∂y_t + ∇ log p(θ);
generalised Gauss-Newton precision  A = Σ_times (R_t S_t)ᵀ (R_t S_t) + I_prior(θ),
where each time's likelihood curvature is given as rows R_t (-∂²log p/∂y_t² ≈ R_tᵀ R_t: exact for
Gaussian readings of linear functions of the state, the Fisher information otherwise) and
I_prior = -∇² log p(θ) comes from the prior.  S_t = dy_t/dθ from integrate_sens.

Evidence (Laplace):
    log p(findings | H) ≈ L(θ*) + (p/2) log 2π - ½ log det A(θ*)
                       = L(θ*) + (p/2) log 2π + ½ log det Σ_post,     Σ_post = A(θ*)⁻¹,
p = number of unknowns.  Exact when the course is linear in θ and everything is Gaussian.

A direction A does not bound (an eigenvalue at numerical zero: neither the findings nor the prior
hold it) is reported by the columns it moves; no ridge is added and no evidence is given.

The evidence step walks one notch tighter: a forward built by ``walk`` carries ``forward.final``, the same walk at
rtol and atol × EVIDENCE_TIGHTEN; once LM stops, L, g and A at θ* are taken again from it (the error control is on
the state only, so the columns of S, hence A and its log det, are good to fewer digits than the state; b7a 第 19 行).

The walk's start bounds the onset times: an onset before it cannot be walked (``walk``'s forward stops by name
instead of leaving it out).  The search puts the start where every disease's onset_lag_h leaves at most the search
tolerance of its mass earlier (``hypotheses``).  An LM trial that takes an onset time before the start is not walked;
instead the point where the step meets the start is walked once: if L there is no lower than at the current point,
L rises all the way to the boundary and the fit stops by name, ``PEAK_AT_WALK_START``, not converged and without a
Laplace evidence (the maximum is on the boundary, where the approximation does not hold).  Otherwise the trial counts
as failed (damping up).

An onset that falls exactly on a finding's time is a kink of the course in t (the reading sees the state just before
the jump on one side and after it on the other): there the derivative in t is one-sided.  Starts avoid it; LM lands
on it with probability 0; nothing is done about it.

Several starts (numerical, against local maxima): each start is fitted; maxima closer than one
posterior standard deviation (Mahalanobis² < 1 under the better one's A) are one peak; the
evidences of distinct peaks add (log-sum-exp).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Callable, Mapping, Protocol, Sequence

import numpy as np

from . import integrate_sens
from .integrate import RTOL, ATOL, Change

# Numerical settings only (each explained in the handback; none carries a medical meaning).
OBJ_TOL = 1e-6         # nats: change of L between accepted steps counted as converged (DESIGN §10)
GRAD_TOL = 1e-6        # |g| counted as converged (DESIGN §10)
# Also converged: the gain a full Gauss-Newton step still promises, ½ gᵀA⁻¹g, is below OBJ_TOL nats (the
# scale-free form of the |g| test; through a walk |g| cannot go below what the integrator's own error leaves).
MAX_ITER = 200         # accepted + rejected LM trials before giving up (reported, never silent)
LAMBDA0 = 1e-3         # LM damping at the start, relative to diag(A)
LAMBDA_STEP = 10.0     # damping up after a failed trial, down after a good one
LAMBDA_MAX = 1e16      # damping at which no step can improve L any more: stop and report
SAME_PEAK = 1.0        # Mahalanobis² below which two maxima are one peak for the Gaussian approximation
EVIDENCE_TIGHTEN = 0.1  # the evidence step's tolerances relative to the search's: one notch (a decade) tighter
PEAK_AT_WALK_START = "PEAK_AT_WALK_START"   # the name a fit stops by when its maximum sits on the walk's start


@dataclass
class Course:
    """What a forward walk gives the fit: the state and dy/dθ at the likelihood's times."""
    ys: np.ndarray                   # (T, n), absent cells 0
    S: np.ndarray                    # (T, n, p)
    present: np.ndarray              # (T, n)
    stopped: list = field(default_factory=list)


@dataclass
class Reading:
    """What a likelihood returns for one course."""
    logp: float                      # log p(findings | course)
    grad: np.ndarray                 # (T, n): ∂ logp / ∂ y_t
    info: Sequence[np.ndarray]       # per time: rows R_t (r_t, n) with -∂² logp / ∂y_t² ≈ R_tᵀ R_t


class Likelihood(Protocol):
    """The findings (batch 4 builds it from the observation files and the case)."""
    times: tuple[float, ...]         # hours; the state is asked for at these times
    def __call__(self, ys: np.ndarray, present: np.ndarray) -> Reading: ...


class Hypothesis(Protocol):
    """A set of onsets (batch 6 builds it from the disease files and the person)."""
    names: tuple[str, ...]           # names of the onsets, in column order (t[k], xi[k] per name)
    def onsets(self, events: np.ndarray) -> tuple[integrate_sens.Onset, ...]: ...      # events = (t_0, ξ_0, t_1, ξ_1, ...)
    def log_prior(self, events: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]: ...
    # Σ_k log p(t_k, ξ_k | person) (normalised), its gradient (2K,), and -Hessian (2K, 2K)


Prior = Callable[[np.ndarray], tuple[float, np.ndarray, np.ndarray]]    # θ -> (log p, ∇, -∇²)
Forward = Callable[[np.ndarray], Course]


def gaussian(mean: np.ndarray, cov: np.ndarray) -> Prior:
    """log N(θ; mean, cov), its gradient and -Hessian (= cov⁻¹)."""
    mean = np.asarray(mean, dtype=float)
    P = np.linalg.inv(np.asarray(cov, dtype=float))
    sign, logdet = np.linalg.slogdet(P)
    const = 0.5 * logdet - 0.5 * len(mean) * math.log(2 * math.pi)

    def prior(theta: np.ndarray):
        d = theta - mean
        return const - 0.5 * float(d @ P @ d), -P @ d, P
    return prior


def joint(v_prior: Prior, d: int, hypothesis: Hypothesis | None) -> Prior:
    """log p(v) + Σ log p(t_k, ξ_k | person) on θ = (v, events)."""
    def prior(theta: np.ndarray):
        lv, gv, iv = v_prior(theta[:d])
        p = len(theta)
        g, I = np.zeros(p), np.zeros((p, p))
        g[:d], I[:d, :d] = gv, iv
        if hypothesis is None or p == d:
            return lv, g, I
        le, ge, ie = hypothesis.log_prior(theta[d:])
        g[d:], I[d:, d:] = ge, ie
        return lv + le, g, I
    return prior


def walk(c, centre: np.ndarray, basis: np.ndarray, present: np.ndarray, t0: float, times: Sequence[float],
         hypothesis: Hypothesis | None = None, inputs0: Mapping | None = None, changes: tuple[Change, ...] = (),
         dfdp=None, rtol: float = RTOL, atol=ATOL, linear: str = "gmres", final: bool = True,
         sens: bool = True) -> Forward:
    """θ -> Course by integrate_sens: y0 = centre + basis v, onsets from the hypothesis.  ``forward.final``: the same
    walk one notch tighter, for the evidence step (``final=False``: none).  ``sens=False``: values only (Course.S has
    no columns; for spot checks, per-finding values, information), no ``final``.  ``forward.t0`` is the walk's start
    and ``forward.d`` the number of v columns; an onset before t0 stops the walk by name."""
    basis = np.asarray(basis, dtype=float).reshape(c.n, -1)
    d = basis.shape[1]
    times = tuple(float(t) for t in times)

    def forward(theta: np.ndarray) -> Course:
        onsets = hypothesis.onsets(theta[d:]) if hypothesis is not None else ()
        early = [f"{PEAK_AT_WALK_START}: 起病时刻 {on.t:.10g} h 早于走的起点 {t0:.10g} h" for on in onsets if on.t < t0]
        r = None if early else integrate_sens.run(
            c, centre + basis @ theta[:d], present, t0, max(times), inputs0=inputs0, changes=changes, onsets=onsets,
            S0=basis, dfdp=dfdp, t_out=times, rtol=rtol, atol=atol, linear=linear, sens=sens)
        width = len(theta) if sens else 0
        if early or r.stopped or len(r.t) != len(times):
            return Course(np.zeros((len(times), c.n)), np.zeros((len(times), c.n, width)),
                          np.zeros((len(times), c.n), dtype=bool), early or r.stopped or ["(没走到最后一个所见的时刻)"])
        return Course(np.nan_to_num(r.y), r.S, r.present, [])
    forward.t0, forward.d = float(t0), d
    if final and sens:
        forward.final = walk(c, centre, basis, present, t0, times, hypothesis, inputs0, changes, dfdp,
                             rtol * EVIDENCE_TIGHTEN, np.asarray(atol, dtype=float) * EVIDENCE_TIGHTEN, linear,
                             final=False)
    return forward


@dataclass
class State:
    theta: np.ndarray
    value: float             # L = loglik + logprior
    loglik: float
    logprior: float
    grad: np.ndarray
    A: np.ndarray            # generalised Gauss-Newton precision


@dataclass
class Peak:
    theta: np.ndarray
    log_joint: float                 # L(θ*)
    loglik: float
    logprior: float
    grad: np.ndarray
    precision: np.ndarray            # A(θ*)
    cov: np.ndarray | None           # A⁻¹ (None when some direction is not bounded)
    log_evidence: float | None
    unconstrained: list[str]         # columns moved by a direction nothing bounds
    converged: bool
    iterations: int
    message: str


def evaluate(theta: np.ndarray, forward: Forward, likelihood: Likelihood, prior: Prior) -> State | None:
    course = forward(theta)
    if course.stopped:
        return None
    rd = likelihood(course.ys, course.present)
    lp, gp, Ip = prior(theta)
    if not (np.isfinite(rd.logp) and np.isfinite(lp)):
        return None
    p = len(theta)
    g, A = np.array(gp, dtype=float), np.array(Ip, dtype=float).reshape(p, p)
    for k in range(len(course.ys)):
        St = course.S[k]
        g += St.T @ rd.grad[k]
        RS = np.asarray(rd.info[k]).reshape(-1, St.shape[0]) @ St
        A += RS.T @ RS
    return State(theta.copy(), float(rd.logp + lp), float(rd.logp), float(lp), g, 0.5 * (A + A.T))


def log_joint(theta: np.ndarray, forward: Forward, likelihood: Likelihood, prior: Prior) -> float | None:
    """L(θ) alone (None when the walk stops or L is not finite): no S used, so a values-only forward will do; a
    likelihood with ``value(ys, present)`` (laplace_glue.Findings) is asked for its value without slopes."""
    course = forward(theta)
    if course.stopped:
        return None
    value_of = getattr(likelihood, "value", None)
    ll = value_of(course.ys, course.present) if value_of is not None else likelihood(course.ys, course.present).logp
    value = float(ll) + float(prior(theta)[0])
    return value if np.isfinite(value) else None


def fit(theta0: np.ndarray, forward: Forward, likelihood: Likelihood, prior: Prior,
        names: Sequence[str]) -> Peak:
    """Levenberg-Marquardt from θ0 to a maximum of L; then the Laplace evidence there."""
    theta0 = np.asarray(theta0, dtype=float)
    cur = evaluate(theta0, forward, likelihood, prior)
    if cur is None:
        p = len(theta0)
        return Peak(theta0, -math.inf, -math.inf, -math.inf, np.zeros(p), np.zeros((p, p)), None, None, [], False, 0,
                    "起点上前推就走不下去（或似然、先验不是有限值）")
    lam, trials, converged, message = LAMBDA0, 0, False, ""
    while trials < MAX_ITER:
        trials += 1
        scale = np.diag(cur.A).copy()
        floor = np.finfo(float).eps * max(float(np.max(np.abs(scale), initial=0.0)), 1.0)
        M = cur.A + lam * np.diag(np.maximum(scale, floor))
        try:
            np.linalg.cholesky(M)
            step = np.linalg.solve(M, cur.grad)
        except np.linalg.LinAlgError:
            lam *= LAMBDA_STEP
            if lam > LAMBDA_MAX:
                message = "阻尼到顶仍解不出步子"
                break
            continue
        edge = before_start(cur, step, forward, likelihood, prior, names)
        if edge is not None:
            if edge[0] is not None and edge[0].value >= cur.value:
                cur, message = edge[0], edge[1]
                break
            lam *= LAMBDA_STEP
            if lam > LAMBDA_MAX:
                message = f"阻尼到顶，没有步子再能让 L 变大（|g| = {np.linalg.norm(cur.grad):.3g}）"
                break
            continue
        new = evaluate(cur.theta + step, forward, likelihood, prior)
        if new is None or not new.value > cur.value:
            lam *= LAMBDA_STEP
            if lam > LAMBDA_MAX:
                message = f"阻尼到顶，没有步子再能让 L 变大（|g| = {np.linalg.norm(cur.grad):.3g}）"
                break
            continue
        change = new.value - cur.value
        cur = new
        lam = max(lam / LAMBDA_STEP, np.finfo(float).eps)
        if change < OBJ_TOL and (np.linalg.norm(cur.grad) < GRAD_TOL or remaining(cur) < OBJ_TOL):
            converged = True
            break
    else:
        message = f"{MAX_ITER} 次试步用完（|g| = {np.linalg.norm(cur.grad):.3g}）"
    if message.startswith(PEAK_AT_WALK_START):
        pk = peak(cur, names, False, trials, message)
        return replace(pk, cov=None, log_evidence=None, unconstrained=[message])
    tight = getattr(forward, "final", None)
    if tight is not None:
        again = evaluate(cur.theta, tight, likelihood, prior)
        if again is None:
            message = (message + "；" if message else "") + "收紧一档的前推在峰上走不下去，证据用搜索那一档的"
        else:
            cur = again
    return peak(cur, names, converged, trials, message)


def before_start(cur: State, step: np.ndarray, forward, likelihood: Likelihood, prior: Prior, names: Sequence[str]
                 ) -> tuple[State | None, str] | None:
    """A trial that takes an onset time (a column named t[..]) before the walk's start: the state where the step
    first meets the start (None when that walk fails) and the stop message; None when the trial stays after the start
    (or the forward has no start)."""
    t0 = getattr(forward, "t0", None)
    if t0 is None:
        return None
    trial = cur.theta + step
    cols = [j for j, name in enumerate(names) if name.startswith("t[") and trial[j] < t0 and step[j] < 0]
    if not cols:
        return None
    a, j = min(((t0 - cur.theta[j]) / step[j], j) for j in cols)
    point = cur.theta + a * step
    point[j] = t0
    st = evaluate(point, forward, likelihood, prior)
    return st, (f"{PEAK_AT_WALK_START}：{names[j]} 走到起点 {t0:.6g} h，L 一路仍在变大"
                f"（起点上 {st.value:.6g}，前一点 {cur.value:.6g}），峰在边界上，不出 Laplace 证据" if st is not None else "")


def remaining(st: State) -> float:
    """½ gᵀA⁻¹g: what L would still gain on its quadratic model (inf when A is not positive definite)."""
    try:
        return 0.5 * float(st.grad @ np.linalg.solve(np.linalg.cholesky(st.A).T,
                                                     np.linalg.solve(np.linalg.cholesky(st.A), st.grad)))
    except np.linalg.LinAlgError:
        return math.inf


def peak(st: State, names: Sequence[str], converged: bool, trials: int, message: str) -> Peak:
    p = len(st.theta)
    w, U = np.linalg.eigh(st.A)
    tiny = p * np.finfo(float).eps * max(float(np.max(np.abs(w), initial=0.0)), np.finfo(float).tiny)
    loose = []
    for k in np.flatnonzero(w <= tiny).tolist():
        u = np.abs(U[:, k])
        loose.append("、".join(names[i] for i in np.flatnonzero(u >= 0.5 * u.max()).tolist())
                     + f"（该方向的精度 {w[k]:.3g}）")
    if loose:
        return Peak(st.theta, st.value, st.loglik, st.logprior, st.grad, st.A, None, None, loose, converged, trials,
                    (message + "；" if message else "") + "有方向所见和先验都没约束到，不出证据")
    logZ = st.value + 0.5 * p * math.log(2 * math.pi) - 0.5 * float(np.sum(np.log(w)))
    cov = (U / w) @ U.T
    return Peak(st.theta, st.value, st.loglik, st.logprior, st.grad, st.A, cov, logZ, [], converged, trials, message)


def combine(peaks: Sequence[Peak]) -> tuple[float | None, list[Peak], list[str]]:
    """Distinct peaks (best first) and their summed evidence; a distinct peak without evidence is named."""
    order = sorted((pk for pk in peaks if np.isfinite(pk.log_joint)), key=lambda pk: -pk.log_joint)
    distinct: list[Peak] = []
    for pk in order:
        if not any(float((pk.theta - q.theta) @ q.precision @ (pk.theta - q.theta)) < SAME_PEAK for q in distinct):
            distinct.append(pk)
    notes = [f"峰 {k}: {'、'.join(pk.unconstrained)}" for k, pk in enumerate(distinct) if pk.log_evidence is None]
    if not distinct or notes:
        return None, distinct, notes
    ev = np.array([pk.log_evidence for pk in distinct])
    top = float(ev.max())
    return top + math.log(float(np.sum(np.exp(ev - top)))), distinct, []


def laplace(starts: Sequence[np.ndarray], forward: Forward, likelihood: Likelihood, prior: Prior,
            names: Sequence[str]) -> tuple[float | None, list[Peak], list[str]]:
    """Fit from every start; return (log evidence of the hypothesis, its distinct peaks, problems)."""
    return combine([fit(np.asarray(s, dtype=float), forward, likelihood, prior, names) for s in starts])


def names_of(d: int, hypothesis: Hypothesis | None) -> list[str]:
    out = [f"v{k}" for k in range(d)]
    for name in (hypothesis.names if hypothesis is not None else ()):
        out += [f"t[{name}]", f"xi[{name}]"]
    return out
