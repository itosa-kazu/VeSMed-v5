"""Rounding-level crossings of a cell's physical range: placed on the bound, counted (工头 12-14, batch 23n).

The solver only promises each cell to within the absolute tolerance it was
given (``atol``, e.g. ``ensemble.tolerances``).  A ``linear`` cell of a
non-negative category below 0, or of a 0-to-1 category outside [0, 1], by no
more than that cell's ``atol`` is therefore taken as sitting on the bound: its
value is put back on the bound and the walk goes on (the step is not
rejected).  Nothing inside the range is ever changed and the tolerance is the
one the caller gave, never widened.  A cell further outside than its ``atol``
is left as it is, for ``guard`` to stop the walk by name as before.

Every placement is counted per cell in a *tally*: ``{cell: [times, largest
distance outside, the cell's atol]}`` (plain lists, so a tally goes into JSON).
Each report prints the tally at its end, "0 次" when there was none.
This is about computing stably; it carries no medical meaning.
"""
from __future__ import annotations

from typing import Iterable, Mapping

import numpy as np

HEAD = ("舍入贴边（某格出了它的物理范围、出界的量不超过这一格的积分绝对容差 atol 的，当作落在边界上："
        "值放回边界、接着走，不拒步；出界的量大于 atol 的照旧按名停）")


def outside(c, y: np.ndarray, present: np.ndarray) -> list[tuple[int, float, int]]:
    """(cell, the bound it is past, outward sign) for every present linear cell outside its physical range."""
    lin = present & (c.scale == 0)
    out = [(i, 0.0, -1) for i in np.flatnonzero(lin & (c.domain >= 1) & (y < 0)).tolist()]
    out += [(i, 1.0, +1) for i in np.flatnonzero(lin & (c.domain == 2) & (y > 1)).tolist()]
    return sorted(out)


def settle(c, y: np.ndarray, present: np.ndarray, atol: np.ndarray) -> list[tuple[int, float]]:
    """Put every cell outside its range by at most its atol back on the bound (in place); [(cell, distance)]."""
    placed = []
    for i, bound, sign in outside(c, y, present):
        distance = (y[i] - bound) * sign
        if distance <= atol[i]:
            y[i] = bound
            placed.append((i, float(distance)))
    return placed


def note(tally: dict, c, placed: Iterable[tuple[int, float]], atol: np.ndarray) -> None:
    for i, distance in placed:
        entry = tally.setdefault(c.cells[i], [0, 0.0, float(atol[i])])
        entry[0] += 1
        entry[1] = max(entry[1], distance)


def merge(into: dict, more: Mapping) -> dict:
    for name, (count, worst, atol) in more.items():
        entry = into.setdefault(name, [0, 0.0, atol])
        entry[0] += count
        entry[1] = max(entry[1], worst)
    return into


def total(tally: Mapping) -> int:
    return sum(v[0] for v in tally.values())


def lines(tally: Mapping, label: Mapping[str, str] | None = None) -> list[str]:
    """The report section: one line per cell (most placements first), or "0 次"."""
    n = total(tally)
    if not n:
        return [f"{HEAD}：0 次。"]
    out = [f"{HEAD}：共 {n} 次，{len(tally)} 个格。"]
    for name in sorted(tally, key=lambda k: (-tally[k][0], k)):
        count, worst, atol = tally[name]
        shown = f"{name}（{label[name]}）" if label and label.get(name) else name
        out.append(f"- {shown}：{count} 次，最大出界量 {worst:.3g}（这一格的 atol = {atol:.3g}）")
    return out
