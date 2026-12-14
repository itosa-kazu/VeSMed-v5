"""The entry's independent walks on several processes (``v8.ask --workers``): steps 2 and 4/6, the search's passes
(``hypotheses.search(runner=)``) and steps 8-11.

The pool is opened when the entry starts; each worker loads the model once (``_init``).  Steps 2 and 4/6 hand their
people's walks to the workers, all at once (``group_people``: ``ensemble.Walker.walk_one``; ``start_people``:
``ask_start.walk_to``), each on a walker built with the entry's walker's arguments (``walker_args``), and take them
back in the people's order, so the group and the starts are the ones the entry walks alone.  After steps 4/6 the
entry writes its group and starts once (``give``); on its first search task each worker builds from them the same
problem the entry builds (``ask.run`` up to the search with those given, same case, model, people, seed and cache;
``_problem``), so a pass gives there exactly what it gives in the entry's own process.  The first passes of the
background and every single are independent: all of them are handed out at once and put back in the order of the
keys.  A refinement depends on the records the search holds when it asks; the keys the search may ask next
(``ahead``) are started early on idle workers, each with the records as they were then, and a started one is used
only when those records are, byte for byte, the ones the search holds when it asks (else it is computed again from
those).  So the order of decisions and every number are the ones the search makes alone; only the wall time differs.

After the search the same workers walk the independent walks of steps 8-11 (``walks``: one per mixture component,
per hypothesis compared; ``log_joints``: the audit's samples, a batch at a time): each is one walk of the problem the
worker holds, handed out at once and taken back in the order asked, so the numbers are those of the walks in order.
"""
from __future__ import annotations

import hashlib
import os
import pickle
import shutil
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from typing import Callable, Mapping, Sequence

from . import hypotheses, laplace

_HOLD: dict = {}


def _init(setup: tuple, given: str) -> None:
    """A worker: the model loaded once, as step 0 loads it; the search's problem is built on first use."""
    from . import disease
    _HOLD["setup"], _HOLD["given"] = setup, given
    _HOLD["dm"] = disease.load(setup[1])


def _ready() -> int:
    return os.getpid()


def _problem():
    """The entry's problem, built here as the entry built it (``ask.run`` up to the search), with the model loaded at
    start and the group and starts the entry wrote after steps 4/6 (``Pool.give``) instead of walking them again."""
    if "problem" not in _HOLD:
        from . import ask
        with open(_HOLD["given"], "rb") as f:
            given = pickle.load(f)
        ask.run(*_HOLD["setup"], hold=_HOLD, given=dict(given, dm=_HOLD["dm"]))
    return _HOLD["problem"]


def walker_args(w) -> tuple:
    """``ensemble.Walker``'s arguments after the model, read off the entry's walker ``w``."""
    return w.ref, w.age, w.reported, w.n, w.seed, w.solver, w.rtol, w.jacobian, w.plan


def _walker(args: tuple):
    from . import ensemble
    return ensemble.Walker(_HOLD["dm"].model, *args)


def _group_person(args: tuple, plan, atol):
    """Step 2: one person of the group walked to presentation (``Walker.walk_one``), with that walk's counts and
    rounding tally."""
    w = _walker(args)
    tally: dict = {}
    y, p, found = w.walk_one(plan, atol, tally)
    return y, p, found, w.stats, tally


def _start_person(args: tuple, plan, atol, times):
    """Steps 4/6: one person walked to the earlier starts (``ask_start.walk_to``)."""
    from . import ask_start
    return ask_start.walk_to(_walker(args), plan, atol, times)


def _first(key: hypotheses.Key, tol: float) -> hypotheses.Record:
    p = _problem()
    return hypotheses.first_pass(p, p.candidate(key), tol)


def _refine(key: hypotheses.Key, payload: bytes, tol: float) -> tuple[hypotheses.Record, bool]:
    p = _problem()
    r, base, members = pickle.loads(payload)
    return hypotheses.refined(p, p.candidate(key), r, base, members, tol)


def _forward(key: hypotheses.Key, times: tuple, sens: bool):
    held = _HOLD.setdefault("forwards", {})
    if (key, times, sens) not in held:
        p = _problem()
        held[(key, times, sens)] = p.forward_at(p.candidate(key).hypothesis, times, sens=sens)
    return held[(key, times, sens)]


def _walk(key: hypotheses.Key, times: tuple, sens: bool, theta):
    """One walk of steps 8-11 (posterior.walk_components, per_finding): the Course at θ."""
    return _forward(key, times, sens)(theta)


def _log_joint(key: hypotheses.Key, theta):
    """One audit sample (audit_is.audit_hypothesis): L(θ) by a values-only walk at the findings' times."""
    p = _problem()
    priors = _HOLD.setdefault("priors", {})
    if key not in priors:
        priors[key] = laplace.joint(p.v_prior, p.d, p.candidate(key).hypothesis)
    return laplace.log_joint(theta, _forward(key, tuple(p.likelihood.times), False), p.likelihood, priors[key])


def payload(key: hypotheses.Key, rec: Mapping) -> bytes:
    """What a refinement of ``key`` reads from the search's records: its own, the background's, its members'."""
    members = [rec[(m,)] for m in key] if len(key) > 1 else []
    return pickle.dumps((rec[key], rec[()], members), protocol=pickle.HIGHEST_PROTOCOL)


class Pool:
    def __init__(self, workers: int, setup: tuple, mark: Callable[[str], None] | None = None,
                 check: Callable[[str], None] | None = None):
        """``setup``: ``ask.run``'s positional arguments (case, model root, people, seed, ahead, audit budget, cache,
        res, progress, limit) as the entry got them; ``mark`` writes a progress line; ``check`` raises when the
        caller's time is up (both may be set later).  Every worker is started now (each loads the model)."""
        self.workers = workers
        self.dir = tempfile.mkdtemp(prefix="vesmed_ask_pool_")
        self.given = os.path.join(self.dir, "given.pickle")   # written once by ``give``
        self.ex = ProcessPoolExecutor(workers, initializer=_init, initargs=(setup, self.given))
        self.mark, self.check = mark or (lambda s: None), check or (lambda s: None)
        self.started: dict = {}          # key -> (sha256 of the payload, future)
        self.used = self.wasted = 0
        self.handed = 0                  # walks of steps 8-11 handed to the workers
        self.people = 0                  # walks of steps 2 and 4/6 handed to the workers
        for _ in range(workers):         # one task each while none is idle: every worker starts and loads now
            self.ex.submit(_ready)

    def group_people(self, w, plans: Sequence, atol) -> list:
        """Step 2 (``ensemble.Walker.run(each=)``): every person's walk to presentation at once, on a walker built
        like ``w``; (y, present, problems, counts, rounding tally) in the order given."""
        args = walker_args(w)
        self.people += len(plans)
        return self._gather([self.ex.submit(_group_person, args, plan, atol) for plan in plans], None)

    def start_people(self, w, items: Sequence[tuple]) -> list:
        """Steps 4/6 (``ask_start.Starts.walk_all(each=)``): every person's walk to the earlier starts at once
        (items: plan, atol, times), on a walker built like ``w``; (outputs, stops) in the order given."""
        args = walker_args(w)
        self.people += len(items)
        return self._gather([self.ex.submit(_start_person, args, *it) for it in items], None)

    def give(self, g, starts) -> None:
        """After steps 4/6: the entry's group and starts, written once for every worker's own problem (``_problem``)."""
        tmp = self.given + ".tmp"
        with open(tmp, "wb") as f:
            pickle.dump({"group": g, "starts": (starts.states, list(starts.input_notes), starts.seconds)}, f,
                        protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, self.given)

    def first_passes(self, keys: Sequence, tol: float) -> dict:
        t0 = time.perf_counter()
        futs = {self.ex.submit(_first, k, tol): k for k in keys}
        out, todo = {}, set(futs)
        while todo:
            done, todo = wait(todo, timeout=30.0, return_when=FIRST_COMPLETED)
            for f in done:
                k = futs[f]
                out[k] = f.result()
                self.mark(f"搜索：第一遍 {len(out)}/{len(keys)} 完 {label(k)}（{time.perf_counter() - t0:.1f} 秒）")
            self.check(f"第一遍 {len(out)}/{len(keys)} 完")
        return out

    def refine(self, key, rec: Mapping, ahead: Sequence, tol: float):
        mine = payload(key, rec)
        digest = hashlib.sha256(mine).digest()
        got = self.started.pop(key, None)
        if got is not None and got[0] != digest:
            self.wasted += 1
            got = None
        if got is None:
            got = (digest, self.ex.submit(_refine, key, mine, tol))
        else:
            self.used += 1
        busy = sum(1 for _, f in self.started.values() if not f.done())
        for k in ahead:                  # idle workers start the next keys from the records as they are now
            if busy >= self.workers - 1:
                break
            if k == key or k in self.started:
                continue
            b = payload(k, rec)
            self.started[k] = (hashlib.sha256(b).digest(), self.ex.submit(_refine, k, b, tol))
            busy += 1
        self.mark(f"搜索：细算 {label(key)}")
        while True:
            done, _ = wait([got[1]], timeout=30.0)
            if done:
                return got[1].result()
            self.check(f"细算 {label(key)}")

    def forget(self) -> None:
        """After the search: refinements started early and never asked for are cancelled (one already running ends
        on its own)."""
        for _, f in self.started.values():
            f.cancel()
        self.started = {}

    def walks(self, items: Sequence[tuple]) -> list:
        """Independent walks (key, times, sens, θ) on the workers, all at once; the Courses in the order given."""
        return self._gather([self.ex.submit(_walk, k, tuple(t), s, th) for k, t, s, th in items], "前推")

    def log_joints(self, key, thetas: Sequence) -> list:
        """The audit's samples of one batch on the workers; L (or None) in the order given."""
        return self._gather([self.ex.submit(_log_joint, key, th) for th in thetas], "抽查")

    def _gather(self, futs: list, what: str | None) -> list:
        """The results in the order of ``futs``; ``what`` None: steps 2 and 4/6 (not counted with steps 8-11, and
        not under the search's time check, as when the entry walked them itself)."""
        if what is not None:
            self.handed += len(futs)
        out = []
        for f in futs:
            while not wait([f], timeout=30.0)[0]:
                if what is not None:
                    self.check(what)
            out.append(f.result())
        return out

    def close(self) -> None:
        for _, f in self.started.values():
            f.cancel()
        self.started = {}
        self.ex.shutdown(wait=False, cancel_futures=True)
        shutil.rmtree(self.dir, ignore_errors=True)


def label(key) -> str:
    return "()" if not key else "+".join(key)
