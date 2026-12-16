"""A group of sample people walked from the reference age to the presentation age (DESIGN §5; 写法约定 t3 §5, §6).

Each person: drawn from the population start (``population.draw``), given a
whole background (reported items as given, the rest from the prior,
``background.draw``), shifted at the reference age (``baseline_shifts``), then
walked forward piece by piece: the solver runs between event times, the
events' actions act on the state at their time, input switches are breakpoints
inside a piece.  A person whose walk leaves a cell's domain (or anything the
walk names) stops there; the group keeps every other person and lists, per
person, which cell, which time, which fluxes.  Nothing is clipped or changed.

Absolute tolerance per cell comes from this group's own size of each cell at
the reference age (the median |value| over the people); a log-stored cell uses
one unit of its logarithm, a cell that is 0 for everyone uses ``integrate.ATOL``.

A group is cached by (model files, v8 code, age, reported background, number of
people, seed, solver settings): the same key gives back the stored arrays.

The people's walks are independent of each other: ``each`` (``ask_pool.Pool.group_people``) may walk them on other
processes; it gives back, in the people's order, what ``Walker.walk_one`` gives for each, so the group is the same.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from . import absent, background, integrate, manifest, rounding, treatment
from .background import Item, Schedule
from .background_schema import Model, load
from .flux_compile import Compiled
from .population import draw as draw_people
from .problems import Problem

LOG_UNIT = 1.0   # the size a log-stored cell's tolerance scales with: an absolute error e in ln C is a relative error e in C
CACHE_VERSION = 2   # bump when the cached layout changes (a file-format number, not a model number)


@dataclass
class Group:
    key: str
    age_years: float
    ref_age: float
    n: int
    seed: int
    cells: tuple[str, ...]
    start: np.ndarray                     # people x cells after the baseline shifts (nan = absent)
    end: np.ndarray                       # people x cells at presentation (nan = absent, or the person stopped)
    present: np.ndarray                   # people x cells at presentation
    stopped: dict[int, list[str]]         # person -> what stopped the walk (file:line: where: what)
    backgrounds: list[dict[str, Any]]     # person -> {input: its numbers} for every input present
    atol: np.ndarray
    seconds: float
    from_cache: bool = False
    stats: dict[str, int] = field(default_factory=dict)
    snapped: dict[int, dict] = field(default_factory=dict)   # person -> rounding tally (``rounding``)

    def snapped_total(self) -> dict:
        out: dict = {}
        for k in sorted(self.snapped):
            rounding.merge(out, self.snapped[k])
        return out

    @property
    def ok(self) -> np.ndarray:
        return np.array([k not in self.stopped for k in range(self.n)], dtype=bool)

    def digest(self) -> str:
        h = hashlib.sha256()
        for a in (self.start, self.end, self.present):
            h.update(np.ascontiguousarray(a).tobytes())
        h.update(json.dumps([self.stopped, self.backgrounds], sort_keys=True, ensure_ascii=False).encode("utf-8"))
        return h.hexdigest()


def group_key(fingerprint: Mapping[str, str], age: float, reported: Mapping, n: int, seed: int, rtol: float,
              solver: str, jacobian: str = integrate.JACOBIAN, treatments: Sequence[Mapping] = ()) -> str:
    keyed = {"version": CACHE_VERSION, "model": fingerprint["model_combined"], "code": fingerprint["code_combined"],
             "age": age, "reported": reported, "n": n, "seed": seed, "rtol": rtol, "solver": solver,
             "jacobian": jacobian}
    if treatments:   # batch 5: treatments declared as on before presentation (约定 6.3 第 4 条)
        keyed["treatments"] = [dict(e) for e in treatments]
    text = json.dumps(keyed, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def walk(root: Path, age_years: float, reported: Mapping[str, Mapping[str, Any]], n: int, seed: int,
         cache_dir: Path | None = None, solver: str = integrate.SOLVER, rtol: float = integrate.RTOL,
         model: Model | None = None, jacobian: str = integrate.JACOBIAN,
         treatments: Sequence[Mapping] = (), each=None) -> tuple[Group | None, list[Problem]]:
    """The group for one presentation age and one reported background; (None, problems) when it cannot start.

    ``treatments``: the case's treatment entries (约定 8 第 1 条); those on before presentation are on in the walk.
    ``each``: walks the people elsewhere (``Walker.run``).
    """
    model = model or load(Path(root))
    if model.compiled is None:
        return None, list(model.problems) or [Problem("(模型)", None, "", "没有编译结果")]
    ages = sorted({a for a, _ in model.loaded.schema.reference_ages})
    if len(ages) != 1:
        return None, [Problem("(模型)", None, "", f"reference_age_years 要恰好一个值，读到 {ages}")]
    plan, found = treatment.read(model.treatments, treatments, age_t0=age_years, ref_age=float(ages[0]))
    if found:
        return None, found
    key = group_key(manifest.build(Path(root)), age_years, reported, n, seed, rtol, solver, jacobian, treatments)
    if cache_dir is not None and (Path(cache_dir) / f"{key}.npz").exists():
        return read_cache(Path(cache_dir), key), []
    clock = time.perf_counter()
    g = Walker(model, float(ages[0]), age_years, reported, n, seed, solver, rtol, jacobian, plan).run(key, each)
    g.seconds = time.perf_counter() - clock
    if cache_dir is not None:
        write_cache(Path(cache_dir), g)
    return g, []


class Walker:
    def __init__(self, model: Model, ref: float, age: float, reported: Mapping, n: int, seed: int,
                 solver: str = integrate.SOLVER, rtol: float = integrate.RTOL, jacobian: str = integrate.JACOBIAN,
                 plan: "treatment.Plan | None" = None):
        self.m, self.c, self.bg = model, model.compiled, model.background
        self.ref, self.age, self.reported, self.n, self.seed = ref, age, reported, n, seed
        self.solver, self.rtol, self.jacobian = solver, rtol, jacobian
        self.plan = plan   # batch 5: the case's treatments (None or empty: every input.* is 0.0, 约定 6.3 第 4 条)
        self.stats: dict[str, int] = {}
        self.snapped: dict[int, dict] = {}

    def run(self, key: str, each=None) -> Group:
        """``each(walker, plans, atol)``: the people's walks done elsewhere, one (y, present, problems, stats, rounding
        tally) per plan in the order given, each as ``walk_one`` gives it on a walker built like this one."""
        c, n = self.c, self.n
        people = draw_people(self.m.loaded.schema, n, self.seed)
        start = np.full((n, c.n), np.nan)
        stopped: dict[int, list[str]] = {}
        plans: list[tuple[np.ndarray, np.ndarray, Schedule] | None] = []
        backgrounds = []
        for k in range(n):
            plan, items, found = self.prepare(people, k)
            backgrounds.append(numbers(items))
            plans.append(None if found else plan)
            if found:
                stopped[k] = texts(k, found)
            else:
                start[k] = np.where(plan[1], plan[0], np.nan)
        atol = tolerances(c, start, self.rtol)
        end = np.full((n, c.n), np.nan)
        present = np.zeros((n, c.n), dtype=bool)
        todo = [k for k, plan in enumerate(plans) if plan is not None]
        walked = dict(zip(todo, each(self, [plans[k] for k in todo], atol))) if each is not None else None
        for k, plan in enumerate(plans):
            if plan is None:
                continue
            if walked is None:
                y, p, found = self.walk_one(plan, atol, self.snapped.setdefault(k, {}))
            else:
                y, p, found, stats, self.snapped[k] = walked[k]
                for name, v in stats.items():
                    self.stats[name] = self.stats.get(name, 0) + v
            if not self.snapped[k]:
                del self.snapped[k]
            if found:
                stopped[k] = texts(k, found)
                continue
            end[k], present[k] = np.where(p, y, np.nan), p
        return Group(key, self.age, self.ref, n, self.seed, c.cells, start, end, present, stopped, backgrounds, atol,
                     0.0, stats=dict(sorted(self.stats.items())), snapped=self.snapped)

    def prepare(self, people, k: int):
        """Population values, background, baseline shifts: the state at the reference age."""
        c = self.c
        items, found = background.draw(self.bg, self.ref, self.age, self.reported, self.seed, k)
        sch, more = background.schedule(self.bg, items, self.ref, self.age)
        if self.plan is not None:
            treatment.into_schedule(sch, self.plan, self.m.config)
        y, present, first = absent.initial_state(c, dict(zip(people.cells, people.stored[k].tolist())))
        found = found + more + first
        if not found:
            found = background.apply_shifts(c, y, present, self.bg.shifts, sch.at_reference)
        return (y, present, sch), items, found

    def walk_one(self, plan, atol: np.ndarray, tally: dict | None = None) -> tuple[np.ndarray, np.ndarray, list[Problem]]:
        """Pieces between event times; each event's actions at its time (6.3.2); rounding placements into ``tally``.
        The walk starts at the reference age, or (presentation below it, t5c 6.2) at the start of the short window."""
        tally = {} if tally is None else tally
        y, present, sch = plan[0].copy(), plan[1].copy(), plan[2]
        t = sch.t_start
        for t_j in sorted({j.t for j in sch.jumps} | {sch.t_end}):
            if t_j > t:
                r = integrate.run(self.c, y, present, t, t_j, inputs0=sch.inputs_at(self.c, t),
                                  changes=sch.changes(self.c, t, t_j), rtol=self.rtol, atol=atol, solver=self.solver,
                                  jacobian=self.jacobian)
                for name, v in r.stats.items():
                    self.stats[name] = self.stats.get(name, 0) + v
                rounding.merge(tally, r.snapped)
                if r.stopped:
                    return r.y_end, r.present_end, r.stopped
                y, present, t = np.where(r.present_end, r.y_end, 0.0), r.present_end.copy(), t_j
            for jump in (j for j in sch.jumps if j.t == t_j):
                placed: list[tuple[int, float]] = []
                found = background.apply_jump(self.c, y, present, jump, atol, placed)
                rounding.note(tally, self.c, placed, atol)
                if found:
                    return y, present, found
        return y, present, []


def tolerances(c: Compiled, start: np.ndarray, rtol: float) -> np.ndarray:
    """Per cell: rtol x (median |value| over the group at the reference age); log cells rtol x LOG_UNIT."""
    atol = np.full(c.n, integrate.ATOL)
    with np.errstate(all="ignore"):
        rows = np.abs(start[np.isfinite(start).any(axis=1)]) if len(start) else start
        size = np.array([np.median(col[np.isfinite(col)]) if np.isfinite(col).any() else 0.0 for col in rows.T]) \
            if rows.size else np.zeros(c.n)
    use = np.isfinite(size) & (size > 0)
    atol[use] = rtol * size[use]
    atol[np.isin(c.scale, (1, 2))] = rtol * LOG_UNIT
    return atol


def texts(k: int, problems: list[Problem]) -> list[str]:
    return [f"第 {k} 个人: {p.text()}" for p in problems]


def numbers(items: Mapping[str, Item]) -> dict[str, Any]:
    return {name: {"reported": it.reported, "when": it.when, "xi": it.xi, "segments": [list(s) for s in it.segments]}
            for name, it in sorted(items.items()) if it.present}


# ------------------------------------------------------------------ cache ---

def write_cache(cache_dir: Path, g: Group) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    meta = {"key": g.key, "age_years": g.age_years, "ref_age": g.ref_age, "n": g.n, "seed": g.seed,
            "cells": list(g.cells), "stopped": {str(k): v for k, v in g.stopped.items()},
            "backgrounds": g.backgrounds, "seconds": g.seconds, "stats": g.stats,
            "snapped": {str(k): v for k, v in g.snapped.items()}}
    tmp = cache_dir / f"{g.key}.tmp.npz"
    np.savez(tmp, start=g.start, end=g.end, present=g.present, atol=g.atol,
             meta=np.frombuffer(json.dumps(meta, sort_keys=True, ensure_ascii=False).encode("utf-8"), dtype=np.uint8))
    os.replace(tmp, cache_dir / f"{g.key}.npz")


def read_cache(cache_dir: Path, key: str) -> Group:
    with np.load(cache_dir / f"{key}.npz") as z:
        meta = json.loads(z["meta"].tobytes().decode("utf-8"))
        return Group(meta["key"], meta["age_years"], meta["ref_age"], meta["n"], meta["seed"], tuple(meta["cells"]),
                     z["start"], z["end"], z["present"], {int(k): v for k, v in meta["stopped"].items()},
                     meta["backgrounds"], z["atol"], meta["seconds"], True, meta["stats"],
                     {int(k): v for k, v in meta["snapped"].items()})
