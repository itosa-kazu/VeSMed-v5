"""posterior: merging, marginals, baseline labels, per-finding odds, expected information (toys, closed forms)."""
from __future__ import annotations

import math
import unittest

import numpy as np
from scipy.stats import norm

from _hyp_toy import EarlyToy, LinearToy, Masked
from v8 import audit_is, hypotheses as hy, laplace as lp, posterior as po

PROBS = (0.1, 0.5, 0.9)


def setup(seed=0, truth=("d1",), sigma=0.3, tol=0.0):
    toy = LinearToy(seed=seed, truth=truth, sigma=sigma)
    res = hy.search(toy, toy.names, tol=tol)
    return toy, res, po.posterior(res)


class Merging(unittest.TestCase):
    def test_probabilities_by_hypothesis_disease_and_group(self):
        toy, res, post = setup(seed=1, sigma=1.5)
        ev = {k: toy.analytic(k)[0] for k in toy.all_keys()}
        top = max(ev.values())
        Z = sum(math.exp(v - top) for v in ev.values())
        for k, p in post.probs.items():
            self.assertAlmostEqual(p, math.exp(ev[k] - top) / Z, places=8)
        dis = po.by_disease(post)
        self.assertAlmostEqual(dis["d0"], sum(p for k, p in post.probs.items() if "d0" in k), places=12)
        grp = po.by_group(post, {"g": ("d0", "d1"), "h": ("d1", "d2"), "e": ()})     # d1 in two groups
        self.assertAlmostEqual(grp["g"], sum(p for k, p in post.probs.items() if {"d0", "d1"} & set(k)), places=12)
        self.assertAlmostEqual(grp["h"], sum(p for k, p in post.probs.items() if {"d1", "d2"} & set(k)), places=12)
        self.assertEqual(grp["e"], 0.0)
        self.assertTrue(all(v <= 1.0 + 1e-12 for v in grp.values()))
        self.assertEqual(po.by_group(post, {}), {})
        self.assertIsNone(post.catchall)
        self.assertTrue(any("都不像" in n for n in post.notes))


class Marginals(unittest.TestCase):
    def test_cell_quantiles_match_the_closed_form_mixture(self):
        toy, res, post = setup(seed=2, sigma=1.0)
        comps, dropped = po.mixture(res, post, tol=0.0)
        self.assertEqual(dropped, 0.0)
        got = po.marginals(toy, comps, [1.0], PROBS)
        w, m, s = [], [], []
        for k, p in post.probs.items():
            _, mean, cov = toy.analytic(k)
            M, b = toy.design(k, None)
            w.append(p)
            m.append(M[1] @ mean + b[1])
            s.append(np.sqrt(np.einsum("ip,pq,iq->i", M[1], cov, M[1])))
        m, s = np.array(m), np.array(s)
        for i in range(toy.n):
            want = po.mixture_quantiles(np.array(w), m[:, i], s[:, i], PROBS)
            np.testing.assert_allclose(got[i].quantiles, want, atol=1e-6)
            self.assertAlmostEqual(got[i].present, 1.0, places=12)

    def test_mixture_quantile_of_one_gaussian(self):
        q = po.mixture_quantiles(np.array([1.0]), np.array([2.0]), np.array([0.5]), PROBS)
        np.testing.assert_allclose(q, 2.0 + 0.5 * norm.ppf(PROBS), atol=1e-12)


class Baseline(unittest.TestCase):
    def test_labels_of_the_group_by_importance_weights(self):
        toy, res, post = setup(seed=3, truth=("d2",))
        comps, _ = po.mixture(res, post)
        rng = np.random.default_rng(0)
        V = rng.normal(size=(40000, toy.d))
        lab = po.labels(comps, toy.d, V, {"v0>0": (V[:, 0] > 0).astype(float), "v1": V[:, 1]}, toy.v_prior)
        want_v1 = sum(c.weight * c.theta[1] for c in comps)
        want_pos = sum(c.weight * norm.sf(0.0, c.theta[0], math.sqrt(c.cov[0, 0])) for c in comps)
        self.assertLess(lab.ess, lab.n)
        err = 4.0 / math.sqrt(lab.ess)
        self.assertAlmostEqual(lab.means["v1"], want_v1, delta=err * 2)
        self.assertAlmostEqual(lab.means["v0>0"], want_pos, delta=err)
        self.assertAlmostEqual(lab.prior_means["v0>0"], 0.5, delta=0.01)

    def test_pre_onset_cells_shift_against_the_group(self):
        toy, res, post = setup(seed=4, truth=("d0",))
        comps, _ = po.mixture(res, post)
        centre, B = np.arange(3.0), np.array([[1.0, 0.0], [0.0, 2.0], [0.0, 0.0]])
        out = po.baseline(comps, toy.d, centre, B, toy.v_mean, toy.v_cov, PROBS)
        self.assertEqual(sorted(s.cell for s in out), [0, 1])              # cell 2 does not move with v
        mean_v = sum(c.weight * c.theta[:2] for c in comps)
        for s in out:
            self.assertEqual(np.sign(s.shift_sd), np.sign((B @ mean_v)[s.cell]))


class Why(unittest.TestCase):
    def test_per_finding_log_likelihoods_add_up_and_drop_one_is_the_closed_form(self):
        toy, res, post = setup(seed=5, truth=("d1",), sigma=0.8)
        first, second = [k for k, _ in post.ranked()[:2]]
        odds = po.per_finding(toy, res, toy.likelihood, first, second)
        for j, key in enumerate((first, second)):
            pk = po.best_peak(res, key)
            course = toy.forward_at(toy.candidate(key).hypothesis, toy.likelihood.times)(pk.theta)
            total = toy.likelihood(course.ys, course.present).logp
            self.assertAlmostEqual(sum(o.loglik[j] for o in odds), total, places=9)
        i = toy.likelihood.labels.index(odds[0].label)
        dropped = po.drop_one(toy, res, toy.likelihood, i, first, second)
        keep = [j for j in range(len(toy.likelihood.labels)) if j != i]
        toy2 = LinearToy(seed=5, truth=("d1",), sigma=0.8)
        toy2.likelihood = toy.likelihood.subset(keep)
        # closed form without finding i: the same toy with that entry masked
        z = []
        for key in (first, second):
            M, b = toy.design(key, None)
            sel = toy2.likelihood.mask.reshape(-1)
            Mf, bf, zf = M.reshape(-1, M.shape[2])[sel], b.reshape(-1)[sel], toy.z.reshape(-1)[sel]
            mu = np.concatenate([toy.v_mean] + [toy.mu[k] for k in key])
            C = np.zeros((len(mu), len(mu)))
            C[:2, :2] = toy.v_cov
            for j, k in enumerate(key):
                C[2 + 2 * j:4 + 2 * j, 2 + 2 * j:4 + 2 * j] = toy.cov[k]
            from scipy.stats import multivariate_normal
            z.append(multivariate_normal(Mf @ mu + bf, Mf @ C @ Mf.T + toy.sigma ** 2 * np.eye(len(zf))).logpdf(zf)
                     + sum(toy.log_mass[k] for k in key))
        self.assertAlmostEqual(dropped.log_odds, z[0] - z[1], places=6)
        self.assertGreater(dropped.walks, 0)


class Probe(unittest.TestCase):
    def test_information_against_a_grid_integral(self):
        toy, res, post = setup(seed=6, truth=("d3",), sigma=1.0)
        comps, _ = po.mixture(res, post, tol=0.0)
        first, second = [k for k, _ in post.ranked()[:2]]
        cell, sd = 2, 0.4
        probe = po.Probe("c2", 2.0, lambda y, p: (float(y[cell]), np.eye(toy.n)[cell]), noise_sd=lambda m: sd)
        flat = po.Probe("flat", 2.0, lambda y, p: (1.0, np.zeros(toy.n)), noise_sd=lambda m: sd)
        got = {x.name: x for x in po.information(toy, res, post, comps, [probe, flat])}
        self.assertAlmostEqual(got["flat"].bits, 0.0, places=9)
        parts = {}
        for k in (first, second):
            cs = [c for c in comps if c.key == k]
            tw = sum(c.weight for c in cs)
            M, b = toy.design(k, None)
            parts[k] = [(c.weight / tw, float(M[2, cell] @ c.theta + b[2, cell]),
                         math.sqrt(float(M[2, cell] @ c.cov @ M[2, cell]) + sd ** 2)) for c in cs]
        y = np.linspace(-60, 60, 1200001)

        def dens(ps):
            return sum(w * norm.pdf(y, m, s) for w, m, s in ps)

        def H(p):
            p = np.maximum(p, 1e-300)
            return -np.sum(p * np.log2(p)) * (y[1] - y[0])
        mix = 0.5 * dens(parts[first]) + 0.5 * dens(parts[second])
        want = H(mix) - 0.5 * H(dens(parts[first])) - 0.5 * H(dens(parts[second]))
        self.assertAlmostEqual(got["c2"].bits, want, places=4)
        self.assertGreater(got["c2"].bits, 0.0)

    def test_a_probe_that_cannot_be_read_is_named_and_a_constant_one_gives_nothing(self):
        toy, res, post = setup(seed=7, truth=("d0",), sigma=1.0)
        comps, _ = po.mixture(res, post, tol=0.0)
        never = po.Probe("never", 1.0, lambda y, p: None, levels=lambda m: np.array([1.0 - m, m]))
        same = po.Probe("same", 1.0, lambda y, p: (0.3, np.zeros(toy.n)), levels=lambda m: np.array([1.0 - m, m]))
        out = {x.name: x for x in po.information(toy, res, post, comps, [never, same])}
        self.assertTrue(math.isnan(out["never"].bits))
        self.assertTrue(out["never"].notes)
        self.assertAlmostEqual(out["same"].bits, 0.0, places=12)
        self.assertEqual(list(out), ["same", "never"])


class ValuesOnly(unittest.TestCase):
    """Per-finding values and the audit walk without sensitivity columns and give what the walk with them gives."""

    def test_per_finding_and_the_audit_agree_with_the_walk_with_columns(self):
        toy = EarlyToy()
        p, k = toy.problem(-2.5), (toy.name,)
        res = hy.search(p, [toy.name], pairs=False)
        split = Masked(toy.times, range(4), toy.likelihood.z, toy.likelihood.sigma)
        theta = po.best_peak(res, k).theta
        course = p.forward_at(p.candidate(k).hypothesis, split.times)(theta)
        self.assertGreater(course.S.shape[2], 0)
        old = sorted([(lab, float(split.subset([i])(course.ys, course.present).logp)) for i, lab in enumerate(split.labels)],
                     key=lambda x: (x[1], x[0]))
        self.assertEqual(po.fit_per_finding(p, res, split, k), old)
        r = res.records[k]
        a = audit_is.audit_hypothesis(p, res, k, 16)
        b = audit_is.audit(r.peaks, r.log_evidence, p.forward(p.candidate(k).hypothesis, None), p.likelihood,
                           lp.joint(p.v_prior, p.d, p.candidate(k).hypothesis), 16, k)
        self.assertEqual((a.log_is, a.n, a.failed), (b.log_is, b.n, b.failed))


if __name__ == "__main__":
    unittest.main()
