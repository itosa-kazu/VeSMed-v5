"""model/model_config.yaml (写法约定 t6r 0.1): the two sections read key by key; a missing file / section / key, a key 0.1
does not know, a wrong type or a value outside 0.1's range is reported at load as ``file:line: key: what is wrong``
and the model is not read; every problem of the file at once.  ``ask --search s12`` stops by name after reading the
model.  Given small YAML texts only (the fixture is model/model_config.yaml's numbers, 61 keys in inference_config),
no patient, plus a direct check that the repository's real model/model_config.yaml loads with 0 problems."""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

import _config
from _model import Model
from v8 import background_schema

F = "model/model_config.yaml"
RULE = "（约定 0.1）"

REMOVED_19 = (
    "coarse_intensity_grid",
    "coarse_lag_tail_prob",
    "coarse_lag_grid_points",
    "coarse_fallback_lag_quantiles",
    "lm_f_tol",
    "lm_grad_tol",
    "lm_max_evals",
    "lm_max_damping",
    "fd_grad_step",
    "lm_fd_polish_max_evals",
    "lm_fd_accept_grad_tol",
    "refine_max_starts",
    "refine_secondary_peak_gap_nats",
    "refine_peak_min_log_lag_sep",
    "refine_peak_min_xi_sep",
    "peak_merge_tol",
    "saddle_escape_step",
    "saddle_escape_min_gain_nats",
    "student_t_prior_precision_floor_ratio",
)

NEW_POS_INT_15 = (
    "coarse_u_points",
    "coarse_xi_points",
    "coarse_fallback_u_points",
    "coarse_fallback_xi_points",
    "refine_single_cells",
    "refine_sub_u",
    "refine_sub_xi",
    "refine_zoom_sub_u",
    "refine_zoom_sub_xi",
    "refine_chronic_tail_cells",
    "ax_gn_steps",
    "ax_gn_backtrack_max",
    "ax_refine_max_nodes",
    "dual_is_samples",
    "post_rollout_samples",
)
NEW_NONNEG_INT_1 = ("refine_plateau_max_extra_cells",)
NEW_OPEN_ONE_CLOSED_1 = ("ax_refine_mass_cover",)
NEW_OPEN_ONE_1 = ("dual_prop_prior_mix",)
NEW_CLOSED_ZERO_OPEN_ONE_2 = ("series_corr_floor", "surprise_eps")
NEW_NONNEG_REAL_1 = ("refine_plateau_gap_nats",)
NEW_POS_REAL_15 = (
    "ode_rtol_chronic",
    "ode_rtol_acute",
    "ode_atol_zero",
    "series_corr_tau_h",
    "surprise_wide_log_sd",
    "surprise_wide_lin_mult",
    "quad_u_half_width",
    "quad_xi_half_width",
    "ax_gn_switch_q_nats",
    "ax_gn_tol_nats",
    "dual_prop_scale",
    "dual_prop_min_sd",
    "dual_path_b_prop_sd",
    "dual_is_min_ess",
    "dual_is_adapt_gap_nats",
)
# t6q 0.1 加了 ax_gn_switch_q_nats；t6r 0.1 一次加了 series_corr_floor、series_corr_tau_h、surprise_eps、surprise_wide_log_sd、surprise_wide_lin_mult
ADDED_36 = (NEW_POS_INT_15 + NEW_NONNEG_INT_1 + NEW_OPEN_ONE_CLOSED_1 + NEW_OPEN_ONE_1 + NEW_CLOSED_ZERO_OPEN_ONE_2
            + NEW_NONNEG_REAL_1 + NEW_POS_REAL_15)

OLD_44_YAML = """\
model_config:
  presentation_window_h: 168.0
  pack_years_min_span_years: 0.25
  pack_years_end_age_floor_years: 0.25
  young_pretreatment_lookback_h: 168.0
  adult_chronic_med_lookback_years: 1.0
inference_config:
  ode_max_steps_acute: 50000
  ode_max_steps_chronic: 100000
  coarse_intensity_grid: [-1.0, 0.0, 1.0, 2.0]
  coarse_lag_tail_prob: 0.01
  coarse_max_lag_h: 8766.0
  coarse_lag_grid_points: 25
  coarse_fallback_lag_quantiles: [0.15, 0.50, 0.85]
  active_axis_min_info: 0.05
  active_axis_min_grad: 0.25
  lm_f_tol: 1.0e-6
  lm_grad_tol: 1.0e-6
  lm_max_evals: 200
  lm_max_damping: 1.0e16
  fd_grad_step: 1.0e-4
  lm_fd_polish_max_evals: 40
  lm_fd_accept_grad_tol: 1.0e-3
  refine_max_starts: 3
  refine_secondary_peak_gap_nats: 10.0
  refine_peak_min_log_lag_sep: 0.7
  refine_peak_min_xi_sep: 1.0
  peak_merge_tol: 0.1
  saddle_escape_step: 0.1
  saddle_escape_min_gain_nats: 1.0e-5
  student_t_prior_precision_floor_ratio: 0.1
  dual_skip_max_residual_nats: 3.0
  dual_skip_high_residual_item_nats: 2.0
  dual_skip_sum_residual_nats: 8.0
  dual_path_a_top_single: 8
  dual_path_a_min_single: 4
  dual_path_a_evidence_gap_nats: 25.0
  dual_path_a_top_partners: 4
  dual_path_b_block_residual_nats: 6.0
  dual_path_b_top_per_block: 3
  dual_path_b_max_pairs: 16
  single_min_refined: 12
  single_max_refined: 30
  single_stop_consecutive: 5
  single_stop_evidence_gap_nats: 15.0
  single_stop_coarse_gap_nats: 20.0
  dual_min_refined: 8
  dual_max_refined: 40
  dual_stop_consecutive: 6
  dual_stop_evidence_gap_nats: 15.0
  audit_high_residual_nats: 3.0
"""


def line_of(text: str, key: str) -> int:
    for i, line in enumerate(text.split("\n"), 1):
        if re.match(rf"^\s*{re.escape(key)}:", line):
            return i
    raise KeyError(key)


def setting(key: str, value: str, text: str = _config.CONFIG_YAML) -> str:
    """The fixture with one key's value written as ``value``."""
    out, n = re.subn(rf"(?m)^(\s*{re.escape(key)}:).*$", lambda m: f"{m.group(1)} {value}", text)
    assert n == 1, key
    return out


def without(key: str, text: str = _config.CONFIG_YAML) -> str:
    out, n = re.subn(rf"(?m)^\s*{re.escape(key)}:.*\n", "", text)
    assert n == 1, key
    return out


def load(text: str | None):
    """(problem texts, Model) of a one-cell toy model with this model_config.yaml (None: no file)."""
    m = Model().cell("d.x")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        if text is not None:
            m.files["model_config.yaml"] = text
        m.write(root)
        if text is None:
            (root / "model_config.yaml").unlink()
        got = background_schema.load(root)
    return [p.text() for p in got.problems], got


class Reads(unittest.TestCase):
    def test_the_fixture_reads_without_a_problem(self):
        problems, m = load(_config.CONFIG_YAML)
        self.assertEqual(problems, [])
        self.assertIsNotNone(m.compiled)
        # t6n 0.1 added ax_gn_tol_nats (> 0); t6q 0.1 加了 ax_gn_switch_q_nats；t6r 0.1 加了 5 个键（56 -> 61 个 inference_config 键）。
        self.assertEqual((len(m.config.model), len(m.config.inference)), (5, 61))
        self.assertEqual(m.config.model["presentation_window_h"], 168.0)
        self.assertEqual((m.config.inference["ode_max_steps_acute"], m.config.inference["ode_max_steps_chronic"]),
                         (50000, 100000))
        self.assertEqual((m.config.inference["ode_rtol_chronic"], m.config.inference["ode_rtol_acute"],
                          m.config.inference["ode_atol_zero"]), (1.0e-6, 1.0e-5, 1.0e-6))
        self.assertEqual(
            (m.config.inference["series_corr_floor"], m.config.inference["series_corr_tau_h"],
             m.config.inference["surprise_eps"], m.config.inference["surprise_wide_log_sd"],
             m.config.inference["surprise_wide_lin_mult"]),
            (0.5, 72.0, 0.05, 1.0, 10.0),
        )
        self.assertEqual((m.config.inference["ax_gn_steps"], m.config.inference["ax_gn_switch_q_nats"],
                          m.config.inference["ax_gn_tol_nats"], m.config.inference["ax_gn_backtrack_max"]),
                         (12, 5.0, 0.05, 8))
        self.assertEqual(m.config.inference["refine_plateau_max_extra_cells"], 16)
        self.assertEqual(m.config.inference["post_rollout_samples"], 16)
        self.assertIs(m.background.config, m.config)
        self.assertIs(m.treatments.config, m.config)

    @unittest.skipUnless(
        (Path(__file__).resolve().parents[2] / "model" / "model_config.yaml").is_file(),
        "仓库里不带模型目录；在带 model/ 的工作区里才核真文件",
    )
    def test_real_model_directory_config_reads_55_keys_with_zero_problems(self):
        from v8 import model_config as MC
        from v8.yaml_load import parse_bytes
        real_root = Path(__file__).resolve().parents[2] / "model"
        doc, parse_problems = parse_bytes((real_root / "model_config.yaml").read_bytes(), F)
        self.assertEqual(parse_problems, [])
        checked, check_problems = MC.check_doc(doc, F)
        self.assertEqual(check_problems, [])
        self.assertIsNotNone(checked)
        cfg = MC.load(real_root)
        # t6r 0.1 一次加了 5 个键（5 + 61 keys）
        self.assertEqual((len(cfg.model), len(cfg.inference)), (5, 61))
        self.assertEqual(list(cfg.model), list(MC.KEYS["model_config"]))
        self.assertEqual(list(cfg.inference), list(MC.KEYS["inference_config"]))
        self.assertEqual((cfg.inference["ax_gn_steps"], cfg.inference["ax_gn_switch_q_nats"],
                          cfg.inference["ax_gn_tol_nats"], cfg.inference["ax_gn_backtrack_max"]), (12, 5.0, 0.05, 8))
        self.assertEqual(
            (cfg.inference["series_corr_floor"], cfg.inference["series_corr_tau_h"],
             cfg.inference["surprise_eps"], cfg.inference["surprise_wide_log_sd"],
             cfg.inference["surprise_wide_lin_mult"]),
            (0.5, 72.0, 0.05, 1.0, 10.0),
        )

    def test_not_listed_as_unchecked(self):
        _, m = load(_config.CONFIG_YAML)
        self.assertFalse([line for line in m.not_checked if "model_config.yaml" in line], m.not_checked)

    def test_keys_are_0_1s(self):
        from v8 import model_config as MC
        # t6r 0.1 加了 5 个键（inference_config 56 -> 61 项：CLOSED_ZERO_OPEN_ONE 2 项，有限正实数 28 -> 31 项）。
        self.assertEqual((len(REMOVED_19), len(ADDED_36)), (19, 36))
        kinds = {}
        for section in MC.KEYS.values():
            for kind in section.values():
                kinds[kind] = kinds.get(kind, 0) + 1
        self.assertEqual((len(MC.KEYS["model_config"]), len(MC.KEYS["inference_config"])), (5, 61))
        self.assertEqual(kinds, {MC.POS_REAL: 31, MC.NONNEG_REAL: 2, MC.OPEN_ONE: 1, MC.CLOSED_ZERO_OPEN_ONE: 2,
                                 MC.OPEN_ONE_CLOSED: 1, MC.POS_INT: 28, MC.NONNEG_INT: 1})
        self.assertFalse(hasattr(MC, "REAL_LIST"))
        self.assertFalse(hasattr(MC, "QUANTILE_LIST"))

    def test_a_real_may_be_written_as_an_integer(self):
        problems, m = load(setting("presentation_window_h", "168"))
        self.assertEqual(problems, [])
        self.assertEqual(m.config.model["presentation_window_h"], 168)


class Stops(unittest.TestCase):
    def one(self, text, *want):
        problems, m = load(text)
        self.assertIsNone(m.compiled)
        self.assertIsNone(m.config)
        for w in want:
            self.assertIn(w, problems)
        return problems

    def test_no_file(self):
        self.one(None, f"{F}: 没有这个文件：模型目录最上层要有 model_config.yaml{RULE}")

    def test_a_section_missing(self):
        text = _config.CONFIG_YAML.split("inference_config:")[0]
        # t6r 0.1 一次加了 5 个键（inference_config 要写 61 个键）。
        self.one(text, f"{F}:1: inference_config: 缺这一段（要写 61 个键）{RULE}")

    def test_t6m_54_key_config_missing_ax_gn_tol_nats_reports_exact_missing_key(self):
        from v8 import model_config as MC
        t6m_text = without("ax_gn_tol_nats", setting("ax_gn_steps", "3"))
        inf_line = line_of(t6m_text, "inference_config")
        want = f"{F}:{inf_line}: inference_config.ax_gn_tol_nats: 缺这个键（有限正实数（> 0））{RULE}"
        problems = [p for p in self.one(t6m_text, want) if p.startswith(F)]
        self.assertEqual(problems, [want])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            root.mkdir()
            (root / "model_config.yaml").write_bytes(t6m_text.encode("utf-8"))
            with self.assertRaises(MC.ConfigError) as cm:
                MC.load(root)
            self.assertEqual([p.text() for p in cm.exception.problems], [want])

    def test_ax_gn_tol_nats_zero_negative_and_non_numbers_rejected(self):
        key = "ax_gn_tol_nats"
        kind = "有限正实数（> 0）"
        for value, shown in (("0", "0"), ("0.0", "0.0"), ("-1e-9", "-1e-09"), ("-0.05", "-0.05"), ("-2", "-2"),
                             (".nan", "nan"), (".inf", "inf"), ("-.inf", "-inf")):
            with self.subTest(case="domain", value=value):
                text = setting(key, value)
                want = f"{F}:{line_of(text, key)}: inference_config.{key}: 要写{kind}，读到的是 {shown}，超出定义域{RULE}"
                self.assertEqual([p for p in self.one(text, want) if p.startswith(F)], [want])
        for value, shown in (("null", "空的"), ("true", "真假值 true"), ("false", "真假值 false"),
                             ("'0.05'", "文字 '0.05'"), ("[0.05]", "一个列表"), ("{a: 1}", "一个映射")):
            with self.subTest(case="type", value=value):
                text = setting(key, value)
                want = f"{F}:{line_of(text, key)}: inference_config.{key}: 要写{kind}，读到的是{shown}{RULE}"
                self.assertEqual([p for p in self.one(text, want) if p.startswith(F)], [want])

    def test_t6p_55_key_config_missing_ax_gn_switch_q_nats_reports_exact_missing_key(self):
        # t6q 0.1 加了 ax_gn_switch_q_nats
        from v8 import model_config as MC
        t6p_text = without("ax_gn_switch_q_nats")
        inf_line = line_of(t6p_text, "inference_config")
        want = f"{F}:{inf_line}: inference_config.ax_gn_switch_q_nats: 缺这个键（有限正实数（> 0））{RULE}"
        problems = [p for p in self.one(t6p_text, want) if p.startswith(F)]
        self.assertEqual(problems, [want])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            root.mkdir()
            (root / "model_config.yaml").write_bytes(t6p_text.encode("utf-8"))
            with self.assertRaises(MC.ConfigError) as cm:
                MC.load(root)
            self.assertEqual([p.text() for p in cm.exception.problems], [want])

    def test_ax_gn_switch_q_nats_zero_negative_and_non_numbers_rejected(self):
        # t6q 0.1 加了 ax_gn_switch_q_nats（严格 > 0）
        key = "ax_gn_switch_q_nats"
        kind = "有限正实数（> 0）"
        for value, shown in (("0", "0"), ("0.0", "0.0"), ("-1e-9", "-1e-09"), ("-5.0", "-5.0"), ("-2", "-2"),
                             (".nan", "nan"), (".inf", "inf"), ("-.inf", "-inf")):
            with self.subTest(case="domain", value=value):
                text = setting(key, value)
                want = f"{F}:{line_of(text, key)}: inference_config.{key}: 要写{kind}，读到的是 {shown}，超出定义域{RULE}"
                self.assertEqual([p for p in self.one(text, want) if p.startswith(F)], [want])
        for value, shown in (("null", "空的"), ("true", "真假值 true"), ("false", "真假值 false"),
                             ("'5.0'", "文字 '5.0'"), ("'abc'", "文字 'abc'"), ("[5.0]", "一个列表"), ("{a: 1}", "一个映射")):
            with self.subTest(case="type", value=value):
                text = setting(key, value)
                want = f"{F}:{line_of(text, key)}: inference_config.{key}: 要写{kind}，读到的是{shown}{RULE}"
                self.assertEqual([p for p in self.one(text, want) if p.startswith(F)], [want])

    def test_t6q_56_key_config_missing_five_t6r_keys_reports_all_five(self):
        from v8 import model_config as MC
        t6q_text = _config.CONFIG_YAML
        t6r_ordered = (
            ("series_corr_floor", MC.CLOSED_ZERO_OPEN_ONE),
            ("surprise_eps", MC.CLOSED_ZERO_OPEN_ONE),
            ("series_corr_tau_h", MC.POS_REAL),
            ("surprise_wide_log_sd", MC.POS_REAL),
            ("surprise_wide_lin_mult", MC.POS_REAL),
        )
        for k, _ in t6r_ordered:
            t6q_text = without(k, t6q_text)
        inf_line = line_of(t6q_text, "inference_config")
        want = [f"{F}:{inf_line}: inference_config.{k}: 缺这个键（{kind}）{RULE}" for k, kind in t6r_ordered]
        problems = [p for p in self.one(t6q_text, *want) if p.startswith(F)]
        self.assertEqual(problems, want)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            root.mkdir()
            (root / "model_config.yaml").write_bytes(t6q_text.encode("utf-8"))
            with self.assertRaises(MC.ConfigError) as cm:
                MC.load(root)
            self.assertEqual([p.text() for p in cm.exception.problems], want)

    def test_t6r_five_keys_domain_and_type_checks(self):
        for key in ("series_corr_floor", "surprise_eps"):
            kind = "实数，0.0 <= p < 1.0"
            for ok_val, ok_num in (("0", 0), ("0.0", 0.0), ("0.5", 0.5), ("0.999999", 0.999999)):
                with self.subTest(case="ok", key=key, value=ok_val):
                    probs, m = load(setting(key, ok_val))
                    self.assertEqual(probs, [])
                    self.assertEqual(m.config.inference[key], ok_num)
            for value, shown in (("-1e-9", "-1e-09"), ("-0.1", "-0.1"), ("1", "1"), ("1.0", "1.0"), ("1.5", "1.5"),
                                 (".nan", "nan"), (".inf", "inf"), ("-.inf", "-inf")):
                with self.subTest(case="domain", key=key, value=value):
                    text = setting(key, value)
                    want = f"{F}:{line_of(text, key)}: inference_config.{key}: 要写{kind}，读到的是 {shown}，超出定义域{RULE}"
                    self.assertEqual([p for p in self.one(text, want) if p.startswith(F)], [want])
            for value, shown in (("null", "空的"), ("true", "真假值 true"), ("false", "真假值 false"),
                                 ("'0.5'", "文字 '0.5'"), ("[0.5]", "一个列表"), ("{a: 1}", "一个映射")):
                with self.subTest(case="type", key=key, value=value):
                    text = setting(key, value)
                    want = f"{F}:{line_of(text, key)}: inference_config.{key}: 要写{kind}，读到的是{shown}{RULE}"
                    self.assertEqual([p for p in self.one(text, want) if p.startswith(F)], [want])

        for key in ("series_corr_tau_h", "surprise_wide_log_sd", "surprise_wide_lin_mult"):
            kind = "有限正实数（> 0）"
            for value, shown in (("0", "0"), ("0.0", "0.0"), ("-1e-9", "-1e-09"), ("-5.0", "-5.0"),
                                 (".nan", "nan"), (".inf", "inf"), ("-.inf", "-inf")):
                with self.subTest(case="domain", key=key, value=value):
                    text = setting(key, value)
                    want = f"{F}:{line_of(text, key)}: inference_config.{key}: 要写{kind}，读到的是 {shown}，超出定义域{RULE}"
                    self.assertEqual([p for p in self.one(text, want) if p.startswith(F)], [want])
            for value, shown in (("null", "空的"), ("true", "真假值 true"), ("false", "真假值 false"),
                                 ("'1.0'", "文字 '1.0'"), ("[1.0]", "一个列表"), ("{a: 1}", "一个映射")):
                with self.subTest(case="type", key=key, value=value):
                    text = setting(key, value)
                    want = f"{F}:{line_of(text, key)}: inference_config.{key}: 要写{kind}，读到的是{shown}{RULE}"
                    self.assertEqual([p for p in self.one(text, want) if p.startswith(F)], [want])

    def test_each_new_key_missing_wrong_type_and_out_of_range(self):
        from v8 import model_config as MC
        inf_line = line_of(_config.CONFIG_YAML, "inference_config")
        for key in ADDED_36:
            kind = MC.KEYS["inference_config"][key]
            with self.subTest(case="missing", key=key):
                text = without(key)
                self.one(text, f"{F}:{inf_line}: inference_config.{key}: 缺这个键（{kind}）{RULE}")
        for key in NEW_POS_INT_15:
            for value, shown in (("2.0", "实数 2.0"), ("2.5", "实数 2.5"), ("true", "真假值 true"), ("'3'", "文字 '3'"),
                                 ("[1]", "一个列表")):
                with self.subTest(case="type", key=key, value=value):
                    text = setting(key, value)
                    self.one(text, f"{F}:{line_of(text, key)}: inference_config.{key}: "
                                   f"要写正整数（int >= 1），读到的是{shown}{RULE}")
            for value in ("0", "-1", "-5"):
                with self.subTest(case="range", key=key, value=value):
                    text = setting(key, value)
                    self.one(text, f"{F}:{line_of(text, key)}: inference_config.{key}: "
                                   f"要写正整数（int >= 1），读到的是整数 {value}，不 >= 1{RULE}")
        for key in NEW_NONNEG_INT_1:
            for value, shown in (("2.0", "实数 2.0"), ("0.0", "实数 0.0"), ("true", "真假值 true"),
                                 ("false", "真假值 false"), ("'0'", "文字 '0'")):
                with self.subTest(case="type", key=key, value=value):
                    text = setting(key, value)
                    self.one(text, f"{F}:{line_of(text, key)}: inference_config.{key}: "
                                   f"要写非负整数（int >= 0），读到的是{shown}{RULE}")
            for value in ("-1", "-3"):
                with self.subTest(case="range", key=key, value=value):
                    text = setting(key, value)
                    self.one(text, f"{F}:{line_of(text, key)}: inference_config.{key}: "
                                   f"要写非负整数（int >= 0），读到的是整数 {value}，不 >= 0{RULE}")
        real_groups = (
            (NEW_OPEN_ONE_CLOSED_1, "实数，0 < p <= 1.0", (("0.0", "0.0"), ("-0.5", "-0.5"), ("1.01", "1.01"),
                                                          (".nan", "nan"))),
            (NEW_OPEN_ONE_1, "实数，0 < p < 1.0", (("0.0", "0.0"), ("-0.2", "-0.2"), ("1.0", "1.0"), ("1.5", "1.5"),
                                                  (".inf", "inf"))),
            (NEW_CLOSED_ZERO_OPEN_ONE_2, "实数，0.0 <= p < 1.0", (("-0.2", "-0.2"), ("1.0", "1.0"), ("1.5", "1.5"),
                                                                (".nan", "nan"), (".inf", "inf"))),
            (NEW_NONNEG_REAL_1, "有限实数（>= 0）", (("-0.1", "-0.1"), ("-2", "-2"), (".nan", "nan"))),
            (NEW_POS_REAL_15, "有限正实数（> 0）", (("0.0", "0.0"), ("0", "0"), ("-1.0", "-1.0"), (".inf", "inf"))),
        )
        for keys, kind, bad_values in real_groups:
            for key in keys:
                for value, shown in (("true", "真假值 true"), ("'1.0'", "文字 '1.0'"), ("[1.0]", "一个列表")):
                    with self.subTest(case="type", key=key, value=value):
                        text = setting(key, value)
                        self.one(text, f"{F}:{line_of(text, key)}: inference_config.{key}: "
                                       f"要写{kind}，读到的是{shown}{RULE}")
                for value, shown in bad_values:
                    with self.subTest(case="range", key=key, value=value):
                        text = setting(key, value)
                        self.one(text, f"{F}:{line_of(text, key)}: inference_config.{key}: "
                                       f"要写{kind}，读到的是 {shown}，超出定义域{RULE}")

    def test_removed_19_keys_are_unknown(self):
        for key in REMOVED_19:
            with self.subTest(key=key):
                text = _config.CONFIG_YAML + f"  {key}: 1\n"
                ln = line_of(text, key)
                problems = self.one(text)
                head = f"{F}:{ln}: inference_config.{key}: inference_config 里没有这个键"
                self.assertTrue(any(p.startswith(head) and p.endswith(RULE) for p in problems), problems)

    def test_old_44_key_file_does_not_read(self):
        # t6r 0.1 加了 5 个键（较 OLD_44_YAML 共新增 36 个键）。
        problems = [p for p in self.one(OLD_44_YAML) if p.startswith(F)]
        self.assertEqual(len(problems), len(REMOVED_19) + len(ADDED_36), problems)
        for key in REMOVED_19:
            head = f"{F}:{line_of(OLD_44_YAML, key)}: inference_config.{key}: inference_config 里没有这个键"
            self.assertTrue(any(p.startswith(head) for p in problems), (key, problems))
        inf_line = line_of(OLD_44_YAML, "inference_config")
        for key in ADDED_36:
            head = f"{F}:{inf_line}: inference_config.{key}: 缺这个键（"
            self.assertTrue(any(p.startswith(head) for p in problems), (key, problems))

    def test_a_key_0_1_does_not_know(self):
        text = _config.CONFIG_YAML + "  absent_linear_reg_mult: 2.0\n"
        self.one(text, f"{F}:{line_of(text, 'absent_linear_reg_mult')}: inference_config.absent_linear_reg_mult: "
                       f"inference_config 里没有这个键{RULE}")
        text = _config.CONFIG_YAML + "probe_config: {a: 1}\n"
        self.assertTrue(any(p.startswith(f"{F}:{line_of(text, 'probe_config')}: probe_config: 认不出的顶层段")
                            for p in self.one(text)))

    def test_out_of_range_model_and_kept_keys(self):
        cases = (("presentation_window_h", "0.0", "有限正实数（> 0）", "0.0"),
                 ("presentation_window_h", ".inf", "有限正实数（> 0）", "inf"),
                 ("coarse_max_lag_h", "-1", "有限正实数（> 0）", "-1"),
                 ("dual_skip_high_residual_item_nats", "-0.5", "有限实数（>= 0）", "-0.5"))
        for key, value, kind, shown in cases:
            with self.subTest(key=key, value=value):
                text = setting(key, value)
                section = "model_config" if key == "presentation_window_h" else "inference_config"
                want = f"要写{kind}，读到的是 {shown}，超出定义域"
                self.one(text, f"{F}:{line_of(text, key)}: {section}.{key}: {want}{RULE}")

    def test_boundaries_0_1_allows(self):
        for key, value in (("refine_plateau_max_extra_cells", "0"), ("refine_plateau_gap_nats", "0.0"),
                           ("dual_skip_high_residual_item_nats", "0.0"), ("ax_refine_mass_cover", "1.0"),
                           ("series_corr_floor", "0.0"), ("surprise_eps", "0.0"),
                           ("coarse_u_points", "1")):
            with self.subTest(key=key):
                self.assertEqual(load(setting(key, value))[0], [])

    def test_the_two_step_limits(self):
        text = without("ode_max_steps_acute")
        self.one(text, f"{F}:{line_of(text, 'inference_config')}: inference_config.ode_max_steps_acute: "
                       f"缺这个键（正整数（int >= 1））{RULE}")
        for value, words in (("0", "读到的是整数 0，不 >= 1"), ("1.5", "读到的是实数 1.5"),
                             ("100000.0", "读到的是实数 100000.0"), ("false", "读到的是真假值 false")):
            with self.subTest(value=value):
                text = setting("ode_max_steps_chronic", value)
                self.one(text, f"{F}:{line_of(text, 'ode_max_steps_chronic')}: inference_config.ode_max_steps_chronic: "
                               f"要写正整数（int >= 1），{words}{RULE}")

    def test_the_two_step_limits_have_no_order(self):
        problems, m = load(setting("ode_max_steps_acute", "200000"))
        self.assertEqual(problems, [])
        self.assertEqual((m.config.inference["ode_max_steps_acute"], m.config.inference["ode_max_steps_chronic"]),
                         (200000, 100000))

    def test_min_above_max(self):
        for key, value, op, other, a, b in (("dual_path_a_min_single", "9", "<=", "dual_path_a_top_single", 9, 8),
                                            ("single_max_refined", "10", ">=", "single_min_refined", 10, 12),
                                            ("dual_max_refined", "7", ">=", "dual_min_refined", 7, 8)):
            with self.subTest(key=key):
                text = setting(key, value)
                self.one(text, f"{F}:{line_of(text, key)}: inference_config.{key}: 须 {op} {other}，读到 {a} 和 {b}{RULE}")

    def test_every_problem_at_once(self):
        text = setting("coarse_u_points", "2.5",
                       setting("dual_prop_prior_mix", "1.0", without("ode_atol_zero")))
        text += "  lm_f_tol: 1.0e-6\n"
        problems = [p for p in self.one(text) if p.startswith(F)]
        self.assertEqual(len(problems), 4, problems)

    def test_a_key_written_twice(self):
        text = _config.CONFIG_YAML + "  ode_rtol_chronic: 1.0e-6\n"
        problems, m = load(text)
        self.assertIsNone(m.compiled)
        self.assertTrue(any(p.startswith(f"{F}:{len(text.splitlines())}: ") and "重复" in p for p in problems), problems)


class Standalone(unittest.TestCase):
    """model_config.load(model_root): the one file alone, every problem in the error."""

    def test_load(self):
        from v8 import model_config as MC
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            root.mkdir()
            with self.assertRaises(MC.ConfigError) as e:
                MC.load(root)
            self.assertEqual([p.text() for p in e.exception.problems],
                             [f"{F}: 没有这个文件：模型目录最上层要有 model_config.yaml{RULE}"])
            (root / "model_config.yaml").write_bytes(
                setting("coarse_u_points", "0", without("ode_rtol_acute")).encode())
            with self.assertRaises(MC.ConfigError) as e:
                MC.load(root)
            self.assertEqual(len(e.exception.problems), 2, str(e.exception))
            (root / "model_config.yaml").write_bytes(_config.CONFIG_YAML.encode())
            cfg = MC.load(root)
        # t6r 0.1 加了 5 个键（5 model_config keys + 61 inference_config keys）。
        self.assertEqual((len(cfg.model), len(cfg.inference)), (5, 61))


class SearchSwitch(unittest.TestCase):
    """ask --search old|s12 (old the default); s12 reads the model and its Config, the case, walks 12.1 第 1 条's
    baseline, runs 12.1 第 3 条 coarse sweep, 12.1 第 2 条 layer-1 residuals/blocks, H0 and single-disease refinement
    (12.2 第 2/3 条 & 12.4 第 1/2/4 条), writes the s12 section, and stops by name at 12.3 with its own exit code
    (4: at 12.3; 5: the baseline stopped by name, scenario B)."""

    def test_s12_stops_by_name_after_the_baseline(self):
        from test_ask import case_file, toy_root
        from v8 import ask, model_config as MC, s12
        with tempfile.TemporaryDirectory() as tmp:
            root, out = toy_root(tmp), Path(tmp) / "out"
            rc = ask.main([str(case_file(tmp)), str(root), "--out", str(out), "--search", "s12"])
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            explained = (out / "说明.txt").read_text(encoding="utf-8")
        self.assertNotIn("crash", res, res.get("traceback"))
        s = res["s12"]
        self.assertEqual(rc, 4)
        self.assertEqual((s["exit_code"], s["built"], s["stopped_at"]),
                         (4, list(s12.BUILT), "12.3"))
        self.assertEqual(s["counts"]["not_built"], 1)
        self.assertEqual(
            s["stop"],
            f"新路（约定 {MC.CONVENTION} 第 12 节）没搭完：已搭的步骤：{'、'.join(s12.BUILT)}；停在：12.3",
        )
        cs = s["coarse_sweep"]
        self.assertEqual(set(cs["diseases"]), {"toy_a", "toy_b"})
        self.assertEqual(cs["all_failed"], [])
        pb = s["pre_base"]
        self.assertEqual(sorted(pb["steps"]["chronic"])[:2], ["accepted", "jacobian_nonfinite"])
        self.assertEqual(pb["steps"]["chronic"]["limit"], 100000)
        self.assertEqual(pb["j_ax_t0_nonfinite"], 0)
        self.assertIn("layer1", s)
        self.assertIn("h0", s)
        self.assertIn("single_search", s)
        self.assertIn("posterior", s)
        self.assertIn("onset_and_intensity", s)
        self.assertIn("audit", s)
        self.assertEqual(s["single_search"]["order_refined"], ["toy_a", "toy_b"])
        self.assertAlmostEqual(sum(p for _, p in s["posterior"]["ranked"]), 1.0, places=12)
        self.assertNotIn("trajectory", s["h0"])
        for entry in s["single_search"]["diseases"].values():
            self.assertNotIn("representative_trajectory", entry)
        want = json.loads(json.dumps(dict(_config.config().inference)))
        self.assertEqual(s["inference_config"], want)
        self.assertEqual([r["step"] for r in res["steps"]], ["0 读模型", f"s12 新路（约定 {MC.CONVENTION} 第 12 节）"])
        self.assertEqual([r["stops"] for r in res["steps"]], [[], [s["stop"]]])
        self.assertNotIn("search", res)
        self.assertIn(s["stop"], explained)

    def test_s12_baseline_past_its_step_limit_stops_by_name(self):
        from test_ask import case_file, toy_root
        from v8 import ask
        with tempfile.TemporaryDirectory() as tmp:
            root, out = toy_root(tmp), Path(tmp) / "out"
            (root / "model_config.yaml").write_bytes(setting("ode_max_steps_chronic", "1").encode())
            rc = ask.main([str(case_file(tmp)), str(root), "--out", str(out), "--search", "s12"])
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
        self.assertNotIn("crash", res, res.get("traceback"))
        s = res["s12"]
        self.assertEqual((rc, s["exit_code"], s["counts"], s["built"]), (5, 5, {"base_stop_ODE_MAX_STEPS": 1}, []))
        b = s["base_stop"]
        self.assertEqual((b["segment"], b["halt"]["kind"], b["halt"]["limit"]), ("chronic", "ODE_MAX_STEPS", 1))
        self.assertIn("ODE_MAX_STEPS", b["problems"][0])
        self.assertIn("12.2 第 5 条", b["problems"][0])

    def test_the_switch_takes_old_or_s12_only(self):
        from v8 import ask
        with self.assertRaises(SystemExit):
            ask.main(["c.json", "model", "--out", "o", "--search", "new"])
        with self.assertRaises(ValueError):
            ask.run(Path("c.json"), Path("model"), search="new")

    def test_s12_run_takes_disease_model_directly(self):
        from test_ask import toy_root
        from v8 import disease, s12
        self.assertFalse(hasattr(s12, "_disease_model"))
        with tempfile.TemporaryDirectory() as tmp:
            dm = disease.load(toy_root(tmp))
        res: dict = {}
        words = s12.run(dm, res)
        self.assertEqual(res["s12"]["exit_code"], s12.EXIT_NOT_BUILT)
        self.assertIn("没给病例", words)
        with self.assertRaises(TypeError):
            s12.run(dm.model, {})

    def test_current_convention_version_read_from_model_config_convention(self):
        import contextlib
        import io
        from unittest import mock
        from test_ask import case_file, toy_root
        from v8 import ask, model_config as MC, s12

        self.assertEqual(MC.CONVENTION, "t6r")
        self.assertIn(f"写法约定\n    {MC.CONVENTION} section 12", ask.run.__doc__)
        self.assertNotIn("t6k", ask.run.__doc__)

        help_buf = io.StringIO()
        with contextlib.redirect_stdout(help_buf):
            with self.assertRaises(SystemExit) as cm_help:
                ask.main(["--help"])
        self.assertEqual(cm_help.exception.code, 0)
        self.assertIn(f"写法约定 {MC.CONVENTION} section 12", help_buf.getvalue())
        self.assertNotIn("t6k", help_buf.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            root, out = toy_root(tmp), Path(tmp) / "out"
            cpath = case_file(tmp)
            rc = ask.main([str(cpath), str(root), "--out", str(out), "--search", "s12"])
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            prog = (out / "进度.txt").read_text(encoding="utf-8")
            self.assertEqual(rc, s12.EXIT_NOT_BUILT)
            self.assertIn(f"新路（约定 {MC.CONVENTION} 第 12 节）没搭完", res["s12"]["stop"])
            self.assertEqual(res["steps"][1]["step"], f"s12 新路（约定 {MC.CONVENTION} 第 12 节）")
            self.assertIn(f"s12 新路（约定 {MC.CONVENTION} 第 12 节）", prog)

            # Swapping MC.CONVENTION updates both s12 stop words, ask progress row and --search help from one place
            out_patch = Path(tmp) / "out_patch"
            with mock.patch.object(MC, "CONVENTION", "t6z"):
                rc_p = ask.main([str(cpath), str(root), "--out", str(out_patch), "--search", "s12"])
                res_p = json.loads((out_patch / "result.json").read_text(encoding="utf-8"))
                self.assertEqual(rc_p, s12.EXIT_NOT_BUILT)
                self.assertIn("新路（约定 t6z 第 12 节）没搭完", res_p["s12"]["stop"])
                self.assertEqual(res_p["steps"][1]["step"], "s12 新路（约定 t6z 第 12 节）")
                patch_help = io.StringIO()
                with contextlib.redirect_stdout(patch_help):
                    with self.assertRaises(SystemExit):
                        ask.main(["--help"])
                self.assertIn("写法约定 t6z section 12", patch_help.getvalue())


if __name__ == "__main__":
    unittest.main()
