"""Draw people from the population start exactly as written (约定 5).

Each person: every constitution axis is a standard normal; every cell's stored
value is ``mean + sum(loading * axis) + sd * own standard normal`` on the cell's
own storage scale.  For ``logit_normal`` cells the same sum is read on the logit
scale and the value is ``1 / (1 + e^-sum)`` (the convention says "normal on the
logit scale"; mean, sd and loadings are read as that normal's parameters).

The draw order is fixed (axes, then cells, each sorted by name) and the seed is
given by the caller, so the same files and seed give the same people.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .schema import NONNEG, UNIT, Schema


@dataclass(frozen=True)
class People:
    seed: int
    axes: tuple[str, ...]
    cells: tuple[str, ...]
    z: np.ndarray            # people x axes
    stored: np.ndarray       # people x cells, on each cell's storage scale (logit_normal: the 0..1 value)
    skipped: tuple[str, ...]  # cells whose population entry has a problem (no mean or sd)


def sampleable(s: Schema) -> tuple[list[str], list[str]]:
    ok, bad = [], []
    for name in sorted(s.pop):
        p = s.pop[name]
        (ok if p.mean is not None and p.sd is not None else bad).append(name)
    return ok, bad


def draw(s: Schema, n_people: int, seed: int) -> People:
    axes = sorted(s.axes)
    cells, skipped = sampleable(s)
    col = {a: i for i, a in enumerate(axes)}
    mean = np.array([s.pop[c].mean for c in cells], dtype=float)
    sd = np.array([s.pop[c].sd for c in cells], dtype=float)
    load = np.zeros((len(cells), len(axes)))
    for i, c in enumerate(cells):
        for axis, value in s.pop[c].loadings:
            load[i, col[axis]] = value
    rng = np.random.default_rng(seed)
    z = rng.standard_normal((n_people, len(axes)))
    own = rng.standard_normal((n_people, len(cells)))
    stored = mean + z @ load.T + own * sd
    logit = np.array([s.pop[c].distribution == "logit_normal" for c in cells], dtype=bool)
    stored[:, logit] = 1.0 / (1.0 + np.exp(-stored[:, logit]))
    return People(seed, tuple(axes), tuple(cells), z, stored, tuple(skipped))


def physical(scale: str, stored: float) -> float:
    """The value in the cell's own unit: e^u for log scales (约定 1.1), the value itself otherwise."""
    return math.exp(stored) if scale in ("log", "log_capacity") else stored


def outside(domain: str, scale: str, stored: float) -> bool:
    """True when a linear / signed value lies outside its category's domain (约定 1.2)."""
    if scale not in ("linear", "signed"):
        return False
    if domain == NONNEG:
        return stored < 0
    if domain == UNIT:
        return stored < 0 or stored > 1
    return False


def chance_outside(s: Schema, name: str) -> float | None:
    """Exact probability that the written normal puts this cell outside its domain.

    Only for linear / signed cells with a bounded domain written as ``normal``;
    None otherwise.  Uses the total spread sqrt(sd^2 + sum(loading^2)).
    """
    cell, p = s.cells[name], s.pop.get(name)
    if p is None or p.mean is None or p.sd is None or p.distribution != "normal":
        return None
    if cell.scale not in ("linear", "signed") or cell.domain not in (NONNEG, UNIT):
        return None
    spread = math.sqrt(p.sd ** 2 + sum(v ** 2 for _, v in p.loadings))
    below = _below(0.0, p.mean, spread)
    above = _below(-1.0, -p.mean, spread) if cell.domain == UNIT else 0.0  # P(X > 1) = P(-X < -1)
    return below + above


def _below(x: float, mean: float, spread: float) -> float:
    if spread == 0:
        return 1.0 if mean < x else 0.0
    return 0.5 * math.erfc((mean - x) / (spread * math.sqrt(2.0)))
