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

The walk's start bounds the onset times: an onset before it cannot be walked (``walk``'s forward stops by name,
``ONSET_BEFORE_WALK_START``, instead of leaving it out).  The search puts the start where every disease's onset_lag_h
leaves at most the search tolerance of its mass earlier (``hypotheses``; 写法约定 t6b 7.1 「倒推搜索起点」).  An LM
trial that takes an onset time before the start is not walked; instead the point where the step meets the start is
walked once: if L there is no lower than at the current point, L rises all the way to the boundary, the fit moves
there and holds that onset time on the start (the column is fixed, the others go on); otherwise the trial counts as
failed (damping up).  A held time is let go again when L would rise by moving it back into the window by at least
OBJ_TOL on its own quadratic model (½ g²/A_tt).  Neither the fit nor the hypothesis stops on the boundary (7.1:
「不得停下报错，也不得丢弃该假设不出证据」): the evidence is the truncated boundary approximation (7.1 「或截断边界
近似」), the Laplace integral of the quadratic model at the constrained maximum taken over the allowed side only,
t_k ≥ start for the held columns h:
    log Z = L(θ_b) + (p/2) log 2π − ½ log det A + ½ gᵀa⁻¹g + log P(X ≥ 0),   X ~ N(a⁻¹g, a⁻¹),
g = ∂L/∂t_h at θ_b (≤ 0: L rises towards earlier times), a = A_hh − A_hf A_ff⁻¹ A_fh (what is left of the held
block once the free columns are integrated out).  One held column: ½ g²/a + log Φ(g/√a) = log(½ erfcx(−g/√(2a)));
two (a pair, both on the start): one dimension in closed form, the other by adaptive quadrature to TOL.  It is exact
when L is quadratic in θ; g = 0 gives half the Gaussian.  The peak names the onsets so held (``Peak.boundary``) and
says ``ONSET_BOUNDARY_HIT`` (onset_boundary_hit, with the onset's name) in its message.  (The other way 7.1 names, a
quadrature along ln Δt_lag, needs a fit of all the other unknowns at every node; not chosen.)

An onset that falls exactly on a finding's time is a kink of the course in t (the reading sees the state just before
the jump on one side and after it on the other): there the derivative in t is one-sided.  Starts avoid it; LM lands
on it with probability 0; nothing is done about it.

Several starts (numerical, against local maxima): each start is fitted; maxima closer than one
posterior standard deviation (Mahalanobis² < 1 under the better one's A) are one peak; the
evidences of distinct peaks add (log-sum-exp).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Mapping, Protocol, Sequence

import numpy as np
from scipy import integrate, special

from . import integrate_sens, walk_ckpt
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
TOL = 1e-4             # DESIGN §10 搜索停止容差 (hypotheses.TOL is this one; moved here unchanged): also the relative
                       # accuracy of the one quadrature in the boundary evidence
ONSET_BEFORE_WALK_START = "ONSET_BEFORE_WALK_START"   # the name a forward stops by on an onset before its start
ONSET_BOUNDARY_HIT = "onset_boundary_hit"   # the note on a peak whose onset time sits on the walk's start (7.1)
# Why ``evaluate`` turns a trial point down, counted on the forward's ``tally`` (a Counter) when it carries one (run8 2):
TALLY_STOPPED = "前推走不下去"
TALLY_JACOBIAN = "前推因 J 或灵敏度不是有限数走不下去"      # integrate_sens.JACOBIAN_NONFINITE / SENS_NONFINITE
TALLY_VALUE = "似然或先验不是有限值"
TALLY_SLOPES = "梯度、精度或灵敏度不是有限值"
NONFINITE = (TALLY_JACOBIAN, TALLY_SLOPES)   # the kinds a value-only check let through before run8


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
         dfdp=None, rtol: float = RTOL, atol=ATOL, linear: str = integrate_sens.LINEAR, final: bool = True,
         sens: bool = True, ckpt: bool | None = None, hold_until: float | None = None) -> Forward:
    """θ -> Course by integrate_sens: y0 = centre + basis v, onsets from the hypothesis.  ``forward.final``: the same
    walk one notch tighter, for the evidence step (``final=False``: none).  ``sens=False``: values only (Course.S has
    no columns; for spot checks, per-finding values, information), no ``final``.  ``forward.t0`` is the walk's start
    and ``forward.d`` the number of v columns; an onset before t0 stops the walk by name.  ``ckpt`` (default
    ``walk_ckpt.USE``): the forward's walks share their checkpoints before the first onset (``forward.cache``, None
    without); a walk of the same v takes up the last one on its way, the Course the same byte for byte.

    ``hold_until`` later than t0: the start is the pre-onset trajectory's start held back to t0 (写法约定 t6d 6.2 新子条,
    q6 第 2 条: 「一律令病前状态保持 P_pre(t) = P_pre(t_traj_start)」): y0 = centre + basis v stays as it is, without
    walking, until the first onset or ``hold_until``, whichever comes first, and the walk starts there; an onset in the
    held stretch jumps from rest (its t column starts from 0, ``integrate_sens.run(rest=True)``), and from it the
    walk goes on to the findings (「从 t_onset 处的 P_pre(t_traj_start) 向前积分至 t_obs」).  A finding at or before
    that time reads y0.  ``inputs0`` are then the inputs held there and ``changes`` those from ``hold_until`` on."""
    basis = np.asarray(basis, dtype=float).reshape(c.n, -1)
    d = basis.shape[1]
    times = tuple(float(t) for t in times)
    cache = walk_ckpt.Cache() if (walk_ckpt.USE if ckpt is None else ckpt) else None

    held = hold_until is not None and hold_until > t0

    def forward(theta: np.ndarray) -> Course:
        onsets = hypothesis.onsets(theta[d:]) if hypothesis is not None else ()
        early = [f"{ONSET_BEFORE_WALK_START}: 起病时刻 {on.t:.10g} h 早于走的起点 {t0:.10g} h" for on in onsets if on.t < t0]
        if held and not early:
            return held_forward(theta, onsets)
        r = None if early else integrate_sens.run(
            c, centre + basis @ theta[:d], present, t0, max(times), inputs0=inputs0, changes=changes, onsets=onsets,
            S0=basis, dfdp=dfdp, t_out=times, rtol=rtol, atol=atol, linear=linear, sens=sens, ckpt=cache)
        width = len(theta) if sens else 0
        if early or r.stopped or len(r.t) != len(times):
            return Course(np.zeros((len(times), c.n)), np.zeros((len(times), c.n, width)),
                          np.zeros((len(times), c.n), dtype=bool), early or r.stopped or ["(没走到最后一个所见的时刻)"])
        return Course(np.nan_to_num(r.y), r.S, r.present, [])

    def held_forward(theta: np.ndarray, onsets) -> Course:
        """The held start (``hold_until``): y0 until the first onset or hold_until, the walk from there."""
        begin = min([float(hold_until)] + [on.t for on in onsets])
        y0 = centre + basis @ theta[:d]
        width = len(theta) if sens else 0
        keep = np.asarray(present, dtype=bool)
        S0 = np.zeros((c.n, width))
        if sens:
            S0[:, :d] = basis
        S0[~keep] = 0.0
        n_held = sum(1 for t in times if t <= begin)
        later = times[n_held:]
        r = None
        if later:
            r = integrate_sens.run(
                c, y0, present, begin, max(later), inputs0=inputs0, changes=changes, onsets=onsets, S0=basis, dfdp=dfdp,
                t_out=later, rtol=rtol, atol=atol, linear=linear, sens=sens,
                ckpt=cache if begin == hold_until else None, rest=True)
            if r.stopped or len(r.t) != len(later):
                return Course(np.zeros((len(times), c.n)), np.zeros((len(times), c.n, width)),
                              np.zeros((len(times), c.n), dtype=bool), r.stopped or ["(没走到最后一个所见的时刻)"])
        ys = np.zeros((len(times), c.n))
        S = np.zeros((len(times), c.n, width))
        pr = np.zeros((len(times), c.n), dtype=bool)
        ys[:n_held], S[:n_held], pr[:n_held] = np.where(keep, y0, 0.0), S0, keep
        if r is not None:
            ys[n_held:], S[n_held:], pr[n_held:] = np.nan_to_num(r.y), r.S, r.present
        return Course(ys, S, pr, [])
    forward.t0, forward.d, forward.cache = float(t0), d, cache
    if final and sens:
        forward.final = walk(c, centre, basis, present, t0, times, hypothesis, inputs0, changes, dfdp,
                             rtol * EVIDENCE_TIGHTEN, np.asarray(atol, dtype=float) * EVIDENCE_TIGHTEN, linear,
                             final=False, ckpt=ckpt, hold_until=hold_until)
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
    boundary: tuple[str, ...] = ()   # onsets whose time is held on the walk's start (onset_boundary_hit)


def tally(forward, what: str) -> None:
    counter = getattr(forward, "tally", None)
    if counter is not None:
        counter[what] += 1


def stopped_by_jacobian(stopped) -> bool:
    return any(integrate_sens.JACOBIAN_NONFINITE in str(getattr(p, "message", p))
               or integrate_sens.SENS_NONFINITE in str(getattr(p, "message", p)) for p in stopped)


def evaluate(theta: np.ndarray, forward: Forward, likelihood: Likelihood, prior: Prior) -> State | None:
    """The state at θ, or None when the trial point is turned down (counted by why on ``forward.tally``): the walk
    stops, L is not finite, or the slopes are not (run8 2: before, only L was checked, and a state with a finite L
    but a non-finite gradient or precision was accepted; its peak's log Z then came out nan)."""
    course = forward(theta)
    if course.stopped:
        tally(forward, TALLY_JACOBIAN if stopped_by_jacobian(course.stopped) else TALLY_STOPPED)
        return None
    rd = likelihood(course.ys, course.present)
    lp, gp, Ip = prior(theta)
    if not (np.isfinite(rd.logp) and np.isfinite(lp)):
        tally(forward, TALLY_VALUE)
        return None
    p = len(theta)
    g, A = np.array(gp, dtype=float), np.array(Ip, dtype=float).reshape(p, p)
    for k in range(len(course.ys)):
        St = course.S[k]
        g += St.T @ rd.grad[k]
        RS = np.asarray(rd.info[k]).reshape(-1, St.shape[0]) @ St
        A += RS.T @ RS
    # S, and the reading's own slopes (with no unknowns g and A are empty, and those slopes still feed the deficit)
    if not (np.all(np.isfinite(g)) and np.all(np.isfinite(A)) and np.all(np.isfinite(course.S))
            and np.all(np.isfinite(rd.grad)) and all(np.all(np.isfinite(np.asarray(R))) for R in rd.info)):
        tally(forward, TALLY_SLOPES)
        return None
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
    held: list[int] = []                 # t[..] columns held on the walk's start
    while trials < MAX_ITER:
        trials += 1
        free = [j for j in range(len(cur.theta)) if j not in held]
        scale = np.diag(cur.A)[free].copy()
        floor = np.finfo(float).eps * max(float(np.max(np.abs(scale), initial=0.0)), 1.0)
        M = cur.A[np.ix_(free, free)] + lam * np.diag(np.maximum(scale, floor))
        try:
            np.linalg.cholesky(M)
            step = np.zeros(len(cur.theta))
            step[free] = np.linalg.solve(M, cur.grad[free])
        except np.linalg.LinAlgError:
            lam *= LAMBDA_STEP
            if lam > LAMBDA_MAX:
                message = "阻尼到顶仍解不出步子"
                break
            continue
        edge = before_start(cur, step, forward, likelihood, prior, names)
        if edge is not None:
            if edge[0] is not None and edge[0].value >= cur.value:
                cur = edge[0]
                held.append(edge[1])
                continue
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
        free = [j for j in range(len(cur.theta)) if j not in held]
        if change < OBJ_TOL and (np.linalg.norm(cur.grad[free]) < GRAD_TOL or remaining(cur, free) < OBJ_TOL):
            back = [j for j in held if cur.grad[j] > 0 and cur.grad[j] ** 2 >= 2 * OBJ_TOL * cur.A[j, j]]
            if back:                     # L rises back into the window: the start no longer holds these
                held = [j for j in held if j not in back]
                continue
            converged = True
            break
    else:
        message = f"{MAX_ITER} 次试步用完（|g| = {np.linalg.norm(cur.grad):.3g}）"
    tight = getattr(forward, "final", None)
    if tight is not None:
        again = evaluate(cur.theta, tight, likelihood, prior)
        if again is None:
            message = (message + "；" if message else "") + "收紧一档的前推在峰上走不下去，证据用搜索那一档的"
        else:
            cur = again
    return peak(cur, names, converged, trials, message, held)


def before_start(cur: State, step: np.ndarray, forward, likelihood: Likelihood, prior: Prior, names: Sequence[str]
                 ) -> tuple[State | None, int] | None:
    """A trial that takes an onset time (a column named t[..]) before the walk's start: the state where the step
    first meets the start (None when that walk fails) and that column; None when the trial stays after the start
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
    return evaluate(point, forward, likelihood, prior), j


def remaining(st: State, free: Sequence[int] | None = None) -> float:
    """½ gᵀA⁻¹g over the free columns: what L would still gain on its quadratic model (inf when A is not positive
    definite there)."""
    free = list(range(len(st.theta))) if free is None else list(free)
    g, A = st.grad[free], st.A[np.ix_(free, free)]
    try:
        Lc = np.linalg.cholesky(A)
        return 0.5 * float(g @ np.linalg.solve(Lc.T, np.linalg.solve(Lc, g)))
    except np.linalg.LinAlgError:
        return math.inf


def log_erfcx(x: float) -> float:
    """ln erfcx(x).  As written, math.log(erfcx(x)), where erfcx(x) is a float; where it is past the floats (x below
    about −26.6, where erfcx(x) ≈ 2 e^(x²)) the same number as x² + ln 2 + ln Φ(−√2 x) (erfc(x) = 2 Φ(−√2 x)),
    instead of ln(inf) = +inf (run9 12-15: a held onset's truncated boundary term came out +inf there)."""
    v = float(special.erfcx(x))
    if math.isfinite(v):
        return math.log(v)
    return x * x + math.log(2.0) + float(special.log_ndtr(-math.sqrt(2.0) * x))


def truncated(g: np.ndarray, a: np.ndarray) -> float | None:
    """log ∫_{s ≥ 0} exp(gᵀs − ½ sᵀ a s) ds − log ∫ exp(−½ sᵀ a s) ds, for one or two dimensions (None for more,
    or when a is not positive definite): what the truncated boundary approximation adds to the Laplace evidence."""
    m = len(g)
    if m == 0:
        return 0.0
    if m > 2 or np.any(np.linalg.eigvalsh(a) <= 0):
        return None
    if m == 1:
        x = -g[0] / math.sqrt(2.0 * a[0, 0])
        v = float(special.erfcx(x))
        if math.isfinite(v):
            return math.log(0.5 * v)
        return x * x + float(special.log_ndtr(-math.sqrt(2.0) * x))     # ln(½ erfcx(x)) where erfcx(x) is past the floats
    # s2 in closed form given s1, then s1 by quadrature; h(s1) = log of the integrand (½ log(π / 2a22) left out)
    a11, a12, a22 = float(a[0, 0]), float(a[0, 1]), float(a[1, 1])

    def h(s1: float) -> float:
        return g[0] * s1 - 0.5 * a11 * s1 ** 2 + log_erfcx(-(g[1] - a12 * s1) / math.sqrt(2.0 * a22))
    marg = a11 - a12 ** 2 / a22          # where s1 would peak with s2 free on both sides
    top = max(h(0.0), h(max(0.0, (g[0] - a12 * g[1] / a22) / marg)))
    inner, _ = integrate.quad(lambda s1: math.exp(h(s1) - top), 0.0, math.inf, epsabs=0.0, epsrel=TOL)
    if not inner > 0:
        return None
    log_half = top + math.log(inner) + 0.5 * math.log(math.pi / (2.0 * a22))
    return log_half - (math.log(2.0 * math.pi) - 0.5 * float(np.linalg.slogdet(a)[1]))


def peak(st: State, names: Sequence[str], converged: bool, trials: int, message: str,
         held: Sequence[int] = ()) -> Peak:
    """The Laplace evidence at st; with ``held`` columns (onset times on the walk's start) the truncated boundary
    approximation (module text) and an ONSET_BOUNDARY_HIT note naming each such onset."""
    p = len(st.theta)
    held = sorted(held)
    boundary = tuple(names[j][2:-1] for j in held)
    if held:
        message = (message + "；" if message else "") + "；".join(
            f"{ONSET_BOUNDARY_HIT}：{names[j][2:-1]} 的起病时刻停在走的起点 {st.theta[j]:.6g} h（L 往更早一路变大），"
            "证据按截断边界近似（约定 7.1）" for j in held)
    w, U = np.linalg.eigh(st.A)
    tiny = p * np.finfo(float).eps * max(float(np.max(np.abs(w), initial=0.0)), np.finfo(float).tiny)
    loose = []
    for k in np.flatnonzero(w <= tiny).tolist():
        u = np.abs(U[:, k])
        loose.append("、".join(names[i] for i in np.flatnonzero(u >= 0.5 * u.max()).tolist())
                     + f"（该方向的精度 {w[k]:.3g}）")
    if loose:
        return Peak(st.theta, st.value, st.loglik, st.logprior, st.grad, st.A, None, None, loose, converged, trials,
                    (message + "；" if message else "") + "有方向所见和先验都没约束到，不出证据", boundary)
    logZ = st.value + 0.5 * p * math.log(2 * math.pi) - 0.5 * float(np.sum(np.log(w)))
    cov = (U / w) @ U.T
    if held:
        free = [j for j in range(p) if j not in held]
        Ahh, Ahf, Aff = st.A[np.ix_(held, held)], st.A[np.ix_(held, free)], st.A[np.ix_(free, free)]
        a = Ahh - Ahf @ np.linalg.solve(Aff, Ahf.T) if free else Ahh
        more = truncated(st.grad[held], 0.5 * (a + a.T))
        if more is None:
            return Peak(st.theta, st.value, st.loglik, st.logprior, st.grad, st.A, cov, None,
                        [f"{len(held)} 个起病时刻同时停在起点上，截断积分这一版只做一、两维"], converged, trials,
                        message, boundary)
        logZ += more
    return Peak(st.theta, st.value, st.loglik, st.logprior, st.grad, st.A, cov, logZ, [], converged, trials, message,
                boundary)


def combine(peaks: Sequence[Peak]) -> tuple[float | None, list[Peak], list[str]]:
    """Distinct peaks (best first) and their summed evidence; a distinct peak without evidence is named."""
    order = sorted((pk for pk in peaks if np.isfinite(pk.log_joint)), key=lambda pk: -pk.log_joint)
    distinct: list[Peak] = []
    for pk in order:
        if not any(float((pk.theta - q.theta) @ q.precision @ (pk.theta - q.theta)) < SAME_PEAK for q in distinct):
            distinct.append(pk)
    notes = [f"峰 {k}: {'、'.join(pk.unconstrained)}" for k, pk in enumerate(distinct) if pk.log_evidence is None]
    notes += [f"峰 {k}: 证据算出来不是有限数（{pk.log_evidence!r}）" for k, pk in enumerate(distinct)
              if pk.log_evidence is not None and not np.isfinite(pk.log_evidence)]   # run8 2: not summed as if absent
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
