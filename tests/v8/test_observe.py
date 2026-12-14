"""Reading and checking observations/ (写法约定 t5c §9): each kind read into an object, every check reports by
file:line and name, unknown fields and names get the closest name."""
from __future__ import annotations

import unittest

from _model import Model, problems
from v8 import observe

GOOD = """\
module_id: obs
observations:
  - observation_id: crea
    name_ja: 血清クレアチニン
    name_en: Serum creatinine
    kind: continuous
    reads: a.x
    unit: mg/dL
    alt_units:
      umol/L: {scale: 0.01131}
    noise: {family: student_t, df: 7.0, on: log, scale: 0.05}
    detection_limit: {lower: 0.1}
    resolution: 0.01
    delay_h: 0.0
  - observation_id: load
    name_ja: 負荷
    name_en: Load
    kind: continuous
    expr: "exp(a.b) * 100"
    unit: "%"
    noise: {family: normal, on: linear, scale: 2.0, scale_rel: 0.1}
  - observation_id: culture
    name_ja: 培養陽性
    name_en: Culture positivity
    kind: binary
    probability:
      link: logistic
      p_min: 0.01
      p_max: 0.9
      intercept: -3.0
      terms:
        - vars:
            - {var: a.b, transform: exp, weight: 2.0}
            - {var: a.x, weight: 1.0}
          transform: ln
          offset: 1.0
          weight: 1.5
          gates:
            - {var: a.x, transform: inv_hill, K: 2.0, n: 1.0}
        - {var: a.x, kernel: hill, K: 1.0, n: 2.0, weight: 0.5}
  - observation_id: dipstick
    name_ja: 尿蛋白（定性）
    name_en: Urine protein (dipstick)
    kind: ordinal
    levels: ["negative", "trace", "1+"]
    latent_score:
      intercept: 0.0
      terms:
        - {var: a.x, kernel: linear, weight: 2.0}
    cutpoints: [-1.0, 1.0]
"""


def model(text: str = GOOD) -> Model:
    m = Model().cell("a.x", mean=1.0).cell("a.b", scale="log", category="load", absent=True)
    m.mech("  - {target: a.x, role: clearance, source: a.x, kernel: linear, weight: 1.0}\n"
           "  - {target: a.b, role: clearance, weight: 1.0}\n", ["a.x", "a.b"])
    m.files["observations/o.yaml"] = text
    return m


def checked(text: str = GOOD):
    loaded = model(text).load()
    return loaded, observe.check_observations(loaded.tree, loaded.schema, loaded.fluxes)


def one(body: str) -> str:
    return "module_id: obs\nobservations:\n" + body


CONT = ("  - observation_id: c\n    name_ja: 量\n    name_en: Q\n    kind: continuous\n    unit: u\n")


class Reads(unittest.TestCase):
    def test_each_kind_read_into_an_object(self):
        loaded, os_ = checked()
        self.assertEqual(problems(loaded), [])
        self.assertEqual(os_.problems, [])
        self.assertEqual(os_.order, ["crea", "load", "culture", "dipstick"])
        c = os_.entries["crea"]
        self.assertEqual((c.reads, c.unit, c.lower, c.upper, c.resolution, c.delay_h, c.alt_units),
                         ("a.x", "mg/dL", 0.1, None, 0.01, 0.0, (("umol/L", 0.01131, 0.0),)))
        self.assertEqual(c.noise, observe.Noise("student_t", 7.0, "log", 0.05, None))
        self.assertEqual(os_.entries["load"].tape.names, ("a.b",))
        self.assertEqual(os_.entries["load"].noise, observe.Noise("normal", None, "linear", 2.0, 0.1))
        b = os_.entries["culture"]
        self.assertEqual((b.p_min, b.p_max, b.intercept, len(b.terms)), (0.01, 0.9, -3.0, 2))
        self.assertEqual((b.terms[0].curve, b.terms[0].params[:2], b.terms[0].weight), ("ln", (1.0, 1.0), 1.5))
        self.assertEqual([p.name for p in b.terms[0].parts], ["a.b", "a.x"])
        self.assertEqual(b.terms[0].gates[0].curve, "inv_hill")
        self.assertEqual(b.terms[1].curve, "hill")
        self.assertEqual(b.names(), ("a.b", "a.x"))
        o = os_.entries["dipstick"]
        self.assertEqual((o.levels, o.cutpoints), (("negative", "trace", "1+"), (-1.0, 1.0)))

    def test_the_mechanism_check_no_longer_lists_observations_as_not_checked(self):
        loaded, _ = checked()
        self.assertFalse(any("observations/" in line for line in loaded.not_checked), loaded.not_checked)


class Checks(unittest.TestCase):
    def found(self, text: str) -> list[str]:
        _, os_ = checked(text)
        return [p.text() for p in os_.problems]

    def has(self, text: str, *pieces: str):
        got = self.found(text)
        for piece in pieces:
            self.assertTrue(any(piece in g for g in got), (piece, got))

    def test_reads_and_expr_exactly_one(self):
        self.has(one(CONT + "    reads: a.x\n    expr: \"a.x\"\n    noise: {family: normal, on: linear, scale: 1}\n"),
                 "o.yaml:3: observations[0]: reads 和 expr 要写且只写一个（约定 9）")
        self.has(one(CONT + "    noise: {family: normal, on: linear, scale: 1}\n"), "reads 和 expr 要写且只写一个")

    def test_unknown_names_and_fields_get_the_closest(self):
        self.has(one(CONT + "    reads: a.xx\n    noise: {family: normal, on: linear, scale: 1}\n"),
                 "o.yaml:8: observations[0].reads: 名字 a.xx 不存在（最像：a.x）")
        self.has(one(CONT + "    reads: a.x\n    noise: {family: normal, on: linear, scale: 1}\n    resolutoin: 0.1\n"),
                 "observations[0].resolutoin: 认不出的字段 'resolutoin'（最像：resolution）")
        self.has(one(CONT + "    expr: \"sqr(a.x)\"\n    noise: {family: normal, on: linear, scale: 1}\n"),
                 "函数 sqr 不在约定 4 的名单里", "（最像：sqrt）")
        self.has(one("  - {observation_id: c, name_ja: 量, name_en: Q, kind: binery}\n"),
                 "kind: 要写 continuous / binary / ordinal 之一，读到的是文字 'binery'（最像：binary）")

    def test_noise_fields_by_family(self):
        self.has(one(CONT + "    reads: a.x\n    noise: {family: student_t, on: log, scale: 1}\n"), "student_t 要写 df")
        self.has(one(CONT + "    reads: a.x\n    noise: {family: normal, df: 3, on: log, scale: 1}\n"),
                 "df 只在 family: student_t 时写")
        self.has(one(CONT + "    reads: a.x\n    noise: {family: normal, on: log, scale: 1, scale_rel: 0.1}\n"),
                 "scale_rel 只在 on: linear 时写")
        self.has(one(CONT + "    reads: a.x\n    noise: {family: normal, scale: 0}\n"),
                 "缺 on（约定 9 没给默认值）", "噪声的 scale 要 > 0")
        self.has(one(CONT + "    reads: a.x\n    noise: {family: cauchy, on: linear, scale: 1}\n"),
                 "要写 student_t / normal 之一")
        self.has(one(CONT + "    reads: a.x\n"), "observations[0]: 缺 noise")

    def test_limits_and_resolution(self):
        self.has(one(CONT + "    reads: a.x\n    noise: {family: normal, on: linear, scale: 1}\n"
                     "    detection_limit: {lower: 5, upper: 1, middle: 2}\n    resolution: 0\n"),
                 "lower 要小于 upper", "认不出的字段 'middle'", "resolution 要 > 0")
        self.has(one(CONT + "    reads: a.x\n    noise: {family: normal, on: log, scale: 1}\n"
                     "    detection_limit: {lower: 0.0}\n"), "on: log 的检查读数恒 > 0，检测限 lower = 0.0 不 > 0")

    def test_binary_fields(self):
        head = "  - observation_id: b\n    name_ja: 所見\n    name_en: F\n    kind: binary\n    probability:\n"
        self.has(one(head + "      link: probit\n      p_min: 0.5\n      p_max: 0.2\n      terms: []\n"),
                 "要写 logistic 之一", "要 0 ≤ p_min ≤ p_max ≤ 1", "probability: 缺 intercept")
        self.has(one(head + "      link: logistic\n      intercept: 0\n      terms:\n"
                     "        - {var: a.x, kernel: hill, transform: hill, K: 1, n: 1, weight: 1}\n"),
                 "kernel 和 transform 只能写一个")
        self.has(one(head + "      link: logistic\n      intercept: 0\n      terms:\n"
                     "        - {var: a.x, kernel: hill, K: 1, weight: 1}\n"
                     "        - {var: a.x, kernel: linear}\n        - {var: a.x, weight: 1}\n"),
                 "kernel: hill 要写 n", "terms[1]: 缺 weight", "terms[2]: 缺 kernel（或 transform）")

    def test_ordinal_fields(self):
        head = ("  - observation_id: o\n    name_ja: 所見\n    name_en: F\n    kind: ordinal\n"
                "    latent_score: {intercept: 0, terms: [{var: a.x, kernel: linear, weight: 1}]}\n")
        self.has(one(head + "    levels: [a, b, c]\n    cutpoints: [1.0, 0.0]\n"),
                 "observations[0].cutpoints: 检查 o 的 cutpoints 要严格递增（约定 9 细则 3），"
                 "第 0 个 1.0 之后的第 1 个是 0.0")
        self.has(one(head + "    levels: [a, b, c, d]\n    cutpoints: [0.0, 1.0, 1.0]\n"),
                 "第 1 个 1.0 之后的第 2 个是 1.0")
        self.has(one(head + "    levels: [a, b, c]\n    cutpoints: [1.0]\n"), "cutpoints 的个数要 = levels 的个数 − 1 = 2")
        self.has(one(head + "    levels: [a, a]\n    cutpoints: [1.0]\n"), "等级的名字有重复")
        self.has(one("  - observation_id: o\n    name_ja: 所見\n    name_en: F\n    kind: ordinal\n"),
                 "缺 levels", "缺 latent_score", "缺 cutpoints")

    def test_duplicate_ids_and_unknown_top_level_section(self):
        text = GOOD + "  - {observation_id: crea, name_ja: 量, name_en: Q, kind: binary, probability: " \
                      "{link: logistic, intercept: 0, terms: []}}\n"
        self.has(text, "observation_id crea 重名，第一次在 model/observations/o.yaml:3")
        loaded = model(GOOD + "fluxes: []\n").load()
        self.assertTrue(any("observations/ 的文件里认不出的顶层段 'fluxes'" in p for p in problems(loaded)))

    def test_alt_unit_offset_is_optional_scale_is_required(self):
        # 约定 9 细则 1: main = other * scale + offset; scale must be written, offset defaults to 0.0
        noise = "    reads: a.x\n    noise: {family: normal, on: linear, scale: 1}\n"
        _, os_ = checked(one(CONT + noise + "    alt_units:\n      degF: {scale: 0.5, offset: -17.0}\n"
                                            "      cK: {scale: 2.0}\n"))
        self.assertEqual(os_.problems, [])
        self.assertEqual(os_.entries["c"].alt_units, (("degF", 0.5, -17.0), ("cK", 2.0, 0.0)))
        self.has(one(CONT + noise + "    alt_units:\n      degF: {offset: -17.0}\n"),
                 "observations[0].alt_units.degF: 缺 scale")
        self.has(one(CONT + noise + "    alt_units:\n      degF: {scale: 0.5, offset: x}\n"),
                 "observations[0].alt_units.degF.offset: 要一个有限的数")
        self.has(one(CONT + noise + "    alt_units:\n      degF: {scale: 0.5, offst: 1}\n"),
                 "认不出的字段 'offst'（最像：offset）")
        for v in ("0.0", "-0.5"):   # t6 细则 1: scale > 0, <= 0 报错
            self.has(one(CONT + noise + f"    alt_units:\n      degF: {{scale: {v}, offset: -17.0}}\n"),
                     f"observations[0].alt_units.degF.scale: 换算的 scale 要 > 0，读到的是 {float(v)!r}"
                     "（约定 9 细则 1：写 <= 0 直接报错，防止 <x / >x 删失方向翻转）")

    def test_negative_delay_stops_by_name(self):
        # 约定 9 细则 5: delay_h >= 0, a negative one stops with an error
        self.has(one(CONT + "    reads: a.x\n    noise: {family: normal, on: linear, scale: 1}\n    delay_h: -2.0\n"),
                 "observations[0].delay_h: 检查 c 的 delay_h 要 ≥ 0，读到的是 -2.0（约定 9 细则 5）")
        _, os_ = checked(one(CONT + "    reads: a.x\n    noise: {family: normal, on: linear, scale: 1}\n"
                                    "    delay_h: 0.0\n"))
        self.assertEqual(os_.problems, [])

    def test_domain_warning_for_a_value_that_can_be_negative(self):
        m = model(one("  - observation_id: b\n    name_ja: 所見\n    name_en: F\n    kind: binary\n    probability:\n"
                      "      link: logistic\n      intercept: 0\n      terms:\n"
                      "        - {var: a.s, kernel: hill, K: 1, n: 1, weight: 1}\n"
                      "        - {vars: [{var: a.s, transform: exp}], kernel: hill, K: 1, n: 1, weight: 1}\n"))
        m.cell("a.s", scale="signed", category="balance", mean=0.0)
        m.mech("  - {target: a.x, role: clearance, source: a.x, kernel: linear, weight: 1.0}\n"
               "  - {target: a.b, role: clearance, weight: 1.0}\n"
               "  - {target: a.s, role: signed_rate, source: a.x, kernel: linear, weight: 0.0}\n", ["a.x", "a.b", "a.s"])
        loaded = m.load()
        os_ = observe.check_observations(loaded.tree, loaded.schema, loaded.fluxes)
        got = [p.text() for p in observe.warnings(os_, loaded.schema)]
        self.assertEqual(len(got), 1, got)
        self.assertIn("observations[0].probability.terms[0]: 按写法看可能出定义域：hill 直接读 a.s", got[0])


if __name__ == "__main__":
    unittest.main()
