"""Background file checks (写法约定 t3 §6.1–6.4): what a clean file reads as, and one test per kind of problem."""
from __future__ import annotations

import unittest

from _model import Model

INPUTS = """\
background_inputs:
  - {name: bg.sex_female, name_ja: 女性, name_en: Female, kind: binary, prior: {link: constant, probability: 0.5}}
  - name: bg.smoke
    name_ja: 喫煙
    name_en: Smoking
    unit: packs/day
    kind: time_course
    prior:
      presence:
        link: logistic
        intercept: -0.5
        terms:
          - {var: bg.age_years, kernel: linear, center: 50.0, weight: 0.02}
          - {var: bg.sex_female, kernel: linear, weight: -1.0}
      intensity: {distribution: lognormal, median: 1.0, log_sd: 0.5}
      start_age_years: {distribution: normal, mean: 20.0, sd: 3.0}
      quit_probability: {link: constant, probability: 0.3}
      quit_duration_years: {distribution: lognormal, median: 5.0, log_sd: 0.5}
  - name: bg.ckd
    name_ja: 慢性腎臓病
    name_en: CKD
    kind: chronic_condition
    prior:
      presence: {link: logistic, intercept: -3.0, terms: [{var: bg.smoke, kernel: linear, weight: 0.4}]}
      duration_years: {distribution: lognormal, median: 8.0, log_sd: 0.6}
      severity: {distribution: normal, mean: 0.0, sd: 0.4}
  - name: bg.preg
    name_ja: 妊娠
    name_en: Pregnancy
    kind: subacute_state
    prior:
      presence:
        link: logistic
        intercept: -3.0
        terms: [{var: bg.age_years, kernel: linear, center: 30.0, weight: -0.05}]
        gates: [{var: bg.sex_female, transform: linear}]
      duration_h: {distribution: lognormal, median: 3000.0, log_sd: 0.5}
  - name: bg.old_mi
    name_ja: 陳旧性心筋梗塞
    name_en: Old MI
    kind: past_event
    prior:
      presence: {link: constant, probability: 0.1}
      years_ago: {distribution: lognormal, median: 6.0, log_sd: 0.8}
      severity: {distribution: normal, mean: 0.0, sd: 0.4}
  - name: bg.allergen
    name_ja: アレルゲン曝露
    name_en: Allergen
    kind: recent_exposure
    prior:
      presence: {link: constant, probability: 0.03}
      hours_before_presentation: {distribution: lognormal, median: 2.0, log_sd: 1.0}
      intensity: {distribution: normal, mean: 0.0, sd: 0.4}
"""

BLOCKS = """\
variables_written: [d.hb, d.cap, d.scar, d.load, d.germ]
baseline_shifts:
  - {target: d.hb, source: bg.sex_female, op: scale_exp, weight: -0.1}
  - {target: d.cap, source: bg.sex_female, op: add, weight: 0.2}
events:
  - trigger: bg.old_mi
    actions:
      - {var: d.scar, op: approach_one, value: 0.2, scale_with_intensity: exp, intensity_scale: 0.4}
      - {var: d.hb, op: subtract, value: 0.5, scale_with_intensity: none}
  - trigger: bg.allergen
    actions:
      - {var: d.load, op: add, value: 1.0, scale_with_intensity: add}
      - {var: d.germ, op: seed_log, value: 2.0, scale_with_intensity: add, intensity_scale: 0.5}
fluxes:
  - {target: d.cap, role: signed_rate, rate_unit: per_year, source: bg.smoke, kernel: linear, weight: -0.01}
"""


def model(inputs: str = INPUTS, blocks: str = BLOCKS) -> Model:
    m = (Model().cell("d.hb", mean=14.0).cell("d.cap", scale="log_capacity", category="capacity", mean=0.0)
         .cell("d.scar", category="fraction", mean=0.0).cell("d.load", absent=True)
         .cell("d.germ", scale="log", category="load", absent=True)
         .cell("d.s", scale="signed", category="balance", mean=0.0))
    m.bg(inputs, "background_mechanisms/00_inputs.yaml")
    return m.bg(blocks, "background_mechanisms/01_blocks.yaml")


def texts(m: Model) -> tuple[list[str], list[str]]:
    loaded = m.load_all()
    return [p.text() for p in loaded.problems], [p.text() for p in loaded.warnings]


class Clean(unittest.TestCase):
    def test_every_kind_and_block_reads(self):
        loaded = model().load_all()
        self.assertEqual([p.text() for p in loaded.problems], [])
        self.assertIsNotNone(loaded.compiled)
        bg = loaded.background
        self.assertEqual({n: i.kind for n, i in bg.inputs.items()},
                         {"bg.sex_female": "binary", "bg.smoke": "time_course", "bg.ckd": "chronic_condition",
                          "bg.preg": "subacute_state", "bg.old_mi": "past_event", "bg.allergen": "recent_exposure"})
        order = list(bg.order)   # each input after what its prior reads (6.2)
        self.assertLess(order.index("bg.sex_female"), order.index("bg.smoke"))
        self.assertLess(order.index("bg.smoke"), order.index("bg.ckd"))
        self.assertLess(order.index("bg.sex_female"), order.index("bg.preg"))
        smoke = bg.inputs["bg.smoke"]
        self.assertEqual((smoke.presence.link, smoke.presence.intercept, [t.name for t in smoke.presence.terms]),
                         ("logistic", -0.5, ["bg.age_years", "bg.sex_female"]))
        self.assertEqual((smoke.dist("intensity").family, smoke.dist("intensity").a), ("lognormal", 1.0))
        self.assertEqual(smoke.quit.probability, 0.3)
        self.assertEqual(bg.inputs["bg.sex_female"].presence.probability, 0.5)
        self.assertEqual(len(bg.inputs["bg.preg"].presence.gates), 1)
        self.assertEqual([(s.target, s.op, s.weight) for s in bg.shifts],
                         [("d.hb", "scale_exp", -0.1), ("d.cap", "add", 0.2)])
        self.assertEqual([(e.trigger, [(a.var, a.op, a.scaling, a.intensity_scale) for a in e.actions]) for e in bg.events],
                         [("bg.old_mi", [("d.scar", "approach_one", "exp", 0.4), ("d.hb", "subtract", "none", 1.0)]),
                          ("bg.allergen", [("d.load", "add", "add", 1.0), ("d.germ", "seed_log", "add", 0.5)])])
        self.assertEqual(loaded.compiled.inputs, ("bg.smoke",))
        self.assertEqual(loaded.not_checked, [])          # the background keys are checked here

    def test_disease_file_reading_bg_is_a_warning(self):
        m = model()
        m.files["diseases/d.yaml"] = ("disease_id: dd\npropensity:\n  terms:\n    - {var: bg.smoke, kernel: linear, "
                                      "weight: 1.0}\n")
        problems, warnings = texts(m)
        self.assertEqual(problems, [])
        self.assertEqual(warnings, ["model/diseases/d.yaml:4: propensity.terms[0].var: 病文件读了 bg.smoke："
                                    "约定 6.4 第 5 条说病文件只读病人权重，不直接读 bg.*（告警）"])


class Problems(unittest.TestCase):
    def has(self, want: str, inputs: str = INPUTS, blocks: str = BLOCKS) -> list[str]:
        problems, _ = texts(model(inputs, blocks))
        self.assertTrue(any(want in p for p in problems), problems)
        return problems

    def test_inputs(self):
        self.has("kind: 不在约定 6.2 的六种里：文字 'chronic_conditon'（最像：chronic_condition）",
                 INPUTS.replace("kind: chronic_condition", "kind: chronic_conditon"))
        self.has("bg.ckd 的先验读", INPUTS.replace("var: bg.smoke, kernel", "var: bg.ckd, kernel"))
        self.has("prior: 缺 duration_years", INPUTS.replace("      duration_years: {distribution: lognormal, median: 8.0, "
                                                            "log_sd: 0.6}\n", ""))
        self.has("prior.intensity.distribution: 要写 normal / lognormal 之一（约定 6.1），读到的是文字 'gamma'",
                 INPUTS.replace("intensity: {distribution: lognormal", "intensity: {distribution: gamma"))
        self.has("probability 要在 0 到 1 之间，读到的是 1.5", INPUTS.replace("probability: 0.03", "probability: 1.5"))
        self.has("lognormal 的 median 要 > 0", INPUTS.replace("median: 6.0", "median: 0.0"))
        self.has("prior.presence.terms[0].var: d.s 是格；这里只能读 bg.age_years 和 background_inputs 里的 bg.*",
                 INPUTS.replace("var: bg.smoke, kernel", "var: d.s, kernel"))
        self.has("名字 bg.smok 不存在（最像：bg.smoke）", INPUTS.replace("var: bg.smoke, kernel", "var: bg.smok, kernel"))
        self.has("prior.presence.link: 要写 constant / logistic 之一", INPUTS.replace("link: constant, probability: 0.1",
                                                                                     "link: probit, probability: 0.1"))
        self.has("terms[0]: 缺 weight", INPUTS.replace(", kernel: linear, weight: 0.4", ", kernel: linear"))
        for v in ("0.0", "-0.4"):   # 约定 7.1 (t6): 全库连续先验 sd / log_sd > 0
            self.has(f"prior.severity.sd: sd 要 > 0（约定 7.1：全库所有连续先验分布的 sd / log_sd 均须严格大于 0），读到的是 {float(v)!r}",
                     INPUTS.replace("sd: 0.4}\n  - name: bg.preg", f"sd: {v}}}\n  - name: bg.preg"))
        self.has("prior.years_ago.log_sd: log_sd 要 > 0（约定 7.1：全库所有连续先验分布的 sd / log_sd 均须严格大于 0），读到的是 0.0", INPUTS.replace("log_sd: 0.8}", "log_sd: 0.0}"))

    def test_names(self):
        self.has("背景输入的名字 bg.Smoke 不合约定 0.2", INPUTS.replace("name: bg.smoke", "name: bg.Smoke"))
        self.has("bg.age_years 是程序自带的只读时钟", INPUTS.replace("name: bg.old_mi", "name: bg.age_years"))
        self.has("background_inputs[5].name: 名字 bg.smoke 重复（另一处在 model/background_mechanisms/00_inputs.yaml:4）",
                 INPUTS.replace("name: bg.allergen", "name: bg.smoke"))
        m = model().cell("bg.taken", scale="signed", category="balance", mean=0.0)
        m.files["background_mechanisms/00_inputs.yaml"] = m.files["background_mechanisms/00_inputs.yaml"].replace(
            "name: bg.preg", "name: bg.taken")
        problems, _ = texts(m)
        self.assertTrue(any("名字 bg.taken 重复（另一处在 model/patient_schema/cells.yaml:9）" in p for p in problems),
                        problems)
        self.has("events[1].trigger: 名字 bg.allergen 不存在", INPUTS.replace("name: bg.allergen", "name: bg.allergy"))

    def test_baseline_shifts(self):
        self.has("scale_exp 是给 linear 格的（约定 6.3 第 1 条：log / log_capacity / signed 格用 add），d.cap 是 log_capacity",
                 blocks=BLOCKS.replace("{target: d.cap, source: bg.sex_female, op: add",
                                       "{target: d.cap, source: bg.sex_female, op: scale_exp"))
        self.has("baseline_shifts[0].op: 要写 add / scale_exp 之一", blocks=BLOCKS.replace("op: scale_exp", "op: multiply"))
        self.has("d.germ 是 absent_by_default 的 log 格，20 岁时不在",
                 blocks=BLOCKS.replace("{target: d.cap, source: bg.sex_female, op: add",
                                       "{target: d.germ, source: bg.sex_female, op: add"))
        self.has("baseline_shifts[0].source: d.s 是格", blocks=BLOCKS.replace("source: bg.sex_female, op: scale_exp",
                                                                              "source: d.s, op: scale_exp"))

    def test_events(self):
        self.has("bg.smoke 是 time_course；events 只由 past_event / recent_exposure 触发",
                 blocks=BLOCKS.replace("trigger: bg.allergen", "trigger: bg.smoke"))
        for target in ("d.cap", "d.germ"):   # 7.2: add / subtract on log_capacity and on log cells (there or not: runtime)
            problems, _ = texts(model(blocks=BLOCKS.replace("{var: d.load, op: add", "{var: %s, op: add" % target)))
            self.assertFalse(any("op" in p and target in p for p in problems), problems)
        self.has("seed_log 只用于 scale: log 的格（约定 7.2）", blocks=BLOCKS.replace("{var: d.germ, op: seed_log",
                                                                                  "{var: d.load, op: seed_log"))
        self.has("approach_one 专用于 0 到 1 的比例 / 占有率格", blocks=BLOCKS.replace("{var: d.scar, op: approach_one",
                                                                                   "{var: d.hb, op: approach_one"))
        self.has("scale_exp 只用于 linear 的不为负或 0 到 1 格", blocks=BLOCKS.replace("{var: d.hb, op: subtract",
                                                                                  "{var: d.s, op: scale_exp"))
        self.has("approach_one 要 Δ ≥ 0（约定 7.2）", blocks=BLOCKS.replace("op: approach_one, value: 0.2",
                                                                          "op: approach_one, value: -0.2"))
        bare = BLOCKS.replace(", scale_with_intensity: none", "")   # 7.2: none or not written
        problems, _ = texts(model(blocks=bare))
        self.assertEqual(problems, [])
        self.has("approach_one 要 Δ ≥ 0（约定 7.2），value -0.2 配 scale_with_intensity: none", blocks=bare.replace(
            "op: approach_one, value: 0.2, scale_with_intensity: exp, intensity_scale: 0.4", "op: approach_one, value: -0.2"))
        self.has("events[0].actions: 要写成非空列表", blocks=BLOCKS.replace(
            "  - trigger: bg.old_mi\n    actions:\n      - {var: d.scar, op: approach_one, value: 0.2, "
            "scale_with_intensity: exp, intensity_scale: 0.4}\n      - {var: d.hb, op: subtract, value: 0.5, "
            "scale_with_intensity: none}\n", "  - {trigger: bg.old_mi, actions: []}\n"))

    def test_written_list_counts_shifts_and_events(self):
        self.has("列了 d.scar，本文件却没有通路写它", blocks=BLOCKS.replace(
            "{var: d.scar, op: approach_one, value: 0.2, scale_with_intensity: exp, intensity_scale: 0.4}",
            "{var: d.load, op: add, value: 0.2, scale_with_intensity: exp}"))
        self.has("写到了 d.hb，它不在本文件的 variables_written 里", blocks=BLOCKS.replace("[d.hb, ", "["))
        self.has("有 baseline_shifts 却缺 variables_written（约定 6.3）",
                 blocks="baseline_shifts:\n  - {target: d.hb, source: bg.sex_female, op: scale_exp, weight: -0.1}\n")

    def test_blocks_belong_in_the_background_directory(self):
        m = model()
        m.files["mechanisms/x.yaml"] = ("module_id: x\nvariables_written: [d.s]\n"
                                        "baseline_shifts: [{target: d.s, source: bg.sex_female, op: add, weight: 1.0}]\n")
        problems, _ = texts(m)
        self.assertIn("model/mechanisms/x.yaml:3: baseline_shifts: baseline_shifts 要写在 background_mechanisms/ 里"
                      "（约定 6.1、6.3）", problems)


if __name__ == "__main__":
    unittest.main()
