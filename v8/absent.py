"""Cells that are not there until something puts them there (写法约定 定稿 §1.3; 答问 7).

- ``linear`` + ``absent_by_default``: starts at exactly 0.0 and is an ordinary
  cell from then on (the program guards >= 0);
- ``log`` + ``absent_by_default``: starts *absent*: not integrated, read as
  physical 0 (see ``rhs``).  ``seed`` activates it with an initial ln C (the
  disease file's ``seed_log``, a later batch); seeding a cell that is already
  there adds the physical amounts, ln(e^u + e^seed).  A production flux, or a
  transfer's ``to`` end, that is strictly positive into an absent cell
  activates it at extinction_log + 0.5 (-1.5 when it has no extinction_log;
  both numbers are the convention's own words, 1.3).  It goes back to absent
  when its value is below its own ``extinction_log`` while d(ln C)/dt < 0.

The stored number of an absent cell is never read; results show it as nan.
"""
from __future__ import annotations

from typing import Mapping

import numpy as np
from scipy.optimize import brentq

from .flux_compile import ROLE_CODE, Compiled
from .problems import Problem

# 约定 1.3, written there as numbers: an absent log cell fed by a positive inflow starts at
# extinction_log + ACTIVATE_ABOVE_EXTINCTION, or at ACTIVATE_WITHOUT_EXTINCTION when it has no extinction_log.
ACTIVATE_ABOVE_EXTINCTION = 0.5
ACTIVATE_WITHOUT_EXTINCTION = -1.5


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
    """Activate one absent log cell with stored value ``value`` (= ln C0); a cell already there gets
    ln(e^u + e^value), the physical amounts added (约定 1.3, 7.2)."""
    index = c.index()
    if name not in index:
        return Problem("(播入)", None, name, "要播入的格不存在")
    i = index[name]
    place = c.cell_places[i]
    if c.scale[i] != 1:
        return Problem(place.file, place.line, name, "seed_log 只用于 scale: log 的格（约定 7.2）")
    if not np.isfinite(value):
        return Problem(place.file, place.line, name, f"播入值要是有限数，读到 {value!r}")
    y[i] = np.logaddexp(y[i], value) if present[i] else value
    present[i] = True
    return None


def activation_level(c: Compiled, i: int) -> float:
    """The stored value an absent log cell starts from when a positive inflow activates it (约定 1.3)."""
    if np.isfinite(c.extinction[i]):
        return float(c.extinction[i]) + ACTIVATE_ABOVE_EXTINCTION
    return ACTIVATE_WITHOUT_EXTINCTION


class Feeds:
    """The contributions that can activate an absent log cell: production fluxes and transfers' ``to`` ends."""

    def __init__(self, c: Compiled):
        role = c.x_role[c.k_flux]
        to_end = (role == ROLE_CODE["transfer"]) & (c.k_cell == c.x_to[c.k_flux]) & (c.k_cell != c.x_from[c.k_flux])
        k = np.flatnonzero(((role == ROLE_CODE["production"]) | to_end) & c.absent_log[c.k_cell])
        self.c, self.k_flux, self.k_cell = c, c.k_flux[k], c.k_cell[k]

    def inflow(self, flux: np.ndarray, present: np.ndarray) -> dict[int, float]:
        """Absent cell -> its largest feeding flux (only cells that have a feeding flux)."""
        out: dict[int, float] = {}
        for j, i in zip(self.k_flux.tolist(), self.k_cell.tolist()):
            if not present[i]:
                out[i] = max(out.get(i, -np.inf), float(flux[j]))
        return out

    def fed(self, flux: np.ndarray, present: np.ndarray) -> list[int]:
        """Absent cells some feeding flux pushes into with a value strictly > 0, by cell number."""
        return sorted(i for i, f in self.inflow(flux, present).items() if f > 0)


def below(c: Compiled, present: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Present cells that can go absent and are below their extinction_log."""
    with np.errstate(invalid="ignore"):
        return np.flatnonzero(present & c.absent_log & np.isfinite(c.extinction) & (y < c.extinction))


def crossing_time(sol, i: int, level: float, t_a: float, t_b: float, y_a: float) -> float:
    """First time in [t_a, t_b] the dense output of cell ``i`` reaches ``level`` (t_a when already below)."""
    if not y_a >= level:
        return t_a
    return brentq(lambda t: sol(t)[i] - level, t_a, t_b)
