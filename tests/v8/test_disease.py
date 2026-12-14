"""Reading and checking diseases/ (写法约定 t5c §7, 7.1–7.3, 2.4, 6.4.5).  Fixtures are toy files: every name is
``toy.*`` and every number is arbitrary; nothing here is a disease."""
from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from _model import Model
from v8 import disease as D

TOY_A = """disease_id: toy_a
name_ja: 玩具A
name_en: Toy A
propensity:
  form: log_hazard_per_year
  intercept: -3.0
  terms:
    - {var: toy.x, kernel: linear, weight: 0.5}
onset_lag_h: {distribution: lognormal, median_h: 10.0, log_sd: 0.5}
intensity: {distribution: normal, mean: 0.0, sd: 1.0}
on_onset:
  - {var: toy.load, op: add, value: 2.0, scale_with_intensity: exp}
variables_written: [toy.load]
fluxes:
  - {target: toy.load, role: clearance, source: toy.load, kernel: linear, weight: 0.1}
"""


def toy_model() -> Model:
    """Cells: toy.x, toy.ramp (linear), toy.load / toy.acc (linear, absent_by_default: 0), toy.germ (log, absent),
    toy.frac (0 to 1), toy.cap (log_capacity); one mechanism: toy.ramp grows at a constant 0.01 per hour."""
    m = Model()
    m.cell("toy.x", mean=1.0).cell("toy.ramp", mean=2.0).cell("toy.load", absent=True).cell("toy.acc", absent=True)
    m.cell("toy.germ", scale="log", category="count", absent=True).cell("toy.frac", category="fraction", mean=0.3)
    m.cell("toy.cap", scale="log_capacity", category="capacity", mean=0.2)
    m.mech("  - {target: toy.ramp, role: production, weight: 0.01}\n", ["toy.ramp"])
    return m


def load(m: Model) -> D.DiseaseModel:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        m.write(root)
        return D.load(root)


def texts(dm: D.DiseaseModel) -> list[str]:
    return [p.text() for p in dm.problems]


def with_files(**files: str) -> D.DiseaseModel:
    m = toy_model()
    for rel, text in files.items():
        rel = rel.replace("__", "/")
        m.files[rel[:-5] + ".yaml" if rel.endswith("_yaml") else rel] = text
    return load(m)


class Reads(unittest.TestCase):
    def test_toy_file_reads_clean(self):
        dm = with_files(diseases__a_yaml=TOY_A)
        self.assertEqual(texts(dm), [])
        d = dm.diseases["toy_a"]
        self.assertEqual((d.name_ja, d.name_en, d.intercept), ("玩具A", "Toy A", -3.0))
        self.assertEqual([(f.parts[0].name, f.curve, f.weight) for f in d.terms], [("toy.x", "linear", 0.5)])
        self.assertEqual((d.lag.median_h, d.lag.log_sd), (10.0, 0.5))
        self.assertEqual((d.intensity.family, d.intensity.mean, d.intensity.sd, d.intensity.df), ("normal", 0.0, 1.0, None))
        self.assertEqual([(a.var, a.op, a.value, a.scaling, a.intensity_scale) for a in d.on_onset],
                         [("toy.load", "add", 2.0, "exp", 1.0)])
        self.assertEqual([(x.role, x.target) for x in d.fluxes], [("clearance", "toy.load")])
        self.assertEqual(dm.model.loaded.schema.names.entry("toy_a").kind, "disease")

    def test_student_t_and_local_names(self):
        text = TOY_A.replace("{distribution: normal, mean: 0.0, sd: 1.0}", "{distribution: student_t, mean: 0.1, sd: 0.7, df: 4}")
        text = text.replace("fluxes:\n", "fluxes:\n  - {target: toy.load, role: production, source: disease.intensity, "
                            "kernel: linear, weight: 1.0, gates: [{var: disease.time_since_onset_h, transform: sigmoid, "
                            "midpoint: 2.0, slope: 1.0}]}\n")
        dm = with_files(diseases__a_yaml=text)
        self.assertEqual(texts(dm), [])
        d = dm.diseases["toy_a"]
        self.assertEqual((d.intensity.family, d.intensity.df), ("student_t", 4.0))
        self.assertEqual(len(d.fluxes), 2)
        self.assertAlmostEqual(d.intensity.ppf(0.5), 0.1)

    def test_check_report_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            m = toy_model()
            m.files["diseases/a.yaml"] = TOY_A.replace("weight: 0.5}", "wieght: 0.5}")
            m.write(root)
            out = Path(tmp) / "r.txt"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(D.main([str(root), "--out", str(out), "--tag", "t"]), 0)
            text = out.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("病文件读核（t）\n"), text[:40])
        self.assertIn("model/diseases/a.yaml:8: [toy_a] propensity.terms[0].wieght: 认不出的字段 'wieght'（最像：weight）", text)


class Problems(unittest.TestCase):
    def one(self, want: str, **files: str) -> list[str]:
        found = texts(with_files(**files))
        self.assertTrue(any(want in f for f in found), found)
        return found

    def test_unknown_top_level_section(self):
        self.one("model/diseases/a.yaml:11: on_onsett: 病文件里认不出的顶层段 'on_onsett'（约定 7）（最像：on_onset）",
                 diseases__a_yaml=TOY_A.replace("on_onset:", "on_onsett:"))

    def test_unknown_term_field_with_hint(self):
        found = self.one("[toy_a] propensity.terms[0].wieght: 认不出的字段 'wieght'（最像：weight）",
                         diseases__a_yaml=TOY_A.replace("weight: 0.5}", "wieght: 0.5}"))
        self.assertTrue(any("[toy_a] propensity.terms[0]: 缺 weight" in f for f in found), found)

    def test_propensity_reads_only_cells(self):
        self.one("[toy_a] propensity.terms[0].var: disease.intensity 是起病后的局部量；propensity 只读病人权重 P(t)",
                 diseases__a_yaml=TOY_A.replace("{var: toy.x, kernel", "{var: disease.intensity, kernel"))
        self.one("[toy_a] propensity.terms[0].var: 名字 toy.xx 不存在（最像：toy.x）",
                 diseases__a_yaml=TOY_A.replace("{var: toy.x, kernel", "{var: toy.xx, kernel"))

    def test_local_name_typo_and_mechanism_cannot_read_it(self):
        self.one("[toy_a] fluxes[0].source: 名字 disease.intensty 不存在（最像：disease.intensity）",
                 diseases__a_yaml=TOY_A.replace("source: toy.load", "source: disease.intensty"))
        m = toy_model()
        m.mech("  - {target: toy.x, role: production, source: disease.intensity, kernel: linear, weight: 1.0}\n",
               ["toy.x"], file="mechanisms/n.yaml")
        found = texts(load(m))
        self.assertTrue(any("mechanisms/n.yaml:5: fluxes[0].source: disease.intensity 是病程局部量（约定 7.2" in f for f in found), found)

    def test_on_onset_rules_are_the_events_rules(self):
        self.one("[toy_a] on_onset[0].op: seed_log 只用于 scale: log 的格（约定 7.2）",
                 diseases__a_yaml=TOY_A.replace("op: add, value: 2.0", "op: seed_log, value: 2.0"))
        self.one("[toy_a] on_onset[0].scale_with_intensity: 要写 exp / add / none 之一，读到的是文字 'expo'（最像：exp）",
                 diseases__a_yaml=TOY_A.replace("scale_with_intensity: exp", "scale_with_intensity: expo"))

    def test_variables_written(self):
        self.one("[toy_a] variables_written: 有 fluxes 却缺 variables_written（约定 2.4）",
                 diseases__a_yaml=TOY_A.replace("variables_written: [toy.load]\n", ""))
        self.one("[toy_a] variables_written: 列了 toy.x，本文件却没有通路写它（约定 2.4）",
                 diseases__a_yaml=TOY_A.replace("[toy.load]", "[toy.load, toy.x]"))
        no_flux = TOY_A.split("variables_written")[0].replace("toy.load, op: add", "toy.acc, op: add")
        self.assertEqual(texts(with_files(diseases__a_yaml=no_flux)), [])   # 2.4 lists fluxes / neural_blocks only

    def test_required_sections_and_distributions(self):
        self.one("model/diseases/a.yaml:1: [toy_a]: 缺 name_ja（约定 7、0.2）",
                 diseases__a_yaml=TOY_A.replace("name_ja: 玩具A\n", ""))
        self.one("[toy_a] intensity: 缺 df", diseases__a_yaml=TOY_A.replace("distribution: normal", "distribution: student_t"))
        self.one("[toy_a] onset_lag_h.distribution: 要写 lognormal 之一（约定 7、7.1），读到的是文字 'lognormel'（最像：lognormal）",
                 diseases__a_yaml=TOY_A.replace("lognormal", "lognormel"))
        self.one("[toy_a] onset_lag_h.median_h: median_h 要 > 0，读到的是 0.0", diseases__a_yaml=TOY_A.replace("10.0", "0.0"))
        for v in ("0.0", "-0.5"):   # 约定 7.1 (t6): sd / log_sd > 0, <= 0 报错
            self.one(f"[toy_a] onset_lag_h.log_sd: log_sd 要 > 0（约定 7.1：全库所有连续先验分布的 sd / log_sd 均须严格大于 0），读到的是 {float(v)!r}",
                     diseases__a_yaml=TOY_A.replace("log_sd: 0.5", f"log_sd: {v}"))
            self.one(f"[toy_a] intensity.sd: sd 要 > 0（约定 7.1：全库所有连续先验分布的 sd / log_sd 均须严格大于 0），读到的是 {float(v)!r}",
                     diseases__a_yaml=TOY_A.replace("sd: 1.0", f"sd: {v}"))
        self.one("[toy_a] propensity.form: 要写 log_hazard_per_year 之一",
                 diseases__a_yaml=TOY_A.replace("form: log_hazard_per_year", "form: log_hazard_per_day"))

    def test_names(self):
        self.one("[toy.x] disease_id: 名字 toy.x 重复（另一处在 model/patient_schema/cells.yaml:3）",
                 diseases__a_yaml=TOY_A.replace("disease_id: toy_a", "disease_id: toy.x"))
        found = self.one("model/diseases/b.yaml:1: [toy_a] disease_id: 名字 toy_a 重复（另一处在 model/diseases/a.yaml:1）",
                         diseases__a_yaml=TOY_A, diseases__b_yaml=TOY_A)
        self.assertEqual(len(found), 1, found)
        self.one("disease_id: 病名 文字 'Toy-A' 不合约定 0.2", diseases__a_yaml=TOY_A.replace("disease_id: toy_a", "disease_id: Toy-A"))

    def test_where_disease_files_sit(self):
        self.one("model/diseases/a.yaml: diseases/ 里的文件缺 disease_id",
                 diseases__a_yaml=TOY_A.replace("disease_id: toy_a\n", "module_id: toy_a\n"))
        self.one("model/mechanisms/a.yaml:1: disease_id: 写了 disease_id 的文件要放在 diseases/ 里（约定 0.1）",
                 mechanisms__a_yaml=TOY_A)

    def test_catchall(self):
        flagged = TOY_A + "is_unlisted_catchall: true\n"
        self.one("[toy_a] is_unlisted_catchall: 标了 is_unlisted_catchall: true，文件却不叫 _unlisted_disease.yaml",
                 diseases__a_yaml=flagged)
        self.one("model/diseases/_unlisted_disease.yaml:1: [toy_a]: _unlisted_disease.yaml 要标 is_unlisted_catchall: true",
                 diseases___unlisted_disease_yaml=TOY_A)
        dm = with_files(diseases___unlisted_disease_yaml=flagged)
        self.assertEqual(texts(dm), [])
        self.assertTrue(dm.diseases["toy_a"].catchall)

    def test_bg_read_is_a_warning_and_neural_blocks_stop(self):
        m = toy_model()
        m.bg("background_inputs:\n  - {name: bg.toy_flag, name_ja: 旗, name_en: Flag, unit: '1', kind: binary, "
             "prior: {link: constant, probability: 0.5}}\n")
        m.files["diseases/a.yaml"] = TOY_A.replace("{var: toy.x, kernel", "{var: bg.toy_flag, kernel")
        dm = load(m)
        self.assertEqual(texts(dm), [])
        self.assertEqual([w.where for w in dm.ds.warnings], ["propensity.terms[0].var"])
        self.assertEqual(dm.diseases["toy_a"].terms[0].parts[0].kind, "input")
        # 约定 7.1 (t6): 病文件内现阶段暂不支持 neural_blocks，写出即报错
        dm = with_files(diseases__a_yaml=TOY_A + "neural_blocks: []\n")
        self.assertNotIn("toy_a", dm.diseases)
        self.assertEqual(texts(dm), ["model/diseases/a.yaml:16: [toy_a] neural_blocks: 病文件内现阶段暂不支持 neural_blocks，"
                                     "写出即报错（约定 7.1）"])
        self.assertFalse(any("neural_blocks" in line for line in dm.ds.not_checked), dm.ds.not_checked)


if __name__ == "__main__":
    unittest.main()
