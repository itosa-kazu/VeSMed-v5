"""hypotheses: the two-pass search, pairs, the tolerance stop, the failure cases (toys only, no cases)."""
from __future__ import annotations

import math
import unittest
from unittest import mock
from types import SimpleNamespace

import numpy as np

from _hyp_toy import EarlyToy, LinearToy, WalkToy
from v8 import hypotheses as hy, laplace as lp


def analytic_posterior(toy):
    ev = {k: toy.analytic(k)[0] for k in toy.all_keys()}
    top = max(ev.values())
    w = {k: math.exp(v - top) for k, v in ev.items()}
    s = sum(w.values())
    return ev, {k: v / s for k, v in w.items()}


def search_posterior(res):
    full = res.full()
    top = max(full.values())
    w = {k: math.exp(v - top) for k, v in full.items()}
    s = sum(w.values())
    return {k: v / s for k, v in w.items()}


class LinearGaussian(unittest.TestCase):
    def test_search_matches_the_closed_form_posterior(self):
        for seed, truth in ((0, ("d1",)), (1, ("d0", "d3")), (2, ())):
            toy = LinearToy(seed=seed, truth=truth)
            ev, post = analytic_posterior(toy)
            res = hy.search(toy, toy.names)
            self.assertEqual(res.unassessed, [])
            for k, r in res.records.items():
                if r.level == "full":
                    self.assertAlmostEqual(r.log_evidence, ev[k], places=7, msg=str(k))
            got = search_posterior(res)
            left_out = sum(p for k, p in post.items() if k not in got)
            self.assertLess(left_out, res.tol, (seed, res.stop))
            for k, p in post.items():
                self.assertAlmostEqual(got.get(k, 0.0), p, delta=res.tol, msg=str(k))

    def test_full_fit_gives_the_closed_form_maximum_and_covariance(self):
        toy = LinearToy(seed=3, truth=("d2",))
        res = hy.search(toy, toy.names, tol=0.0)
        for k in [(), ("d2",), ("d1", "d2"), ("d2", "d2")]:
            _, mean, cov = toy.analytic(k)
            pk = res.records[k].peaks[0]
            np.testing.assert_allclose(pk.theta, mean, atol=1e-7)
            np.testing.assert_allclose(pk.cov, cov, rtol=1e-6, atol=1e-10)

    def test_superposition_is_exact_when_effects_add(self):
        """A pair's approximate evidence at v̄ equals the full Laplace with v fixed at v̄ (no walk spent)."""
        toy = LinearToy(seed=4, truth=("d0", "d1"))
        res = hy.search(toy, toy.names, tol=0.0)
        r = res.records[("d0", "d1")]
        self.assertEqual((r.approx_how, r.walks["叠加"]), ("叠加", 0))
        M, b = toy.design(("d0", "d1"), toy.v_mean)
        fixed = LinearToy.__new__(LinearToy)
        fixed.__dict__.update(toy.__dict__)
        fixed.v_mean, fixed.v_cov = np.zeros(0), np.zeros((0, 0))
        fixed.b0 = toy.b0 + np.einsum("tnp,p->tn", toy.M, toy.v_mean)
        fixed.M = np.zeros((toy.T, toy.n, 0))
        self.assertAlmostEqual(r.approx, fixed.analytic(("d0", "d1"))[0], places=7)


class Tolerance(unittest.TestCase):
    def test_the_stop_is_by_mass_not_by_count(self):
        toy = LinearToy(seed=5, n_d=6, truth=("d4",), sigma=1.5)
        _, post = analytic_posterior(toy)
        done = {}
        for tol in (1e-1, 1e-4, 0.0):
            res = hy.search(toy, toy.names, tol=tol)
            done[tol] = len(res.full())
            self.assertLessEqual(sum(p for k, p in post.items() if k not in res.full()), tol)
            if res.stop != "全部做完":
                self.assertLess(res.omitted, tol)
                self.assertIn("容差", res.stop)
        self.assertLess(done[1e-1], done[1e-4])
        self.assertLess(done[1e-4], done[0.0])
        self.assertEqual(done[0.0], len(toy.all_keys()))

    def test_every_record_says_how_much_it_cost_and_why_it_stopped(self):
        toy = LinearToy(seed=6, truth=("d1",))
        res = hy.search(toy, toy.names)
        self.assertEqual(res.walks, sum(r.total_walks for r in res.records.values()))
        for k, r in res.records.items():
            self.assertTrue(r.why, k)
            if r.level == "full":
                self.assertGreater(r.walks["第二遍"], 0)
                self.assertIn("第二遍", r.seconds)
                self.assertTrue(any(w.startswith("第二遍：") for w in r.why))


class Failures(unittest.TestCase):
    def test_a_walk_that_stops_is_kept_with_its_reason_and_its_mass_unknown(self):
        toy = LinearToy(seed=7, truth=("d1",))
        toy.broken = {("d3",)}
        res = hy.search(toy, toy.names)
        r = res.records[("d3",)]
        self.assertEqual(r.level, "failed")
        self.assertIn(("d3",), res.unassessed)
        self.assertTrue(any("没有有限的峰" in w for w in r.why), r.why)
        self.assertNotIn(("d3",), res.full())

    def test_an_unbounded_direction_gives_no_evidence_and_says_which(self):
        toy = LinearToy(seed=8, truth=("d1",))
        toy.E["d2"][:, :, 1] = 0.0                  # the findings never see ξ of d2 ...
        base = toy.candidate

        def candidate(key):                        # ... and its prior says nothing of ξ
            c = base(key)
            if key == ("d2",):
                h = c.hypothesis
                inner = h.log_prior

                def log_prior(e):
                    v, g, I = inner(e)
                    I = I.copy()
                    I[1, :], I[:, 1] = 0.0, 0.0
                    g = g.copy()
                    g[1] = 0.0
                    return v, g, I
                h.log_prior = log_prior
            return c
        toy.candidate = candidate
        res = hy.search(toy, toy.names, pairs=False)
        r = res.records[("d2",)]
        self.assertEqual(r.level, "failed")
        self.assertIsNone(r.log_evidence)
        self.assertTrue(any("xi[d2#0]" in w for w in r.why), r.why)
        self.assertIn(("d2",), res.unassessed)

    def test_a_candidate_that_cannot_be_built_is_named(self):
        toy = LinearToy(seed=9, truth=())
        base = toy.candidate
        toy.candidate = lambda key: (hy.Candidate(key, None, problems=["玩具：建不起来"]) if key == ("d0",) else base(key))
        res = hy.search(toy, toy.names)
        self.assertEqual(res.records[("d0",)].level, "failed")
        self.assertIn("玩具：建不起来", res.records[("d0",)].why[0])
        self.assertEqual(res.records[("d0", "d1")].level, "full")       # the pair itself can be built: fitted
        self.assertIn("叠加做不了", " ".join(res.records[("d0", "d1")].why))


class Mirrors(unittest.TestCase):
    def test_exchangeable_instances(self):
        self.assertEqual(hy.exchangeable(("a", "b")), [])
        self.assertEqual(hy.exchangeable(("a", "a")), [(1, 0)])
        self.assertEqual(len(hy.exchangeable(("a", "a", "b", "b"))), 3)

    def test_a_distinct_mirror_peak_doubles_the_mass_and_a_symmetric_one_does_not(self):
        def pk(theta):
            th = np.asarray(theta, float)
            return lp.Peak(th, -1.0, -1.0, 0.0, np.zeros(5), np.eye(5), np.eye(5), -0.5, [], True, 1, "")
        apart = pk([0.0, 1.0, 2.0, 5.0, 6.0])
        z, distinct, _ = lp.combine([apart, hy.mirror(apart, (1, 0), 1)])
        self.assertEqual(len(distinct), 2)
        self.assertAlmostEqual(z, -0.5 + math.log(2.0), places=12)
        np.testing.assert_array_equal(distinct[1].theta if distinct[0] is apart else distinct[0].theta,
                                      [0.0, 5.0, 6.0, 1.0, 2.0])
        same = pk([0.0, 1.0, 2.0, 1.0, 2.0])
        z, distinct, _ = lp.combine([same, hy.mirror(same, (1, 0), 1)])
        self.assertEqual((len(distinct), z), (1, -0.5))

    def test_pair_starts_drop_repeats_and_put_symmetric_ones_last(self):
        a = np.array([1.0, 0.0])
        b = np.array([3.0, 0.0])
        rec = hy.Record(("x",), False, 0.0, approx_peaks=[lp.Peak(a, 0, 0, 0, a, np.eye(2), np.eye(2), 0, [], True, 1, "")])
        out = hy.pair_starts([rec, rec], [np.r_[a, b], np.r_[b, a], np.r_[b, b]], ("x", "x"))
        self.assertEqual([s.tolist() for s in out], [[1.0, 0.0, 3.0, 0.0], [1.0, 0.0, 1.0, 0.0], [3.0, 0.0, 3.0, 0.0]])


class ThroughTheWalk(unittest.TestCase):
    """Two toy diseases on a walked system: the generating hypothesis comes out on top, a pair is told apart."""

    def check(self, truth):
        toy = WalkToy(truth)
        res = hy.search(toy.problem, toy.names)
        post = search_posterior(res)
        best = max(post, key=post.get)
        self.assertEqual(best, tuple(truth), (post, res.stop))
        self.assertGreater(post[best], 0.9, post)
        # a wrong hypothesis may want an onset before the walk's start (0 h, no earlier state in this toy): the fit holds
        # it on the start and gives the truncated boundary evidence, named (约定 7.1: not stopped, not dropped)
        self.assertEqual(res.unassessed, [])
        for k, r in res.records.items():
            if r.boundary:
                self.assertIn(lp.ONSET_BOUNDARY_HIT, " ".join(r.why), k)
                self.assertIsNotNone(r.log_evidence if r.level == "full" else r.approx, k)
        return res

    def test_the_generating_single_wins(self):
        self.check(("ta",))

    def test_the_generating_pair_wins_over_either_single(self):
        res = self.check(("ta", "tb"))
        # tb kicks the slow cell: its time and size are pinned; ta's decay along a ridge (later = smaller), not pinned
        np.testing.assert_allclose(res.records[("ta", "tb")].peaks[0].theta[3:], [0.5, 0.3], atol=0.05)


class CountedPassesTheWalkOn(unittest.TestCase):
    """The search's walk counter hands laplace.fit the walk's start and its tighter evidence walk."""

    def test_counted_carries_t0_d_and_final(self):
        toy = EarlyToy()
        f = toy.problem(0.0).forward(toy.hyp((toy.name,)), None)
        cf = hy.Counted(f)
        self.assertEqual((cf.t0, cf.d), (f.t0, f.d))
        theta = np.array([0.0, 0.5, 0.3])
        np.testing.assert_array_equal(cf.final(theta).ys, f.final(theta).ys)
        cf(theta)
        self.assertEqual(cf.n, 2)              # the tighter walk counts with the search's

    def test_an_onset_before_the_given_start_is_held_there_with_an_evidence(self):
        toy = EarlyToy()
        res = hy.search(toy.problem(0.0), [toy.name], pairs=False)
        r = res.records[(toy.name,)]
        self.assertIn(f"{lp.ONSET_BOUNDARY_HIT}：ta#0 ", " ".join(r.why))
        self.assertEqual((r.level, r.boundary, res.unassessed), ("full", ["ta#0"], []))
        self.assertTrue(np.isfinite(r.log_evidence))
        self.assertLess(r.total_walks, 60, r.walks)        # was 152 + 156 before the fit saw the start
        post = search_posterior(res)
        self.assertEqual(set(post), {(), (toy.name,)})
        from v8 import posterior
        self.assertIn("onset_boundary_hit（起病时刻停在走的起点上，证据按截断边界近似，约定 7.1）：ta：ta#0",
                      posterior.posterior(res).notes)


class EarlierStart(unittest.TestCase):
    """Each hypothesis walks from where its own diseases' earliest_for puts it (inv2b ask 1)."""

    def test_an_earlier_start_gives_what_starting_there_gives(self):
        toy = EarlyToy()
        k = (toy.name,)
        p = toy.problem(0.0, earliest_for=lambda d: -2.5, start_at=toy.state_at)
        moved = hy.search(p, [toy.name], pairs=False)
        there = hy.search(toy.problem(-2.5), [toy.name], pairs=False)
        a, b = moved.records[k], there.records[k]
        self.assertEqual((a.level, moved.unassessed), ("full", []))
        self.assertEqual(a.log_evidence, b.log_evidence)
        np.testing.assert_array_equal(a.peaks[0].theta, b.peaks[0].theta)
        np.testing.assert_allclose(a.peaks[0].theta[1:], [-1.0, 0.3], atol=0.1)
        self.assertEqual(a.why[0], "走的起点 -2.5 h（ta 的 earliest_for；给定的起点 0 h）")
        self.assertEqual(toy.calls, [-2.5])                       # asked once for the time, however often built
        # the posterior's walks start there too
        hyp = p.candidate(k).hypothesis
        np.testing.assert_array_equal(p.forward_at(hyp, toy.times)(a.peaks[0].theta).ys,
                                      toy.problem(-2.5).forward_at(toy.hyp(k), toy.times)(a.peaks[0].theta).ys)
        # the background alone walks from the given start
        self.assertEqual(p.origin(p.candidate(()).hypothesis)[0], 0.0)

    def test_a_start_with_no_state_leaves_the_hypothesis_unbuilt_by_name(self):
        toy = EarlyToy()
        res = hy.search(toy.problem(0.0, earliest_for=lambda d: -4.0, start_at=toy.state_at), [toy.name], pairs=False)
        r = res.records[(toy.name,)]
        self.assertEqual(r.level, "failed")
        self.assertIn("建不起来：起点 -4 h 上没有状态：早于这团人的起点 -3 h", r.why)
        self.assertEqual(res.unassessed, [(toy.name,)])

    def test_a_pair_is_superposed_on_the_background_of_its_members_start(self):
        """乙1: the members walk from an earlier start than the given one, and the given state there is not what walking
        from the earlier start gives (a group's mean at t0 is not its mean person walked there): each member's
        difference is taken against the background walked from its own start, so at the expansion point the
        superposition is the pair's own walk (effects add in this linear system)."""
        toy = EarlyToy()
        toy.mu["tb"], toy.cov["tb"], toy.log_mass["tb"] = np.array([-1.0, 0.0]), np.eye(2), math.log(0.05)
        centre, basis, present = toy.walked(0.0)
        p = hy.WalkProblem(toy.c, centre + np.array([0.0, 0.0, 1.0, 0.5]), basis, present, 0.0, toy.likelihood,
                           np.zeros(1), np.eye(1), hypothesis_for=lambda key: (toy.hyp(key), []),
                           starts_for=lambda d: [(-1.0, 0.3)], log_mass_for=toy.log_mass.get, rtol=1e-5, atol=1e-7,
                           linear="lu", earliest_for=lambda d: -2.5, start_at=toy.state_at)
        base = hy.first_pass(p, p.candidate(()), hy.TOL)
        members = [hy.first_pass(p, p.candidate((k,)), hy.TOL) for k in ("ta", "tb")]
        key = ("ta", "tb")
        cand = p.candidate(key)
        made, real = [], hy.superpose
        with mock.patch.object(hy, "superpose", lambda *a, **k: made.append(real(*a, **k)) or made[-1]):
            hy.superposition(p, cand, hy.Record(key, False, 0.0), base, members, hy.TOL)
        star = np.concatenate([m.approx_peaks[0].theta for m in members])
        walked = p.forward(cand.hypothesis, np.zeros(1))(star)
        self.assertEqual(walked.stopped, [])
        np.testing.assert_allclose(made[0](star).ys, walked.ys, rtol=0.0, atol=1e-4)
        self.assertEqual([(m.start_t, m.walks["同起点背景"]) for m in members], [(-2.5, 1), (-2.5, 1)])
        self.assertIsNone(base.start_course)               # the background alone needs none

    def test_the_bound_mass_is_not_cut_at_zero(self):
        """工头 12-15 08:10 第 2 处 (q6impl ④): with the presentation window (t6d 7.1) a member's onset prior mass can
        be above 1; the pair's log m is the members' sum less ln(m!) as it is, never cut down to 0 (a cut bound would
        be below the evidence it bounds)."""
        toy = EarlyToy()
        toy.mu["tb"], toy.cov["tb"], toy.log_mass["tb"] = np.array([-1.0, 0.0]), np.eye(2), math.log(0.05)
        mass = {"ta": math.log(3.0), "tb": math.log(2.0)}
        centre, basis, present = toy.walked(0.0)
        p = hy.WalkProblem(toy.c, centre, basis, present, 0.0, toy.likelihood, np.zeros(1), np.eye(1),
                           hypothesis_for=lambda key: (toy.hyp(key), []), starts_for=lambda d: [(-1.0, 0.3)],
                           log_mass_for=mass.get, rtol=1e-5, atol=1e-7, linear="lu")
        self.assertAlmostEqual(p.candidate(("ta", "tb")).log_mass, math.log(6.0), places=12)
        self.assertAlmostEqual(p.candidate(("ta", "ta")).log_mass, 2 * math.log(3.0) - math.log(2.0), places=12)
        self.assertAlmostEqual(p.candidate(("ta",)).log_mass, math.log(3.0), places=12)

    def test_a_start_no_earlier_than_the_given_one_is_the_given_one(self):
        toy = EarlyToy()
        c = toy.problem(-2.5, earliest_for=lambda d: -1.5, start_at=toy.state_at).candidate((toy.name,))
        self.assertEqual(c.notes, ["走的起点 -2.5 h（给定的；ta 的 earliest_for -1.5 h 不更早）"])
        self.assertEqual(toy.calls, [])

    def test_both_or_neither(self):
        with self.assertRaises(ValueError):
            EarlyToy().problem(0.0, earliest_for=lambda d: -1.0)

    def test_lag_reach_leaves_tol_of_the_lag_earlier(self):
        from scipy import stats
        d = SimpleNamespace(lag=SimpleNamespace(median_h=30.0, log_sd=0.8))
        t = hy.lag_reach(d, presented_at=5.0)
        self.assertAlmostEqual(stats.lognorm(s=0.8, scale=30.0).sf(5.0 - t) / hy.TOL, 1.0, places=9)
        # not before birth (q4 第 4 条)
        self.assertEqual(hy.lag_reach(d, presented_at=5.0, age_years=0.01), 5.0 - 0.01 * 8766.0)
        self.assertEqual(hy.lag_reach(d, presented_at=5.0, age_years=80.0), t)


class SuperpositionDomain(unittest.TestCase):
    """裁定 1: the sum of two downward differences can cross a cell's stated edge; the estimate takes it back."""

    @staticmethod
    def toy():
        from _hyp_toy import ToyHyp
        T, n = 2, 2
        S = lambda: np.zeros((T, n, 2))
        base = lp.Course(np.tile([1.0, 0.0], (T, 1)), np.zeros((T, n, 0)), np.ones((T, n), bool))

        def member(drop, gain):
            Sk = S()
            Sk[:, 1, 0] = gain                   # cell 1 moves with the onset time; cell 0 does not
            return lp.Course(np.tile([1.0 - drop, 0.5], (T, 1)), Sk, np.ones((T, n), bool))

        def likelihood(ys, present):              # cell 0 read through a curve defined for x >= 0 only
            if np.any(ys[:, 0] < 0):
                return lp.Reading(-math.inf, np.zeros_like(ys), [np.zeros((0, n))] * T)
            r = (np.array([1.2, 1.4]) - ys[:, 1]) / 0.3
            g = np.zeros_like(ys)
            g[:, 1] = r / 0.3
            rows = np.zeros((1, n))
            rows[0, 1] = 1 / 0.3
            return lp.Reading(float(-0.5 * r @ r), g, [rows] * T)
        likelihood.times = (0.0, 1.0)
        rec = lambda c: SimpleNamespace(courses=[c], approx=0.0, approx_peaks=[SimpleNamespace(theta=np.zeros(2))],
                                        start_course=None, start_t=None)
        mus = {"a": np.zeros(2), "b": np.zeros(2)}
        covs = {"a": np.eye(2), "b": np.eye(2)}
        hyp = ToyHyp(("a", "b"), mus, covs, {"a": 0.0, "b": 0.0})
        problem = SimpleNamespace(likelihood=likelihood, bounds=(np.array([0.0, -np.inf]), np.array([np.inf, np.inf])),
                                  cell_names=("c0", "c1"))
        return problem, hy.Candidate(("a", "b"), hyp), SimpleNamespace(courses=[base]), [rec(member(0.7, 1.0)),
                                                                                       rec(member(0.6, 0.5))]

    def test_a_summed_value_outside_its_cells_domain_is_taken_back_to_the_edge(self):
        problem, cand, base, members = self.toy()
        parts = [(m.courses[0], m.approx_peaks[0].theta) for m in members]
        e = np.array([0.4, 0.0, -0.2, 0.0])
        raw = hy.superpose(base.courses[0], parts)(e)           # unchanged without bounds: 1 − 0.7 − 0.6
        np.testing.assert_allclose(raw.ys[:, 0], 1.0 - 0.7 - 0.6)
        over = {}
        got = hy.superpose(base.courses[0], parts, None, problem.bounds, over)(e)
        self.assertTrue(np.all(got.ys[:, 0] == 0.0))            # onto the edge, the clamp's sensitivity 0
        self.assertTrue(np.all(got.S[:, 0, :] == 0.0))
        np.testing.assert_array_equal(got.ys[:, 1], raw.ys[:, 1])
        np.testing.assert_array_equal(got.S[:, 1, :], raw.S[:, 1, :])
        self.assertAlmostEqual(over[0], 0.3, places=12)
        # the pair now has an estimate, and its record names the cell and how far
        key = ("a", "b")
        r = hy.Record(key, False, 0.0, level="bound")
        r, second = hy.refined(problem, cand, r, base, members, hy.TOL)
        self.assertFalse(second)
        self.assertIsNotNone(r.approx)
        self.assertTrue(math.isfinite(r.approx))
        self.assertEqual(list(r.clamped), ["c0"])
        self.assertAlmostEqual(r.clamped["c0"], 0.3, places=12)
        self.assertTrue(any("取回边上" in w and "c0" in w for w in r.why), r.why)


class Unranked(unittest.TestCase):
    """裁定 2: a pair whose superposition gives no finite estimate is fitted in full with its number unchanged, after
    the pairs the estimates put in the band, and the whole set is handed out at once."""

    LATE = (("d0", "d1"), ("d1", "d3"))

    def run_search(self, runner=None):
        toy = LinearToy(seed=8, truth=("d1",))
        real = hy.superposition

        def failing(problem, cand, r, base, members, tol):
            real(problem, cand, r, base, members, tol)
            if cand.key in self.LATE:                    # as if every expansion point left no finite likelihood
                r.approx, r.approx_peaks = None, []
        with mock.patch.object(hy, "superposition", failing):
            return toy, hy.search(toy, toy.names, tol=1e-4, runner=runner(toy) if runner else None)

    def test_a_pair_with_no_estimate_is_fitted_in_full_after_the_band(self):
        toy, res = self.run_search()
        self.assertEqual(res.order[-len(self.LATE):], list(self.LATE))   # after every refinement the stop asked for
        self.assertEqual(res.late, list(self.LATE))
        for k in self.LATE:
            r = res.records[k]
            self.assertEqual(r.level, "full")
            self.assertAlmostEqual(r.log_evidence, toy.analytic(k)[0], places=7)   # the number is the full fit's
            self.assertTrue(any("排不了" in w for w in r.why), r.why)
        self.assertIn("容差", res.stop)
        self.assertLess(res.omitted, res.tol)

    def test_with_a_runner_the_unranked_pairs_go_out_at_once(self):
        asked = []

        class Here:
            def __init__(self, toy):
                self.toy = toy

            def first_passes(self, keys, tol):
                return {k: hy.first_pass(self.toy, self.toy.candidate(k), tol) for k in keys}

            def refine(self, key, rec, ahead, tol):
                asked.append((key, list(ahead)))
                members = [rec[(m,)] for m in key] if len(key) > 1 else []
                return hy.refined(self.toy, self.toy.candidate(key), rec[key], rec[()], members, tol)
        toy, res = self.run_search(Here)
        late = [(k, a) for k, a in asked if k in self.LATE and res.records[k].level == "full"]
        self.assertEqual(late[-2:], [(self.LATE[0], [self.LATE[1]]), (self.LATE[1], [])])


class MemberWithoutEstimate(unittest.TestCase):
    """工头 12-15 08:10 第 1 处: a pair one of whose members got no estimate in pass 1 cannot be superposed; it is the
    same kind as a pair the superposition leaves without a finite estimate: not ranked, fitted in full after the stop,
    each handed out with the rest ahead.  Its number is the full fit's, unchanged."""

    NO_EST = "d3"

    def run_search(self, runner=None):
        toy = LinearToy(seed=8, truth=("d1",))
        real = hy.first_pass

        def no_estimate(problem, cand, tol):
            r = real(problem, cand, tol)
            if cand.key == (self.NO_EST,):               # as if pass 1 found no finite peak for this single
                r.approx, r.approx_peaks = None, []
            return r
        with mock.patch.object(hy, "first_pass", no_estimate):
            res = hy.search(toy, toy.names, tol=1e-4, runner=runner(toy, no_estimate) if runner else None)
        return toy, res

    def with_member(self, res):
        return [k for k in res.records if len(k) == 2 and self.NO_EST in k and res.records[k].level != "bound"]

    def test_fitted_in_full_after_the_stop(self):
        toy, res = self.run_search()
        late = self.with_member(res)
        self.assertTrue(late)
        self.assertEqual(sorted(res.late), sorted(late))
        self.assertEqual(sorted(res.order[-len(late):]), sorted(late))   # after every refinement the stop asked for
        for k in late:
            r = res.records[k]
            self.assertEqual(r.level, "full")
            self.assertAlmostEqual(r.log_evidence, toy.analytic(k)[0], places=7)
            self.assertTrue(any("排不了" in w for w in r.why), r.why)
        self.assertIn("容差", res.stop)

    def test_with_a_runner_each_goes_out_with_the_rest_ahead(self):
        asked = []

        class Here:
            def __init__(self, toy, fp):
                self.toy, self.fp = toy, fp

            def first_passes(self, keys, tol):
                return {k: self.fp(self.toy, self.toy.candidate(k), tol) for k in keys}

            def refine(self, key, rec, ahead, tol):
                asked.append((key, list(ahead)))
                members = [rec[(m,)] for m in key] if len(key) > 1 else []
                return hy.refined(self.toy, self.toy.candidate(key), rec[key], rec[()], members, tol)
        toy, res = self.run_search(Here)
        late = list(res.late)
        self.assertTrue(late)
        full = [(k, a) for k, a in asked if k in late and res.records[k].level == "full"]
        self.assertEqual(full[-len(late):], [(k, late[i + 1:]) for i, k in enumerate(late)])


if __name__ == "__main__":
    unittest.main()
