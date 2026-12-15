"""Checkpoints of the walk before its first onset, shared by the walks of one forward (fast2 交回第 17 行).

Within one forward (``laplace.walk``: the same model, start, inputs, changes, output times and tolerances) the walks
of every θ that gives the same y0 and S0 (every θ of the first pass, where v is held) are, before their earliest
onset, one walk: they differ only in where that onset ends the segment it falls in, and so in the steps cut to land
on it.  Each walk therefore keeps, at the top of the step loop of ``integrate_sens.Walk.segment`` whenever the last
trial was accepted (and at each segment's start), everything the walk reads from there on (``STORED``), and on the
way every step size it decided: a segment's first step before it is cut to the room left, then each trial's free
size, the next output time, the size taken and where it lands.  A later walk replays those decisions with its own
marks (land = min(next mark, next output), h = min(free size, land − t)): up to the first decision that comes out
different every trial is the one it would take itself, so it takes up the last checkpoint before that decision and
before its own earliest onset, puts the state back and walks on from there.  The SensResult is the same, byte for
byte, as the walk from the start (the step counts included: they are kept with the state).  Nothing is kept from
the first onset on (an onset may swap the system, and its time and size are what the fit moves).

Every attribute of the walk's objects is either kept (``STORED``, with how it is copied) or named in
``NOT_STORED`` with the reason it need not be; ``tests/v8/test_walk_ckpt.py`` checks that no attribute is in
neither list and that none of those not kept, other than evaluations kept by their exact inputs and the step's
own factorization, is written by a walk before its first onset.
"""
from __future__ import annotations

import bisect
import math
from collections import OrderedDict
from dataclasses import dataclass, field

import numpy as np

from .rhs import Inputs

USE = True    # laplace.walk's default: its forwards keep checkpoints (results byte for byte the same either way)
KEEP = 1      # histories kept per forward, by start (y0, S0, ...): the first pass holds v, so one.  Not a model number

# Kept, per class of the walk's objects: attribute -> how it is copied.  "value": immutable, or never written in
# place once made (the Jacobian kept for a step that read non-finite entries).
STORED: dict[str, dict[str, str]] = {
    "Walk": {"h": "value", "held": "dict", "owner": "dict", "switches": "list", "snaps": "dict", "stats": "dict",
             "out": "list"},
    "Rhs": {"present": "array", "inputs": "inputs", "calls": "value"},
    "AnalyticJacobian": {"last_finite": "value", "stale": "value"},
}

ONSET = "only an onset swaps it (Walk.use); nothing is kept from the first onset on"
FIXED = "fixed for the whole walk before its first step, and part of the history's key"
BUILT = "built from the compiled model when the object is made, never written after"
MEMO = "evaluations kept by their exact inputs: recomputing gives the same bytes, only slower"
FACTOR = "the step's factorization: every trial factors W before anything solves with it"
SHARED = "the walk's own stats dict (the same object), kept with the walk"
TAPE = "the recorder of checkpoints itself"
HALT = ("how the walk stopped (ode_halt.Halt): written only when it stops, and a walk goes no further after that, so "
        "no checkpoint is taken after it is written; a walk taken up from a checkpoint starts with none")
OBJECT = "the walk's object, never replaced before an onset; its own fields are listed under its class"
NATIVE = ("the machine-code plan (native.attach, None with VESMED_V8_NATIVE off): tables made once from the compiled "
          "model when the object is made and only read after; the kernel makes its work arrays afresh on every call "
          "and keeps nothing between calls")

LAYOUT = ("sparse layouts by the (row, column) pattern they are made from (jacobian.CscLayout / ShiftLayout): "
          "made again from the same pattern they are the same arrays, so they only save time")

# Not kept, with the reason.  Reasons other than MEMO, FACTOR, SHARED, TAPE, LAYOUT and HALT promise that a walk before
# its first onset does not write the attribute (the test holds every attribute to that).
NOT_STORED: dict[str, dict[str, str]] = {
    "Walk": {"c": ONSET, "reads": ONSET, "rhs": ONSET, "jac": ONSET, "feeds": ONSET, "linear": OBJECT,
             "rtol": FIXED, "atol": FIXED, "m": FIXED, "dfdp": FIXED, "every": FIXED, "known": FIXED, "tape": TAPE,
             "rest": FIXED, "max_steps": FIXED, "own_jacobian": FIXED, "halt": HALT},
    "Rhs": {name: BUILT for name in ("c", "n", "part_groups", "factor_groups", "prod_order", "prod_starts",
                                     "prod_owner", "add", "parts_per_factor", "transfer", "eq", "rate", "eq_convert",
                                     "algebra")} | {"memo": MEMO, "native": NATIVE},
    "AnalyticJacobian": {name: BUILT for name in (
        "c", "rhs", "n", "rows", "cols", "first_derived", "width", "part_groups", "factor_groups", "derived_cols",
        "block_cols", "order", "at_pos", "not_last", "pair_contrib", "pair_part", "eq_contrib", "add_gate_term",
        "eq_ln")} | {"memo": MEMO, "native": NATIVE, "layouts": LAYOUT, "shifts": LAYOUT},
    "Linear": {"kind": FIXED, "stats": SHARED, "lu": FACTOR, "W": FACTOR, "d": FACTOR, "fac": FACTOR},
    "Feeds": {"c": BUILT, "k_flux": BUILT, "k_cell": BUILT},
}
WRITTEN = (MEMO, FACTOR, SHARED, TAPE, LAYOUT, HALT)   # reasons under which a walk may write an attribute it does not keep


def parts(w) -> dict[str, object]:
    """The walk's objects by class name (those the lists above speak of)."""
    return {"Walk": w, "Rhs": w.rhs, "AnalyticJacobian": w.jac, "Linear": w.linear, "Feeds": w.feeds}


def _copy(v, how: str):
    if how == "dict":
        return dict(v)
    if how == "list":
        return list(v)
    if how == "array":
        return np.array(v, copy=True)
    if how == "inputs":
        return Inputs(np.array(v.value, copy=True), np.array(v.slope, copy=True), v.since)
    return v


def save(w) -> dict[tuple[str, str], object]:
    objs = parts(w)
    return {(cls, name): _copy(getattr(objs[cls], name), how)
            for cls, table in STORED.items() for name, how in table.items()}


def restore(w, state: dict[tuple[str, str], object]) -> None:
    objs = parts(w)
    for (cls, name), v in state.items():
        how = STORED[cls][name]
        if cls == "Walk" and name == "stats":     # one dict shared with the walk's Linear: filled in place
            w.stats.clear()
            w.stats.update(v)
        else:
            setattr(objs[cls], name, _copy(v, how))


@dataclass
class Checkpoint:
    t: float                  # the walk's time at the top of the step loop
    start: float              # the start of the segment it is in (the marks at that time are done)
    at: int                   # its place among the history's events
    y: np.ndarray
    S: np.ndarray
    outs: list[float]         # output times not yet reached
    f0: np.ndarray | None     # f, J, T at (t, y) when the loop has them (None: evaluated afresh at the top)
    J: object
    T: np.ndarray | None
    state: dict


@dataclass
class Resume:
    """A checkpoint put back: the loop's own variables, fresh copies for the walk to write into."""
    t: float
    start: float
    y: np.ndarray
    S: np.ndarray
    outs: list[float]
    f0: np.ndarray | None
    J: object
    T: np.ndarray | None


class Tape:
    """What one walk records before its first onset: ("seg", start), ("first", t, h0, h), ("trial", t, h_free,
    ahead, h, land) and ("cp", Checkpoint), in the order they happen."""

    def __init__(self, events=(), start: float | None = None, reach: float = -math.inf):
        self.events, self.start, self.reach = list(events), start, reach

    def segment(self, t: float) -> None:
        self.events.append(("seg", t))
        self.start = t

    def first(self, t: float, h0: float, h: float) -> None:
        self.events.append(("first", t, h0, h))

    def trial(self, t: float, h_free: float, ahead: float, h: float, land: float) -> None:
        self.events.append(("trial", t, h_free, ahead, h, land))

    def top(self, w, t: float, y, S, outs, f0, J, T) -> None:
        have = f0 is not None
        cp = Checkpoint(t, self.start, len(self.events), np.array(y, copy=True), np.array(S, copy=True), list(outs),
                        np.array(f0, copy=True) if have else None, J if have else None,
                        np.array(T, copy=True) if have else None, save(w))
        self.events.append(("cp", cp))
        self.reach = t


def find(events, marks: list[float], t_stop: float, first_onset: float) -> Checkpoint | None:
    """The last checkpoint a walk with these mark times (sorted) and this earliest onset reaches by the same trials."""
    best, t_b = None, None
    for ev in events:
        kind = ev[0]
        if kind == "seg":
            i = bisect.bisect_right(marks, ev[1])
            t_b = marks[i] if i < len(marks) else t_stop
        elif kind == "first":
            _, t, h0, h = ev
            if min(h0, t_b - t) != h:
                break
        elif kind == "trial":
            _, t, h_free, ahead, h, land = ev
            land2 = min(t_b, ahead)
            h2 = min(h_free, land2 - t)
            on, on2 = h == land - t, h2 == land2 - t
            if h2 != h or on2 != on or (on and land2 != land):
                break
        else:
            cp = ev[1]
            if not cp.t < first_onset:
                break
            best = cp
    return best


@dataclass
class Cache:
    """One forward's histories (``laplace.walk`` makes one per forward): key -> the Tape that reached furthest."""
    keep: int = KEEP
    histories: OrderedDict = field(default_factory=OrderedDict)
    counts: dict = field(default_factory=lambda: dict(walks=0, resumed=0, steps=0, steps_skipped=0, rejected=0,
                                                      rejected_skipped=0))
    _key: object = None
    _tape: Tape | None = None

    def start(self, w, key, marks: list[float], first_onset: float, t_stop: float) -> Resume | None:
        """Before the walk's first step (its marks at t0 not yet done): find a checkpoint, put its state back into
        ``w`` and give the loop's variables (None: walk from the start).  Either way ``w`` records from here."""
        self.counts["walks"] += 1
        hist = self.histories.get(key)
        cp = find(hist.events, marks, t_stop, first_onset) if hist is not None else None
        if hist is not None:
            self.histories.move_to_end(key)
        self._key = key
        if cp is None:
            self._tape = w.tape = Tape()
            return None
        self._tape = w.tape = Tape(hist.events[:cp.at + 1], cp.start, cp.t)
        restore(w, cp.state)
        self.counts["resumed"] += 1
        self.counts["steps_skipped"] += cp.state[("Walk", "stats")]["steps"]
        self.counts["rejected_skipped"] += cp.state[("Walk", "stats")]["rejected"]
        return Resume(cp.t, cp.start, np.array(cp.y, copy=True), np.array(cp.S, copy=True), list(cp.outs),
                      None if cp.f0 is None else np.array(cp.f0, copy=True), None if cp.J is None else cp.J.copy(),
                      None if cp.T is None else np.array(cp.T, copy=True))

    def finish(self, w) -> None:
        """After the walk: keep its history if it reached further than the one kept for its key."""
        tape, key = self._tape, self._key
        self._tape = self._key = None
        w.tape = None
        self.counts["steps"] += w.stats["steps"]
        self.counts["rejected"] += w.stats["rejected"]
        if tape is None or tape.reach == -math.inf:
            return
        old = self.histories.get(key)
        if old is None or tape.reach > old.reach:
            self.histories[key] = tape
            self.histories.move_to_end(key)
        while len(self.histories) > self.keep:
            self.histories.popitem(last=False)
