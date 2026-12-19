"""12.1 第 2 条 (lines 904-911) & 12.3 路 B 第一款 (line 1018): ell_max, per-finding residuals r_m without any ODE walk,
recursive derived/neural expansion to 10 patient_schema physiological/compartment blocks (excluding rx.*, 00 and 11),
B_m = 0 accounting, negative-residual accounting under scale_rel / log-resolution without clamping, and block_sums
strictly above dual_skip_high_residual_item_nats.

Given predictions, readings, states and small toy models only (no fabricated patient), plus a real-model block-mapping
test skipped when <repo>/model is absent."""
from __future__ import annotations

import dataclasses
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

import _config
from v8 import (
    algebra,
    background_schema,
    disease as D,
    laplace_glue,
    likelihood as lk,
    names,
    observe,
    s12_base as SB,
    s12_layer1 as L1,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
REAL_MODEL_DIR = REPO_ROOT / "model"


def _load_obs_toy(extra_files: dict[str, str], cells: list[tuple[str, str, str, float, str]] | None = None):
    """Build a small checked Model + observations dict with custom patient_schema files."""
    files: dict[str, str] = {
        "patient_schema/00_population_axes.yaml": (
            "module_id: axes\n"
            "population:\n"
            "  reference_age_years: 20.0\n"
            "  axes:\n"
            "    - {axis_id: ax_a, name_ja: 軸A, name_en: Axis A}\n"
            "  variables: []\n"
        ),
    }
    pop_vars: list[str] = []
    by_schema_file: dict[str, list[str]] = {}
    if cells is None:
        cells = [
            ("inflam.x", "signed", "balance", 0.0, "01_inflammation_immune.yaml"),
            ("resp.p", "linear", "concentration", 2.0, "02_respiratory.yaml"),
            ("cardio.c", "signed", "balance", 1.0, "03_cardiovascular.yaml"),
            ("rx.drug", "linear", "concentration", 0.0, "11_therapeutics_pk.yaml"),
        ]
    for cname, scale, cat, mean, sfile in cells:
        is_rx = cname.startswith("rx.")
        extra = ", absent_by_default: true" if is_rx else ""
        by_schema_file.setdefault(sfile, []).append(
            f"  - {{name: {cname}, name_ja: 格, name_en: Cell, unit: u, scale: {scale}, category: {cat}{extra}}}\n"
        )
        if not is_rx:
            pop_vars.append(f"    - {{name: {cname}, mean: {mean!r}, sd: 0.0}}\n")
    for sfile, lines in by_schema_file.items():
        files[f"patient_schema/{sfile}"] = f"module_id: s_{sfile.split('_')[0]}\nvariables:\n" + "".join(lines)
    if pop_vars:
        files["patient_schema/00_population_axes.yaml"] = (
            "module_id: axes\n"
            "population:\n"
            "  reference_age_years: 20.0\n"
            "  axes:\n"
            "    - {axis_id: ax_a, name_ja: 軸A, name_en: Axis A}\n"
            "  variables:\n" + "".join(pop_vars)
        )
    files.update(extra_files)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_bytes(text.encode("utf-8"))
        _config.write(root)
        m = background_schema.load(root)
    assert not m.problems, [p.text() for p in m.problems]
    os_ = observe.check_observations(m.loaded.tree, m.loaded.schema, m.loaded.fluxes)
    assert not os_.problems, [p.text() for p in os_.problems]
    return m, os_.entries


class TestEllMaxAndResiduals(unittest.TestCase):
    """Four reading kinds (continuous value, censored '<x' / '>x', binary, ordinal): r >= 0 on given predictions,
    r == 0 when continuous mu == y, and un-clamped negative r counted by id under scale_rel / log+resolution."""

    @classmethod
    def setUpClass(cls):
        obs_yaml = """\
module_id: obs_test
observations:
  - observation_id: cont_lin_norm
    name_ja: 連続線形正規
    name_en: Continuous linear normal
    kind: continuous
    reads: inflam.x
    unit: u
    noise: {family: normal, on: linear, scale: 1.5}
    delay_h: 2.0

  - observation_id: cont_lin_res
    name_ja: 連続丸め
    name_en: Continuous rounded
    kind: continuous
    reads: inflam.x
    unit: u
    noise: {family: student_t, df: 5.0, on: linear, scale: 0.8}
    resolution: 0.4
    delay_h: 0.0

  - observation_id: cont_log_t
    name_ja: 連続対数t
    name_en: Continuous log student_t
    kind: continuous
    reads: resp.p
    unit: u
    noise: {family: student_t, df: 6.0, on: log, scale: 0.25}
    detection_limit: {lower: 0.5, upper: 10.0}
    delay_h: 0.0

  - observation_id: cont_log_res
    name_ja: 連続対数丸め
    name_en: Continuous log rounded
    kind: continuous
    reads: resp.p
    unit: u
    noise: {family: normal, on: log, scale: 0.2}
    resolution: 0.5
    delay_h: 0.0

  - observation_id: cont_scale_rel
    name_ja: 比例ノイズ連続
    name_en: Continuous with scale_rel
    kind: continuous
    reads: cardio.c
    unit: u
    noise: {family: normal, on: linear, scale: 1.0, scale_rel: 0.5}
    delay_h: 0.0

  - observation_id: bin_bounded
    name_ja: 二値所見
    name_en: Binary finding
    kind: binary
    probability:
      link: logistic
      p_min: 0.04
      p_max: 0.92
      intercept: -1.0
      terms:
        - {var: inflam.x, kernel: linear, weight: 1.5}
    delay_h: 0.0

  - observation_id: ord_4
    name_ja: 四段階所見
    name_en: Four-level ordinal finding
    kind: ordinal
    levels: ["neg", "trace", "1+", "2+"]
    latent_score:
      intercept: 0.0
      terms:
        - {var: inflam.x, kernel: linear, weight: 1.0}
    cutpoints: [-0.6, 0.8, 2.2]
    delay_h: 0.0
"""
        cls.model, cls.obs = _load_obs_toy({"observations/01_obs.yaml": obs_yaml})
        cls.c = cls.model.compiled
        cls.idx = cls.c.index()

    def _point(self, t: float, **cell_vals: float) -> SB.Point:
        y = np.zeros(self.c.n, dtype=float)
        present = np.ones(self.c.n, dtype=bool)
        defaults = {"inflam.x": 0.0, "resp.p": 2.0, "cardio.c": 1.0, "rx.drug": 0.0}
        defaults.update(cell_vals)
        for name, val in defaults.items():
            y[self.idx[name]] = float(val)
        return SB.Point(float(t), y, present, None)

    def _cfg_eps0(self):
        return dataclasses.replace(
            self.model.config,
            inference={**self.model.config.inference, "surprise_eps": 0.0},
        )

    def test_continuous_mu_equals_y_has_zero_residual_and_other_predictions_nonnegative(self):
        o_ln = self.obs["cont_lin_norm"]
        o_lr = self.obs["cont_lin_res"]
        o_lt = self.obs["cont_log_t"]
        o_lgr = self.obs["cont_log_res"]

        # Exact mu == y across distinct timestamps (note cont_lin_norm has delay_h = 2.0, so t_obs = 5.0 -> t_m = 3.0)
        readings_exact = [
            (o_ln, 5.0, -2.25, None),
            (o_lr, 0.0, 1.4, None),
            (o_lt, 1.0, 3.5, None),
            (o_lgr, 2.0, 2.0, None),
        ]
        f_exact = laplace_glue.Findings(
            self.c,
            readings_exact,
            weight_mode=laplace_glue.WEIGHT_MODE_S12,
            config=self.model.config,
            at_t0=self._point(0.0),
        )
        states_exact = {
            3.0: self._point(3.0, **{"inflam.x": -2.25}),
            0.0: self._point(0.0, **{"inflam.x": 1.4}),
            1.0: self._point(1.0, **{"resp.p": 3.5}),
            2.0: self._point(2.0, **{"resp.p": 2.0}),
        }
        r_exact = L1.residuals(f_exact, states_exact)
        self.assertEqual(r_exact.shape, (4,))
        np.testing.assert_array_equal(r_exact, np.zeros(4, dtype=float))

        # Offset predictions without scale_rel: r > 0 and equals analytic formula
        cfg0 = self._cfg_eps0()
        for x_pred in (-5.0, -2.25, 0.0, 4.1):
            f_one = laplace_glue.Findings(
                self.c,
                [(o_ln, 5.0, -2.25, None), (o_lr, 3.0, 1.4, None)],
                weight_mode=laplace_glue.WEIGHT_MODE_S12,
                config=cfg0,
                at_t0=self._point(0.0),
            )
            r_got = L1.residuals(f_one, {3.0: self._point(3.0, **{"inflam.x": x_pred})})
            self.assertGreaterEqual(r_got[0], 0.0)
            self.assertGreaterEqual(r_got[1], 0.0)
            want_0 = 0.5 * ((-2.25 - x_pred) / 1.5) ** 2
            self.assertAlmostEqual(r_got[0], want_0, places=14)

        for p_pred in (0.4, 1.2, 3.5, 9.0):
            f_log = laplace_glue.Findings(
                self.c,
                [(o_lt, 0.0, 3.5, None)],
                weight_mode=laplace_glue.WEIGHT_MODE_S12,
                config=cfg0,
                at_t0=self._point(0.0),
            )
            r_log = L1.residuals(f_log, {0.0: self._point(0.0, **{"resp.p": p_pred})})
            self.assertGreaterEqual(r_log[0], 0.0)

    def test_censored_below_and_above_readings_have_nonnegative_residuals(self):
        o_ln = self.obs["cont_lin_norm"]
        o_lt = self.obs["cont_log_t"]
        rd_below = lk.reading(o_lt, "<0.5")
        rd_above = lk.reading(o_lt, ">10.0")
        rd_lin_below = lk.reading(o_ln, "<-1.0")
        self.assertEqual(L1.ell_max(o_lt, rd_below), 0.0)
        self.assertEqual(L1.ell_max(o_lt, rd_above), 0.0)
        self.assertEqual(L1.ell_max(o_ln, rd_lin_below), 0.0)

        cfg0 = self._cfg_eps0()
        for p_pred in (0.05, 0.5, 2.0, 10.0, 50.0):
            for x_pred in (-20.0, -1.0, 5.0):
                f = laplace_glue.Findings(
                    self.c,
                    [
                        (o_lt, 0.0, "<", None),
                        (o_lt, 0.0, ">", None),
                        (o_ln, 2.0, "<-1.0", None),
                    ],
                    weight_mode=laplace_glue.WEIGHT_MODE_S12,
                    config=cfg0,
                    at_t0=self._point(0.0),
                )
                r = L1.residuals(f, {0.0: self._point(0.0, **{"inflam.x": x_pred, "resp.p": p_pred})})
                self.assertTrue(np.all(r >= 0.0), r)
                # At mu == x on symmetric linear normal, P(Y <= x) = 0.5 -> r = -ln(0.5) = ln(2)
                if x_pred == -1.0:
                    self.assertAlmostEqual(r[2], math.log(2.0), places=14)

    def test_binary_and_ordinal_ell_max_and_nonnegative_residuals(self):
        o_bin = self.obs["bin_bounded"]
        o_ord = self.obs["ord_4"]

        self.assertAlmostEqual(L1.ell_max(o_bin, lk.reading(o_bin, True)), math.log(0.92), places=15)
        self.assertAlmostEqual(L1.ell_max(o_bin, True), math.log(0.92), places=15)
        self.assertAlmostEqual(L1.ell_max(o_bin, lk.reading(o_bin, False)), math.log1p(-0.04), places=15)
        self.assertAlmostEqual(L1.ell_max(o_bin, False), math.log1p(-0.04), places=15)

        # Ordinal first/last levels have supremum 1 -> ell_max == 0.0; middle levels achieve max at cutpoint midpoint
        self.assertEqual(L1.ell_max(o_ord, lk.reading(o_ord, "neg")), 0.0)
        self.assertEqual(L1.ell_max(o_ord, lk.reading(o_ord, "2+")), 0.0)
        mid_trace = 0.5 * (-0.6 + 0.8)  # 0.1
        mid_1p = 0.5 * (0.8 + 2.2)     # 1.5
        self.assertAlmostEqual(
            L1.ell_max(o_ord, lk.reading(o_ord, "trace")),
            lk.level_loglik(o_ord, mid_trace, 1)[0],
            places=15,
        )
        self.assertAlmostEqual(
            L1.ell_max(o_ord, lk.reading(o_ord, "1+")),
            lk.level_loglik(o_ord, mid_1p, 2)[0],
            places=15,
        )

        # At exact cutpoint midpoint eta = inflam.x = 0.1 (for "trace") and 1.5 (for "1+"), residual is 0.0
        f_mid = laplace_glue.Findings(
            self.c,
            [(o_ord, 0.0, "trace", None), (o_ord, 1.0, "1+", None)],
            weight_mode=laplace_glue.WEIGHT_MODE_S12,
            config=self.model.config,
            at_t0=self._point(0.0),
        )
        r_mid = L1.residuals(
            f_mid,
            {
                0.0: self._point(0.0, **{"inflam.x": mid_trace}),
                1.0: self._point(1.0, **{"inflam.x": mid_1p}),
            },
        )
        np.testing.assert_array_equal(r_mid, np.zeros(2, dtype=float))

        # Across wide predictions, binary & all 4 ordinal levels satisfy r >= 0
        for x_val in (-30.0, -2.0, 0.1, 1.5, 4.0, 30.0):
            readings = [
                (o_bin, 0.0, True, None),
                (o_bin, 0.0, False, None),
                (o_ord, 0.0, "neg", None),
                (o_ord, 0.0, "trace", None),
                (o_ord, 0.0, "1+", None),
                (o_ord, 0.0, "2+", None),
            ]
            f_all = laplace_glue.Findings(
                self.c,
                readings,
                weight_mode=laplace_glue.WEIGHT_MODE_S12,
                config=self.model.config,
                at_t0=self._point(0.0),
            )
            r_all = L1.residuals(f_all, {0.0: self._point(0.0, **{"inflam.x": x_val})})
            self.assertTrue(np.all(r_all >= 0.0), (x_val, r_all))

    def test_scale_rel_and_log_resolution_negative_residuals_not_clamped_and_counted(self):
        o_sr = self.obs["cont_scale_rel"]   # scale = 1.0, scale_rel = 0.5
        o_lgr = self.obs["cont_log_res"]    # on: log, scale = 0.2, resolution = 0.5
        cfg0 = self._cfg_eps0()

        # 1) At mu == y = 4.0, r == 0.0; at mu = 3.2, sigma(3.2) = sqrt(3.56) < sqrt(5) = sigma(4.0), so r < 0!
        f_eq = laplace_glue.Findings(
            self.c,
            [(o_sr, 0.0, 4.0, None)],
            weight_mode=laplace_glue.WEIGHT_MODE_S12,
            config=cfg0,
            at_t0=self._point(0.0),
        )
        self.assertEqual(L1.residuals(f_eq, {0.0: self._point(0.0, **{"cardio.c": 4.0})})[0], 0.0)

        # Geometric midpoint for cont_log_res at y = 1.0, r = 0.5 is sqrt(1.0 - 0.0625) = sqrt(0.9375) < 1.0
        mu_geom = math.sqrt(1.0 - 0.25 ** 2)
        f_neg = laplace_glue.Findings(
            self.c,
            [
                (o_sr, 0.0, 4.0, None),
                (o_lgr, 0.0, 1.0, None),
                (self.obs["cont_log_t"], 0.0, "<0.5", None),
            ],
            weight_mode=laplace_glue.WEIGHT_MODE_S12,
            config=cfg0,
            at_t0=self._point(0.0),
        )
        pts = {0.0: self._point(0.0, **{"cardio.c": 3.2, "resp.p": mu_geom})}
        r_neg = L1.residuals(f_neg, pts)

        want_sr = (-0.5 * math.log(5.0)) - (-0.5 * math.log(3.56) - 0.5 * (0.8 ** 2) / 3.56)
        self.assertLess(want_sr, 0.0)
        self.assertAlmostEqual(r_neg[0], want_sr, places=14)
        self.assertLess(r_neg[0], 0.0)   # must NOT be clamped to 0
        self.assertLess(r_neg[1], 0.0)   # log + resolution at geometric midpoint is also < 0 and not clamped

        rep = L1.analyze_layer1(self.model, f_neg, pts, cfg0)
        self.assertEqual(rep.negative_residual_count, 2)
        self.assertEqual(rep.negative_residual_scale_rel_count, 1)
        self.assertEqual(rep.negative_residual_log_resolution_count, 1)
        self.assertEqual(rep.negative_residual_ids, ("cont_scale_rel", "cont_log_res"))
        self.assertEqual(rep.censored_ell_max_sup_zero_count, 1)
        self.assertEqual(rep.censored_ell_max_sup_zero_ids, ("cont_log_t",))


class TestBlocksAndBlockSums(unittest.TestCase):
    """Block attribution across 01-10 (excluding rx.*, 00, 11), recursive derived & neural as:derived opening,
    B_m = 0 counting, and block_sums threshold & equal-split rules."""

    def test_toy_recursive_derived_neural_rx_exclusion_bm_zero_and_block_sums(self):
        cells = [
            ("inflam.a", "linear", "concentration", 1.0, "01_inflammation_immune.yaml"),
            ("resp.b", "linear", "concentration", 2.0, "02_respiratory.yaml"),
            ("hepato.alb", "linear", "concentration", 4.0, "04_hepatobiliary_gi.yaml"),
            ("chem.na", "linear", "concentration", 140.0, "05_renal_electrolyte_acidbase.yaml"),
            ("neuro.g", "linear", "concentration", 1.0, "08_neuro_neuromuscular_psych.yaml"),
            ("rx.steroid", "linear", "concentration", 0.0, "11_therapeutics_pk.yaml"),
        ]
        mech_yaml = """\
module_id: mech_alg
variables_written: [inflam.a]
fluxes:
  - {target: inflam.a, role: production, source: bg.age_years, kernel: linear, weight: 0.0}
derived:
  - name: d.inner
    name_ja: 内層
    name_en: Inner derived
    unit: u
    expr: "chem.na - 100.0 + rx.steroid"
  - name: d.outer
    name_ja: 外層
    name_en: Outer derived
    unit: u
    expr: "d.inner + 2.5 * (4.0 - hepato.alb)"
  - name: d.prod
    name_ja: 積派生
    name_en: Product derived
    unit: u
    product:
      - {var: inflam.a, transform: linear}
      - {var: resp.b, transform: linear}
neural_blocks:
  - block_id: nn_demo
    inputs:
      - {var: neuro.g}
      - {var: rx.steroid}
    layers:
      - weights: [[0.5, 0.2]]
        bias: [0.1]
        activation: linear
    outputs:
      - var: nn.score
        as: derived
        name_ja: 神経スコア
        name_en: Neural score
        unit: u
        gates:
          - {var: resp.b, transform: hill, K: 1.0, n: 1.0}
"""
        bg_yaml = (
            "module_id: bg_t\n"
            "background_inputs:\n"
            "  - {name: bg.sex_female, name_ja: 女, name_en: F, kind: binary, prior: {link: constant, probability: 0.5}}\n"
        )
        obs_yaml = """\
module_id: obs_blocks
observations:
  - observation_id: obs_outer_ag
    name_ja: 補正AG様
    name_en: Outer derived obs
    kind: continuous
    reads: d.outer
    unit: u
    noise: {family: normal, on: linear, scale: 1.0}

  - observation_id: obs_prod_plus_rx
    name_ja: 積と薬
    name_en: Product and rx obs
    kind: binary
    probability:
      link: logistic
      intercept: -1.0
      terms:
        - var: d.prod
          kernel: linear
          weight: 1.0
          gates:
            - {var: rx.steroid, transform: inv_hill, K: 1.0, n: 1.0}

  - observation_id: obs_nn
    name_ja: 小網所見
    name_en: Neural derived obs
    kind: continuous
    expr: "nn.score + rx.steroid"
    unit: u
    noise: {family: normal, on: linear, scale: 1.0}

  - observation_id: obs_rx_only
    name_ja: 薬のみ
    name_en: Rx only obs
    kind: continuous
    reads: rx.steroid
    unit: u
    noise: {family: normal, on: linear, scale: 0.5}

  - observation_id: obs_bg_rx_only
    name_ja: 背景と薬のみ
    name_en: Bg and rx only
    kind: continuous
    expr: "bg.age_years * 0.01 + rx.steroid"
    unit: u
    noise: {family: normal, on: linear, scale: 0.5}
"""
        model, obs = _load_obs_toy(
            {
                "background_mechanisms/00_bg.yaml": bg_yaml,
                "mechanisms/00_alg.yaml": mech_yaml,
                "observations/01_obs.yaml": obs_yaml,
            },
            cells=cells,
        )

        self.assertEqual(
            L1.blocks(model, obs["obs_outer_ag"]),
            ("04_hepatobiliary_gi.yaml", "05_renal_electrolyte_acidbase.yaml"),
        )
        self.assertEqual(
            L1.blocks(model, obs["obs_prod_plus_rx"]),
            ("01_inflammation_immune.yaml", "02_respiratory.yaml"),
        )
        self.assertEqual(
            L1.blocks(model, obs["obs_nn"]),
            ("02_respiratory.yaml", "08_neuro_neuromuscular_psych.yaml"),
        )
        self.assertEqual(L1.blocks(model, obs["obs_rx_only"]), ())
        self.assertEqual(L1.blocks(model, obs["obs_bg_rx_only"]), ())

        # Test block_sums strictly above threshold (> only_above, NOT >= only_above) and B_m = 0 exclusion
        r_given = np.array([6.0, 2.0, 4.5, 9.0, 1.2], dtype=float)
        B_given = [
            L1.blocks(model, obs["obs_outer_ag"]),       # r = 6.0 > 2.0, B_m = 2 -> +3.0 to 04 and 05
            L1.blocks(model, obs["obs_prod_plus_rx"]),   # r = 2.0 == 2.0 (at threshold, NOT > 2.0) -> +0.0
            L1.blocks(model, obs["obs_nn"]),             # r = 4.5 > 2.0, B_m = 2 -> +2.25 to 02 and 08
            L1.blocks(model, obs["obs_rx_only"]),        # r = 9.0 > 2.0, B_m = 0 -> +0.0 everywhere
            L1.blocks(model, obs["obs_bg_rx_only"]),     # r = 1.2 <= 2.0, B_m = 0 -> +0.0
        ]
        sums = L1.block_sums(r_given, B_given, 2.0, np.ones(len(r_given), dtype=float))
        self.assertEqual(tuple(sums.keys()), L1.BLOCKS_10)
        self.assertAlmostEqual(sums["04_hepatobiliary_gi.yaml"], 3.0, places=15)
        self.assertAlmostEqual(sums["05_renal_electrolyte_acidbase.yaml"], 3.0, places=15)
        self.assertAlmostEqual(sums["02_respiratory.yaml"], 2.25, places=15)
        self.assertAlmostEqual(sums["08_neuro_neuromuscular_psych.yaml"], 2.25, places=15)
        for blk in L1.BLOCKS_10:
            if blk not in {
                "02_respiratory.yaml",
                "04_hepatobiliary_gi.yaml",
                "05_renal_electrolyte_acidbase.yaml",
                "08_neuro_neuromuscular_psych.yaml",
            }:
                self.assertEqual(sums[blk], 0.0)

        # Verify B_m = 0 counting and observation_id listing via analyze_layer1
        c = model.compiled
        idx = c.index()
        y = np.zeros(c.n, dtype=float)
        for cname, _, _, mean, _ in cells:
            y[idx[cname]] = mean
        pt = SB.Point(0.0, y, np.ones(c.n, dtype=bool), None)
        readings = [
            (obs["obs_outer_ag"], 0.0, 45.0, None),
            (obs["obs_rx_only"], 0.0, 2.5, None),
            (obs["obs_bg_rx_only"], 0.0, 1.0, None),
        ]
        findings = laplace_glue.Findings(
            c,
            readings,
            inputs_at=lambda _t: {"bg.age_years": 50.0},
            weight_mode=laplace_glue.WEIGHT_MODE_S12,
            config=model.config,
            at_t0=pt,
        )
        rep = L1.analyze_layer1(model, findings, {0.0: pt}, model.config)
        self.assertEqual(rep.zero_block_count, 2)
        self.assertEqual(rep.zero_block_ids, ("obs_rx_only", "obs_bg_rx_only"))
        self.assertEqual(rep.counts["zero_block_findings"], 2)

    @unittest.skipUnless(REAL_MODEL_DIR.is_dir(), "仓库里不带 model/ 目录；在带 model/ 的工作区里才核真模型归块")
    def test_real_model_observations_and_multi_organ_derived_blocks(self):
        dm = D.load(REAL_MODEL_DIR)
        self.assertEqual(dm.problems, [])
        m = dm.model
        os_ = observe.check_observations(m.loaded.tree, m.loaded.schema, m.loaded.fluxes)
        self.assertEqual(os_.problems, [])
        c = m.compiled
        self.assertIsNotNone(c)

        # Independent ground-truth map from compiled algebra.dependencies(c)
        dep_map, _ = algebra.dependencies(c)
        derived_slot = {name: c.algebra.first_slot + k for k, name in enumerate(c.derived)}

        def expected_blocks_for_names(read_names) -> tuple[str, ...]:
            cell_indices: set[int] = set()
            cell_idx = c.index()
            for nm in read_names:
                if nm in cell_idx:
                    cell_indices.add(cell_idx[nm])
                elif nm in derived_slot:
                    cell_indices.update(int(i) for i in dep_map[derived_slot[nm]].tolist())
            hit = set()
            for ci in cell_indices:
                cname = c.cells[ci]
                if cname.startswith("rx."):
                    continue
                bname = c.cell_places[ci].file.replace("\\", "/").rsplit("/", 1)[-1]
                if bname in L1.BLOCKS_10:
                    hit.add(bname)
            return tuple(b for b in L1.BLOCKS_10 if b in hit)

        # Every real observation in model/observations/ must match compiled dependency expansion identically
        multi_block_ids: list[str] = []
        for oid, o in os_.entries.items():
            got = L1.blocks(m, o)
            want = expected_blocks_for_names(o.names())
            self.assertEqual(got, want, oid)
            for bname in got:
                self.assertIn(bname, L1.BLOCKS_10)
            if len(got) >= 2:
                multi_block_ids.append(oid)
        self.assertTrue(multi_block_ids)

        # Real cross-organ IGRA (reads comp.*, inflam.*, and excludes rx.systemic_corticosteroid_activity)
        self.assertIn("igra_positivity", os_.entries)
        self.assertEqual(
            L1.blocks(m, os_.entries["igra_positivity"]),
            ("01_inflammation_immune.yaml", "10_compartment_pathogens_lesions.yaml"),
        )

        # Named examples from prompt (mean_arterial_pressure, anion_gap) & multi-block derived chains on real model:
        if "mean_arterial_pressure" in os_.entries:
            self.assertEqual(L1.blocks(m, os_.entries["mean_arterial_pressure"]), ("03_cardiovascular.yaml",))
        if "anion_gap" in os_.entries:
            self.assertIn("05_renal_electrolyte_acidbase.yaml", L1.blocks(m, os_.entries["anion_gap"]))

        place = names.Place("(test)", 1, "test")
        noise = observe.Noise("normal", None, "linear", 1.0, None)
        obs_map = observe.Observation("t_map", "MAP", "MAP", "continuous", place, unit="mmHg",
                                      reads="cardio.map_mmhg", noise=noise)
        obs_ag = observe.Observation("t_ag", "AG", "AG", "continuous", place, unit="mmol/L",
                                     reads="acidbase.anion_gap_mmol_l", noise=noise)
        obs_cag = observe.Observation("t_cag", "cAG", "cAG", "continuous", place, unit="mmol/L",
                                      reads="acidbase.corrected_anion_gap_mmol_l", noise=noise)
        obs_ph = observe.Observation("t_ph", "pH", "pH", "continuous", place, unit="pH",
                                     reads="acidbase.arterial_ph", noise=noise)
        obs_do2 = observe.Observation("t_do2", "DO2", "DO2", "continuous", place, unit="mL/min",
                                      reads="cardio.oxygen_delivery_do2_ml_min", noise=noise)

        self.assertEqual(L1.blocks(m, obs_map), ("03_cardiovascular.yaml",))
        self.assertEqual(L1.blocks(m, obs_ag), ("05_renal_electrolyte_acidbase.yaml",))
        self.assertEqual(
            L1.blocks(m, obs_cag),
            ("04_hepatobiliary_gi.yaml", "05_renal_electrolyte_acidbase.yaml"),
        )
        self.assertEqual(
            L1.blocks(m, obs_ph),
            ("02_respiratory.yaml", "05_renal_electrolyte_acidbase.yaml"),
        )
        self.assertEqual(
            L1.blocks(m, obs_do2),
            (
                "01_inflammation_immune.yaml",
                "02_respiratory.yaml",
                "03_cardiovascular.yaml",
                "05_renal_electrolyte_acidbase.yaml",
                "06_hematology_coagulation.yaml",
            ),
        )


class TestUndeclaredObsInputStop(unittest.TestCase):
    """Card 15 item 2: observations reading ``bg.*`` / ``input.*`` outside compiled ``c.inputs`` stop by
    ``laplace_glue.OBS_INPUT_UNDECLARED`` across ``Findings.__init__``, ``s12_layer1._build_state``, ``s12_sweep`` and
    ``s12.run``."""

    def test_findings_init_and_layer1_build_state_and_s12_run_share_obs_input_undeclared(self):
        import json
        from v8 import case_names, s12, s12_sweep

        tx_yaml = """\
module_id: tx_unused
treatments:
  - treatment_id: drug_unused
    name_ja: 未使用薬
    name_en: Unused drug
    mode: continuous
    default_route: po
"""
        bg_yaml = """\
module_id: bg_unused
background_inputs:
  - {name: bg.unused_flag, name_ja: 未使用背景, name_en: Unused bg, kind: binary, prior: {link: constant, probability: 0.2}}
"""
        obs_yaml = """\
module_id: obs_undecl
observations:
  - observation_id: obs_undecl_tx
    name_ja: 未宣言治療所見
    name_en: Undeclared tx obs
    kind: continuous
    expr: "inflam.x + input.drug_unused"
    unit: u
    noise: {family: normal, on: linear, scale: 1.0}

  - observation_id: obs_undecl_bg
    name_ja: 未宣言背景所見
    name_en: Undeclared bg obs
    kind: continuous
    expr: "resp.p + bg.unused_flag"
    unit: u
    noise: {family: normal, on: linear, scale: 1.0}
"""
        dis_yaml = """\
disease_id: toy_d
name_ja: 玩具病
name_en: Toy disease
propensity: {form: log_hazard_per_year, intercept: -2.0}
onset_lag_h: {distribution: lognormal, median_h: 5.0, log_sd: 0.5}
intensity: {distribution: normal, mean: 0.0, sd: 1.0}
"""
        model, obs = _load_obs_toy(
            {
                "treatments/00_tx.yaml": tx_yaml,
                "background_mechanisms/00_bg.yaml": bg_yaml,
                "observations/01_obs.yaml": obs_yaml,
            }
        )
        c = model.compiled
        self.assertEqual(c.inputs, ())

        # 1) Evidence path: Findings.__init__ raises UndeclaredObsInput (subclass of ValueError) with OBS_INPUT_UNDECLARED
        self.assertTrue(issubclass(laplace_glue.UndeclaredObsInput, ValueError))
        with self.assertRaises(laplace_glue.UndeclaredObsInput) as cm_one:
            laplace_glue.Findings(
                c,
                [(obs["obs_undecl_tx"], 0.0, 1.0, None)],
                weight_mode=laplace_glue.WEIGHT_MODE_S12,
                config=model.config,
                at_t0=(np.zeros(c.n, dtype=float), np.ones(c.n, dtype=bool)),
            )
        exc_one = cm_one.exception
        self.assertEqual(exc_one.stop_name, laplace_glue.OBS_INPUT_UNDECLARED)
        self.assertEqual(exc_one.items, (("obs_undecl_tx", "input.drug_unused"),))
        self.assertEqual(
            str(exc_one),
            f"{laplace_glue.OBS_INPUT_UNDECLARED}：所见 obs_undecl_tx 读外部输入 input.drug_unused，"
            "它不在编译后的 c.inputs 里（没有通路读它）",
        )

        # Multiple undeclared external inputs listed line-by-line in order, deduplicated across timestamps
        with self.assertRaises(laplace_glue.UndeclaredObsInput) as cm_two:
            laplace_glue.Findings(
                c,
                [
                    (obs["obs_undecl_tx"], 0.0, 1.0, None),
                    (obs["obs_undecl_tx"], 6.0, 1.5, None),
                    (obs["obs_undecl_bg"], 2.0, 2.0, None),
                ],
                weight_mode=laplace_glue.WEIGHT_MODE_S12,
                config=model.config,
                at_t0=(np.zeros(c.n, dtype=float), np.ones(c.n, dtype=bool)),
            )
        self.assertEqual(
            cm_two.exception.items,
            (("obs_undecl_tx", "input.drug_unused"), ("obs_undecl_bg", "bg.unused_flag")),
        )
        self.assertEqual(len(str(cm_two.exception).splitlines()), 2)

        # 2) Layer 1: _build_state directly given an extra name in given_in raises the exact same exception & stop name
        y_vec = np.zeros(c.n, dtype=float)
        pr = np.ones(c.n, dtype=bool)
        with self.assertRaises(laplace_glue.UndeclaredObsInput) as cm_l1:
            L1._build_state(c, y_vec, pr, {"input.drug_unused": 1.0}, 0.0, observation_id="obs_undecl_tx")
        self.assertEqual(cm_l1.exception.stop_name, laplace_glue.OBS_INPUT_UNDECLARED)
        self.assertEqual(str(cm_l1.exception), str(exc_one))

        with self.assertRaises(laplace_glue.UndeclaredObsInput) as cm_l1_default:
            L1._build_state(c, y_vec, pr, {"bg.unused_flag": 1.0}, 0.0)
        self.assertEqual(cm_l1_default.exception.stop_name, laplace_glue.OBS_INPUT_UNDECLARED)
        self.assertIn(laplace_glue.OBS_INPUT_UNDECLARED, str(cm_l1_default.exception))
        self.assertIn("bg.unused_flag", str(cm_l1_default.exception))

        # 3) s12_sweep & s12.run: sweep stops naturally via Findings, and s12.run catches and records obs_input_stop
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            for rel, doc_txt in {
                "patient_schema/00_population_axes.yaml": (
                    "module_id: axes\n"
                    "population:\n"
                    "  reference_age_years: 20.0\n"
                    "  axes:\n"
                    "    - {axis_id: ax_a, name_ja: 軸A, name_en: Axis A}\n"
                    "  variables:\n"
                    "    - {name: inflam.x, mean: 0.0, sd: 0.1}\n"
                    "    - {name: resp.p, mean: 2.0, sd: 0.1}\n"
                ),
                "patient_schema/01_inflammation_immune.yaml": (
                    "module_id: s01\n"
                    "variables:\n"
                    "  - {name: inflam.x, name_ja: 格X, name_en: Cell X, unit: u, scale: signed, category: balance}\n"
                ),
                "patient_schema/02_respiratory.yaml": (
                    "module_id: s02\n"
                    "variables:\n"
                    "  - {name: resp.p, name_ja: 格P, name_en: Cell P, unit: u, scale: linear, category: concentration}\n"
                ),
                "treatments/00_tx.yaml": tx_yaml,
                "background_mechanisms/00_bg.yaml": bg_yaml,
                "observations/01_obs.yaml": obs_yaml,
                "diseases/toy_d.yaml": dis_yaml,
            }.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(doc_txt, encoding="utf-8")
            _config.write(root)
            dm = D.load(root)
            self.assertEqual(dm.problems, [])
            nms = case_names.load(root)
            os_ = nms.observations.entries

            base = SB.pre_base(dm.model, dm.model.config, SB.CaseInputs(40.0, {}, [], [0.0]))
            with self.assertRaises(laplace_glue.UndeclaredObsInput) as cm_sw:
                s12_sweep.sweep(dm, base, [(os_["obs_undecl_tx"], 0.0, 1.0, "u")], dm.model.config)
            self.assertEqual(cm_sw.exception.stop_name, laplace_glue.OBS_INPUT_UNDECLARED)

            case_path = Path(tmp) / "case.json"
            case_path.write_text(
                json.dumps(
                    {
                        "t0_text": "来院時",
                        "age_years": 40,
                        "age_source": "40歳",
                        "findings": [
                            {"observation_id": "obs_undecl_tx", "time": {"day": 0}, "value": 1.0, "unit": "u", "source": "s1"},
                            {"observation_id": "obs_undecl_bg", "time": {"day": 0}, "value": 2.0, "unit": "u", "source": "s2"},
                        ],
                        "background": [],
                        "treatments": [],
                        "unmatched": [],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            res: dict = {}
            words = s12.run(dm, res, case_path, nms, os_)
            s = res["s12"]
            self.assertEqual(s["exit_code"], s12.EXIT_SCENARIO_B)
            self.assertEqual(s["counts"], {"obs_input_undeclared": 2})
            self.assertEqual(
                s["obs_input_stop"],
                {
                    "stop_name": laplace_glue.OBS_INPUT_UNDECLARED,
                    "items": [
                        {"observation_id": "obs_undecl_tx", "input": "input.drug_unused"},
                        {"observation_id": "obs_undecl_bg", "input": "bg.unused_flag"},
                    ],
                },
            )
            self.assertIn(laplace_glue.OBS_INPUT_UNDECLARED, words)


if __name__ == "__main__":
    unittest.main()
