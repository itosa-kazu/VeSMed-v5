"""Cells that are not there until something puts them there (写法约定 定稿 §1.3; 答问 7).

- ``linear`` + ``absent_by_default``: starts at exactly 0.0 and is an ordinary
  cell from then on (the program guards >= 0);
- ``log`` + ``absent_by_default``: starts *absent*: not integrated, read as
  physical 0 (see ``rhs``).  ``seed`` activates it with an initial ln C (the
  disease file's ``seed_log``, a later batch); it goes back to absent when its
  value is below its own ``extinction_log`` while d(ln C)/dt < 0.

The stored number of an absent cell is never read; results show it as nan.
"""
from __future__ import annotations

from typing import Mapping

import numpy as np
from scipy.optimize import brentq

from .flux_compile import Compiled
from .problems import Problem


def initial_state(c: Compiled, values: Mapping[str, float]) -> tuple[np.ndarray, np.ndarray, list[Problem]]:
    """(stored values, present mask, problems) from starting values given by name."""
    y = np.zeros(c.n)
    present = ~c.absent_log
    problems = []
    index = c.index()
    for name in sorted(values):
        if name not in index:
            problems.append(Problem("(起点)", None, name, "起点里给了一个不存在的格"))
            continue
        i = index[name]
        if c.absent_log[i] or c.absent_zero[i]:
            place = c.cell_places[i]
            problems.append(Problem(place.file, place.line, name, "这格标了 absent_by_default，起点由约定 1.3 定"
                                    "（linear 为 0.0，log 为不在），不收外给的值"))
            continue
        y[i] = values[name]
    for i in np.flatnonzero(~c.absent_log & ~c.absent_zero).tolist():
        if c.cells[i] not in values:
            place = c.cell_places[i]
            problems.append(Problem(place.file, place.line, c.cells[i], "起点里没有这一格的值"))
    return y, present, problems


def seed(c: Compiled, y: np.ndarray, present: np.ndarray, name: str, value: float) -> Problem | None:
    """Activate one absent log cell with stored value ``value`` (= ln C0)."""
    index = c.index()
    if name not in index:
        return Problem("(播入)", None, name, "要播入的格不存在")
    i = index[name]
    place = c.cell_places[i]
    if not c.absent_log[i]:
        return Problem(place.file, place.line, name, "只有 log + absent_by_default 的格能播入（约定 1.3）")
    if present[i]:
        return Problem(place.file, place.line, name, "这格已经在了；约定 1.3 / 7.2 只说播入不在的格，没说在的时候再播是什么意思")
    if not np.isfinite(value):
        return Problem(place.file, place.line, name, f"播入值要是有限数，读到 {value!r}")
    y[i] = value
    present[i] = True
    return None


def below(c: Compiled, present: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Present cells that can go absent and are below their extinction_log."""
    with np.errstate(invalid="ignore"):
        return np.flatnonzero(present & c.absent_log & np.isfinite(c.extinction) & (y < c.extinction))


def crossing_time(sol, i: int, level: float, t_a: float, t_b: float, y_a: float) -> float:
    """First time in [t_a, t_b] the dense output of cell ``i`` reaches ``level`` (t_a when already below)."""
    if not y_a >= level:
        return t_a
    return brentq(lambda t: sol(t)[i] - level, t_a, t_b)
