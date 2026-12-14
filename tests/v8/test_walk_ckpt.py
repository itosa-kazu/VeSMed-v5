"""Checkpoints before the first onset (v8.walk_ckpt): a walk taken up from an earlier walk's checkpoint gives the same
SensResult byte for byte as the walk from the start (other onset times, across a change, across an extinction, two
onsets, a system swapped at the onset, values only), a search gives the same records with and without, and every
attribute of the walk's objects is either kept or named with the reason it need not be (and those are not written
before the first onset)."""
from __future__ import annotations

import importlib.util
import unittest

import numpy as np
import scipy.sparse as sp

import test_onset_system as tos
from _hyp_toy import WalkToy
from test_integrate import compiled, linear_system, start
from test_integrate_sens import DOSE, act, fake_start, onset
from test_jacobian import flux_model
from v8 import hypotheses as hy, integrate_sens as isens, laplace as lp, walk_ckpt as wc
from v8.integrate import Change

TOL = dict(rtol=1e-6, atol=1e-8)
HAS_NUMBA = importlib.util.find_spec("numba") is not None


def result_bytes(r: isens.SensResult) -> list:
    out = []
    for name in ("t", "y", "S", "present", "y_end", "S_end", "present_end"):
        a = np.asarray(getattr(r, name))
        out.append((name, a.dtype.str, a.shape, a.tobytes()))
    out += [("columns", r.columns), ("t_end", repr(r.t_end)), ("stopped", [p.text() for p in r.stopped]),
            ("switches", repr(r.switches)), ("snaps", repr(r.snaps)), ("stats", repr(sorted(r.stats.items())))]
    return out


class Walks(unittest.TestCase):
    def same_through(self, go, settings, min_resumed=1):
        """``go(setting, ckpt)`` -> SensResult; every setting with one shared cache equals it without, in order."""
        cache = wc.Cache()
        for s in settings:
            fresh = go(s, None)
            again = go(s, cache)
            self.assertEqual(result_bytes(again), result_bytes(fresh), s)
        self.assertGreaterEqual(cache.counts["resumed"], min_resumed, cache.counts)
        self.assertGreater(cache.counts["steps_skipped"], 0, cache.counts)
        return cache

    def test_other_onset_times(self):
        """Later and earlier than the history, on an output time, at the start, past the end, twice the same."""
        c = flux_model()
        y, present = fake_start(c)
        outs = [2.0, 4.0, 6.0, 8.0]

        def go(s, ckpt):
            tau, xi = s
            return isens.run(c, y, present, 0.0, 8.0, inputs0=DOSE, onsets=(onset(tau, xi),), t_out=outs, ckpt=ckpt,
                             **TOL)
        settings = [(3.0, 0.2), (3.4, 0.25), (2.2, 0.2), (5.5, 0.1), (4.0, 0.2), (3.0, 0.2), (7.9, 0.3), (0.0, 0.2),
                    (9.0, 0.2), (1e-3, 0.2), (6.0, -0.1), (5.999999, 0.2)]
        cache = self.same_through(go, settings, min_resumed=8)
        self.assertGreater(cache.counts["steps_skipped"], cache.counts["steps"] / 4, cache.counts)

    def test_starting_directions_and_values_only(self):
        """S0 columns kept along (the second pass' shape), and a walk without columns."""
        c = flux_model()
        y, present = fake_start(c)
        S0 = np.random.default_rng(1).normal(size=(c.n, 2))
        S0[~present] = 0.0
        outs = [2.0, 5.0, 8.0]
        for sens in (True, False):
            def go(s, ckpt):
                return isens.run(c, y, present, 0.0, 8.0, inputs0=DOSE, onsets=(onset(s, 0.2),), S0=S0, t_out=outs,
                                 sens=sens, ckpt=ckpt, **TOL)
            self.same_through(go, [3.0, 3.6, 2.5, 6.0], min_resumed=3)

    def test_two_onsets(self):
        c = flux_model()
        y, present = fake_start(c)
        outs = [3.0, 6.0, 8.0]

        def go(s, ckpt):
            return isens.run(c, y, present, 0.0, 8.0, inputs0=DOSE, onsets=(onset(s[0], 0.2), onset(s[1], 0.1)),
                             t_out=outs, ckpt=ckpt, **TOL)
        self.same_through(go, [(4.0, 5.0), (5.0, 4.5), (4.2, 4.2), (2.0, 6.0), (6.5, 7.0)], min_resumed=4)

    def test_across_a_change(self):
        """Inputs and a seed changed at fixed times before (and at, and after) the onset."""
        c = flux_model()
        y, present = fake_start(c)
        outs = [2.0, 4.0, 7.0]
        changes = (Change(1.5, inputs={"bg.dose": 1.3}), Change(2.5, seeds={"c.z": -0.5}))

        def go(s, ckpt):
            return isens.run(c, y, present, 0.0, 7.0, inputs0=DOSE, changes=changes, onsets=(onset(s, 0.2),),
                             t_out=outs, ckpt=ckpt, **TOL)
        settings = [3.5, 4.5, 1.0, 1.5, 2.5, 2.6, 3.0, 5.0, 1.6]
        self.same_through(go, settings, min_resumed=6)
        r = go(4.5, None)
        self.assertIn((2.5, "c.z", "seeded"), r.switches)

    def test_across_an_extinction(self):
        """A log cell seeded by a change goes absent below its extinction_log before the onset seeds it again."""
        _, m = linear_system()
        m.cell("d.l", scale="log", category="load", absent=True, extinction=-3.0)
        m.mech("  - {target: d.l, role: signed_rate, weight: -1.0}\n"
               "  - {target: d.l, role: signed_rate, source: d.s1, kernel: linear, weight: -0.3}\n"
               "  - {target: d.s0, role: signed_rate, source: d.l, kernel: exp, weight: 0.3}\n", ["d.l", "d.s0"],
               file="mechanisms/load.yaml")
        c = compiled(m)
        y, present = start(c, {f"d.s{i}": float(i + 1) for i in range(4)})
        seed = (act("d.l", "seed_log", 0.5, "exp", 0.4),)
        S0 = np.zeros((c.n, 1))
        S0[c.index()["d.s1"], 0] = 1.0
        changes = (Change(0.5, seeds={"d.l": 0.5}),)

        def go(s, ckpt):
            return isens.run(c, y, present, 0.0, 9.0, changes=changes, onsets=(isens.Onset(s, 0.1, seed),), S0=S0,
                             t_out=[2.0, 5.0, 9.0], ckpt=ckpt, **TOL)
        r = go(6.0, None)
        gone = [t for t, cell, what in r.switches if cell == "d.l" and what == "absent"]
        self.assertTrue(gone and gone[0] < 6.0, r.switches)
        self.same_through(go, [6.0, 7.0, 5.0, gone[0] + 0.5, 8.0, gone[0] - 0.2], min_resumed=4)

    def test_a_system_swapped_at_the_onset(self):
        """Diseases with their own fluxes (the onset carries the system to walk from then on)."""
        h = tos.hypothesis(tos.Swap.INSTANCES)
        y, p = tos.start()

        def go(ev, ckpt):
            return isens.run(tos.C0, y, p, 0.0, 9.0, inputs0=tos.inputs0(h), onsets=h.onsets(np.asarray(ev, float)),
                             t_out=tos.Swap.OUT, ckpt=ckpt, **TOL)
        # the toy is slow (its first step is about 4 h): onsets late enough for steps before them to be shared
        base = [6.0, 0.35, 7.0, 0.4, 8.0, 0.2]
        settings = [base, [6.5] + base[1:], [5.0] + base[1:], base[:2] + [6.2] + base[3:], [7.5, 0.3, 4.5, 0.4, 8.0, 0.2],
                    [5.5, 0.3, 6.0, 0.4, 5.8, 0.2]]
        self.same_through(go, settings, min_resumed=3)


class Forwards(unittest.TestCase):
    def test_laplace_walk_with_and_without(self):
        toy = WalkToy(("ta",))
        hyp = toy.problem.candidate(("ta",)).hypothesis
        on = lp.walk(toy.c, toy.y0, np.zeros((toy.c.n, 0)), toy.present, 0.0, toy.times, hyp, ckpt=True)
        off = lp.walk(toy.c, toy.y0, np.zeros((toy.c.n, 0)), toy.present, 0.0, toy.times, hyp, ckpt=False)
        self.assertIsNone(off.cache)
        for e in ([0.5, 0.3], [0.7, 0.3], [0.45, 0.2], [1.5, 0.1], [0.5, 0.3]):
            a, b = on(np.array(e)), off(np.array(e))
            for x, z in ((a.ys, b.ys), (a.S, b.S), (a.present, b.present)):
                self.assertEqual(x.tobytes(), z.tobytes())
            self.assertEqual(a.stopped, b.stopped)
        self.assertGreater(on.cache.counts["resumed"], 0)

    def test_a_search_gives_the_same_records(self):
        keep = wc.USE
        got = {}
        try:
            for use in (False, True):
                wc.USE = use
                toy = WalkToy(("ta", "tb"))
                res = hy.search(toy.problem, toy.names)
                got[use] = {k: (repr(r.approx), repr(r.log_evidence), r.level, dict(r.walks),
                                [pk.theta.tobytes() for pk in r.peaks], [pk.theta.tobytes() for pk in r.approx_peaks])
                            for k, r in res.records.items()}
        finally:
            wc.USE = keep
        self.assertEqual(got[True], got[False])


def fingerprint(v, parts, seen) -> object:
    """Everything a value holds, by bytes (the walk's own objects by identity: they are checked one by one)."""
    if any(v is p for p in parts):
        return ("part", id(v))
    if v is None or isinstance(v, (bool, int, float, str, bytes, complex)):
        return repr(v)
    if isinstance(v, np.ndarray):
        return ("array", v.dtype.str, v.shape, v.tobytes())
    if isinstance(v, np.generic):
        return repr(v)
    if sp.issparse(v):
        v = v.tocsc()
        return ("sparse", v.shape, v.data.tobytes(), v.indices.tobytes(), v.indptr.tobytes())
    if isinstance(v, (list, tuple)):
        return (type(v).__name__, [fingerprint(x, parts, seen) for x in v])
    if isinstance(v, (set, frozenset)):
        return ("set", sorted(repr(x) for x in v))
    if isinstance(v, dict):
        return ("dict", [(repr(k), fingerprint(x, parts, seen)) for k, x in v.items()])
    if id(v) in seen:
        return ("seen", id(v))
    seen.add(id(v))
    if hasattr(v, "__dict__") and type(v).__module__.startswith("v8"):
        return (type(v).__name__, id(v), {k: fingerprint(x, parts, seen) for k, x in vars(v).items()})
    if hasattr(v, "__dataclass_fields__"):
        return (type(v).__name__, {k: fingerprint(getattr(v, k), parts, seen) for k in v.__dataclass_fields__})
    return (type(v).__name__, id(v))


def not_kept(w) -> dict:
    """Fingerprints of what the walk holds and does not keep, other than what it may write (walk_ckpt.WRITTEN)."""
    objs = wc.parts(w)
    parts = list(objs.values())
    return {(cls, name): fingerprint(getattr(objs[cls], name), parts, set())
            for cls, table in wc.NOT_STORED.items() for name, why in table.items()
            if why not in wc.WRITTEN and hasattr(objs[cls], name)}


class StateLists(unittest.TestCase):
    def walks(self, linear):
        """Walk objects made by run (through an onset swapping the system, a change, an extinction)."""
        made, orig = [], isens.Walk

        class Spy(orig):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                made.append(self)
        Spy.__name__ = "Walk"
        isens.Walk = Spy
        try:
            h = tos.hypothesis(tos.Swap.INSTANCES)
            y, p = tos.start()
            isens.run(tos.C0, y, p, 0.0, 9.0, inputs0=tos.inputs0(h), onsets=h.onsets(np.asarray(tos.Swap.EVENTS)),
                      t_out=tos.Swap.OUT, linear=linear, ckpt=wc.Cache(), **TOL)
            c = flux_model()
            y, present = fake_start(c)
            isens.run(c, y, present, 0.0, 7.0, inputs0=DOSE, changes=(Change(1.5, inputs={"bg.dose": 1.3}),),
                      onsets=(onset(3.0, 0.2),), t_out=[2.0, 7.0], linear=linear, **TOL)
        finally:
            isens.Walk = orig
        return made

    def test_every_attribute_is_kept_or_named(self):
        for cls in wc.STORED:
            self.assertEqual(set(wc.STORED[cls]) & set(wc.NOT_STORED[cls]), set(), cls)
        for linear in ("lu", "gmres") + (("lu_native",) if HAS_NUMBA else ()):
            for w in self.walks(linear):
                for cls, obj in wc.parts(w).items():
                    self.assertEqual(type(obj).__name__, cls)
                    listed = set(wc.STORED.get(cls, {})) | set(wc.NOT_STORED[cls])
                    self.assertEqual(set(vars(obj)) - listed, set(),
                                     f"{cls}: 新字段要放进 walk_ckpt.STORED 或 NOT_STORED（写明为什么不存）")
                for cls, table in wc.STORED.items():
                    for name in table:
                        self.assertTrue(hasattr(wc.parts(w)[cls], name), (cls, name))

    def test_what_is_not_kept_is_not_written_before_the_first_onset(self):
        """At every checkpoint of walks without an onset (a change, a seed, an extinction, outputs on the way) and at
        their end, what the walk does not keep reads the same as at its first checkpoint."""
        seen, orig_top, orig_finish = [], wc.Tape.top, wc.Cache.finish

        def top(self, w, *a):
            seen.append(not_kept(w))
            return orig_top(self, w, *a)

        def finish(self, w):
            seen.append(not_kept(w))
            seen.append(None)
            return orig_finish(self, w)
        wc.Tape.top, wc.Cache.finish = top, finish
        try:
            c = flux_model()
            y, present = fake_start(c)
            isens.run(c, y, present, 0.0, 7.0, inputs0=DOSE, t_out=[2.0, 4.0, 7.0], ckpt=wc.Cache(), **TOL,
                      changes=(Change(1.5, inputs={"bg.dose": 1.3}), Change(2.5, seeds={"c.z": -0.5})))
            _, m = linear_system()
            m.cell("d.l", scale="log", category="load", absent=True, extinction=-3.0)
            m.mech("  - {target: d.l, role: signed_rate, weight: -1.0}\n", ["d.l"], file="mechanisms/load.yaml")
            c2 = compiled(m)
            y2, p2 = start(c2, {f"d.s{i}": float(i + 1) for i in range(4)})
            r = isens.run(c2, y2, p2, 0.0, 9.0, changes=(Change(0.5, seeds={"d.l": 0.5}),), t_out=[9.0],
                          ckpt=wc.Cache(), **TOL)
            self.assertIn("absent", [what for _, _, what in r.switches])
        finally:
            wc.Tape.top, wc.Cache.finish = orig_top, orig_finish
        walks, cur = [], []
        for s in seen:
            if s is None:
                walks.append(cur)
                cur = []
            else:
                cur.append(s)
        self.assertEqual(len(walks), 2)
        for one in walks:
            self.assertGreater(len(one), 10)
            for later in one[1:]:
                self.assertEqual([k for k in one[0] if one[0][k] != later[k]], [])


if __name__ == "__main__":
    unittest.main()
