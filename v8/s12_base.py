"""写法约定 t6k 12.1 第 1 条: the deterministic pre-onset baseline μ_pre(t), the whole disease-free course P_H0(t) and
the axes' Jacobian J_ax(t), once per case (s12 card 2b).

Background (12.1 第 1 条第一款; q10 Q9, Q10 r1, 补 3 r2): a background item the case does not report is absent / 0.0
(no events; fluxes and baseline_shifts read 0.0), except ``bg.sex_female``, which reads its prior.probability when
not reported; an item reported without its continuous attributes takes the prior's median (lognormal) / mean
(normal), severity / intensity 0.0; a time_course takes its start, quitting and end, and intensity by the three
clauses of 12.1 第 1 条 (``fixed_items``).  Nothing is drawn and the unreported discrete background is not carried
anywhere (Q10).

The walk (12.1 第 1 条第二款; Q12, Q13): the population mean at the reference age (every z_ax = 0, every cell's own
residual 0), the baseline shifts, then one walk forward to presentation t0 along the background schedule and the
treatments on before it, carrying the 30 axes' forward sensitivities; its start columns are ∂(start)/∂z_ax: the
loadings on the stored scale, σ'(mean) × loadings for a logit_normal cell (population.draw reads σ(mean + z·L)), 0
for an absent log cell.  A baseline shift carries them by its own derivative (add: 1; scale_exp: e^{w s}); an events
entry (past_event / recent_exposure) is handed to ``integrate_sens.run`` as an onset (``Onset``) at its fixed time, so
that S goes through the jump by the same formula as at a disease's onset (S+ = G S-; the onset's own t / ξ columns are
dropped: neither moves with z).  Entries at the walk's start act before it (a walk of length 0), so that the walk's
checkpoints are not cut there.  This walk counts its steps against ``inference_config.ode_max_steps_chronic`` (2.4;
q11 补 1 r2).  After t0 the same course goes on without an acute disease to the case's last finding t_obs,max, values
only, every bg.* held at its t0 value, the clock going on, the case's treatments after presentation applied; that walk
counts from 0 against ``ode_max_steps_acute`` (12.1 第 1 条 903 行).  Both walks use ``rtol = ode_rtol_chronic`` and
the per-cell ``atol`` vector from the 20-year deterministic start before ``baseline_shifts`` (``s12_tol.atol`` with
``ode_atol_zero``; 2.4 lines 302-303), and take no stand-in Jacobian (``own_jacobian``, 第 4 节 derived).  Before the
walk's start t_traj_start the state is held at its value there (6.2;
Q13 r2); a time before birth stops by name (6.2).

Times asked of a PreBase are on the case clock (hours from presentation, t0 = 0).  The two walks keep checkpoints
(``walk_ckpt``'s Tape); a time asked later is walked from the last checkpoint before it (``Replay``), and comes out
byte for byte as one walk from the start stopping there would give it, step counts included (the same limit's key).

Scenario B (12.2 第 5 条; q11 R6 r1): a state past its bound, a derived quantity or slope not finite / out of domain,
a walk past its step limit: the baseline stops by name (``BaseStop``: file, line, cell / quantity, time, pathway, and
for the step limit the time, step size and stiffest pathway as ``ode_halt`` gives them); nothing is skipped and no
other value stands in.  The independent residuals' diagonal D is not given (t6i: nobody uses it).
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

import numpy as np

from . import absent, background, integrate_sens, population, s12_tol, treatment, walk_ckpt
from .background import Item, Schedule
from .flux_compile import HOURS_PER_YEAR
from .flux_schema import CLOCK
from .problems import Problem

SEX = "bg.sex_female"
CHRONIC, ACUTE = "ode_max_steps_chronic", "ode_max_steps_acute"
RTOL_CHRONIC, ATOL_ZERO = "ode_rtol_chronic", "ode_atol_zero"
HELD_UNTIL = 10        # walk_ckpt.Tape's key layout: t_stop and the output times sit at 10 and 11 (integrate_sens.run)


class BaseStop(Exception):
    """Scenario B: the baseline walk cannot go on; ``problems`` by name, ``halt`` (ode_halt.Halt) when a walk stopped,
    ``segment``: "chronic" (to t0), "acute" (after t0) or "setup"."""

    def __init__(self, segment: str, problems: Sequence[Problem], halt=None):
        self.segment, self.problems, self.halt = segment, list(problems), halt
        super().__init__("；".join(str(p) for p in self.problems))


# ------------------------------------------------------------ background ---

def prior_centre(inp, key: str) -> float | None:
    """12.1 第 1 条: a prior's deterministic value: lognormal its median, normal its mean (None: no such prior)."""
    d = inp.dist(key)
    return None if d is None else float(d.a)        # Dist.a: the median (lognormal) or the mean (normal)


def fixed_items(bg, ref: float, age_t0: float, reported: Mapping[str, Mapping[str, Any]], config
                ) -> tuple[dict[str, Item], float | None, list[Problem], list[str]]:
    """Every background item as 12.1 第 1 条 fixes it: (items, value read for an unreported ``bg.sex_female`` (None:
    reported), problems, notes).  ``config``: model_config.Config (6.4 第 2 条's two pack_years numbers)."""
    problems = background.check_reported(bg, reported, age_t0)
    items: dict[str, Item] = {}
    notes: list[str] = []
    sex_p = None
    if SEX in bg.inputs and SEX not in reported:
        link = bg.inputs[SEX].presence
        if link.link != "constant" or link.probability is None:
            problems.append(Problem(link.place.file, link.place.line, SEX, "没报告时约定 12.1 第 1 条取它的 "
                                    "prior.probability，这里的 prior 不是 link: constant，没有 probability"))
        else:
            sex_p = float(link.probability)

    def value(name: str) -> float:        # 6.2: the priors read at the presentation age, other bg.* as they are then
        if name == CLOCK:
            return age_t0
        if name == SEX and sex_p is not None:
            return sex_p
        return background.item_value(items[name], age_t0, ref, age_t0)

    for name in bg.order:
        inp = bg.inputs[name]
        given = dict(reported.get(name) or {})
        if not given:
            items[name] = Item(name, inp.kind, False, False)
            continue
        present = bool(given.get("present"))
        if inp.kind == "time_course" and "segments" not in given and given.get("pack_years") == 0:
            present = False                                   # 6.4 第 2 条
        if not present or inp.kind == "binary":
            items[name] = Item(name, inp.kind, present, True)
            continue
        if inp.kind != "time_course":
            when = given.get(background.WHEN[inp.kind])
            xi = given.get(background.XI[inp.kind])
            items[name] = Item(name, inp.kind, True, True,
                               when=float(when) if background.finite(when) else prior_centre(inp, background.WHEN[inp.kind]),
                               xi=float(xi) if background.finite(xi) else 0.0)
            continue
        carried = tuple((k, given[k]) for k in background.CARRIED["time_course"] if k in given)
        if "segments" in given:
            segs = tuple((float(s["start_age_years"]), None if s["end_age_years"] is None else float(s["end_age_years"]),
                          float(s["intensity"])) for s in given["segments"])
            items[name] = Item(name, inp.kind, True, True, segments=segs, carried=carried)
            continue
        start = float(given["start_age_years"]) if background.finite(given.get("start_age_years")) \
            else prior_centre(inp, "start_age_years")
        if given.get("currently_active") is True:
            end = None
        elif background.finite(given.get("quit_duration_years")):
            end = age_t0 - float(given["quit_duration_years"])
        elif given.get("currently_active") is False:
            end = age_t0 - prior_centre(inp, "quit_duration_years")
        else:
            p_quit = background.probability(inp.quit, value)
            end = age_t0 - prior_centre(inp, "quit_duration_years") if p_quit >= 0.5 else None
            notes.append(f"{name}：就诊年龄 {age_t0:g} 岁上 quit_probability = {p_quit:.6g}，"
                         f"{'≥ 0.5 取已戒' if p_quit >= 0.5 else '< 0.5 取未戒'}（约定 12.1 第 1 条）")
        if background.finite(given.get("pack_years")) and given["pack_years"] > 0:
            stop = age_t0 if end is None else end
            if not stop - start > 0:                            # 6.4 第 2 条 跨度下限: the end kept, not drawn again
                was = (start, stop)
                if stop <= 0:
                    stop = min(age_t0, config.model["pack_years_end_age_floor_years"])
                    end = None if end is None else stop
                start = max(0.0, stop - config.model["pack_years_min_span_years"])
                notes.append(f"{name}：起止 {was[0]:g} 到 {was[1]:g} 岁，跨度 <= 0，取 {start:g} 到 {stop:g} 岁（约定 6.4 第 2 条）")
            segs = ((start, end, float(given["pack_years"]) / (stop - start)),)
        else:
            segs = ((start, end, prior_centre(inp, "intensity")),)   # present: true only (end <= start: 6.2 no exposure)
        items[name] = Item(name, inp.kind, True, True, segments=segs, carried=carried)
    return items, sex_p, problems, notes


# ----------------------------------------------------------------- start ---

def start_state(c, schema) -> tuple[np.ndarray, np.ndarray, np.ndarray, tuple[str, ...], list[Problem]]:
    """(y, present, S0 (cells x axes), axes, problems): the population start at z_ax = 0, residuals 0, and
    ∂(start)/∂z_ax, as population.draw forms it (stored = mean + z·L + own·sd; logit_normal: σ of that)."""
    axes = tuple(sorted(schema.axes))
    cells, _ = population.sampleable(schema)
    col = {a: k for k, a in enumerate(axes)}
    mean = np.array([schema.pop[n].mean for n in cells], dtype=float)
    load = np.zeros((len(cells), len(axes)))
    for i, n in enumerate(cells):
        for axis, v in schema.pop[n].loadings:
            load[i, col[axis]] = v
    logit = np.array([schema.pop[n].distribution == "logit_normal" for n in cells], dtype=bool)
    stored = mean.copy()
    stored[logit] = 1.0 / (1.0 + np.exp(-stored[logit]))                       # as population.draw
    a = np.abs(mean[logit])
    load[logit] *= (np.exp(-a) / (1.0 + np.exp(-a)) ** 2)[:, None]            # σ'(x) = σ(x) σ(−x)
    y, present, problems = absent.initial_state(c, dict(zip(cells, stored.tolist())))
    S0 = np.zeros((c.n, len(axes)))
    index = c.index()
    for i, n in enumerate(cells):
        if n in index:
            S0[index[n]] = load[i]
    S0[~present] = 0.0
    return y, present, S0, axes, problems


def shift_sens(c, S: np.ndarray, shifts, source) -> None:
    """baseline_shifts on S (6.3 第 1 条, in file order, as background.apply_shifts on y): add leaves a row, scale_exp
    multiplies it by e^{w s}."""
    index = c.index()
    for s in shifts:
        if s.op != "add":
            i = index[s.target]
            S[i] = background.times_exp(S[i], s.weight * source(s.source))


# ---------------------------------------------------------------- replay ---

def _same(a, b) -> bool:
    return a[:HELD_UNTIL] + a[HELD_UNTIL + 2:] == b[:HELD_UNTIL] + b[HELD_UNTIL + 2:]


class Replay:
    """``walk_ckpt.Cache``'s protocol for one PreBase walk: the first walk records its Tape; a later walk of the same
    segment that differs only in where it stops is taken up at the last checkpoint it reaches by the same trials
    (``walk_ckpt.find``), as a walk from the start stopping there would be, byte for byte (counts included)."""

    def __init__(self):
        self.key = None
        self.tape: walk_ckpt.Tape | None = None
        self.counts = dict(walks=0, resumed=0, steps_skipped=0, rejected_skipped=0)
        self._recording = None

    def start(self, w, key, marks: list[float], first_onset: float, t_stop: float):
        self.counts["walks"] += 1
        if self.key is None:
            self.key = key
            w.tape = walk_ckpt.Tape()
            self._recording = w.tape
            return None
        if not _same(key, self.key):
            raise ValueError("Replay: 这一走和记检查点的那一走不止停点不同（程序错）")
        self._recording = None
        w.tape = None
        cp = walk_ckpt.find(self.tape.events, marks, t_stop, first_onset) if self.tape is not None else None
        if cp is None:
            return None
        walk_ckpt.restore(w, cp.state)
        self.counts["resumed"] += 1
        self.counts["steps_skipped"] += cp.state[("Walk", "stats")]["steps"]
        self.counts["rejected_skipped"] += cp.state[("Walk", "stats")]["rejected"]
        return walk_ckpt.Resume(cp.t, cp.start, np.array(cp.y, copy=True), np.array(cp.S, copy=True), [],
                                None if cp.f0 is None else np.array(cp.f0, copy=True),
                                None if cp.J is None else cp.J.copy(), None if cp.T is None else np.array(cp.T, copy=True))

    def finish(self, w) -> None:
        if self._recording is not None:
            self.tape = self._recording
        self._recording = None
        w.tape = None


# -------------------------------------------------------------- PreBase ---

@dataclass
class Point:
    t: float                 # case clock
    y: np.ndarray            # stored values, nan where absent
    present: np.ndarray
    J: np.ndarray | None     # cells x axes (0 rows where absent); None on P_H0 after t0
    held: bool = False       # 6.2: before t_traj_start, the value there


@dataclass
class PreBase:
    c: Any
    sch: Schedule
    plan: Any
    axes: tuple[str, ...]
    t_end: float             # walk hours from the reference age to presentation
    t_traj_start: float      # case clock
    t_birth: float           # case clock
    t_obs_max: float         # case clock
    limits: dict
    walk_args: dict          # the chronic walk's arguments (but t_stop)
    post_args: dict | None   # the acute walk's (None: no finding after t0)
    start: Point             # at t_traj_start, after its events (the hold value)
    at_t0: Point
    sex_p: float | None
    notes: list[str]
    replay: Replay
    replay_post: Replay | None
    stats: dict = field(default_factory=dict)
    memo: dict = field(default_factory=dict)
    seconds: dict = field(default_factory=dict)
    config: Any = None

    def _before_birth(self, t: float) -> None:
        if t < self.t_birth:
            raise BaseStop("query", [Problem("(病例)", None, "t", f"t = {t:.10g} h 早于出生（{self.t_birth:.10g} h），"
                                                                   "约定 6.2：物理不可能的病例时间，停下报错")])

    def mu_pre(self, t: float) -> Point:
        """μ_pre(t), J_ax(t) for t on the case clock, t ≤ 0 (held at t_traj_start before it; 6.2, Q13)."""
        self._before_birth(t)
        if t > 0.0:
            raise BaseStop("query", [Problem("(s12)", None, "t", f"μ_pre / J_ax 只在 t ≤ t0 上有（问的 t = {t:.10g} h）")])
        if t < self.t_traj_start:
            self.stats["held"] = self.stats.get("held", 0) + 1
            p = self.start
            return Point(t, p.y, p.present, p.J, True)
        if t == 0.0:
            return self.at_t0
        if t == self.t_traj_start:
            return self.start
        if t not in self.memo:
            r = integrate_sens.run(**self.walk_args, t_stop=self.t_end + t, ckpt=self.replay)
            self.stats["chronic_query_walks"] = self.stats.get("chronic_query_walks", 0) + 1
            if r.halt is not None:
                raise BaseStop("chronic", r.stopped, r.halt)
            self.memo[t] = Point(t, r.y_end, r.present_end.copy(), r.S_end[:, :len(self.axes)].copy())
        return self.memo[t]

    def p_h0(self, t: float) -> Point:
        """P_H0(t): μ_pre for t ≤ t0, the disease-free walk after it, up to t_obs,max (12.1 第 1 条)."""
        if t <= 0.0:
            return self.mu_pre(t)
        if self.post_args is None or t > self.t_obs_max:
            raise BaseStop("query", [Problem("(s12)", None, "t", f"P_H0 只推到最后一个所见 t_obs,max = "
                                                                   f"{self.t_obs_max:.10g} h（问的 t = {t:.10g} h）")])
        key = ("post", t)
        if key not in self.memo:
            r = integrate_sens.run(**self.post_args, t_stop=t, ckpt=self.replay_post)
            self.stats["acute_query_walks"] = self.stats.get("acute_query_walks", 0) + 1
            if r.halt is not None:
                raise BaseStop("acute", r.stopped, r.halt)
            self.memo[key] = Point(t, r.y_end, r.present_end.copy(), None)
        return self.memo[key]

    def trajectory(self, names: Sequence[str]):
        """The pre-onset trajectory for ``laplace_glue.onset_time_prior`` (``disease.Trajectory`` on the walk clock,
        and the offset t_end; ask_start.pre_trajectory's place): the values-only walk to t0 recorded at every
        accepted step and breakpoint, the inputs ``names`` from the schedule."""
        from . import disease as D
        key = ("trajectory",)
        if key not in self.memo:
            args = dict(self.walk_args, sens=False, S0=None, steps=True)
            r = integrate_sens.run(**args, t_stop=self.t_end)
            if r.halt is not None:
                raise BaseStop("chronic", r.stopped, r.halt)
            self.memo[key] = r
        r = self.memo[key]
        ts = np.concatenate([[self.sch.t_start], r.t, [self.t_end]])
        ys = np.vstack([self.start.y[None], r.y, self.at_t0.y[None]])
        ps = np.vstack([self.start.present[None], r.present, self.at_t0.present[None]])
        keep = np.concatenate([[True], np.diff(ts) > 0])
        inputs = [{n: (self.sch.ref_age + t / HOURS_PER_YEAR if n == CLOCK else self.sch.value(n, t)) for n in names}
                  for t in ts[keep].tolist()]
        return D.Trajectory(ts[keep], ys[keep], ps[keep], inputs), self.t_end


@dataclass
class CaseInputs:
    age_years: float
    reported: Mapping[str, Mapping[str, Any]]
    treatments: Sequence[Mapping[str, Any]]
    t_obs: Sequence[float | None]          # every finding's time on the case clock (None when unknown)


def onsets_of(jumps) -> tuple[integrate_sens.Onset, ...]:
    """Background events entries as onsets at their fixed times (names keep the schedule's order at one time)."""
    return tuple(integrate_sens.Onset(t=j.t, xi=j.xi, actions=tuple(j.actions), trigger=j.trigger, name=f"{k:06d}")
                 for k, j in enumerate(jumps))


def pre_base(model, config, case: CaseInputs) -> PreBase:
    """12.1 第 1 条 for one case; scenario B stops raise ``BaseStop``."""
    clock = time.perf_counter()
    c, bg = model.compiled, model.background
    ages = sorted({a for a, _ in model.loaded.schema.reference_ages})
    if len(ages) != 1:
        raise BaseStop("setup", [Problem("(模型)", None, "reference_age_years", f"要恰好一个值，读到 {ages}")])
    ref, age_t0 = float(ages[0]), float(case.age_years)
    timed_obs = [float(t) for t in case.t_obs if t is not None]
    early = [t for t in timed_obs if t < -age_t0 * HOURS_PER_YEAR]
    if early:
        raise BaseStop("setup", [Problem("(病例)", None, "所见时刻", f"{len(early)} 条所见早于出生（最早 {min(early):.10g} h），"
                                         "约定 6.2：物理不可能的病例时间，停下报错")])
    limits = {CHRONIC: config.inference[CHRONIC], ACUTE: config.inference[ACUTE]}
    plan, found = treatment.read(model.treatments, case.treatments, age_t0=age_t0, ref_age=ref)
    items, sex_p, more, notes = fixed_items(bg, ref, age_t0, case.reported, config)
    found = list(found) + more
    if found:
        raise BaseStop("setup", found)
    sch, found = background.schedule(bg, items, ref, age_t0)
    treatment.into_schedule(sch, plan, config)
    if sex_p is not None:                       # 12.1 第 1 条: the unreported sex reads its prior probability
        sch.windows[SEX] = [(sch.t_start, sch.t_end, sex_p)]
    source = (lambda n: sex_p if n == SEX else sch.at_reference(n)) if sex_p is not None else sch.at_reference
    y, present, S0, axes, first = start_state(c, model.loaded.schema)
    y_ref = y.copy()
    found = list(found) + first
    if not found:
        found = background.apply_shifts(c, y, present, bg.shifts, source)
        shift_sens(c, S0, bg.shifts, source)
    if found:
        raise BaseStop("setup", found)
    rtol = float(config.inference[RTOL_CHRONIC])
    atol = s12_tol.atol(c, y_ref, rtol, float(config.inference[ATOL_ZERO]))
    t0w, t1w = sch.t_start, sch.t_end
    common = dict(c=c, inputs0=sch.inputs_at(c, t0w), rtol=rtol, atol=atol, linear=integrate_sens.LINEAR,
                  own_jacobian=True)
    at_start = tuple(j for j in sch.jumps if j.t == t0w)
    later = onsets_of([j for j in sch.jumps if j.t > t0w])
    stats: dict = {"segments_walked": 0}
    if at_start:              # entries at the walk's start: before it, so that its checkpoints are not cut there
        r = integrate_sens.run(y0=y, present0=present, t0=t0w, t_stop=t0w, onsets=onsets_of(at_start), S0=S0,
                               max_steps=limits[CHRONIC], **common)
        if r.halt is not None:
            raise BaseStop("chronic", r.stopped, r.halt)
        y, present, S0 = np.where(r.present_end, r.y_end, 0.0), r.present_end.copy(), r.S_end[:, :len(axes)].copy()
    start = Point(t0w - t1w, np.where(present, y, np.nan), present.copy(), np.where(present[:, None], S0, 0.0))
    walk_args = dict(common, y0=y, present0=present, t0=t0w, changes=sch.changes(c, t0w, t1w), onsets=later, S0=S0,
                     max_steps=limits[CHRONIC])
    replay = Replay()
    r = integrate_sens.run(**walk_args, t_stop=t1w, ckpt=replay)
    stats["segments_walked"] += 1
    stats["chronic"] = dict(r.stats)
    if r.halt is not None:
        raise BaseStop("chronic", r.stopped, r.halt)
    at_t0 = Point(0.0, r.y_end, r.present_end.copy(), r.S_end[:, :len(axes)].copy())
    seconds = {"chronic": time.perf_counter() - clock}
    t_obs_max = max(timed_obs, default=0.0)
    post_args, replay_post = None, None
    clock = time.perf_counter()
    if t_obs_max > 0.0:
        post_args = dict(c=c, y0=np.where(r.present_end, r.y_end, 0.0), present0=r.present_end.copy(), t0=0.0,
                         inputs0=treatment.after_presentation(c, sch, plan, 0.0),
                         changes=plan.changes(c, 0.0, t_obs_max), rtol=rtol, atol=atol,
                         linear=integrate_sens.LINEAR, sens=False, max_steps=limits[ACUTE], own_jacobian=True)
        replay_post = Replay()
        rp = integrate_sens.run(**post_args, t_stop=t_obs_max, ckpt=replay_post)
        stats["segments_walked"] += 1
        stats["acute"] = dict(rp.stats)
        if rp.halt is not None:
            raise BaseStop("acute", rp.stopped, rp.halt)
    seconds["acute"] = time.perf_counter() - clock
    base = PreBase(c, sch, plan, axes, t1w, t0w - t1w, -age_t0 * HOURS_PER_YEAR, t_obs_max, limits, walk_args,
                   post_args, start, at_t0, sex_p, notes + list(sch.skipped), replay, replay_post, stats, {}, seconds,
                   config=config)
    if post_args is not None:
        base.memo[("post", t_obs_max)] = Point(t_obs_max, rp.y_end, rp.present_end.copy(), None)
    return base
