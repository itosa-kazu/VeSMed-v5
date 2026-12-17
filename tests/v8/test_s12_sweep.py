"""12.1 第 3 条: level-1 forward coarse quadrature over the standardized 2D grid (s12_sweep).

All numbers here are given constants or self-contained toy models in temporary directories; neither model/ nor spec/
under the repository root is read."""
from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy.special import ndtri
from scipy.stats import multivariate_normal

import _config
from _model import Model
from test_background_schema import BLOCKS as BG_BLOCKS, INPUTS as BG_INPUTS
from v8 import disease as D, integrate_sens, laplace_glue, observe, s12_base as SB, s12_sweep as SW, s12_tol, treatment

HOURS_PER_YEAR = 8766.0

# Given constants copied from real disease files in model/diseases/ (without reading model/ at test time):
# - model/diseases/anaphylaxis.yaml (disease_id: anaphylaxis): median_h: 0.75, log_sd: 0.85;
#   intensity: student_t, mean: 0.0, sd: 0.65, df: 5.0
ANAPHYLAXIS_MEDIAN_H = 0.75
ANAPHYLAXIS_LOG_SD = 0.85
ANAPHYLAXIS_INTENSITY = D.Intensity("student_t", 0.0, 0.65, 5.0)

# - model/diseases/pneumococcal_pneumonia.yaml (disease_id: pneumococcal_pneumonia): median_h: 54.0, log_sd: 0.70
PNEUMOCOCCAL_MEDIAN_H = 54.0
PNEUMOCOCCAL_LOG_SD = 0.70

# - model/diseases/primary_lung_cancer.yaml (disease_id: primary_lung_cancer): median_h: 2880.0, log_sd: 0.80
LUNG_CANCER_MEDIAN_H = 2880.0
LUNG_CANCER_LOG_SD = 0.80

# - model/diseases/idiopathic_pulmonary_fibrosis.yaml (disease_id: idiopathic_pulmonary_fibrosis):
#   median_h: 8766.0, log_sd: 0.75; intensity: normal, mean: 0.0, sd: 0.50
IPF_MEDIAN_H = 8766.0
IPF_LOG_SD = 0.75
IPF_INTENSITY = D.Intensity("normal", 0.0, 0.50, None)

# - model/diseases/_unlisted_disease.yaml (disease_id: _unlisted_disease):
#   median_h: 96.0, log_sd: 1.45; intensity: student_t, mean: 0.0, sd: 1.0, df: 3.0
UNLISTED_MEDIAN_H = 96.0
UNLISTED_LOG_SD = 1.45
UNLISTED_INTENSITY = D.Intensity("student_t", 0.0, 1.0, 3.0)


TOY_TX = """\
module_id: tx_toy
treatments:
  - treatment_id: drug_a
    name_ja: 薬A
    name_en: Drug A
    mode: continuous
    default_route: iv
    dose_unit: mg
    standard_dose:
      default: 40.0
      prior: {distribution: lognormal, median: 40.0, log_sd: 0.3}
  - treatment_id: proc_p
    name_ja: 処置P
    name_en: Procedure P
    mode: pulse_and_hold
    default_route: procedure
    pulse_duration_h: 2.0
variables_written: [rx.a, rx.p]
fluxes:
  - {target: rx.a, role: production, source: input.drug_a, kernel: linear, weight: 0.4,
     gates: [{var: rx.a, transform: one_minus}]}
  - {target: rx.a, role: clearance, source: rx.a, kernel: linear, weight: 0.1}
  - {target: rx.p, role: production, source: input.proc_p, kernel: linear, weight: 2.0,
     gates: [{var: rx.p, transform: one_minus}]}
"""

TOY_OBS = """\
module_id: obs_toy
observations:
  - observation_id: obs_s
    name_ja: 指標S
    name_en: Marker S
    kind: continuous
    reads: d.s
    unit: u
    noise: {family: normal, on: linear, scale: 0.5}
    delay_h: 0.0
  - observation_id: obs_hb
    name_ja: 指標Hb
    name_en: Marker Hb
    kind: continuous
    reads: d.hb
    unit: u
    noise: {family: normal, on: linear, scale: 1.0}
    delay_h: 0.0
"""


def build_toy_dm(diseases: dict[str, str], config_yaml: str | None = None,
                 extra_files: dict[str, str] | None = None):
    """Build a small self-contained DiseaseModel + observations dict in a temporary directory."""
    m = (Model()
         .cell("d.hb", mean=14.0)
         .cell("d.cap", scale="log_capacity", category="capacity", mean=0.0)
         .cell("d.scar", category="fraction", mean=0.0)
         .cell("d.load", absent=True)
         .cell("d.germ", scale="log", category="load", absent=True)
         .cell("d.s", scale="signed", category="balance", mean=1.0)
         .cell("rx.a", category="fraction", absent=True)
         .cell("rx.p", category="fraction", absent=True))
    m.bg(BG_INPUTS, "background_mechanisms/00_inputs.yaml")
    m.bg(BG_BLOCKS, "background_mechanisms/01_blocks.yaml")
    m.mech("  - {target: d.s, role: signed_rate, source: d.s, kernel: linear, center: 1.0, weight: -0.02}\n", ["d.s"])
    loadings = {"d.hb": "loadings: {ax_a: 0.8}", "d.s": "loadings: {ax_a: 0.4}"}
    m.pops = [
        p.replace(", sd: 0.0}", f", sd: 0.0, {loadings[n]}}}")
        if (n := p.split("name: ")[1].split(",")[0]) in loadings else p
        for p in m.pops
    ]
    m.files["treatments/01_tx.yaml"] = TOY_TX
    m.files["observations/01_obs.yaml"] = TOY_OBS
    if config_yaml is not None:
        m.files["model_config.yaml"] = config_yaml
    for rel, txt in (extra_files or {}).items():
        m.files[rel] = txt
    for did, body in diseases.items():
        m.files[f"diseases/{did}.yaml"] = body
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        m.write(root)
        dm = D.load(root)
    assert not dm.problems, [p.text() for p in dm.problems]
    os_ = observe.check_observations(dm.model.loaded.tree, dm.model.loaded.schema, dm.model.loaded.fluxes)
    assert not os_.problems, [p.text() for p in os_.problems]
    return dm, os_.entries


class AxisGainMath(unittest.TestCase):
    """12.1 line 925: 30x30 closed-form Delta_ax vs dense Gaussian integration directly in cell space."""

    def test_30x30_axis_gain_matches_dense_cell_space_gaussian_integral(self):
        rng = np.random.default_rng(20261216)
        n_cells, n_axes, n_obs = 48, 30, 14
        J = rng.normal(scale=0.35, size=(n_cells, n_axes))
        x0 = rng.normal(size=n_cells)
        C = rng.normal(scale=0.5, size=(n_obs, n_cells))
        sigma = rng.uniform(0.4, 1.5, size=n_obs)
        y = C @ x0 + rng.normal(scale=1.2, size=n_obs)

        inv_var = 1.0 / (sigma ** 2)
        g = C.T @ (inv_var * (y - C @ x0))
        R = C / sigma[:, None]
        H_obs = R.T @ R

        got = SW.project_axes(g, R, J)
        self.assertIsNotNone(got)
        b, A, delta_30 = got
        self.assertEqual(b.shape, (30,))
        self.assertEqual(A.shape, (30, 30))

        # Dense formula 1: directly in N_x x N_x cell space via Sigma_x = J J^T
        Sigma_x = J @ J.T
        M_dense = np.eye(n_cells) + Sigma_x @ H_obs
        sign_d, logdet_d = np.linalg.slogdet(M_dense)
        self.assertEqual(sign_d, 1.0)
        delta_cell_dense = 0.5 * float(g @ np.linalg.solve(M_dense, Sigma_x @ g)) - 0.5 * float(logdet_d)
        self.assertAlmostEqual(delta_30, delta_cell_dense, places=12)

        # Dense formula 2: exact marginal Gaussian log-density ratio in observation space
        Sigma_y = np.diag(sigma ** 2)
        ll_base = float(multivariate_normal(C @ x0, Sigma_y).logpdf(y))
        ll_marg = float(multivariate_normal(C @ x0, Sigma_y + C @ Sigma_x @ C.T).logpdf(y))
        self.assertAlmostEqual(delta_30, ll_marg - ll_base, places=12)

    def test_empty_and_nonfinite_inputs(self):
        J = np.ones((5, 30), dtype=float)
        got = SW.project_axes(np.zeros(5), np.zeros((0, 5)), J)
        self.assertIsNotNone(got)
        self.assertEqual(got[2], 0.0)
        bad_g = np.array([1.0, math.nan, 0.0, 0.0, 0.0])
        self.assertIsNone(SW.project_axes(bad_g, np.ones((2, 5)), J))
        bad_A = np.full((30, 30), math.nan)
        self.assertIsNone(SW.delta_ax_from_b_A(np.zeros(30), bad_A))


class BoundsAndGridMath(unittest.TestCase):
    """12.1 lines 913-915 and 919: u_max, u_hi, u_lo, tau_sweep on real disease numbers, and 7-point xi grid."""

    def test_bounds_by_hand_on_real_disease_constants(self):
        cfg = _config.config()
        q_tail = -float(ndtri(1.0e-4))  # Phi^-1(1 - 1e-4)

        # 1. anaphylaxis (60 y): quad_u_half_width = 3.7 binds u_hi; -quad_u_half_width = -3.7 binds u_lo
        b1 = SW.coarse_bounds(ANAPHYLAXIS_MEDIAN_H, ANAPHYLAXIS_LOG_SD, 60.0, cfg)
        want_umax_1 = min(q_tail, (math.log(60.0 * HOURS_PER_YEAR) - math.log(0.75)) / 0.85)
        self.assertAlmostEqual(b1.u_max, want_umax_1, places=14)
        self.assertEqual(b1.u_hi, 3.7)
        self.assertEqual(b1.u_lo, -3.7)
        self.assertAlmostEqual(b1.tau_sweep, 0.75 * math.exp(0.85 * 3.7), places=13)
        self.assertEqual(b1.xi_half, 3.5)

        # 2. primary_lung_cancer (60 y): coarse_max_lag_h = 8766.0 binds u_hi
        b2 = SW.coarse_bounds(LUNG_CANCER_MEDIAN_H, LUNG_CANCER_LOG_SD, 60.0, cfg)
        want_uhi_2 = (math.log(8766.0) - math.log(2880.0)) / 0.80
        self.assertAlmostEqual(b2.u_max, q_tail, places=14)
        self.assertAlmostEqual(b2.u_hi, want_uhi_2, places=14)
        self.assertEqual(b2.u_lo, -3.7)
        self.assertAlmostEqual(b2.tau_sweep, 8766.0, places=11)

        # 3. idiopathic_pulmonary_fibrosis (60 y): coarse_max_lag_h = 8766.0 == median_h -> u_hi = 0.0
        b3 = SW.coarse_bounds(IPF_MEDIAN_H, IPF_LOG_SD, 60.0, cfg)
        self.assertEqual(b3.u_hi, 0.0)
        self.assertEqual(b3.u_lo, -3.7)
        self.assertEqual(b3.tau_sweep, 8766.0)

        # 4. idiopathic_pulmonary_fibrosis at young age (0.2 y): u_max binds u_hi AND (u_hi - 2.0) binds u_lo!
        b4 = SW.coarse_bounds(IPF_MEDIAN_H, IPF_LOG_SD, 0.2, cfg)
        want_umax_4 = (math.log(0.2 * HOURS_PER_YEAR) - math.log(8766.0)) / 0.75  # -ln(5)/0.75 ≈ -2.1459184
        self.assertAlmostEqual(b4.u_max, want_umax_4, places=14)
        self.assertAlmostEqual(b4.u_hi, want_umax_4, places=14)
        self.assertAlmostEqual(b4.u_lo, want_umax_4 - 2.0, places=14)
        self.assertLess(b4.u_lo, -3.7)
        self.assertAlmostEqual(b4.tau_sweep, 0.2 * HOURS_PER_YEAR, places=11)

        # 5. pneumococcal_pneumonia when quad_u_half_width is widened to 4.0: u_max = Phi^-1(1 - 1e-4) binds u_hi
        cfg_wide = _config.config(_config.CONFIG_YAML.replace("quad_u_half_width: 3.7", "quad_u_half_width: 4.0"))
        b5 = SW.coarse_bounds(PNEUMOCOCCAL_MEDIAN_H, PNEUMOCOCCAL_LOG_SD, 60.0, cfg_wide)
        self.assertAlmostEqual(b5.u_hi, q_tail, places=14)
        self.assertEqual(b5.u_lo, -4.0)

    def test_midpoint_grid_seven_points_is_minus_three_to_plus_three(self):
        nodes, h = SW.midpoint_grid(-3.5, 3.5, 7)
        self.assertEqual(h, 1.0)
        np.testing.assert_array_equal(nodes, np.array([-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0]))

        u_nodes, h_u = SW.midpoint_grid(-3.7, 1.3, 25)
        self.assertAlmostEqual(h_u, 0.2, places=15)
        self.assertEqual(len(u_nodes), 25)
        self.assertAlmostEqual(float(u_nodes[0]), -3.6, places=15)
        self.assertAlmostEqual(float(u_nodes[-1]), 1.2, places=15)


class PriorJacobianIdentities(unittest.TestCase):
    """12.2 item 1 / 12.1 line 927: standardized coordinate log-density identities for u~ and xi~."""

    def test_u_prior_equals_lognormal_lag_plus_jacobian(self):
        for median_h, log_sd in ((PNEUMOCOCCAL_MEDIAN_H, PNEUMOCOCCAL_LOG_SD),
                                 (LUNG_CANCER_MEDIAN_H, LUNG_CANCER_LOG_SD),
                                 (UNLISTED_MEDIAN_H, UNLISTED_LOG_SD)):
            lag = D.Lag(median_h, log_sd)
            dummy_d = D.Disease("d", "日", "En", None, -5.0, (), lag, IPF_INTENSITY, (), (), False)
            for u_std in (-3.6, -1.25, 0.0, 0.85, 3.4):
                tau = median_h * math.exp(log_sd * u_std)
                lhs = SW.log_std_u_prior(u_std)
                rhs_scipy = lag.logpdf(tau) + math.log(tau * log_sd)
                rhs_glue = laplace_glue.lag_prior(dummy_d, tau)[0] + math.log(tau * log_sd)
                self.assertAlmostEqual(lhs, rhs_scipy, places=13)
                self.assertAlmostEqual(lhs, rhs_glue, places=13)

    def test_xi_prior_equals_physical_intensity_plus_log_sd_for_normal_and_student_t(self):
        normal_cases = (IPF_INTENSITY, D.Intensity("normal", 0.45, 0.80, None))
        student_cases = (ANAPHYLAXIS_INTENSITY, UNLISTED_INTENSITY, D.Intensity("student_t", -0.35, 1.25, 4.5))
        for it in normal_cases + student_cases:
            for xi_std in (-3.0, -1.1, 0.0, 0.75, 2.9):
                xi = it.mean + it.sd * xi_std
                lhs = SW.log_std_intensity_prior(it, xi_std)
                rhs = it.logpdf(xi) + math.log(it.sd)
                with self.subTest(family=it.family, sd=it.sd, xi_std=xi_std):
                    self.assertAlmostEqual(lhs, rhs, places=13)


class AreaWeightedSumMath(unittest.TestCase):
    """12.1 line 929: exact area-weighted logsumexp over a given ell table, bit-for-bit."""

    def test_area_logsumexp_matches_given_table_bit_for_bit(self):
        h_u, h_xi = 0.25, 1.4
        area = h_u * h_xi
        ell = np.array([
            [-850.5, -848.2, -math.inf],
            [-849.0, -847.25, -852.0],
        ], dtype=float)
        areas = np.full_like(ell, area)
        finite = [float(x) for x in ell.ravel() if math.isfinite(x)]
        terms = [math.log(area) + x for x in finite]
        top = max(terms)
        want = top + math.log(sum(math.exp(t - top) for t in terms))
        got = SW.area_logsumexp(areas, ell)
        self.assertEqual(got, want)

    def test_all_minus_inf_gives_minus_inf(self):
        ell = np.full((5, 5), -math.inf)
        areas = np.full((5, 5), 0.2)
        self.assertEqual(SW.area_logsumexp(areas, ell), -math.inf)


class CoarseSetModeAndReader(unittest.TestCase):
    """M_coarse / t_tx_first (including start_h == t0), mode selection, early reading -> P_H0, and translation vs fallback."""

    DISEASES = {
        "acute_d": (
            "disease_id: acute_d\nname_ja: 急性病\nname_en: Acute D\n"
            "propensity: {form: log_hazard_per_year, intercept: -4.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 10.0, log_sd: 0.5}\n"
            "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
            "on_onset:\n"
            "  - {var: d.s, op: add, value: 2.5, scale_with_intensity: add, intensity_scale: 0.4}\n"
        ),
        "slow_d": (
            "disease_id: slow_d\nname_ja: 慢性病\nname_en: Slow D\n"
            "propensity: {form: log_hazard_per_year, intercept: -6.0}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 400.0, log_sd: 0.6}\n"
            "intensity: {distribution: student_t, mean: 0.0, sd: 0.5, df: 5.0}\n"
            "on_onset:\n"
            "  - {var: d.s, op: add, value: 1.2, scale_with_intensity: none}\n"
        ),
        "_unlisted_disease": (
            "disease_id: _unlisted_disease\nname_ja: 名簿外\nname_en: Unlisted\n"
            "is_unlisted_catchall: true\n"
            "propensity: {form: log_hazard_per_year, intercept: -3.6}\n"
            "onset_lag_h: {distribution: lognormal, median_h: 24.0, log_sd: 0.5}\n"
            "intensity: {distribution: student_t, mean: 0.0, sd: 1.0, df: 3.0}\n"
            "variables_written: [d.s]\n"
            "fluxes:\n"
            "  - {target: d.s, role: signed_rate, source: disease.intensity, kernel: exp, scale: 0.2, weight: 0.05}\n"
        ),
    }

    @classmethod
    def setUpClass(cls):
        cfg_yaml = (
            _config.CONFIG_YAML
            .replace("coarse_u_points: 25", "coarse_u_points: 5")
            .replace("coarse_xi_points: 7", "coarse_xi_points: 3")
            .replace("coarse_fallback_u_points: 5", "coarse_fallback_u_points: 5")
            .replace("coarse_fallback_xi_points: 5", "coarse_fallback_xi_points: 3")
        )
        cls.dm, cls.obs = build_toy_dm(cls.DISEASES, config_yaml=cfg_yaml)

    def _plan(self, entries, age=40.0):
        p, probs = treatment.read(self.dm.model.treatments, entries, age_t0=age, ref_age=20.0)
        self.assertEqual(probs, [])
        return p

    def test_m_coarse_and_t_tx_first_including_start_at_t0(self):
        o = self.obs["obs_s"]
        readings = [(o, -12.0, 1.0, "u"), (o, 0.0, 2.0, "u"), (o, 6.0, 2.5, "u"), (o, 24.0, 1.8, "u")]

        # No post-t0 finite switch (only a chronic start_h: null, stop_h: null medication): t_tx_first = +inf
        cs_inf = SW.coarse_observations(readings, self._plan([{"treatment_id": "drug_a", "start_h": None, "stop_h": None}]))
        self.assertEqual(cs_inf.t_tx_first, math.inf)
        self.assertTrue(cs_inf.sweep_nonempty)
        self.assertEqual(cs_inf.m_sweep_indices, (0, 1, 2, 3))
        self.assertEqual(cs_inf.m_coarse_indices, (0, 1, 2, 3))
        self.assertEqual(cs_inf.delta_post, 24.0)

        # start_h == t0 (0.0): t_tx_first == 0.0, M_sweep keeps t_m <= 0.0 (-12.0 and 0.0), delta_post == 0.0
        cs_zero = SW.coarse_observations(
            readings, self._plan([{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": 48.0}])
        )
        self.assertEqual(cs_zero.t_tx_first, 0.0)
        self.assertTrue(cs_zero.sweep_nonempty)
        self.assertEqual(cs_zero.m_sweep_indices, (0, 1))
        self.assertEqual(cs_zero.m_coarse_indices, (0, 1))
        self.assertEqual(cs_zero.times, (-12.0, 0.0))
        self.assertEqual(cs_zero.delta_post, 0.0)

        # start_h == 0.0 and all findings strictly > 0.0: M_sweep is empty -> M_coarse takes ALL findings, fallback!
        post_only = [(o, 6.0, 2.5, "u"), (o, 24.0, 1.8, "u")]
        cs_empty = SW.coarse_observations(
            post_only, self._plan([{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": None}])
        )
        self.assertEqual(cs_empty.t_tx_first, 0.0)
        self.assertFalse(cs_empty.sweep_nonempty)
        self.assertEqual(cs_empty.m_sweep_indices, ())
        self.assertEqual(cs_empty.m_coarse_indices, (0, 1))
        self.assertEqual(cs_empty.times, (6.0, 24.0))
        self.assertEqual(cs_empty.delta_post, 24.0)

        # stop_h >= t0 on a chronic start_h: null medication: t_tx_first = stop_h = 6.0
        cs_stop = SW.coarse_observations(
            readings, self._plan([{"treatment_id": "drug_a", "start_h": None, "stop_h": 6.0}])
        )
        self.assertEqual(cs_stop.t_tx_first, 6.0)
        self.assertEqual(cs_stop.m_coarse_indices, (0, 1, 2))
        self.assertEqual(cs_stop.delta_post, 6.0)

    def test_mode_selection_rules(self):
        m = self.dm.model
        cfg = m.config
        # Case 1: allergen at -100 h, steady-state chronic drug (start_h: null), finite pre-t0 drug stopped at -120 h
        tx = [
            {"treatment_id": "drug_a", "start_h": None, "stop_h": None},
            {"treatment_id": "drug_a", "start_h": -200.0, "stop_h": -120.0},
        ]
        rep = {"bg.sex_female": {"present": False},
               "bg.allergen": {"present": True, "hours_before_presentation": 100.0}}
        base = SB.pre_base(m, cfg, SB.CaseInputs(30.0, rep, tx, [0.0, 12.0]))

        # acute_d has tau_sweep = 10 * exp(0.5 * 3.7) ≈ 63.598 h: (-63.598, 0) has NO event (-100 <= -63.6) and NO tx jump
        b_acute = SW.coarse_bounds(10.0, 0.5, 30.0, cfg)
        mode_a, basis_a = SW.choose_mode(b_acute.tau_sweep, True, base.sch, base.plan)
        self.assertEqual(mode_a, SW.MODE_TRANSLATION)
        self.assertEqual(basis_a.bg_events_in_window, ())
        self.assertEqual(basis_a.tx_jumps_in_window, ())

        # slow_d has tau_sweep = 400 * exp(0.6 * 3.7) ≈ 3683 h: (-3683, 0) catches BOTH allergen at -100 and tx jumps!
        b_slow = SW.coarse_bounds(400.0, 0.6, 30.0, cfg)
        mode_s, basis_s = SW.choose_mode(b_slow.tau_sweep, True, base.sch, base.plan)
        self.assertEqual(mode_s, SW.MODE_FALLBACK)
        self.assertEqual(len(basis_s.bg_events_in_window), 1)
        self.assertEqual(basis_s.bg_events_in_window[0][1], "bg.allergen")
        self.assertEqual(len(basis_s.tx_jumps_in_window), 2)

        # Empty M_sweep forces fallback even when window is clean
        mode_empty, basis_empty = SW.choose_mode(b_acute.tau_sweep, False, base.sch, base.plan)
        self.assertEqual(mode_empty, SW.MODE_FALLBACK)
        self.assertFalse(basis_empty.m_sweep_nonempty)

    def test_early_reading_returns_p_h0_and_translation_agrees_with_fallback(self):
        m, cfg = self.dm.model, self.dm.model.config
        o = self.obs["obs_s"]
        # Findings at -500 h (guaranteed earlier than acute_d's maximum lag ~63.6 h!), -5 h, 0 h, and +4 h
        readings = [(o, -500.0, 1.0, "u"), (o, -5.0, 2.2, "u"), (o, 0.0, 3.0, "u"), (o, 4.0, 2.8, "u")]
        t_obs = [t for _, t, _, _ in readings]

        # Run 1: clean background, no treatments -> all 3 diseases (including _unlisted_disease) run in translation mode
        base_tr = SB.pre_base(m, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], t_obs))
        res_tr = SW.sweep(self.dm, base_tr, readings, cfg)
        self.assertEqual(set(res_tr.diseases), {"acute_d", "slow_d", "_unlisted_disease"})
        for did, ds in res_tr.diseases.items():
            self.assertEqual(ds.mode, SW.MODE_TRANSLATION)
            self.assertIsNotNone(ds.trajectories)
            self.assertEqual(len(ds.trajectories), 3)
            self.assertTrue(math.isfinite(ds.l1), did)

        # For acute_d, every tau_a < 64 h, so t_m = -500.0 <= -tau_a MUST read P_H0(-500.0)
        ds_a = res_tr.diseases["acute_d"]
        p_h0_early = base_tr.p_h0(-500.0)
        idx_s = m.compiled.index()["d.s"]
        for a in range(ds_a.n_u):
            self.assertLessEqual(-500.0, -float(ds_a.tau_nodes[a]))
            pt_early = SW.state(res_tr, "acute_d", a, 1, -500.0)
            np.testing.assert_array_equal(pt_early.y, p_h0_early.y)
            np.testing.assert_array_equal(pt_early.present, p_h0_early.present)
            # Boundary equality t_m == -tau_a also reads P_H0(-tau_a)
            t_eq = -float(ds_a.tau_nodes[a])
            pt_eq = res_tr.state("acute_d", a, 1, t_eq)
            np.testing.assert_array_equal(pt_eq.y, base_tr.p_h0(t_eq).y)
            # After onset (t_m = 0.0 > -tau_a), acute_d added +2.5 to d.s so state differs from P_H0(0.0)
            pt_t0 = res_tr.state("acute_d", a, 1, 0.0)
            self.assertGreater(pt_t0.y[idx_s], base_tr.p_h0(0.0).y[idx_s] + 0.5)

        # Run 2: force fallback mode on the exact same time-invariant system (via an unused tx jump at t0 = 0.0 with
        # post-t0 findings only so M_sweep is empty, while drug_a writes rx.a which d.s and obs_s do not read!)
        post_readings = [(o, 4.0, 2.8, "u")]
        base_tr2 = SB.pre_base(m, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], [4.0]))
        res_tr2 = SW.sweep(self.dm, base_tr2, post_readings, cfg)
        base_fb2 = SB.pre_base(
            m, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}},
                                  [{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": None}], [4.0])
        )
        res_fb2 = SW.sweep(self.dm, base_fb2, post_readings, cfg)
        self.assertEqual(res_tr2.diseases["acute_d"].mode, SW.MODE_TRANSLATION)
        self.assertEqual(res_fb2.diseases["acute_d"].mode, SW.MODE_FALLBACK)
        self.assertIsNotNone(res_fb2.diseases["acute_d"].fallback_states)
        np.testing.assert_allclose(res_tr2.diseases["acute_d"].ell, res_fb2.diseases["acute_d"].ell, rtol=1e-4, atol=1e-4)
        self.assertAlmostEqual(res_tr2.diseases["acute_d"].l1, res_fb2.diseases["acute_d"].l1, delta=1e-4)

    def test_acute_tolerances_max_steps_and_own_jacobian_are_passed(self):
        rtol_a, atol_z, limit_a = 3.2e-5, 6.4e-7, 1234
        cfg_yaml = (
            _config.CONFIG_YAML
            .replace("ode_rtol_acute: 1.0e-5", f"ode_rtol_acute: {rtol_a!r}")
            .replace("ode_atol_zero: 1.0e-6", f"ode_atol_zero: {atol_z!r}")
            .replace("ode_max_steps_acute: 50000", f"ode_max_steps_acute: {limit_a}")
            .replace("coarse_u_points: 25", "coarse_u_points: 2")
            .replace("coarse_xi_points: 7", "coarse_xi_points: 2")
        )
        dm, obs = build_toy_dm({"acute_d": self.DISEASES["acute_d"]}, config_yaml=cfg_yaml)
        m, cfg = dm.model, dm.model.config
        readings = [(obs["obs_s"], 0.0, 2.0, "u")]
        base = SB.pre_base(m, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        y_ref, _, _, _, _ = SB.start_state(m.compiled, m.loaded.schema)
        want_atol = s12_tol.atol(m.compiled, y_ref, rtol_a, atol_z)

        seen = []
        real_run = integrate_sens.run

        def spy(*args, **kwargs):
            seen.append((kwargs["rtol"], np.array(kwargs["atol"], copy=True), kwargs.get("sens", True),
                         kwargs["max_steps"], kwargs["own_jacobian"]))
            return real_run(*args, **kwargs)

        with mock.patch.object(integrate_sens, "run", side_effect=spy):
            SW.sweep(dm, base, readings, cfg)

        # Only the 2 xi translation walks run inside sweep (mu_pre queries use chronic rtol if uncached; filter acute walks)
        acute_calls = [c for c in seen if c[2] is False]
        self.assertEqual(len(acute_calls), 2)
        for got_rtol, got_atol, got_sens, got_max, got_own in acute_calls:
            self.assertEqual(got_rtol, rtol_a)
            np.testing.assert_array_equal(got_atol, want_atol)
            self.assertFalse(got_sens)
            self.assertEqual(got_max, limit_a)
            self.assertTrue(got_own)


class FailuresAndSFailRule(unittest.TestCase):
    """12.1 lines 928-930 & 12.2 item 5 (Scenario C, line 994): s_fail strict < rule, 5 failure reason counters, all -inf -> L1 = -inf."""

    def test_translation_s_fail_keeps_only_points_strictly_before_s_fail(self):
        # d.hb starts around 14.0; drain_d drains d.hb at constant rate -1.0/h via signed_rate? Wait: d.hb is non-negative
        # linear concentration, so signed_rate isn't allowed on non-negative linear cells or let's check: a signed_rate
        # with negative weight on a non-negative linear cell IS checked by boundary_problems? Wait: boundary_problems
        # checks clearance/transfer, signed_rate is only for signed/log/log_capacity! Instead, a derived quantity
        # `b.margin` with category `concentration` (non-negative!) and expr `10.0 - d.s` where `d.s` (signed, starts at 1.0)
        # rises at +1.0/h crosses 0 at s_fail = 9.0 h! OR on_onset subtracts on d.hb at jump, OR ode_max_steps_acute = 3
        # stops the walk at a clean intermediate s_fail! Let's test BOTH ode_max_steps_acute intermediate s_fail AND
        # derived domain halt at intermediate s_fail!
        diseases = {
            "ramp_d": (
                "disease_id: ramp_d\nname_ja: 上昇病\nname_en: Ramp D\n"
                "propensity: {form: log_hazard_per_year, intercept: -4.0}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 8.0, log_sd: 0.9}\n"
                "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
                "variables_written: [d.s]\n"
                "fluxes:\n"
                "  - {target: d.s, role: signed_rate, weight: 1.0}\n"
            ),
        }
        derived_yaml = (
            "derived:\n"
            "  - {name: d.margin, name_ja: 余裕, name_en: Margin, unit: u, category: concentration, expr: \"10.0 - d.s\"}\n"
        )
        cfg_yaml = (
            _config.CONFIG_YAML
            .replace("coarse_u_points: 25", "coarse_u_points: 7")
            .replace("coarse_xi_points: 7", "coarse_xi_points: 2")
        )
        dm, obs = build_toy_dm(diseases, config_yaml=cfg_yaml, extra_files={"mechanisms/00_derived.yaml": derived_yaml})
        m, cfg = dm.model, dm.model.config
        readings = [(obs["obs_s"], 0.0, 4.0, "u"), (obs["obs_s"], 2.0, 5.0, "u")]
        base = SB.pre_base(m, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], [0.0, 2.0]))
        res = SW.sweep(dm, base, readings, cfg)
        ds = res.diseases["ramp_d"]
        self.assertEqual(ds.mode, SW.MODE_TRANSLATION)
        for b, traj in enumerate(ds.trajectories):
            self.assertIsNotNone(traj.s_fail)
            self.assertGreater(traj.s_fail, 2.0)
            self.assertLess(traj.s_fail, ds.bounds.tau_sweep + 2.0)
            for a in range(ds.n_u):
                tau_a = float(ds.tau_nodes[a])
                needed = [tau_a + tm for tm in (0.0, 2.0) if tm > -tau_a]
                if all(s < traj.s_fail for s in needed):
                    self.assertTrue(math.isfinite(ds.ell[a, b]), (a, b, needed, traj.s_fail))
                else:
                    self.assertEqual(ds.ell[a, b], -math.inf)
        self.assertGreater(ds.valid_cells, 0)
        self.assertLess(ds.valid_cells, ds.total_cells)
        self.assertEqual(ds.failures[SW.FAIL_DERIVED_NONFINITE], ds.total_cells - ds.valid_cells)
        self.assertTrue(math.isfinite(ds.l1))

        # Also check exact boundary s == s_fail vs 1-ULP below s_fail:
        # s == s_fail must be rejected (strict < s_fail), while nextafter(s_fail, +inf) must be accepted.
        traj0 = ds.trajectories[0]
        with self.assertRaises(ValueError):
            traj0.point_at(traj0.s_fail, 2.0)
        cfg_1x1 = (
            _config.CONFIG_YAML
            .replace("coarse_u_points: 25", "coarse_u_points: 1")
            .replace("coarse_xi_points: 7", "coarse_xi_points: 1")
        )
        ok_1x1 = {
            "edge_d": (
                "disease_id: edge_d\nname_ja: 境界\nname_en: Edge\n"
                "propensity: {form: log_hazard_per_year, intercept: -4.0}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 4.0, log_sd: 0.5}\n"
                "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
                "on_onset:\n"
                "  - {var: d.s, op: add, value: 0.5, scale_with_intensity: none}\n"
            ),
        }
        dm_ex, obs_ex = build_toy_dm(ok_1x1, config_yaml=cfg_1x1)
        base_ex = SB.pre_base(
            dm_ex.model, dm_ex.model.config, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], [2.0])
        )
        real_run = integrate_sens.run

        def halt_at(s_cut: float):
            def wrapped(*args, **kwargs):
                r = real_run(*args, **kwargs)
                if not kwargs.get("sens", True):
                    h = SW.ode_halt.Halt(SW.ode_halt.ODE_MAX_STEPS, s_cut, 0.1, 5, 0, 5)
                    keep = r.t <= s_cut
                    return integrate_sens.SensResult(
                        t=r.t[keep], y=r.y[keep], S=r.S[keep], present=r.present[keep], columns=r.columns,
                        t_end=s_cut, y_end=r.y_end, S_end=r.S_end, present_end=r.present_end,
                        stopped=[], switches=r.switches, snaps=r.snaps, stats=r.stats, halt=h,
                    )
                return r
            return wrapped

        # Midpoint u_0 = 0.0 -> tau_0 = 4.0; with t_m = 2.0, required s = 6.0
        with mock.patch.object(integrate_sens, "run", side_effect=halt_at(6.0)):
            res_eq = SW.sweep(dm_ex, base_ex, [(obs_ex["obs_s"], 2.0, 1.5, "u")], dm_ex.model.config)
        self.assertEqual(res_eq.diseases["edge_d"].ell[0, 0], -math.inf)
        self.assertEqual(res_eq.diseases["edge_d"].failures[SW.FAIL_ODE_MAX_STEPS], 1)

        with mock.patch.object(integrate_sens, "run", side_effect=halt_at(math.nextafter(6.0, math.inf))):
            res_lt = SW.sweep(dm_ex, base_ex, [(obs_ex["obs_s"], 2.0, 1.5, "u")], dm_ex.model.config)
        self.assertTrue(math.isfinite(res_lt.diseases["edge_d"].ell[0, 0]))
        self.assertEqual(res_lt.diseases["edge_d"].failures[SW.FAIL_ODE_MAX_STEPS], 0)

    def test_translation_point_at_rejects_unrecorded_intermediate_s(self):
        cfg_yaml = (
            _config.CONFIG_YAML
            .replace("coarse_u_points: 25", "coarse_u_points: 3")
            .replace("coarse_xi_points: 7", "coarse_xi_points: 2")
        )
        ok_d = {
            "ok_d": (
                "disease_id: ok_d\nname_ja: 正常\nname_en: OK\n"
                "propensity: {form: log_hazard_per_year, intercept: -4.0}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 6.0, log_sd: 0.4}\n"
                "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
                "on_onset:\n"
                "  - {var: d.s, op: add, value: 0.5, scale_with_intensity: none}\n"
            ),
        }
        dm, obs = build_toy_dm(ok_d, config_yaml=cfg_yaml)
        m, cfg = dm.model, dm.model.config
        base = SB.pre_base(m, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        res = SW.sweep(dm, base, [(obs["obs_s"], 0.0, 1.5, "u")], cfg)
        traj = res.diseases["ok_d"].trajectories[0]
        self.assertFalse(hasattr(traj, "extinction"))
        self.assertGreaterEqual(len(traj.s), 2)
        # Exact stored point succeeds:
        pt_exact = traj.point_at(float(traj.s[1]), 0.0)
        np.testing.assert_array_equal(pt_exact.y, traj.y[1])
        # Midpoint between two stored samples is not stored -> must raise with queried s and convention note:
        s_mid = 0.5 * (float(traj.s[0]) + float(traj.s[1]))
        self.assertNotIn(s_mid, set(traj.s.tolist()))
        with self.assertRaises(ValueError) as ctx:
            traj.point_at(s_mid, 0.0)
        self.assertIn(repr(s_mid), str(ctx.exception))
        self.assertIn("约定没给存点之间怎么取", str(ctx.exception))

    def test_fallback_missing_outputs_without_halt_raises_instead_of_counting_failure(self):
        with self.assertRaises(RuntimeError):
            SW._classify_halt(None, (), set())

        cfg_yaml = (
            _config.CONFIG_YAML
            .replace("coarse_fallback_u_points: 5", "coarse_fallback_u_points: 2")
            .replace("coarse_fallback_xi_points: 5", "coarse_fallback_xi_points: 2")
        )
        ok_d = {
            "fb_d": (
                "disease_id: fb_d\nname_ja: 回退\nname_en: Fallback D\n"
                "propensity: {form: log_hazard_per_year, intercept: -4.0}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 6.0, log_sd: 0.4}\n"
                "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
                "on_onset:\n"
                "  - {var: d.s, op: add, value: 0.5, scale_with_intensity: none}\n"
            ),
        }
        dm, obs = build_toy_dm(ok_d, config_yaml=cfg_yaml)
        m, cfg = dm.model, dm.model.config
        # start_h = 0.0 with finding at 4.0 -> M_sweep empty -> fallback mode with later_times = [4.0] (1 point wanted)
        base = SB.pre_base(
            m, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}},
                                  [{"treatment_id": "drug_a", "start_h": 0.0, "stop_h": None}], [4.0])
        )
        real_run = integrate_sens.run

        def drop_outputs(*args, **kwargs):
            r = real_run(*args, **kwargs)
            if not kwargs.get("sens", True) and kwargs.get("t_out"):
                return integrate_sens.SensResult(
                    t=np.zeros(0, dtype=float),
                    y=np.zeros((0, m.compiled.n), dtype=float),
                    S=np.zeros((0, m.compiled.n, 0), dtype=float),
                    present=np.zeros((0, m.compiled.n), dtype=bool),
                    columns=r.columns, t_end=r.t_end, y_end=r.y_end, S_end=r.S_end,
                    present_end=r.present_end, stopped=[], switches=r.switches,
                    snaps=r.snaps, stats=r.stats, halt=None,
                )
            return r

        with mock.patch.object(integrate_sens, "run", side_effect=drop_outputs):
            with self.assertRaises(RuntimeError) as ctx:
                SW.sweep(dm, base, [(obs["obs_s"], 4.0, 1.5, "u")], cfg)
        msg = str(ctx.exception)
        self.assertIn("fb_d", msg)
        self.assertIn("(0, 0)", msg)
        self.assertIn("1", msg)
        self.assertIn("0", msg)

    def test_all_five_failure_reasons_and_all_failed_listed_by_name(self):
        diseases = {
            "ok_d": (
                "disease_id: ok_d\nname_ja: 正常\nname_en: OK\n"
                "propensity: {form: log_hazard_per_year, intercept: -4.0}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 6.0, log_sd: 0.4}\n"
                "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
                "on_onset:\n"
                "  - {var: d.s, op: add, value: 0.5, scale_with_intensity: none}\n"
            ),
            # 1. State out of domain: on_onset subtracts 100 from d.hb (starts at 14.0 -> -86.0 < 0) on every grid cell
            "fail_state_d": (
                "disease_id: fail_state_d\nname_ja: 越界\nname_en: State Fail\n"
                "propensity: {form: log_hazard_per_year, intercept: -4.0}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 6.0, log_sd: 0.4}\n"
                "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
                "on_onset:\n"
                "  - {var: d.hb, op: subtract, value: 100.0, scale_with_intensity: none}\n"
            ),
            # 2. Derived non-finite: on_onset pushes d.s to -9.0 where derived ln(d.s + 3.0) is out of domain
            "fail_derived_d": (
                "disease_id: fail_derived_d\nname_ja: 代数失敗\nname_en: Derived Fail\n"
                "propensity: {form: log_hazard_per_year, intercept: -4.0}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 6.0, log_sd: 0.4}\n"
                "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
                "on_onset:\n"
                "  - {var: d.s, op: subtract, value: 10.0, scale_with_intensity: none}\n"
            ),
            # 3. Propensity non-finite: trajectory/derived/likelihood/A are all valid (d.s = 1.5),
            #    while propensity reads ln(d.s - 2.0) at mu_pre (d.s = 1.0 -> 1.0 - 2.0 = -1.0 <= 0, out of domain)
            "fail_prop_d": (
                "disease_id: fail_prop_d\nname_ja: 発症率失敗\nname_en: Propensity Fail\n"
                "propensity:\n"
                "  form: log_hazard_per_year\n"
                "  intercept: -4.0\n"
                "  terms:\n"
                "    - {var: d.s, kernel: ln, offset: -2.0, weight: 1.0}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 6.0, log_sd: 0.4}\n"
                "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
                "on_onset:\n"
                "  - {var: d.s, op: add, value: 0.5, scale_with_intensity: none}\n"
            ),
            # 4. Likelihood/A non-finite: state, derived, and propensity stay valid, observation expr ln(d.s) fails at d.s = -0.5
            "fail_lik_d": (
                "disease_id: fail_lik_d\nname_ja: 尤度失敗\nname_en: Lik Fail\n"
                "propensity: {form: log_hazard_per_year, intercept: -4.0}\n"
                "onset_lag_h: {distribution: lognormal, median_h: 6.0, log_sd: 0.4}\n"
                "intensity: {distribution: normal, mean: 0.0, sd: 0.5}\n"
                "on_onset:\n"
                "  - {var: d.s, op: subtract, value: 1.5, scale_with_intensity: none}\n"
            ),
        }
        derived_yaml = (
            "derived:\n"
            "  - {name: d.pos_log, name_ja: 対数, name_en: PosLog, unit: u, expr: \"ln(d.s + 3.0)\"}\n"
        )
        obs_yaml = TOY_OBS + (
            "  - observation_id: obs_lns\n"
            "    name_ja: 対数S\n"
            "    name_en: Ln S\n"
            "    kind: continuous\n"
            "    expr: \"ln(d.s)\"\n"
            "    unit: u\n"
            "    noise: {family: normal, on: linear, scale: 0.5}\n"
            "    delay_h: 0.0\n"
        )
        cfg_yaml = (
            _config.CONFIG_YAML
            .replace("coarse_u_points: 25", "coarse_u_points: 3")
            .replace("coarse_xi_points: 7", "coarse_xi_points: 2")
        )
        dm, obs = build_toy_dm(
            diseases, config_yaml=cfg_yaml,
            extra_files={"mechanisms/00_derived.yaml": derived_yaml, "observations/01_obs.yaml": obs_yaml}
        )
        m, cfg = dm.model, dm.model.config
        readings = [(obs["obs_lns"], 0.0, 0.2, "u")]
        base = SB.pre_base(m, cfg, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        res = SW.sweep(dm, base, readings, cfg)

        self.assertTrue(math.isfinite(res.diseases["ok_d"].l1))
        self.assertFalse(res.diseases["ok_d"].all_failed)

        for did, reason in (("fail_state_d", SW.FAIL_STATE_OUT_OF_DOMAIN),
                            ("fail_derived_d", SW.FAIL_DERIVED_NONFINITE),
                            ("fail_prop_d", SW.FAIL_PROPENSITY_NONFINITE),
                            ("fail_lik_d", SW.FAIL_LIKELIHOOD_OR_AX)):
            ds = res.diseases[did]
            self.assertEqual(ds.l1, -math.inf, did)
            self.assertTrue(ds.all_failed, did)
            self.assertEqual(ds.valid_cells, 0, did)
            self.assertEqual(ds.failures[reason], 6, (did, ds.failures))
            self.assertEqual(sum(ds.failures.values()), 6, (did, ds.failures))
            self.assertTrue(np.all(ds.ell == -math.inf))

        self.assertEqual(res.all_failed, ("fail_derived_d", "fail_lik_d", "fail_prop_d", "fail_state_d"))
        summ = SW.summary(res)
        self.assertEqual(summ["failures"][SW.FAIL_PROPENSITY_NONFINITE], 6)
        self.assertEqual(summ["failures"][SW.FAIL_LIKELIHOOD_OR_AX], 6)

        # 5. ode_max_steps_acute = 1: walk stops before reaching any tau_a > 0 -> all cells fail under ode_max_steps_acute
        cfg_1 = _config.config(cfg_yaml.replace("ode_max_steps_acute: 50000", "ode_max_steps_acute: 1"))
        base_1 = SB.pre_base(m, cfg_1, SB.CaseInputs(25.0, {"bg.sex_female": {"present": False}}, [], [0.0]))
        res_1 = SW.sweep(dm, base_1, [(obs["obs_s"], 0.0, 1.0, "u")], cfg_1)
        ds_ok_1 = res_1.diseases["ok_d"]
        self.assertGreater(ds_ok_1.failures[SW.FAIL_ODE_MAX_STEPS], 0)


if __name__ == "__main__":
    unittest.main()
