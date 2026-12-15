"""model/model_config.yaml (写法约定 t6j 0.1): the two sections read key by key; a missing file / section / key, a key 0.1
does not know, a wrong type or a value outside 0.1's range is reported at load as ``file:line: key: what is wrong``
and the model is not read; every problem of the file at once.  ``ask --search s12`` stops by name after reading the
model.  Given small YAML texts only (the fixture is t6i's numbers, 44 keys: t6i added the two step limits of one ODE walk),
no patient (s12 cards 1 and 2)."""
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
        self.assertEqual((len(m.config.model), len(m.config.inference)), (5, 44))
        self.assertEqual(m.config.model["presentation_window_h"], 168.0)
        self.assertEqual(m.config.inference["coarse_fallback_lag_quantiles"], (0.15, 0.50, 0.85))
        self.assertEqual((m.config.inference["ode_max_steps_acute"], m.config.inference["ode_max_steps_chronic"]),
                         (50000, 100000))
        self.assertIs(m.background.config, m.config)
        self.assertIs(m.treatments.config, m.config)

    def test_not_listed_as_unchecked(self):
        _, m = load(_config.CONFIG_YAML)
        self.assertFalse([line for line in m.not_checked if "model_config.yaml" in line], m.not_checked)

    def test_keys_are_0_1s(self):
        from v8 import model_config as MC
        kinds = {}
        for section in MC.KEYS.values():
            for kind in section.values():
                kinds[kind] = kinds.get(kind, 0) + 1
        self.assertEqual((len(MC.KEYS["model_config"]), len(MC.KEYS["inference_config"])), (5, 44))
        self.assertEqual(kinds, {MC.POS_REAL: 26, MC.NONNEG_REAL: 2, MC.OPEN_HALF: 1, MC.OPEN_ONE_CLOSED: 1,
                                 MC.POS_INT: 17, MC.REAL_LIST: 1, MC.QUANTILE_LIST: 1})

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
        self.one(text, f"{F}:1: inference_config: 缺这一段（要写 44 个键）{RULE}")

    def test_a_key_missing(self):
        text = without("lm_f_tol")
        self.one(text, f"{F}:{line_of(text, 'inference_config')}: inference_config.lm_f_tol: 缺这个键（有限正实数（> 0））{RULE}")

    def test_a_key_0_1_does_not_know(self):
        text = _config.CONFIG_YAML + "  absent_linear_reg_mult: 2.0\n"       # a t6g key t6h took out (Q11)
        self.one(text, f"{F}:{line_of(text, 'absent_linear_reg_mult')}: inference_config.absent_linear_reg_mult: "
                       f"inference_config 里没有这个键{RULE}")
        text = _config.CONFIG_YAML + "probe_config: {a: 1}\n"
        self.assertTrue(any(p.startswith(f"{F}:{line_of(text, 'probe_config')}: probe_config: 认不出的顶层段")
                            for p in self.one(text)))

    def test_a_wrong_type(self):
        for value, shown in (("2.5", "实数 2.5"), ("2.0", "实数 2.0"), ("true", "真假值 true"), ("'25'", "文字 '25'")):
            text = setting("coarse_lag_grid_points", value)
            self.one(text, f"{F}:{line_of(text, 'coarse_lag_grid_points')}: inference_config.coarse_lag_grid_points: "
                           f"要写正整数（int >= 1），读到的是{shown}{RULE}")
        text = setting("lm_f_tol", "'1e-6'")
        self.one(text, f"{F}:{line_of(text, 'lm_f_tol')}: inference_config.lm_f_tol: 要写有限正实数（> 0），读到的是文字 '1e-6'{RULE}")
        text = setting("coarse_intensity_grid", "1.0")
        self.one(text, f"{F}:{line_of(text, 'coarse_intensity_grid')}: inference_config.coarse_intensity_grid: "
                       f"要写非空有限实数列表（允许负值与 0.0），读到的是实数 1.0{RULE}")

    def test_out_of_range_each_kind(self):
        cases = (("presentation_window_h", "0.0", "有限正实数（> 0）", "0.0"),
                 ("presentation_window_h", ".inf", "有限正实数（> 0）", "inf"),
                 ("coarse_max_lag_h", "-1", "有限正实数（> 0）", "-1"),
                 ("refine_secondary_peak_gap_nats", "-0.5", "有限实数（>= 0）", "-0.5"),
                 ("coarse_lag_tail_prob", "0.5", "实数，0 < p < 0.5", "0.5"),
                 ("coarse_lag_tail_prob", "0.0", "实数，0 < p < 0.5", "0.0"),
                 ("student_t_prior_precision_floor_ratio", "1.5", "实数，0 < r <= 1.0", "1.5"),
                 ("student_t_prior_precision_floor_ratio", "0.0", "实数，0 < r <= 1.0", "0.0"),
                 ("lm_max_evals", "0", None, None))
        for key, value, kind, shown in cases:
            with self.subTest(key=key, value=value):
                text = setting(key, value)
                section = "model_config" if key == "presentation_window_h" else "inference_config"
                want = (f"要写{kind}，读到的是 {shown}，超出定义域" if kind else "要写正整数（int >= 1），读到的是整数 0，不 >= 1")
                self.one(text, f"{F}:{line_of(text, key)}: {section}.{key}: {want}{RULE}")

    def test_boundaries_0_1_allows(self):
        for key, value in (("refine_secondary_peak_gap_nats", "0.0"), ("student_t_prior_precision_floor_ratio", "1.0"),
                           ("coarse_intensity_grid", "[-3.0, 0.0]"), ("lm_max_evals", "1")):
            with self.subTest(key=key):
                self.assertEqual(load(setting(key, value))[0], [])

    def test_lists(self):
        g, q = "coarse_intensity_grid", "coarse_fallback_lag_quantiles"
        text = setting(g, "[]")
        self.one(text, f"{F}:{line_of(text, g)}: inference_config.{g}: 要写非空有限实数列表（允许负值与 0.0），读到的是空列表{RULE}")
        text = setting(g, "[1.0, .nan]")
        self.one(text, f"{F}:{line_of(text, g)}: inference_config.{g}: 第 1 项要写有限数，读到的是 nan（非空有限实数列表（允许负值与 0.0））{RULE}")
        text = setting(q, "[0.15, 1.0]")
        self.one(text, f"{F}:{line_of(text, q)}: inference_config.{q}: 第 1 项要满足 0 < q < 1，读到的是 1.0（非空实数列表，每项 0 < q < 1）{RULE}")
        text = setting(q, "[0.0, 0.5]")
        self.one(text, f"{F}:{line_of(text, q)}: inference_config.{q}: 第 0 项要满足 0 < q < 1，读到的是 0.0（非空实数列表，每项 0 < q < 1）{RULE}")

    def test_the_two_step_limits(self):
        """t6i 0.1 (q11 R9): ode_max_steps_acute and ode_max_steps_chronic, 正整数类 like the other fifteen; a file without
        them (t6h's) is not read any more."""
        text = without("ode_max_steps_acute")
        self.one(text, f"{F}:{line_of(text, 'inference_config')}: inference_config.ode_max_steps_acute: "
                       f"缺这个键（正整数（int >= 1））{RULE}")
        for value, words in (("0", "读到的是整数 0，不 >= 1"), ("1.5", "读到的是实数 1.5"),
                             ("100000.0", "读到的是实数 100000.0"), ("false", "读到的是真假值 false")):
            with self.subTest(value=value):
                text = setting("ode_max_steps_chronic", value)
                self.one(text, f"{F}:{line_of(text, 'ode_max_steps_chronic')}: inference_config.ode_max_steps_chronic: "
                               f"要写正整数（int >= 1），{words}{RULE}")
        text = without("ode_max_steps_chronic", without("ode_max_steps_acute"))     # t6h's 42 keys
        problems = [p for p in self.one(text) if p.startswith(F)]
        self.assertEqual(len(problems), 2, problems)

    def test_the_two_step_limits_have_no_order(self):
        """0.1 writes no relation between the two (q11 HANDBACK line 9): acute above chronic reads."""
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
        text = setting("lm_max_evals", "2.5", setting("coarse_lag_tail_prob", "0.7", without("peak_merge_tol")))
        text += "  absent_linear_reg_mult: 2.0\n"
        problems = [p for p in self.one(text) if p.startswith(F)]
        self.assertEqual(len(problems), 4, problems)

    def test_a_key_written_twice(self):
        text = _config.CONFIG_YAML + "  lm_f_tol: 1.0e-6\n"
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
            (root / "model_config.yaml").write_bytes(setting("lm_max_evals", "0", without("fd_grad_step")).encode())
            with self.assertRaises(MC.ConfigError) as e:
                MC.load(root)
            self.assertEqual(len(e.exception.problems), 2, str(e.exception))
            (root / "model_config.yaml").write_bytes(_config.CONFIG_YAML.encode())
            cfg = MC.load(root)
        self.assertEqual((len(cfg.model), len(cfg.inference)), (5, 44))


class SearchSwitch(unittest.TestCase):
    """ask --search old|s12 (old the default); s12 reads the model and its Config, the case, walks 12.1 第 1 条's
    baseline (card 2b), writes the s12 section, stops by name with its own exit code (4: at 12.1 第 2 条; 5: the
    baseline stopped by name, scenario B)."""

    def test_s12_stops_by_name_after_the_baseline(self):
        from test_ask import case_file, toy_root
        from v8 import ask
        with tempfile.TemporaryDirectory() as tmp:
            root, out = toy_root(tmp), Path(tmp) / "out"
            rc = ask.main([str(case_file(tmp)), str(root), "--out", str(out), "--search", "s12"])
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            explained = (out / "说明.txt").read_text(encoding="utf-8")
        self.assertNotIn("crash", res, res.get("traceback"))
        s = res["s12"]
        self.assertEqual(rc, 4)
        self.assertEqual((s["exit_code"], s["counts"], s["built"], s["stopped_at"]),
                         (4, {"not_built": 1}, ["12.1 第 1 条"], "12.1 第 2 条"))
        self.assertEqual(s["stop"], "新路（约定 t6j 第 12 节）没搭完：已搭的步骤：12.1 第 1 条；停在：12.1 第 2 条")
        pb = s["pre_base"]
        self.assertEqual(sorted(pb["steps"]["chronic"])[:2], ["accepted", "jacobian_nonfinite"])
        self.assertEqual(pb["steps"]["chronic"]["limit"], 100000)
        self.assertEqual(pb["j_ax_t0_nonfinite"], 0)
        want = json.loads(json.dumps({k: list(v) if isinstance(v, tuple) else v
                                      for k, v in _config.config().inference.items()}))
        self.assertEqual(s["inference_config"], want)
        self.assertEqual([r["step"] for r in res["steps"]], ["0 读模型", "s12 新路（约定 t6j 第 12 节）"])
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

    def test_the_switch_takes_old_or_s12_only(self):
        from v8 import ask
        with self.assertRaises(SystemExit):
            ask.main(["c.json", "model", "--out", "o", "--search", "new"])
        with self.assertRaises(ValueError):
            ask.run(Path("c.json"), Path("model"), search="new")


if __name__ == "__main__":
    unittest.main()
