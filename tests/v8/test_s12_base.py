"""s12 card 2b: 写法约定 t6k 12.1 第 1 条 (μ_pre, P_H0, J_ax), scenario B of 12.2 第 5 条 (q10 Q9, Q10, Q12, 补 3, Q13;
q11 R6, R9, 补 1).  Given numbers only: the small background table of test_background_schema (the same priors), and a
small system with one axis; no patient."""
from __future__ import annotations

import dataclasses
import math
import tempfile
import unittest
from pathlib import Path

from unittest import mock

import numpy as np

import _config
from test_background_schema import model as bg_model
from v8 import background_schema, ensemble, fdjac, integrate_sens, ode_halt, s12_base as SB, s12_tol
from v8.background_schema import Link, Term
from v8.flux_schema import CLOCK

H = 8766.0
LOADED = bg_model().load_all()
BG = LOADED.background


def with_input(bg, name, **changes):
    inp = dataclasses.replace(bg.inputs[name], **changes)
    return dataclasses.replace(bg, inputs={**bg.inputs, name: inp})


def fixed(reported, age=64.0, bg=BG):
    items, sex_p, problems, notes = SB.fixed_items(bg, 20.0, age, reported, LOADED.config)
    return items, sex_p, problems, notes


class Background(unittest.TestCase):
    """12.1 第 1 条第一款 on the given table."""

    def test_unreported_absent_sex_from_its_prior(self):
        items, sex_p, problems, _ = fixed({})
        self.assertEqual(problems, [])
        self.assertTrue(all(not it.present for it in items.values()))
        self.assertEqual(sex_p, 0.5)                      # prior.probability, not 1 or 0
        items, sex_p, _, _ = fixed({"bg.sex_female": {"present": False}})
        self.assertIsNone(sex_p)
        self.assertFalse(items["bg.sex_female"].present)

    def test_reported_missing_attributes_median_mean_and_zero(self):
        ckd = BG.inputs["bg.ckd"]
        sev = dataclasses.replace(ckd.dist("severity"), a=0.7)        # a mean that is not 0: severity still 0.0
        bg = with_input(BG, "bg.ckd", dists=tuple((k, sev if k == "severity" else d) for k, d in ckd.dists))
        items, _, problems, _ = fixed({"bg.ckd": {"present": True}, "bg.preg": {"present": True},
                                       "bg.old_mi": {"present": True}, "bg.allergen": {"present": True},
                                       "bg.sex_female": {"present": True}}, age=30.0, bg=bg)
        self.assertEqual(problems, [])
        got = {n: (it.when, it.xi) for n, it in items.items() if it.kind not in ("binary", "time_course")}
        self.assertEqual(got, {"bg.ckd": (8.0, 0.0), "bg.preg": (3000.0, 0.0), "bg.old_mi": (6.0, 0.0),
                               "bg.allergen": (2.0, 0.0)})
        items, _, _, _ = fixed({"bg.ckd": {"present": True, "duration_years": 3.0, "severity": -0.2}}, bg=bg)
        self.assertEqual((items["bg.ckd"].when, items["bg.ckd"].xi), (3.0, -0.2))

    def smoke(self, given, age=64.0, quit=None):
        bg = BG if quit is None else with_input(BG, "bg.smoke", quit=quit)
        items, _, problems, notes = fixed({"bg.smoke": given}, age=age, bg=bg)
        self.assertEqual(problems, [])
        return items["bg.smoke"].segments, notes

    def test_time_course_three_ways_of_quitting(self):
        q5, md = 5.0, 20.0                                # quit_duration_years median, start_age_years mean
        self.assertEqual(self.smoke({"present": True, "pack_years": 30.0, "currently_active": True})[0],
                         ((md, None, 30.0 / (64.0 - md)),))
        self.assertEqual(self.smoke({"present": True, "pack_years": 30.0, "currently_active": False})[0],
                         ((md, 64.0 - q5, 30.0 / (64.0 - q5 - md)),))
        self.assertEqual(self.smoke({"present": True, "pack_years": 30.0, "quit_duration_years": 3.0,
                                     "start_age_years": 25.0})[0], ((25.0, 61.0, 30.0 / 36.0),))
        self.assertEqual(self.smoke({"present": True, "currently_active": True})[0], ((md, None, 1.0),))  # median 1.0

    def test_quit_probability_at_the_presentation_age(self):
        """No quitting given: quit_probability on bg.age_years = age_t0; ≥ 0.5 quits (median years), else not."""
        place = BG.inputs["bg.smoke"].quit.place
        on_age = Link("logistic", None, 0.0, (Term("bg.age_years", "linear", (50.0, 1.0, 0.0, 0.0), 1.0),), (), place)
        for age, want_end in ((64.0, 59.0), (50.0, 45.0), (40.0, None)):     # σ(14), σ(0) = 0.5, σ(−10)
            with self.subTest(age=age):
                segs, notes = self.smoke({"present": True, "pack_years": 10.0}, age=age, quit=on_age)
                self.assertEqual(segs[0][1], want_end)
                self.assertTrue(any("quit_probability" in n for n in notes))
        self.assertEqual(self.smoke({"present": True}, quit=dataclasses.replace(on_age, intercept=-100.0))[0],
                         ((20.0, None, 1.0),))
        self.assertEqual(self.smoke({"present": True})[0], ((20.0, None, 1.0),))        # the table's 0.3 < 0.5

    def test_pack_years_span_floor(self):
        floor = LOADED.config.model["pack_years_min_span_years"]
        segs, notes = self.smoke({"present": True, "pack_years": 2.0, "start_age_years": 63.0,
                                  "quit_duration_years": 2.0})
        self.assertEqual(segs, ((62.0 - floor, 62.0, 2.0 / floor),))
        self.assertTrue(notes)
        self.assertEqual(fixed({"bg.smoke": {"present": True, "pack_years": 0}})[0]["bg.smoke"].present, False)


# --------------------------------------------------------- small system ---

MECH = ("  - {target: d.s, role: signed_rate, source: d.s, kernel: linear, weight: -0.002}\n"
        "  - {target: d.s, role: signed_rate, source: d.cap, kernel: linear, weight: 0.001}\n")
CASE = dict(age_years=20.5, reported={"bg.sex_female": {"present": True},
                                      "bg.old_mi": {"present": True, "years_ago": 0.2},
                                      "bg.allergen": {"present": True, "hours_before_presentation": 5.0}},
            treatments=[], t_obs=[-10.0, 24.0, 3000.0])


def small(chronic=100000, acute=50000, rtol_chronic=1.0e-6, rtol_acute=1.0e-5, atol_zero=1.0e-6):
    m = bg_model().mech(MECH, ["d.s"])
    load = {"d.hb": "loadings: {ax_a: 1.0}", "d.cap": "loadings: {ax_a: 0.5}", "d.s": "loadings: {ax_a: 0.2}"}
    m.pops = [p.replace(", sd: 0.0}", f", sd: 0.0, {load[n]}}}") if (n := p.split("name: ")[1].split(",")[0]) in load
              else p for p in m.pops]
    m.pops = [("    - {name: d.scar, distribution: logit_normal, mean: -1.0, sd: 0.0, loadings: {ax_a: 0.3}}\n"
               if "d.scar" in p else p) for p in m.pops]
    m.files["model_config.yaml"] = (
        _config.CONFIG_YAML
        .replace("ode_max_steps_acute: 50000", f"ode_max_steps_acute: {acute}")
        .replace("ode_max_steps_chronic: 100000", f"ode_max_steps_chronic: {chronic}")
        .replace("ode_rtol_chronic: 1.0e-6", f"ode_rtol_chronic: {rtol_chronic!r}")
        .replace("ode_rtol_acute: 1.0e-5", f"ode_rtol_acute: {rtol_acute!r}")
        .replace("ode_atol_zero: 1.0e-6", f"ode_atol_zero: {atol_zero!r}")
    )
    loaded = m.load_all()
    assert not loaded.problems, [p.text() for p in loaded.problems]
    return loaded


def base(loaded, **case):
    return SB.pre_base(loaded, loaded.config, SB.CaseInputs(**{**CASE, **case}))


class Start(unittest.TestCase):
    def test_start_columns_are_the_loadings(self):
        loaded = small()
        c = loaded.compiled
        y, present, S0, axes, problems = SB.start_state(c, loaded.loaded.schema)
        i = c.index()
        self.assertEqual((axes, problems), (("ax_a",), []))
        s = 1.0 / (1.0 + math.exp(1.0))
        self.assertEqual((y[i["d.hb"]], y[i["d.scar"]]), (14.0, s))
        self.assertEqual(S0[i["d.hb"], 0], 1.0)
        self.assertEqual(S0[i["d.cap"], 0], 0.5)
        self.assertAlmostEqual(S0[i["d.scar"], 0], 0.3 * s * (1.0 - s), places=15)
        self.assertEqual((S0[i["d.germ"], 0], S0[i["d.load"], 0]), (0.0, 0.0))


class Walk(unittest.TestCase):
    loaded = small()

    def fd(self, b, t):
        """J_ax(t) by central differences in z (fdjac's step rule), each side a values-only walk to t."""
        c = b.c
        h = fdjac.REL_STEP * max(1.0, 0.0)
        cols = []
        for sign in (1.0, -1.0):
            y0 = b.walk_args["y0"] + sign * h * b.walk_args["S0"][:, 0]
            r = integrate_sens.run(**dict(b.walk_args, y0=y0, sens=False, S0=None), t_stop=b.t_end + t)
            self.assertIsNone(r.halt)
            cols.append(r.y_end)
        return (cols[0] - cols[1]) / (2 * h)

    def test_baseline_values_jacobian_hold_and_birth(self):
        b = base(self.loaded)
        c = b.c
        i = c.index()
        jump = b.t_end - 5.0                               # the exposure's events (walk clock)
        self.assertEqual(len(b.sch.jumps), 2)             # old_mi 0.2 years ago, the exposure 5 h ago
        self.assertAlmostEqual(b.sch.jumps[0].t, 0.3 * H, places=6)
        self.assertEqual(b.sch.jumps[1].t, jump)
        for t in (0.0, -2.0, -1000.0, -3000.0):           # t0; after the exposure's jump; before it, after old_mi; before both
            with self.subTest(t=t):
                p = b.mu_pre(t)
                d = self.fd(b, t)
                got = p.J[:, 0]
                ok = p.present & np.isfinite(d)
                np.testing.assert_allclose(got[ok], d[ok], rtol=1e-4, atol=1e-7)
                again = integrate_sens.run(**b.walk_args, t_stop=b.t_end + t)          # one walk from the start
                self.assertTrue(np.array_equal(again.y_end, p.y, equal_nan=True))
                self.assertTrue(np.array_equal(again.S_end[:, :1], p.J))
        self.assertEqual(b.mu_pre(-3000.0).J[i["d.scar"], 0], b.start.J[i["d.scar"], 0])
        self.assertNotEqual(b.mu_pre(-1000.0).J[i["d.scar"], 0], b.start.J[i["d.scar"], 0])   # approach_one carried
        held = b.mu_pre(b.t_traj_start - 100.0)
        self.assertTrue(held.held)
        self.assertTrue(np.array_equal(held.J, b.start.J))
        self.assertEqual(b.stats["held"], 1)
        with self.assertRaises(SB.BaseStop):
            b.mu_pre(-20.6 * H)                            # before birth (6.2)
        with self.assertRaises(SB.BaseStop):
            b.p_h0(3000.5)                                 # past t_obs,max

    def test_old_path_and_after_t0(self):
        b = base(self.loaded)
        c = b.c
        w = ensemble.Walker(self.loaded, 20.0, 20.5, {}, 1, 0)
        start = np.where(b.walk_args["present0"], b.walk_args["y0"], 0.0)
        y, present, found = w.walk_one((start, b.walk_args["present0"].copy(), b.sch), b.walk_args["atol"])
        self.assertEqual(found, [])
        np.testing.assert_allclose(np.where(present, y, np.nan), b.at_t0.y, rtol=1e-3, atol=1e-6)
        p = b.p_h0(24.0)
        again = integrate_sens.run(**b.post_args, t_stop=24.0)
        self.assertTrue(np.array_equal(again.y_end, p.y, equal_nan=True))
        self.assertIsNone(p.J)
        self.assertEqual(b.stats["segments_walked"], 2)
        self.assertTrue(np.array_equal(b.p_h0(0.0).y, b.at_t0.y, equal_nan=True))

    def test_trajectory_for_the_onset_prior(self):
        b = base(self.loaded)
        tr, offset = b.trajectory([CLOCK, "bg.smoke"])
        self.assertEqual(offset, b.t_end)
        self.assertEqual((tr.t[0], tr.t[-1]), (b.sch.t_start, b.t_end))
        self.assertTrue(np.all(np.diff(tr.t) > 0))
        self.assertTrue(np.array_equal(tr.y[-1], b.at_t0.y, equal_nan=True))
        self.assertEqual(tr.inputs[-1][CLOCK], 20.5)


class Limits(unittest.TestCase):
    """2.4 / 补 1: to t0 against ode_max_steps_chronic, after it from 0 against ode_max_steps_acute; past either the
    baseline stops by name (scenario B)."""

    def test_each_segment_its_own_key(self):
        b = base(small())
        st_c, st_a = b.stats["chronic"], b.stats["acute"]
        n_c, n_a = st_c["steps"] + st_c["rejected"], st_a["steps"] + st_a["rejected"]
        self.assertGreater(n_c, 3)
        self.assertGreaterEqual(n_a, 2)                   # the acute limit n_a - 1 is still a positive integer
        with self.assertRaises(SB.BaseStop) as e:
            base(small(chronic=n_c - 1))
        h = e.exception.halt
        self.assertEqual((e.exception.segment, h.kind, h.limit, h.accepted + h.rejected), ("chronic", ode_halt.ODE_MAX_STEPS,
                                                                                            n_c - 1, n_c - 1))
        self.assertLess(h.t, b.t_end)
        self.assertIsNotNone(h.stiffest)
        self.assertIn("ODE_MAX_STEPS", e.exception.problems[0].message)
        self.assertIsNotNone(e.exception.problems[0].file)
        base(small(chronic=n_c))                           # exactly enough
        with self.assertRaises(SB.BaseStop) as e:
            base(small(chronic=n_c, acute=n_a - 1))        # the acute count starts from 0 at t0
        h = e.exception.halt
        self.assertEqual((e.exception.segment, h.limit, h.accepted + h.rejected), ("acute", n_a - 1, n_a - 1))
        self.assertGreater(h.t, 0.0)
        self.assertIn("ODE_MAX_STEPS", e.exception.problems[0].message)
        base(small(chronic=n_c, acute=n_a))


class Tolerances(unittest.TestCase):
    """2.4 lines 302-303: both segments of 12.1 第 1 条 pass ode_rtol_chronic and s12_tol.atol on the 20-year start
    before baseline_shifts; no s12 module reads the old path's tolerance constants or function."""

    def test_both_segments_pass_rtol_and_atol_from_the_three_keys(self):
        rtol_c, rtol_a, atol_z = 2.5e-6, 7.5e-5, 4.2e-7
        loaded = small(rtol_chronic=rtol_c, rtol_acute=rtol_a, atol_zero=atol_z)
        c = loaded.compiled
        idx = c.index()
        y_ref, _, _, _, problems = SB.start_state(c, loaded.loaded.schema)
        self.assertEqual(problems, [])
        want_atol = s12_tol.atol(c, y_ref, rtol_c, atol_z)
        s_scar = 1.0 / (1.0 + math.exp(1.0))
        self.assertEqual(want_atol[idx["d.hb"]], rtol_c * 14.0)           # before baseline_shifts (not 14 * e^-0.1)
        self.assertAlmostEqual(want_atol[idx["d.scar"]], rtol_c * s_scar, places=20)
        self.assertEqual(want_atol[idx["d.cap"]], rtol_c * 1.0)
        self.assertEqual(want_atol[idx["d.germ"]], rtol_c * 1.0)
        self.assertEqual(want_atol[idx["d.load"]], atol_z)
        self.assertEqual(want_atol[idx["d.s"]], atol_z)

        calls = []
        real_run = integrate_sens.run

        def spy(*args, **kwargs):
            calls.append((kwargs["rtol"], np.array(kwargs["atol"], copy=True), kwargs.get("sens", True),
                          kwargs["t0"], kwargs["t_stop"]))
            return real_run(*args, **kwargs)

        reported_with_start_jump = {
            "bg.sex_female": {"present": True},
            "bg.old_mi": {"present": True, "years_ago": 0.5},             # at 20.0 years (t0w = 0): exercises at_start
            "bg.allergen": {"present": True, "hours_before_presentation": 5.0},
        }
        with mock.patch.object(integrate_sens, "run", side_effect=spy):
            b = base(loaded, reported=reported_with_start_jump)
            b.mu_pre(-500.0)
            b.p_h0(12.0)
            b.trajectory([CLOCK, "bg.smoke"])

        self.assertGreaterEqual(len(calls), 6)                            # at_start, chronic, acute, mu_pre, p_h0, trajectory
        self.assertTrue(any(sens and t_stop > t0 for _, _, sens, t0, t_stop in calls))
        self.assertTrue(any((not sens) and t0 == 0.0 and t_stop == 3000.0 for _, _, sens, t0, t_stop in calls))
        for got_rtol, got_atol, _, _, _ in calls:
            self.assertEqual(got_rtol, rtol_c)
            np.testing.assert_array_equal(got_atol, want_atol)

    def test_boundary_rounding_uses_the_same_atol_vector(self):
        loaded_wide = small(rtol_chronic=2.5e-6, atol_zero=5.0e-7)
        loaded_tight = small(rtol_chronic=2.5e-6, atol_zero=1.0e-7)
        load_cell = loaded_wide.compiled.index()["d.load"]
        real_attempt = integrate_sens.Walk.attempt
        nudged = []

        def nudge_once(walk, t, y, f0, J, T, h):
            st = real_attempt(walk, t, y, f0, J, T, h)
            if st is not None and not nudged:
                nudged.append(True)
                st.y[load_cell] = -3.0e-7              # within 5.0e-7 (placed back on 0), past 1.0e-7 (rejected)
            return st

        case_no_allergen = dict(reported={"bg.sex_female": {"present": True}}, t_obs=[24.0])
        with mock.patch.object(integrate_sens.Walk, "attempt", nudge_once):
            b_wide = base(loaded_wide, **case_no_allergen)
        self.assertEqual(b_wide.at_t0.y[load_cell], 0.0)
        self.assertEqual(b_wide.stats["chronic"]["rejected"], 0)

        nudged.clear()
        with mock.patch.object(integrate_sens.Walk, "attempt", nudge_once):
            b_tight = base(loaded_tight, **case_no_allergen)
        self.assertGreaterEqual(b_tight.stats["chronic"]["rejected"], 1)

    def test_s12_sources_do_not_mention_old_tolerances(self):
        v8_dir = Path(__file__).resolve().parents[2] / "v8"
        s12_files = sorted(v8_dir.glob("s12*.py"))
        self.assertGreaterEqual({p.name for p in s12_files}, {"s12.py", "s12_base.py", "s12_tol.py"})
        forbidden = ("integrate" + ".RTOL", "integrate" + ".ATOL", "ensemble" + ".tolerances")
        for path in s12_files:
            src = path.read_text(encoding="utf-8")
            for token in forbidden:
                with self.subTest(file=path.name, token=token):
                    self.assertNotIn(token, src)


if __name__ == "__main__":
    unittest.main()
