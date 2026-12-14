"""The search's passes on several processes (``hypotheses.search(runner=)``), for the entry (``v8.ask --workers``).

Every worker builds the same problem the entry builds (``ask.run`` up to the search, same case, model, people,
seed and cache), so a pass gives there exactly what it gives in the entry's own process.  The first passes of the
background and every single are independent: all of them are handed out at once and put back in the order of the
keys.  A refinement depends on the records the search holds when it asks; the keys the search may ask next
(``ahead``) are started early on idle workers, each with the records as they were then, and a started one is used
only when those records are, byte for byte, the ones the search holds when it asks (else it is computed again from
those).  So the order of decisions and every number are the ones the search makes alone; only the wall time differs.
"""
from __future__ import annotations

import hashlib
import pickle
import time
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from typing import Callable, Mapping, Sequence

from . import hypotheses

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

    def close(self) -> None:
        for _, f in self.started.values():
            f.cancel()
        self.ex.shutdown(wait=False, cancel_futures=True)


def label(key) -> str:
    return "()" if not key else "+".join(key)
