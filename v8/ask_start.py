"""The person's coordinates for the inverse walk, from the background group (INTERFACES_s2 steps 3 and 4).

The group's people at presentation (``ensemble.walk``, those not stopped): centre = their mean, the deviations
D = X - centre = U Σ Wᵀ (thin SVD, every direction with a singular value above numpy's rank tolerance max(N, n)·eps·Σ_max kept, so the people are
represented exactly, no truncation); basis = W, person k's coordinates v_k = U_k Σ, v_mean = 0,
v_cov = Σ² / (N - 1) (the people's own covariance in these coordinates).

An earlier start t (case clock, < 0): the same people walked from the group's start to t (each with their own
schedule, the walk ``ensemble.Walker.walk_one`` does, with outputs at t), centre(t) = their mean and
basis(t) = D(t)ᵀ U Σ⁻¹ — the least-squares map from the same v_k to their states at t.  The people's deviations at
any time and their coordinates both sum to zero over the people, so every person is exactly centre(t) + basis(t) v_k
at every t: one v names one person at every moment (INTERFACES_s2 step 3).  At t = 0 this gives basis = W.

Cells present in only some of the people: not present in the centre; listed by name (``notes``).  Inputs at t: each
person's ``treatment.after_presentation``; an input whose value differs between people gets their mean, listed by
name.  A person whose walk stops before t: no state there, by name (``Start.problems``), the hypothesis is then left
unbuilt by ``hypotheses.WalkProblem``.

A time before the people's own walk start (the pre-onset trajectory's start t_traj_start) and not before birth
(写法约定 t6d 6.2 新子条, q6 第 2 条: 「一律令病前状态保持 P_pre(t) = P_pre(t_traj_start)、不报错停下」): each person's
state at that start (after the events the schedule puts there), the inputs those at that start held (a slope set to 0)
and taking their own course again from it; ``Start.hold_until`` = that start, so the walk holds the state until then
or the first onset (``laplace.walk(hold_until=...)``).  Before birth: no state, by name (the convention says nothing
of it).  The people's walk starts must agree (one walk holds them all until one time); otherwise no state, by name.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

import numpy as np

from . import ensemble, hypotheses, integrate, treatment
from .flux_compile import HOURS_PER_YEAR
from .population import draw as draw_people


def traj_start(schedules: Sequence) -> float | None:
    """The pre-onset trajectory's start on the case clock (t6d 6.2 t_traj_start: where the people's walk starts); when
    the people's differ, the earliest of them (t6e 6.2 「多人团的轨迹起点不齐」: the group's common start); None when
    there are none."""
    return min((sch.t_start - sch.t_end for sch in schedules), default=None)


def held_state(w: ensemble.Walker, plan, atol: np.ndarray) -> tuple[tuple[np.ndarray, np.ndarray] | None, list[str]]:
    """One person's state at their walk's start, after the events the schedule puts there (as ``walk_to`` gives a
    state: absent cells nan), for the hold before it (t6d 6.2); (None, why) when an event there cannot be applied.

    ``atol`` settles those ``t_start`` jumps so this state follows the same path as ``ensemble.Walker.walk_one``
    (same start, same jumps, same ``Group.atol``); placement counts live in ``walk_one``'s tally (``Walker.snapped`` /
    ``Group.snapped``) and are not counted again here."""
    from . import background
    y, present, sch = plan[0].copy(), plan[1].copy(), plan[2]
    for jump in (j for j in sch.jumps if j.t == sch.t_start):
        found = background.apply_jump(w.c, y, present, jump, atol)
        if found:
            return None, [str(p) for p in found]
    return (np.where(present, y, np.nan), present.copy()), []


@dataclass
class Coordinates:
    centre: np.ndarray
    basis: np.ndarray                 # n x d
    present: np.ndarray
    v_mean: np.ndarray
    v_cov: np.ndarray
    v_people: np.ndarray              # N x d: the group's people (ok ones, in order) in these coordinates
    people: list[int]                 # their index in the group
    U: np.ndarray                     # N x d
    sv: np.ndarray                    # Σ
    notes: list[str] = field(default_factory=list)


def coordinates(g: ensemble.Group) -> tuple[Coordinates | None, list[str]]:
    people = [k for k in range(g.n) if k not in g.stopped]
    if len(people) < 2:
        return None, [f"走到就诊的人只有 {len(people)} 个（共 {g.n} 个），定不出人与人之间的方向"]
    X, P = g.end[people], g.present[people]
    common = P.all(axis=0)
    notes = []
    some = np.where(P.any(axis=0) & ~common)[0]
    if len(some):
        notes.append("只在部分人身上有的格，中心里当作没有：" + "、".join(
            f"{g.cells[i]}（{int(P[:, i].sum())}/{len(people)} 人有）" for i in some))
    centre = np.where(common, np.nan_to_num(X).mean(axis=0), 0.0)
    D = np.where(common, np.nan_to_num(X) - centre, 0.0)
    U, s, Wt = np.linalg.svd(D, full_matrices=False)
    keep = s > s.max() * max(D.shape) * np.finfo(float).eps if s.size and s.max() > 0 else np.zeros(0, bool)
    if not keep.any():
        return None, [f"{len(people)} 个人在就诊时的状态完全相同，没有人与人之间的方向"]
    U, s, W = U[:, keep], s[keep], Wt[keep].T
    V = U * s
    cov = np.diag(s ** 2 / (len(people) - 1))
    return Coordinates(centre, W, common, np.zeros(len(s)), cov, V, people, U, s, notes), []


class Starts:
    """``start_at(t)`` for ``hypotheses.WalkProblem``: the first call walks the people once to every time in
    ``times`` (all the starts the search can ask for) and keeps them; later calls read from that."""

    def __init__(self, model, g: ensemble.Group, co: Coordinates, reported: Mapping, plan: treatment.Plan,
                 times: Sequence[float], t_end: float):
        self.m, self.c, self.g, self.co = model, model.compiled, g, co
        self.reported, self.plan, self.t_end = reported, plan, float(t_end)
        self.times = sorted({float(t) for t in times if t < 0.0})
        self.states: dict[float, hypotheses.Start] | None = None
        self.seconds = 0.0
        self.input_notes: list[str] = []

    def walker(self) -> ensemble.Walker:
        ages = sorted({a for a, _ in self.m.loaded.schema.reference_ages})
        return ensemble.Walker(self.m, float(ages[0]), self.g.age_years, self.reported, self.g.n, self.g.seed,
                               plan=self.plan)

    def schedules(self) -> tuple[list, list[str]]:
        """Each of the people's schedules (no walking): for the inputs at the given start."""
        w = self.walker()
        people = draw_people(self.m.loaded.schema, self.g.n, self.g.seed)
        out, why = [], []
        for k in self.co.people:
            plan, _, found = w.prepare(people, k)
            if found:
                why += ensemble.texts(k, found)
            else:
                out.append(plan[2])
        return out, why

    def inputs(self, schedules: Sequence, t: float) -> tuple[dict, list[str]]:
        each = [treatment.after_presentation(self.c, sch, self.plan, t) for sch in schedules]
        out, differ = {}, []
        for name in each[0]:
            vals = [e[name] for e in each]
            if all(v == vals[0] for v in vals):
                out[name] = vals[0]
            elif all(isinstance(v, tuple) for v in vals):
                out[name] = tuple(float(np.mean([v[i] for v in vals])) for i in range(len(vals[0])))
                differ.append(name)
            else:
                out[name] = float(np.mean([float(v) for v in vals]))
                differ.append(name)
        return out, differ

    def walk_all(self, each=None) -> None:
        """``each(walker, items)``: the people's walks (``walk_to``; one item (plan, atol, times) per person who could
        be prepared) done elsewhere, in the order given, each as ``walk_to`` gives it on a walker built like this one."""
        import time as _time
        clock = _time.perf_counter()
        w = self.walker()
        people = draw_people(self.m.loaded.schema, self.g.n, self.g.seed)
        got: dict[float, list] = {t: [] for t in self.times}
        why: dict[float, list[str]] = {t: [] for t in self.times}
        holds: dict[float, set] = {t: set() for t in self.times}
        birth = -float(self.g.age_years) * HOURS_PER_YEAR
        schedules = []
        prepared, walked = {}, None
        if each is not None:   # every person prepared first (each from its own seed), then all the walks at once
            prepared = {k: w.prepare(people, k) for k in self.co.people}
            walked = iter(each(w, [(plan, self.g.atol, [plan[2].t_end + t for t in self.times])
                                   for plan, _, found in prepared.values() if not found]))
        for k in self.co.people:
            plan, _, found = prepared[k] if walked is not None else w.prepare(people, k)
            if found:
                for t in self.times:
                    why[t].append(f"第 {k} 人准备不了：" + "；".join(ensemble.texts(k, found)))
                continue
            sch = plan[2]
            schedules.append(sch)
            outs, stops = next(walked) if walked is not None else \
                walk_to(w, plan, self.g.atol, [sch.t_end + t for t in self.times])
            held = None
            for t in self.times:
                tg = sch.t_end + t
                if t < birth:
                    why[t].append(f"早于出生（就诊前 {-birth:.10g} h）：约定 6.2 细则「早于出生的所见」：属物理不可能的病例"
                                  "时间输入，停下报错")
                elif tg < sch.t_start:       # t6d 6.2: held at the person's walk start
                    held = held or held_state(w, plan, self.g.atol)
                    if held[0] is None:
                        why[t].append(f"第 {k} 人轨迹起点上的事件施加不了：" + "；".join(held[1]))
                    else:
                        got[t].append(held[0])
                        holds[t].add(sch.t_start - sch.t_end)
                elif tg in outs:
                    got[t].append(outs[tg])
                    holds[t].add(None)
                else:
                    why[t].append(f"第 {k} 人没走到这里：" + "；".join(stops))
        self.states = {}
        # t6e 6.2 「多人团的轨迹起点不齐」: each person held at their own start (got[t] above), the group's common start
        # the earliest of them; before it every person is held and the group's mean stays as it is there (hold =
        # that start); from it on the mean at t is the people's mix of held and walked states, walked from t
        cohort = traj_start(schedules)
        own = sorted({sch.t_start - sch.t_end for sch in schedules})
        if len(own) > 1:
            self.input_notes.append("人与人的病前轨迹起点不齐（" + "、".join(f"{x:.10g} h" for x in own) + "）：照约定 6.2 "
                                    f"细则各人保持在自己的起点，整团的共同起点取最早的 {cohort:.10g} h")
        for t in self.times:
            hold = cohort if (holds[t] and None not in holds[t]) else None
            if why[t] or len(got[t]) != len(self.co.people):
                self.states[t] = hypotheses.Start(problems=tuple(dict.fromkeys(why[t])) or ("没有状态",))
                continue
            self.states[t] = self.at(t, got[t], schedules, hold)
        self.seconds = _time.perf_counter() - clock

    def at(self, t: float, got: list, schedules, hold: float | None = None) -> hypotheses.Start:
        X = np.stack([y for y, _ in got])
        P = np.stack([p for _, p in got])
        common = P.all(axis=0)
        centre = np.where(common, np.nan_to_num(X).mean(axis=0), 0.0)
        D = np.where(common, np.nan_to_num(X) - centre, 0.0)
        basis = D.T @ self.co.U / self.co.sv
        if hold is not None:      # t6d 6.2: the inputs at the trajectory's start, held until it
            real, differ = self.inputs(schedules, hold)
            if differ:
                self.input_notes.append(f"{t:.10g} h（保持在 {hold:.10g} h）：人与人不同的输入取 {len(schedules)} 人的平均："
                                        + "、".join(differ))
            inputs0 = {n: ((v[0], 0.0) if isinstance(v, tuple) else v) for n, v in real.items()}
            moving = {n: v for n, v in real.items() if isinstance(v, tuple) and v[1] != 0.0}
            changes = ((integrate.Change(hold, inputs=moving),) if moving else ()) + self.plan.changes(self.c, hold,
                                                                                                    self.t_end)
            return hypotheses.Start(centre, basis, common, inputs0, changes, hold_until=hold)
        inputs0, differ = self.inputs(schedules, t)
        if differ:
            self.input_notes.append(f"{t:.10g} h：人与人不同的输入取 {len(schedules)} 人的平均：" + "、".join(differ))
        return hypotheses.Start(centre, basis, common, inputs0, self.plan.changes(self.c, t, self.t_end))

    def __call__(self, t: float) -> hypotheses.Start:
        if self.states is None:
            self.walk_all()
        t = float(t)
        if t not in self.states:
            return hypotheses.Start(problems=(f"{t:.10g} h 不在事先算好的起点里",))
        return self.states[t]


def walk_to(w: ensemble.Walker, plan, atol: np.ndarray, times: Sequence[float]):
    """One person's walk as ``Walker.walk_one`` does it (pieces between the schedule's jumps, the jumps at their
    times), stopped after the last of ``times`` (group clock) and read at each of them: ({t: (y, present)}, stops).

    ``Starts`` re-walks ``co.people`` up to ``last < sch.t_end`` with the same walker settings and ``Group.atol`` as
    ``ensemble.Walker.walk_one`` (same start, same jumps up to ``last``, same ``atol``; ``t_out`` only reads
    ``dense_output``): ``atol`` settles jumps and steps so the path matches ``walk_one``, while placement counts live
    in ``walk_one``'s tally (``Walker.snapped`` / ``Group.snapped``) and are not counted again here."""
    y, present, sch = plan[0].copy(), plan[1].copy(), plan[2]
    want = sorted(t for t in times if t >= sch.t_start)
    if not want:
        return {}, []
    last = want[-1]
    t = sch.t_start
    outs: dict[float, tuple[np.ndarray, np.ndarray]] = {}
    if t in want:
        outs[t] = (np.where(present, y, np.nan), present.copy())
    for t_j in sorted({j.t for j in sch.jumps if j.t <= last} | {last}):
        if t_j > t:
            here = [x for x in want if t < x <= t_j]
            r = integrate.run(w.c, y, present, t, t_j, inputs0=sch.inputs_at(w.c, t), changes=sch.changes(w.c, t, t_j),
                              t_out=here, rtol=w.rtol, atol=atol, solver=w.solver, jacobian=w.jacobian)
            for k, tk in enumerate(r.t):
                outs.setdefault(float(tk), (r.y[k].copy(), r.present[k].copy()))
            if r.stopped:
                return outs, [str(p) for p in r.stopped]
            y, present, t = np.where(r.present_end, r.y_end, 0.0), r.present_end.copy(), t_j
        for jump in (j for j in sch.jumps if j.t == t_j):
            from . import background
            found = background.apply_jump(w.c, y, present, jump, atol)
            if found:
                return outs, [str(p) for p in found]
    return outs, []



def pre_trajectory(st: Starts, names: Sequence[str]):
    """The pre-onset trajectory the onset-time prior reads (``disease.Trajectory``, group clock): the people's mean
    state at each start that has one and at presentation, the inputs ``names`` averaged over their schedules
    (clock = reference age + t / 8766 as ``disease.trajectory_of``)."""
    from . import disease as D
    if st.states is None:
        st.walk_all()
    schedules, _ = st.schedules()
    rows = [(t, s.centre, s.present) for t, s in sorted(st.states.items()) if not s.problems and s.hold_until is None]
    held = [(s.hold_until, s.centre, s.present) for _, s in sorted(st.states.items())
            if not s.problems and s.hold_until is not None]
    if held and held[0][0] not in {t for t, _, _ in rows} | {0.0}:
        rows.insert(0, held[0])       # t6d 6.2: the trajectory's start; before it the prior holds its first row
    rows.append((0.0, st.co.centre, st.co.present))
    t_end = schedules[0].t_end
    ts = np.array([t + t_end for t, _, _ in rows])
    y = np.stack([np.where(p, c, np.nan) for _, c, p in rows])
    pres = np.stack([p for _, _, p in rows])
    inputs = [{n: float(np.mean([(s.ref_age + tg / D.HOURS_PER_YEAR) if n == D.CLOCK else s.value(n, tg)
                                 for s in schedules])) for n in names} for tg in ts.tolist()]
    return D.Trajectory(ts, y, pres, inputs), t_end
