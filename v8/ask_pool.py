"""The search's passes on several processes (``hypotheses.search(runner=)``), for the entry (``v8.ask --workers``).

Every worker builds the same problem the entry builds (``ask.run`` up to the search, same case, model, people,
seed and cache), so a pass gives there exactly what it gives in the entry's own process.  The first passes of the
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
import pickle
import time
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from typing import Callable, Mapping, Sequence

from . import hypotheses, laplace

_HOLD: dict = {}


def _init(args: tuple) -> None:
    from . import ask
    ask.run(*args, hold=_HOLD)


def _first(key: hypotheses.Key, tol: float) -> hypotheses.Record:
    p = _HOLD["problem"]
    return hypotheses.first_pass(p, p.candidate(key), tol)


def _refine(key: hypotheses.Key, payload: bytes, tol: float) -> tuple[hypotheses.Record, bool]:
    p = _HOLD["problem"]
    r, base, members = pickle.loads(payload)
    return hypotheses.refined(p, p.candidate(key), r, base, members, tol)


def _forward(key: hypotheses.Key, times: tuple, sens: bool):
    held = _HOLD.setdefault("forwards", {})
    if (key, times, sens) not in held:
        p = _HOLD["problem"]
        held[(key, times, sens)] = p.forward_at(p.candidate(key).hypothesis, times, sens=sens)
    return held[(key, times, sens)]


def _walk(key: hypotheses.Key, times: tuple, sens: bool, theta):
    """One walk of steps 8-11 (posterior.walk_components, per_finding): the Course at θ."""
    return _forward(key, times, sens)(theta)


def _log_joint(key: hypotheses.Key, theta):
    """One audit sample (audit_is.audit_hypothesis): L(θ) by a values-only walk at the findings' times."""
    p = _HOLD["problem"]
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
        caller's time is up."""
        self.workers = workers
        self.ex = ProcessPoolExecutor(workers, initializer=_init, initargs=(setup,))
        self.mark, self.check = mark or (lambda s: None), check or (lambda s: None)
        self.started: dict = {}          # key -> (sha256 of the payload, future)
        self.used = self.wasted = 0
        self.handed = 0                  # walks of steps 8-11 handed to the workers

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

    def _gather(self, futs: list, what: str) -> list:
        self.handed += len(futs)
        out = []
        for f in futs:
            while not wait([f], timeout=30.0)[0]:
                self.check(what)
            out.append(f.result())
        return out

    def close(self) -> None:
        for _, f in self.started.values():
            f.cancel()
        self.ex.shutdown(wait=False, cancel_futures=True)


def label(key) -> str:
    return "()" if not key else "+".join(key)
