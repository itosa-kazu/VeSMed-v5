"""Which hypotheses to fit, in what order, and when to stop (DESIGN §6, "搜索怎么不靠档位压住").

A hypothesis is a tuple of disease ids (``()`` = background only, no acute disease; ``(a,)`` one disease;
``(a, b)`` two at once, ``(a, a)`` the same disease twice).  Its evidence is laplace's
log p(findings | H) = log ∫ p(findings | v, events) p(v) p(events | person) dv d(events); the onset priors carry
how common each disease is, so a pair costs the product of both by itself (§6 step 4); no rule is added here.

Pass 1 (cheap, every single and the background): v held at the group's mean v̄, Laplace over the events only
(2 unknowns per disease) → an approximate evidence log p(findings | H, v̄).

Pairs, without any walk: each pair's evidence is bounded by  log p_sat + log m_H  (the findings can at best be fitted
perfectly, log p_sat ≈ loglik + D at a pass-1 fit, D = ½ Σ_t g_tᵀ (R_tᵀR_t)⁺ g_t what the likelihood's own quadratic
model could still gain by moving the state freely; m_H the prior probability that the onsets fall in the window, from
the hypothesis builder, 0 = not known = no pruning).  A pair whose bound matters is refined by superposition at v̄:
course ≈ course_∅ + (course_A − course_∅,A) + (course_B − course_∅,B) around the pass-1 maxima, with their sensitivities
(exact for linear systems), then Laplace over the 4 event unknowns → an approximate evidence, again without a walk.
course_∅,X is the background alone walked from the start X was walked from (pass 1 walks it once, at v̄), so X's
difference is 0 before X's onset; course_∅ is the background from the pair's own start (its earliest member's).
The sum is linear, so it can leave the domain a cell's own category states (约定 1.2: ≥ 0, or 0 to 1, for a linear
cell; the walk itself never does, ``background.outside``): such a value is taken back onto that edge (its
sensitivity there is 0, the clamp's own), only for the estimate; which cells and how far are kept in
``Record.clamped``.  A pair whose superposition still gives no finite estimate is fitted in full after the stop
(below), not ranked.

Pass 2: the hypothesis with the largest outstanding estimate (approximate evidence + the largest
full − approximate offset seen so far; or a pair's bound) is refined: a bound becomes a superposition estimate, an
estimate becomes a full Laplace over (v, events) from several starts.  Stop when the outstanding estimates add up to
less than ``tol`` of the total (DESIGN §10: the probability mass left unexamined).  A hypothesis no pass could rank
(pass 1 had no finite peak, or an unbounded direction) is fitted in full regardless: before the loop those pass 1
left so, after the stop the pairs whose superposition gave no finite estimate or could not be made (a member's pass 1
left no estimate) (``Search.late``; they are not ranked,
so they come after the ones the estimates put in the band), each set handed out at once (``runner``); one that still
gets no evidence is kept with its reason and named in ``Search.unassessed`` (its mass is unknown, never 0).  An onset time that the
fit pushes onto the walk's start does not make a hypothesis unassessed (约定 7.1): the fit holds it there and gives the
truncated boundary evidence (``laplace``); the record names it (``Record.boundary``, onset_boundary_hit in ``why``).

Several starts (numerical, DESIGN §10 "多起点个数"): starts are fitted in order until one leaves the combined
evidence and the number of distinct peaks unchanged (within ``tol`` of the mass); a start whose walk fails does not
count as confirming.  Instances of the same disease are exchangeable: each peak's mirror image (instances swapped)
is the same mass at another point and is added (laplace.combine merges it when it is the same peak).
"""
from __future__ import annotations

import collections
import itertools
import math
import time
from dataclasses import dataclass, field, replace
from typing import Callable, Mapping, Protocol, Sequence

import numpy as np

from . import laplace
from .laplace import Course, Peak

TOL = laplace.TOL   # DESIGN §10 搜索停止容差: probability mass allowed to stay unexamined (also the multi-start test)

Key = tuple[str, ...]


# ------------------------------------------------------------------ what the caller gives ---

@dataclass
class Candidate:
    key: Key
    hypothesis: laplace.Hypothesis | None          # None for the background only
    starts: tuple[np.ndarray, ...] = ()            # event vectors (t_0, ξ_0, t_1, ξ_1, ...), numerical seeds
    log_mass: float = 0.0                          # log P(onsets fall where the findings can see them) ≤ 0; 0 = unknown
    catchall: bool = False                         # is_unlisted_catchall among its diseases (7.3)
    problems: list[str] = field(default_factory=list)   # why it cannot be fitted at all (by name)
    notes: list[str] = field(default_factory=list)      # how it was built (e.g. the walk's start), into Record.why


class Problem(Protocol):
    """One case: the findings, the person's prior over v, and how to walk a hypothesis."""
    d: int                                         # number of v directions
    v_mean: np.ndarray                             # v̄, the group's mean in v
    v_prior: laplace.Prior
    v_starts: Sequence[np.ndarray]                 # further v starts for pass 2 (group sample people)
    likelihood: laplace.Likelihood

    def forward(self, hypothesis: laplace.Hypothesis | None, v_fixed: np.ndarray | None) -> laplace.Forward: ...
    # v_fixed given: θ = events only (v held there); None: θ = (v, events)

    def candidate(self, key: Key) -> Candidate: ...


# ------------------------------------------------------------------ what comes back ---

@dataclass
class Record:
    key: Key
    catchall: bool
    log_mass: float
    level: str = "approx"                  # bound | approx | full | failed
    approx: float | None = None            # approximate log evidence at v̄ (pass 1 or superposition)
    approx_how: str = ""
    approx_peaks: list[Peak] = field(default_factory=list)
    courses: list[Course] = field(default_factory=list)    # at each distinct approx peak (pass 1 only), v̄
    start_t: float | None = None           # where pass 1 walked from (None: not known)
    start_course: Course | None = None     # pass 1: the background alone from that start at v̄ (None: the problem's own
                                           # start, i.e. the background record's course)
    loglik: float | None = None            # at the best approx peak
    deficit: float | None = None           # D there (nats the quadratic model could still gain)
    bound: float | None = None
    clamped: dict[str, float] = field(default_factory=dict)   # superposition: cell -> how far its summed value left
                                           # the cell's own domain (largest seen in the fit), taken back to the edge
    log_evidence: float | None = None      # full Laplace (pass 2)
    peaks: list[Peak] = field(default_factory=list)
    walks: dict[str, int] = field(default_factory=dict)
    seconds: dict[str, float] = field(default_factory=dict)
    why: list[str] = field(default_factory=list)            # per pass: why it stopped, problems by name
    rejected: dict[str, dict[str, int]] = field(default_factory=dict)   # per pass: trial points laplace.evaluate turned
                                           # down, by why (laplace.TALLY_*; run8 2)

    @property
    def nonfinite(self) -> int:
        """Trial points turned down because a walk's J or S, or the slopes at them, were not finite (run8 1, 2)."""
        return sum(n for counts in self.rejected.values() for what, n in counts.items() if what in laplace.NONFINITE)

    @property
    def total_walks(self) -> int:
        return sum(self.walks.values())

    @property
    def boundary(self) -> list[str]:
        """onset_boundary_hit (约定 7.1): the onsets whose time sits on the walk's start at a peak of the latest pass
        (its evidence is the truncated boundary approximation; laplace module text)."""
        return sorted({name for pk in (self.peaks or self.approx_peaks) for name in pk.boundary})


@dataclass
class Search:
    records: dict[Key, Record]
    order: list[Key]                       # refined in this order (pass 2)
    omitted: float                         # outstanding estimated mass / total at the stop
    unassessed: list[Key]                  # no evidence and no estimate: mass unknown
    stop: str
    log_sat: float | None
    offset: float | None                   # largest full − approx seen
    tol: float
    walks: int = 0
    seconds: float = 0.0
    late: list[Key] = field(default_factory=list)   # pairs with no finite superposition, fitted in full after the stop

    def full(self) -> dict[Key, float]:
        return {k: r.log_evidence for k, r in self.records.items() if r.level == "full"}


# ------------------------------------------------------------------ pieces ---

class Counted:
    """A forward that counts its walks.  What laplace.fit reads off a forward is passed on: ``t0`` and ``d`` (the
    walk's start, for the stop at the start) and ``final`` (the walk one notch tighter for the evidence step, counted
    with this one).  Without them the fit inside the search never saw the start and never took the tighter walk.
    ``tally``: the trial points laplace.evaluate turned down on this forward (and its ``final``), by why."""
    def __init__(self, f: laplace.Forward, owner: "Counted | None" = None):
        self.f, self.n, self.owner = f, 0, owner
        self.tally = owner.tally if owner is not None else collections.Counter()   # laplace.evaluate's turn-downs
        for name in ("t0", "d"):
            if hasattr(f, name):
                setattr(self, name, getattr(f, name))
        if getattr(f, "final", None) is not None:
            self.final = Counted(f.final, self)

    def __call__(self, theta: np.ndarray) -> Course:
        (self.owner or self).n += 1
        return self.f(theta)


def no_prior(theta: np.ndarray):
    return 0.0, np.zeros(0), np.zeros((0, 0))


def deficit(reading: laplace.Reading) -> float:
    """½ Σ_t g_tᵀ (R_tᵀR_t)⁺ g_t: what the likelihood's quadratic model could still gain with the state free."""
    total = 0.0
    for g, R in zip(reading.grad, reading.info):
        R = np.asarray(R, dtype=float).reshape(-1, len(g))
        if R.shape[0] == 0:
            continue
        x = np.linalg.lstsq(R.T, g, rcond=None)[0]
        total += 0.5 * float(x @ x)
    return total


def exchangeable(key: Key) -> list[tuple[int, ...]]:
    """Permutations of the instances that swap only instances of the same disease (identity excluded)."""
    groups: dict[str, list[int]] = {}
    for k, did in enumerate(key):
        groups.setdefault(did, []).append(k)
    per = [[(g, p) for p in itertools.permutations(g)] for g in groups.values()]
    out = []
    for choice in itertools.product(*per):
        perm = list(range(len(key)))
        for g, p in choice:
            for a, b in zip(g, p):
                perm[a] = b
        if perm != list(range(len(key))):
            out.append(tuple(perm))
    return out


def mirror(pk: Peak, perm: Sequence[int], d: int) -> Peak:
    """The same peak with the instances permuted (columns v.. unchanged, (t, ξ) pairs moved)."""
    cols = list(range(d)) + [d + 2 * perm[k] + j for k in range(len(perm)) for j in (0, 1)]
    P = pk.precision[np.ix_(cols, cols)]
    cov = None if pk.cov is None else pk.cov[np.ix_(cols, cols)]
    return replace(pk, theta=pk.theta[cols], precision=P, cov=cov, grad=pk.grad[cols])


def same_mass(a: float | None, b: float | None, tol: float) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) < math.log1p(tol)


def multistart(starts: Sequence[np.ndarray], forward, likelihood, prior, names, d: int, key: Key, tol: float
               ) -> tuple[float | None, list[Peak], list[str], int, str]:
    """Fit the starts in order until one changes nothing; (log evidence, distinct peaks, notes, starts used, why)."""
    perms = exchangeable(key)
    peaks: list[Peak] = []
    last: tuple[float | None, int] | None = None
    used, why, trace = 0, "", []
    z, distinct, notes = None, [], []
    for s in starts:
        used += 1
        s = np.asarray(s, dtype=float)
        if len(s) == 0:
            st = laplace.evaluate(s, forward, likelihood, prior)
            pk = (laplace.peak(st, names, True, 1, "") if st is not None else
                  Peak(s, -math.inf, -math.inf, -math.inf, s, np.zeros((0, 0)), None, None, [], False, 1,
                       "前推走不下去（或似然、先验不是有限值）"))
        else:
            pk = laplace.fit(s, forward, likelihood, prior, names)
        peaks.append(pk)
        trace.append(f"起点 {used}：{'收敛' if pk.converged else '未收敛'}，{pk.iterations} 次试步"
                     + (f"，{pk.message}" if pk.message else ""))
        if not np.isfinite(pk.log_joint):
            continue
        use = usable(peaks)
        z, distinct, notes = laplace.combine(use + [mirror(q, p, d) for q in use for p in perms])
        now = (z, len(distinct))
        if last is not None and now[1] == last[1] and same_mass(now[0], last[0], tol):
            why = f"第 {used} 个起点没让证据和峰数变"
            break
        last = now
        if len(s) == 0:
            why = "没有未知数，算一次即是"
            break
    else:
        why = f"起点用完（{used} 个）" if last is not None else f"{used} 个起点都没有有限的峰"
    if peaks and not any(pk.converged for pk in peaks if np.isfinite(pk.log_joint)) and distinct:
        why += "；没有一个起点收敛，证据取自未收敛的点"
    return z, distinct, notes, used, why + "（" + "；".join(trace) + "）"


def usable(peaks: Sequence[Peak]) -> list[Peak]:
    """Converged finite peaks; only when none converged, the finite ones (said so in the record).  A fit stopped by
    its trial cap is not a stationary point: its Laplace mass would be counted next to the peak it was heading to."""
    finite = [pk for pk in peaks if np.isfinite(pk.log_joint)]
    return [pk for pk in finite if pk.converged] or finite


def nonfinite_note(tally: Mapping[str, int]) -> str:
    """The pass's trial points turned down for non-finite numbers (run8 1, 2), said in its why when there are any."""
    got = [f"{what} {tally[what]} 个" for what in laplace.NONFINITE if tally.get(what)]
    return "；试点因不是有限数被拒：" + "，".join(got) if got else ""


def peak_notes(peaks: Sequence[Peak]) -> list[str]:
    return [f"峰 {k}：{'收敛' if pk.converged else '未收敛'}，{pk.iterations} 次试步" + (f"，{pk.message}" if pk.message else "")
            for k, pk in enumerate(peaks)]


def look(forward, likelihood, theta) -> tuple[Course, laplace.Reading | None]:
    course = forward(theta)
    if course.stopped:
        return course, None
    return course, likelihood(course.ys, course.present)


# ------------------------------------------------------------------ the passes ---

def first_pass(problem: Problem, cand: Candidate, tol: float) -> Record:
    r = Record(cand.key, cand.catchall, cand.log_mass, approx_how="第一遍", why=list(cand.notes))
    if cand.problems:
        r.level = "failed"
        r.why.append("建不起来：" + "；".join(cand.problems))
        return r
    t0 = time.perf_counter()
    fwd = Counted(problem.forward(cand.hypothesis, np.asarray(problem.v_mean, dtype=float)))
    prior = laplace.joint(no_prior, 0, cand.hypothesis)
    names = laplace.names_of(0, cand.hypothesis)
    starts = cand.starts if cand.key else (np.zeros(0),)
    z, distinct, notes, used, why = multistart(starts, fwd, problem.likelihood, prior, names, 0, cand.key, tol)
    r.approx_peaks = distinct
    r.rejected["第一遍"] = dict(fwd.tally)
    r.why.append(f"第一遍：{why}" + ("；" + "；".join(notes) if notes else "") + nonfinite_note(fwd.tally))
    for pk in distinct:
        course, reading = look(fwd, problem.likelihood, pk.theta)
        r.courses.append(course)
        if reading is not None and r.loglik is None:
            r.loglik, r.deficit = float(reading.logp), deficit(reading)
    r.approx = z if (z is not None and distinct) else None
    r.walks["第一遍"] = fwd.n
    r.start_t = getattr(fwd, "t0", None)
    own = getattr(problem, "forward_background", None)
    bg = own(cand.hypothesis, np.asarray(problem.v_mean, dtype=float)) if (own is not None and cand.key) else None
    if bg is not None:          # the background alone from this start, for the pairs' superposition
        r.start_course = bg(np.zeros(0))
        r.walks["同起点背景"] = 1
    r.seconds["第一遍"] = time.perf_counter() - t0
    return r


def superpose(base: Course, parts: Sequence[tuple[Course, np.ndarray]],
              owns: Sequence[Course | None] | None = None,
              bounds: tuple[np.ndarray, np.ndarray] | None = None,
              over: dict[int, float] | None = None) -> laplace.Forward:
    """events -> course_∅ + Σ (course_X − course_∅,X + S_X (e_X − e_X*)): the pair's walk without walking.  ``base``
    is the background from the pair's start; ``owns[k]`` the background from the start part k was walked from (None
    or not given: base's start), so each difference is 0 before its own onset.  ``bounds`` (lo, hi) per cell: the
    domain each cell's own category states; a present value outside is taken back onto the edge and its sensitivity
    set to 0 (what the clamp gives), and ``over[cell]`` keeps the largest distance it was outside."""
    def forward(e: np.ndarray) -> Course:
        ys, present, S, off = base.ys.copy(), base.present.copy(), [], 0
        for j, (course, star) in enumerate(parts):
            own = base if owns is None or owns[j] is None else owns[j]
            k = len(star)
            ys += course.ys - own.ys + np.einsum("tnp,p->tn", course.S, e[off:off + k] - star)
            present |= course.present
            S.append(course.S)
            off += k
        S = np.concatenate(S, axis=2)
        if bounds is not None:
            lo, hi = bounds
            below, above = present & (ys < lo), present & (ys > hi)
            if below.any() or above.any():
                dist = np.where(below, lo - ys, 0.0) + np.where(above, ys - hi, 0.0)
                if over is not None:
                    for i in np.flatnonzero((below | above).any(axis=0)).tolist():
                        over[i] = max(over.get(i, 0.0), float(dist[:, i].max()))
                ys = np.where(below, lo, np.where(above, hi, ys))
                S = np.where((below | above)[:, :, None], 0.0, S)
        return Course(ys, S, present, [])
    return forward


def image(s: np.ndarray, perm: Sequence[int]) -> np.ndarray:
    """Event vector with the instances permuted."""
    return s[[2 * perm[k] + j for k in range(len(perm)) for j in (0, 1)]]


def order_starts(starts: Sequence[np.ndarray], key: Key, precisions: Sequence[np.ndarray | None] = ()) -> list[np.ndarray]:
    """Repeats and mirror images dropped; a start that is its own mirror (two instances of one disease at one point:
    exactly, or within laplace.SAME_PEAK under the precision given with it) keeps a symmetric fit on the diagonal,
    so those go last."""
    perms = exchangeable(key)
    out: list[tuple[np.ndarray, bool]] = []
    for k, s in enumerate(starts):
        s = np.asarray(s, dtype=float)
        if any(np.array_equal(s, o) or any(np.array_equal(image(s, p), o) for p in perms) for o, _ in out):
            continue
        P = precisions[k] if k < len(precisions) else None
        own = [image(s, p) - s for p in perms]
        out.append((s, any(not np.any(x) or (P is not None and float(x @ P @ x) < laplace.SAME_PEAK) for x in own)))
    return [s for s, y in out if not y] + [s for s, y in out if y]


def pair_starts(members: Sequence[Record], raw: Sequence[np.ndarray], key: Key) -> list[np.ndarray]:
    """Combinations of the members' approx maxima, then the raw starts (``order_starts``)."""
    combos = [np.concatenate(c) for c in itertools.product(*[[pk.theta for pk in m.approx_peaks] for m in members])]
    return order_starts(combos + [np.asarray(x, dtype=float) for x in raw], key)


def superposition(problem: Problem, cand: Candidate, r: Record, base: Record, members: Sequence[Record],
                  tol: float) -> None:
    t0 = time.perf_counter()
    parts_for = [list(zip(m.courses, [pk.theta for pk in m.approx_peaks])) for m in members]
    owns = [m.start_course for m in members]
    # the pair walks from its earliest member's start (WalkProblem.start_for): its background is that member's own
    first = min(range(len(members)), key=lambda k: (math.inf if members[k].start_t is None else members[k].start_t, k))
    pair_base = base.courses[0] if owns[first] is None else owns[first]
    bounds = getattr(problem, "bounds", None)      # (lo, hi) per cell: each cell's own stated domain
    over: dict[int, float] = {}
    starts, fwds = [], []
    tally = collections.Counter()   # laplace.evaluate's turn-downs over every expansion point's fit
    for combo in itertools.product(*parts_for):
        if any(c.stopped for c, _ in combo) or any(o is not None and o.stopped for o in owns):
            continue
        star = np.concatenate([s for _, s in combo])
        f = superpose(pair_base, combo, owns, bounds, over)
        f.tally = tally
        fwds.append((star, f))
    prior = laplace.joint(no_prior, 0, cand.hypothesis)
    names = laplace.names_of(0, cand.hypothesis)
    perms = exchangeable(cand.key)
    peaks = []
    for star, f in fwds:            # each expansion point is its own linear model; its maximum is one start
        z, distinct, notes, used, why = multistart([star], f, problem.likelihood, prior, names, 0, cand.key, tol)
        peaks += distinct
    z, distinct, notes = laplace.combine(peaks + [mirror(q, p, 0) for q in peaks for p in perms]) if peaks else (None, [], [])
    r.approx, r.approx_peaks, r.approx_how = z, distinct, "叠加"
    r.rejected["叠加"] = dict(tally)
    r.level = "approx"
    cells = getattr(problem, "cell_names", None)
    r.clamped = {(cells[i] if cells is not None else str(i)): x for i, x in sorted(over.items())}
    r.why.append(f"叠加：{len(fwds)} 个展开点" + ("；" + "；".join(notes) if notes else "")
                 + ("；叠出来出了格自己的定义域、取回边上：" + "，".join(f"{k} 最多越 {x:.3g}" for k, x in r.clamped.items())
                    if r.clamped else "")
                 + ("" if z is not None else "；没有有限的近似证据") + nonfinite_note(tally))
    r.walks["叠加"] = 0
    r.seconds["叠加"] = time.perf_counter() - t0


def second_pass(problem: Problem, cand: Candidate, r: Record, tol: float,
                event_starts: Sequence[np.ndarray] | None = None) -> None:
    t0 = time.perf_counter()
    fwd = Counted(problem.forward(cand.hypothesis, None))
    prior = laplace.joint(problem.v_prior, problem.d, cand.hypothesis)
    names = laplace.names_of(problem.d, cand.hypothesis)
    raw = cand.starts if event_starts is None else event_starts
    events = order_starts([pk.theta for pk in r.approx_peaks] + [np.asarray(s, dtype=float) for s in raw], cand.key,
                          [pk.precision for pk in r.approx_peaks])
    if not cand.key:
        events = [np.zeros(0)]
    vs = [np.asarray(problem.v_mean, dtype=float)] + [np.asarray(v, dtype=float) for v in problem.v_starts]
    starts = [np.r_[vs[0], e] for e in events] + [np.r_[v, events[0]] for v in vs[1:]] if events else []
    z, distinct, notes, used, why = multistart(starts, fwd, problem.likelihood, prior, names, problem.d, cand.key, tol)
    r.peaks, r.log_evidence = distinct, z
    r.level = "full" if z is not None else "failed"
    r.rejected["第二遍"] = dict(fwd.tally)
    r.why.append(f"第二遍：{why}" + ("；" + "；".join(notes) if notes else "") + "；" + "；".join(peak_notes(distinct))
                 + nonfinite_note(fwd.tally))
    r.walks["第二遍"] = fwd.n
    r.seconds["第二遍"] = time.perf_counter() - t0


def logsumexp(xs: Sequence[float]) -> float:
    xs = [x for x in xs if x is not None and np.isfinite(x)]
    if not xs:
        return -math.inf
    top = max(xs)
    return top + math.log(sum(math.exp(x - top) for x in xs))


def refined(problem: Problem, cand: Candidate, r: Record, base: Record, members: Sequence[Record],
            tol: float) -> tuple[Record, bool]:
    """One refinement of a hypothesis: a bound pair by superposition, else the full Laplace pass.  A superposition
    that gives no finite approximation, or one that cannot be made (a member's or the background's pass 1 left no
    estimate or no course), leaves the pair unranked (level approx, no estimate): the search fits it in full after the
    stop.  Reads only r, the background's and the members' first-pass records and the candidate, so
    it gives the same record wherever it runs.  (r, whether pass 2 ran)."""
    if r.level == "bound":
        if base.courses and all(m.approx is not None and m.courses for m in members):
            superposition(problem, cand, r, base, members, tol)
            if r.approx is None:
                r.why.append("叠加没有有限的近似证据：排不了，停下以后做完整 Laplace")
            return r, False
        # the same kind as above (工头 12-15 08:10 第 1 处): no estimate to rank it by, so it waits for the stop
        r.level, r.approx, r.approx_peaks = "approx", None, []
        r.why.append("叠加做不了（成员或背景第一遍没有估计或曲线）：排不了，停下以后做完整 Laplace")
        return r, False
    second_pass(problem, cand, r, tol, pair_starts(members, cand.starts, cand.key) if members else None)
    return r, True


class Runner(Protocol):
    """Where the search's independent pieces run (``search(runner=)``; None = here, one after another).  Each
    gives exactly what ``first_pass`` / ``refined`` give here; ``ahead`` lists the keys the search may refine next,
    best first (a runner may start them early; what it hands back must still be computed from the records as they
    are when that key is asked for)."""
    def first_passes(self, keys: Sequence[Key], tol: float) -> dict[Key, Record]: ...
    def refine(self, key: Key, rec: Mapping[Key, Record], ahead: Sequence[Key], tol: float) -> tuple[Record, bool]: ...


def search(problem: Problem, diseases: Sequence[str], pairs: bool = True, tol: float = TOL,
           runner: Runner | None = None) -> Search:
    """Pass 1 on the background and every single, pairs by bound / superposition, pass 2 until the outstanding mass
    falls under ``tol``.  ``runner``: the passes run there (e.g. on several processes); the order of decisions and
    every number are the same as without it."""
    t_start = time.perf_counter()
    cands: dict[Key, Candidate] = {}
    rec: dict[Key, Record] = {}
    singles = [()] + [(d,) for d in diseases]
    if runner is None:
        for key in singles:
            cands[key] = problem.candidate(key)
            rec[key] = first_pass(problem, cands[key], tol)
    else:
        done = runner.first_passes(singles, tol)
        for key in singles:
            cands[key] = problem.candidate(key)
            rec[key] = done[key]

    fitted = [r.loglik + r.deficit for r in rec.values() if r.loglik is not None and r.deficit is not None]
    log_sat = max(fitted) if fitted else None
    if pairs:
        for a, b in itertools.combinations_with_replacement(sorted(diseases), 2):
            key = (a, b)
            cands[key] = c = problem.candidate(key)
            r = rec[key] = Record(key, c.catchall, c.log_mass, why=list(c.notes))
            if c.problems:
                r.level = "failed"
                r.why.append("建不起来：" + "；".join(c.problems))
            elif log_sat is not None:
                r.level, r.bound = "bound", log_sat + c.log_mass
                r.why.append(f"上界：log p_sat {log_sat:.6g} + log m {c.log_mass:.6g}")
            else:
                r.level = "approx"          # nothing to bound it with: it will be fitted in full
                r.why.append("没有拟合得上的单病，无从定上界")

    order: list[Key] = []
    offset: float | None = None

    def refine(key: Key, ahead: Sequence[Key] = ()) -> None:
        nonlocal offset
        if runner is None:
            members = [rec[(m,)] for m in key] if len(key) > 1 else []
            r, second = refined(problem, cands[key], rec[key], rec[()], members, tol)
        else:
            r, second = runner.refine(key, rec, ahead, tol)
        rec[key] = r
        if not second:
            return
        order.append(key)
        if r.level == "full" and r.approx is not None and r.approx_how:
            gap = r.log_evidence - r.approx
            offset = gap if offset is None else max(offset, gap)

    def unranked() -> list[Key]:
        return [k for k, r in rec.items() if r.level == "approx" and r.approx is None]

    def fit_all(keys: list[Key]) -> None:
        """Each in full; independent of one another, so with a runner the rest go to idle workers at once."""
        for i, key in enumerate(keys):
            refine(key, keys[i + 1:] if runner is not None else ())

    # those no pass could rank are fitted in full regardless
    fit_all(unranked())

    def estimate(r: Record) -> float | None:
        if r.level == "bound":
            return r.bound
        if r.level == "approx" and r.approx is not None:
            return r.approx + (offset or 0.0)
        return None

    stop, omitted = "", 1.0
    while True:
        open_ = {k: estimate(r) for k, r in rec.items() if r.level in ("bound", "approx") and estimate(r) is not None}
        done = [r.log_evidence for r in rec.values() if r.level == "full"]
        if not open_:
            stop, omitted = "全部做完", 0.0
            break
        if done:
            total = logsumexp(done + list(open_.values()))
            omitted = sum(math.exp(v - total) for v in open_.values() if np.isfinite(v))
            if omitted < tol:
                stop = f"未细算的估计质量 / 总 = {omitted:.3g} < 容差 {tol:g}"
                break
        key = max(sorted(open_), key=open_.get)
        refine(key, sorted(sorted(open_), key=lambda k: -open_[k]) if runner is not None else ())

    # pairs the superposition could not rank: fitted in full regardless, after the ones in the band
    late = unranked()
    if late:
        fit_all(late)
        open_ = [v for v in (estimate(r) for r in rec.values() if r.level in ("bound", "approx")) if v is not None]
        done = [r.log_evidence for r in rec.values() if r.level == "full"]
        total = logsumexp(done + open_)
        omitted = sum(math.exp(v - total) for v in open_ if np.isfinite(v)) if np.isfinite(total) else omitted
        stop += f"；之后做完整 Laplace 的排不了的对 {len(late)} 个，未细算的估计质量 / 总 = {omitted:.3g}"

    unassessed = [k for k, r in rec.items() if r.level == "failed"]
    walks = sum(r.total_walks for r in rec.values())
    return Search(rec, order, omitted, unassessed, stop, log_sat, offset, tol, walks, time.perf_counter() - t_start,
                  late)


# ------------------------------------------------------------------ a Problem on the real walk ---

@dataclass
class Start:
    """What the caller gives for a walk start earlier than the problem's own (``WalkProblem(start_at=...)``): the state
    there in the problem's own v coordinates, y(t) = centre + basis v for the same v ~ N(v_mean, v_cov) (the same
    people walked to t, e.g. the background group's walk stopped at t with its sensitivities to v), the inputs at t
    and the input changes from t on; ``problems`` = why there is no state at t (by name; the hypothesis is then not
    built).  ``hold_until``: t is earlier than the pre-onset trajectory's start, the state there is the one at that
    start and is held until it (写法约定 t6d 6.2; ``laplace.walk(hold_until=...)``); None: walked from t as it is."""
    centre: np.ndarray | None = None
    basis: np.ndarray | None = None
    present: np.ndarray | None = None
    inputs0: Mapping | None = None
    changes: tuple = ()
    problems: Sequence[str] = ()
    hold_until: float | None = None


class Started:
    """A hypothesis with the walk start it is walked from (``WalkProblem.candidate``); everything else is the
    hypothesis' own."""

    def __init__(self, hypothesis, t: float, start: Start):
        self.hypothesis, self.walk_t0, self.walk_start = hypothesis, float(t), start

    def __getattr__(self, name):
        if name == "hypothesis":
            raise AttributeError(name)
        return getattr(self.hypothesis, name)


class WalkProblem:
    """``Problem`` on ``laplace.walk``: y0 = centre + basis v, v ~ N(v_mean, v_cov).

    ``hypothesis_for(key) -> (laplace.Hypothesis, problems)`` builds the onsets of a tuple of disease ids (e.g.
    ``onsets_for`` below); ``starts_for(disease_id) -> [(t, ξ), ...]`` numerical seeds; ``log_mass_for(disease_id)``
    log P(onset in the window) or None (= 0, no pruning).  Instances are independent, so a pair's seeds are the
    product of its members' and its log mass the sum.

    The walk's start per hypothesis (inv2b ask 1): ``t0`` with ``centre`` / ``basis`` / ``present`` / ``inputs0`` /
    ``changes`` is the start given (the background-only hypothesis walks from it).  With ``earliest_for(disease_id) ->
    t`` (case clock, e.g. ``lag_reach``) and ``start_at(t) -> Start``, a hypothesis walks from the earliest of t0 and
    its diseases' ``earliest_for``; the state there comes from ``start_at`` (asked once per time), the start and which
    disease set it go into the record's ``why``, a ``Start`` with problems leaves the hypothesis unbuilt by name.
    ``hold_until``: the given start is held until then (``Start.hold_until``, 写法约定 t6d 6.2)."""

    def __init__(self, c, centre, basis, present, t0: float, likelihood: laplace.Likelihood, v_mean, v_cov,
                 hypothesis_for: Callable[[Key], tuple[laplace.Hypothesis, list[str]]],
                 starts_for: Callable[[str], Sequence[tuple[float, float]]],
                 log_mass_for: Callable[[str], float] | None = None, catchall: Sequence[str] = (),
                 v_starts: Sequence[np.ndarray] = (), inputs0: Mapping | None = None, changes: tuple = (),
                 rtol: float = laplace.RTOL, atol=laplace.ATOL, linear: str = laplace.integrate_sens.LINEAR,
                 earliest_for: Callable[[str], float] | None = None, start_at: Callable[[float], Start] | None = None,
                 hold_until: float | None = None):
        if (earliest_for is None) != (start_at is None):
            raise ValueError("earliest_for 和 start_at 要么都给，要么都不给")
        self.c, self.centre, self.present, self.t0 = c, np.asarray(centre, dtype=float), present, float(t0)
        self.basis = np.asarray(basis, dtype=float).reshape(c.n, -1)
        self.d = self.basis.shape[1]
        self.likelihood = likelihood
        self.v_mean = np.asarray(v_mean, dtype=float)
        self.v_prior = laplace.gaussian(self.v_mean, np.asarray(v_cov, dtype=float))
        self.v_starts = tuple(v_starts)
        self.hypothesis_for, self.starts_for, self.log_mass_for = hypothesis_for, starts_for, log_mass_for
        self.catchall = set(catchall)
        self.earliest_for, self.start_at = earliest_for, start_at
        self.starts: dict[float, Start] = {}
        # each cell's own stated domain (约定 1.2; the rule the walk checks, background.outside): the superposition
        # takes a summed value outside it back onto the edge
        lin = np.asarray(c.scale) == 0
        dom = np.asarray(c.domain)
        self.bounds = (np.where(lin & (dom >= 1), 0.0, -np.inf), np.where(lin & (dom == 2), 1.0, np.inf))
        self.cell_names = tuple(c.cells)
        self.solver = dict(rtol=rtol, atol=atol, linear=linear)
        self.walk_args = dict(inputs0=inputs0, changes=changes, hold_until=hold_until, **self.solver)

    def origin(self, hypothesis):
        """(t0, centre, basis, present, walk arguments) the hypothesis is walked from."""
        s = getattr(hypothesis, "walk_start", None) if hypothesis is not None else None
        if s is None:
            return self.t0, self.centre, self.basis, self.present, self.walk_args
        return (hypothesis.walk_t0, np.asarray(s.centre, dtype=float), np.asarray(s.basis, dtype=float).reshape(self.c.n, -1),
                s.present, dict(inputs0=s.inputs0, changes=tuple(s.changes), hold_until=s.hold_until, **self.solver))

    def forward(self, hypothesis, v_fixed):
        t0, centre, basis, present, args = self.origin(hypothesis)
        times = self.likelihood.times
        if v_fixed is not None:
            return laplace.walk(self.c, centre + basis @ v_fixed, np.zeros((self.c.n, 0)), present, t0, times,
                                hypothesis, **args)
        return laplace.walk(self.c, centre, basis, present, t0, times, hypothesis, **args)

    def forward_background(self, hypothesis, v_fixed):
        """θ = () -> the background alone (no onset), v held at ``v_fixed``, walked from the start ``hypothesis`` is
        walked from, at the likelihood's times; None when that start is the problem's own (the background hypothesis'
        own walk).  For the pairs' superposition (``superpose``)."""
        if getattr(hypothesis, "walk_start", None) is None:
            return None
        t0, centre, basis, present, args = self.origin(hypothesis)
        return laplace.walk(self.c, centre + basis @ np.asarray(v_fixed, dtype=float), np.zeros((self.c.n, 0)), present,
                            t0, self.likelihood.times, None, **args)

    def forward_at(self, hypothesis, times, sens: bool = True):
        """θ = (v, events) walked to the given times (posterior: now, the days ahead, a probe's time); ``sens=False``
        values only."""
        t0, centre, basis, present, args = self.origin(hypothesis)
        return laplace.walk(self.c, centre, basis, present, t0, tuple(times), hypothesis, sens=sens, **args)

    def start_for(self, key: Key) -> tuple[float, Start | None, list[str], list[str]]:
        """(start time, the state there or None = the given one, notes, problems) for a hypothesis."""
        if not key or self.earliest_for is None:
            return self.t0, None, [], []
        reach = {did: float(self.earliest_for(did)) for did in dict.fromkeys(key)}
        did = min(reach, key=reach.get)
        t = reach[did]
        if not t < self.t0:
            return self.t0, None, [f"走的起点 {self.t0:.10g} h（给定的；{did} 的 earliest_for {t:.10g} h 不更早）"], []
        if t not in self.starts:
            self.starts[t] = self.start_at(t)
        s = self.starts[t]
        note = f"走的起点 {t:.10g} h（{did} 的 earliest_for；给定的起点 {self.t0:.10g} h）"
        problems = [f"起点 {t:.10g} h 上没有状态：{p}" for p in s.problems]
        if not problems:
            if s.centre is None or s.basis is None or s.present is None:
                problems.append(f"起点 {t:.10g} h：start_at 没给 centre、basis、present")
            elif np.asarray(s.basis).size != self.c.n * self.d:
                problems.append(f"起点 {t:.10g} h：basis 的列数不是 {self.d}（要和 v_mean、v_cov 同一套 v）")
        return t, (None if problems else s), [note], problems

    def candidate(self, key: Key) -> Candidate:
        if not key:
            return Candidate((), None)
        hyp, problems = self.hypothesis_for(key)
        t, s, notes, more = self.start_for(key)
        if s is not None:
            hyp = Started(hyp, t, s)
        seeds = [[np.asarray(e, dtype=float) for e in self.starts_for(d)] for d in key]
        starts = tuple(np.concatenate(c) for c in itertools.product(*seeds))
        mass = sum((self.log_mass_for(d) or 0.0) if self.log_mass_for else 0.0 for d in key)
        if self.log_mass_for:       # the same symmetry factor the hypothesis' own prior takes off (7.1, t6d)
            from .laplace_glue import log_symmetry
            mass -= log_symmetry(key)
        # as it is, not cut at 0: with the presentation window (7.1) m can be above 1, and a cut would put the bound
        # below the evidence it bounds (工头 12-15 08:10 第 2 处; q6impl ④)
        return Candidate(key, hyp, starts, mass, any(d in self.catchall for d in key),
                         list(problems) + more, notes)


def onsets_for(dm, c, time_prior_for: Callable[[str], Callable], presented_at: float = 0.0
               ) -> Callable[[Key], tuple[laplace.Hypothesis, list[str]]]:
    """key -> laplace_glue.Onsets: a disease that appears more than once gets labels ``<id>#1``, ``<id>#2`` (b6 #12);
    the onset_lag_h prior on (7.1), Δt = ``presented_at`` - t on the case clock."""
    from . import laplace_glue

    def build(key: Key):
        count: dict[str, int] = {}
        instances = []
        for did in key:
            count[did] = count.get(did, 0) + 1
            instances.append((did, f"{did}#{count[did]}" if key.count(did) > 1 else ""))
        h = laplace_glue.Onsets(dm, c, instances, [time_prior_for(did) for did in key], presented_at=presented_at)
        return h, list(h.problems)
    return build


def lag_reach(d, presented_at: float = 0.0, tol: float = TOL, age_years: float | None = None) -> float:
    """The earliest onset worth walking from, by the disease's own onset_lag_h (7.1, lognormal(median_h, log_sd)):
    presented_at minus the lag's 1 - ``tol`` quantile, median_h · exp(log_sd · Φ⁻¹(1 - tol)), so at most ``tol`` of
    the lag's mass lies earlier (the search's own tolerance, DESIGN §10); not before birth when the age at
    presentation is given (7.1, q4 第 4 条: 「Δt_max,d = min(median_h·exp(log_sd·Φ⁻¹(1 − 1e-4)), age_t0·8766)」).
    For ``WalkProblem(earliest_for=...)``."""
    from scipy.special import ndtri
    reach = d.lag.median_h * math.exp(-d.lag.log_sd * float(ndtri(tol)))
    if age_years is not None:
        from .disease import HOURS_PER_YEAR
        reach = min(reach, float(age_years) * HOURS_PER_YEAR)
    return float(presented_at) - reach


def lag_starts(d) -> list[tuple[float, float]]:
    """Seeds from the disease file itself (case clock, presentation = 0): onset at minus the lag's median and its
    median × e^(±log_sd), intensity at the distribution's centre.  Only where the fit starts; the lag's density
    itself enters the onset prior in laplace_glue.Onsets (7.1)."""
    m, s = d.lag.median_h, d.lag.log_sd
    return [(-m, d.intensity.mean)] + ([(-m * math.exp(-s), d.intensity.mean), (-m * math.exp(s), d.intensity.mean)]
                                       if s > 0 else [])


def onset_log_mass(log_density: Callable[[float], float], lo: float, hi: float, tol: float = TOL) -> float:
    """log ∫_lo^hi exp(log_density(t)) dt by adaptive quadrature (relative error ``tol``, the stop rule's own budget)
    in u = ln(hi − t), so a density piled up within minutes of ``hi`` and one spread over years in a window of
    either length are resolved alike; u runs down to where hi − t is the window's width times the double's epsilon
    (what is closer to ``hi`` than that is not told apart from it at the window's scale)."""
    from scipy.integrate import quad
    if not lo < hi:
        return -math.inf
    top = math.log(hi - lo)
    bottom = top + math.log(np.finfo(float).eps)
    us = np.linspace(bottom, top, int(math.ceil(top - bottom)) + 1)
    ref = max(log_density(hi - math.exp(u)) + u for u in us)      # the scale only: exp below neither under- nor overflows
    if not math.isfinite(ref):
        return -math.inf
    val = quad(lambda u: math.exp(log_density(hi - math.exp(u)) + u - ref), bottom, top, epsabs=0.0, epsrel=tol,
               limit=200)[0]
    return math.log(val) + ref if val > 0 else -math.inf
