"""v8 cell and population-start checks (写法约定 定稿 §0.2–0.4, §1, §5): one test per kind of problem."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from v8 import schema
from v8.schema import check_tree
from v8.yaml_load import load_tree

POP_HEAD = "population:\n  reference_age_years: 20.0\n  axes:\n    - {axis_id: ax_a, name_ja: 軸A, name_en: Axis A}\n  variables:\n"


def cell(name="d.x", **kw):
    fields = {"name": name, "name_ja": "ジャ", "name_en": "En", "unit": "mg/dL", "scale": "linear",
              "category": "concentration"}
    fields.update(kw)
    body = ", ".join(f"{k}: {v}" for k, v in fields.items() if v is not None)
    return "  - {" + body + "}\n"


def pop(name="d.x", **kw):
    fields = {"name": name, "mean": "1.0", "sd": "0.1"}
    fields.update(kw)
    body = ", ".join(f"{k}: {v}" for k, v in fields.items() if v is not None)
    return "    - {" + body + "}\n"


def run(files: dict[str, str]):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_bytes(text.encode("utf-8"))
        tree = load_tree(root)
        return tree, check_tree(tree)


def one(cells: str, pops: str, extra: dict | None = None):
    files = {"patient_schema/a.yaml": "variables:\n" + cells,
             "patient_schema/p.yaml": POP_HEAD + (pops or "    []\n")}
    files.update(extra or {})
    tree, s = run(files)
    return s, [p.text() for p in tree.problems + s.problems]


class Clean(unittest.TestCase):
    def test_clean_files_have_no_problem_and_keep_values(self):
        s, problems = one(cell() + cell("d.y", scale="log", category="load"),
                          pop(loadings="{ax_a: -2}") + pop("d.y", mean="-3", sd="0"))
        self.assertEqual(problems, [])
        self.assertEqual(s.pop["d.y"].mean, -3)
        self.assertIsInstance(s.pop["d.y"].mean, int)
        self.assertEqual(s.pop["d.x"].loadings, (("ax_a", -2),))
        self.assertEqual((s.pop["d.x"].distribution, s.pop["d.x"].distribution_written), ("normal", False))
        self.assertEqual(s.reference_ages[0][0], 20.0)


class Checks(unittest.TestCase):
    def assertProblem(self, problems, *parts):
        hits = [p for p in problems if all(part in p for part in parts)]
        self.assertTrue(hits, f"{parts} not in {problems}")


class CellProblems(Checks):
    def test_missing_required_fields(self):
        for key in ("name_ja", "name_en", "unit", "scale", "category"):
            _, problems = one(cell(**{key: None}), pop())
            self.assertProblem(problems, "a.yaml:2: variables[0]: 缺 " + key)

    def test_unknown_field_is_reported_with_hint(self):
        _, problems = one(cell(categroy="mass", category=None), pop())
        self.assertProblem(problems, "variables[0].categroy: 认不出的字段 'categroy'（最像：category）")
        self.assertProblem(problems, "variables[0]: 缺 category")

    def test_scale_and_category_outside_the_lists(self):
        _, problems = one(cell(scale="lin", category="fractoin"), pop())
        self.assertProblem(problems, "variables[0].scale: 不在约定 1.1 尺度的名单里：'lin'（最像：linear）")
        self.assertProblem(problems, "variables[0].category: 不在约定 1.2 类别的名单里：'fractoin'（最像：fraction）")

    def test_text_fields_must_be_text(self):
        _, problems = one(cell(unit="1", name_en="''"), pop())
        self.assertProblem(problems, "variables[0].unit: 要写文字，读到的是数 1")
        self.assertProblem(problems, "variables[0].name_en: 要写文字，读到的是空文字")

    def test_name_rules_of_0_2(self):
        for bad in ("D.x", "dx", "d.x-y"):
            _, problems = one(cell(bad), pop(bad))
            self.assertProblem(problems, f"variables[0].name: 名字 {bad} 不合约定 0.2")
        _, problems = one(cell(), pop(), {"patient_schema/q.yaml":
                                          "population:\n  reference_age_years: 20\n  axes:\n    - {axis_id: Ax, name_ja: j, name_en: e}\n"})
        self.assertProblem(problems, "axes[0].axis_id: 名字 Ax 不合约定 0.2")

    def test_absent_flag_must_be_true_or_false(self):
        _, problems = one(cell(absent_by_default="yes"), pop())
        self.assertProblem(problems, "variables[0].absent_by_default: 要写 true 或 false，读到的是文字 'yes'")
        _, problems = one(cell(absent_by_default="yes"), "")
        self.assertFalse([p for p in problems if "人群起点里却没有它" in p])

    def test_absent_only_for_linear_and_log(self):
        _, problems = one(cell(scale="log_capacity", category="capacity", absent_by_default="true"), "")
        self.assertProblem(problems, "约定 1.3 只定义了 linear 和 log 两种尺度的 absent_by_default，这一格是 log_capacity")

    def test_extinction_only_for_absent_log(self):
        _, problems = one(cell(extinction_log="-2", absent_by_default="true"), "")
        self.assertProblem(problems, "variables[0].extinction_log: extinction_log 只对 scale: log 且 absent_by_default: true")
        _, problems = one(cell(scale="log", category="load", absent_by_default="true", extinction_log="1/24"), "")
        self.assertProblem(problems, "variables[0].extinction_log: 要一个数，读到的是文字 '1/24'")
        _, problems = one(cell(scale="log", category="load", absent_by_default="true", extinction_log="-2"), "")
        self.assertEqual(problems, [])

    def test_scale_that_cannot_hold_the_category_domain(self):
        _, problems = one(cell(scale="signed", category="mass"), pop())
        self.assertProblem(problems, "scale signed 是可正可负的双向量（约定 1.1），category 却是不为负")
        _, problems = one(cell(scale="log", category="fraction"), pop())
        self.assertProblem(problems, "scale log 的物理值 e^u 没有上限（约定 1.1），category 却是 0 到 1")
        _, problems = one(cell(scale="linear", category="temperature"), pop())
        self.assertEqual(problems, [])

    def test_duplicate_cell_name_across_files(self):
        _, problems = one(cell(), pop(), {"patient_schema/b.yaml": "variables:\n" + cell()})
        self.assertProblem(problems, "b.yaml:2: variables[0]: 名字 d.x 重复（另一处在 model/patient_schema/a.yaml:2）")

    def test_unknown_top_level_key_and_later_batches(self):
        tree, s = run({"patient_schema/a.yaml": "variables:\n" + cell() + "fluxes: []\n",
                       "patient_schema/p.yaml": POP_HEAD + pop(),
                       "mechanisms/m.yaml": "module_id: m\nfluxes: []\n"})
        problems = [p.text() for p in s.problems]
        self.assertIn("model/patient_schema/a.yaml:3: fluxes: 认不出的字段 'fluxes'", problems)
        self.assertEqual(s.not_checked, ["model/mechanisms/m.yaml: module_id, fluxes"])

    def test_cells_in_other_directories_are_cells(self):
        s, problems = one(cell(), pop(), {"treatments/t.yaml": "treatments: []\nvariables:\n"
                                          + cell("rx.t", category="occupancy", absent_by_default="true")})
        self.assertEqual(problems, [])
        self.assertIn("rx.t", s.cells)


class PopulationProblems(Checks):
    def test_numbers_must_be_finite_numbers(self):
        cases = {"'0.2 前後'": "要一个数，读到的是文字 '0.2 前後'", "true": "要一个数，读到的是真假值 True",
                 ".inf": "要一个有限的数，读到的是 inf", "~": "要一个数，读到的是空的", "[1]": "要一个数，读到的是一个列表"}
        for raw, words in cases.items():
            _, problems = one(cell(), pop(mean=raw))
            self.assertProblem(problems, "p.yaml:6: population.variables[0].mean: " + words)

    def test_population_sd_zero_taken_negative_refused(self):
        """写法约定 t6c 第 5 节第 4 条 (q5 answer 1): the population start's own residual sd >= 0.0, 0.0 taken."""
        self.assertEqual(one(cell(), pop(sd="0.0"))[1], [])
        self.assertProblem(one(cell(), pop(sd="-0.1"))[1], "population.variables[0].sd: sd 是标准差，不能为负，读到的是 -0.1")

    def test_missing_mean_or_sd(self):
        _, problems = one(cell(), pop(sd=None))
        self.assertProblem(problems, "population.variables[0]: 缺 sd")

    def test_negative_sd(self):
        _, problems = one(cell(), pop(sd="-0.1"))
        self.assertProblem(problems, "population.variables[0].sd: sd 是标准差，不能为负，读到的是 -0.1")

    def test_unknown_cell_and_unknown_axis(self):
        _, problems = one(cell(), pop("d.y") + pop(loadings="{ax_b: 1, ax_a: x}"))
        self.assertProblem(problems, "population.variables[0].name: 名字 d.y 不存在（最像：d.x）")
        self.assertProblem(problems, "population.variables[1].loadings.ax_b: 名字 ax_b 不存在（最像：ax_a）")
        self.assertProblem(problems, "population.variables[1].loadings.ax_a: 要一个数，读到的是文字 'x'")
        _, problems = one(cell(), pop(loadings="[1, 2]"))
        self.assertProblem(problems, "loadings: 要写成「主轴: 数」的映射，读到的是一个列表")

    def test_axis_name_where_cell_belongs(self):
        _, problems = one(cell(), pop() + pop("ax_a"))
        self.assertProblem(problems, "population.variables[1].name: 名字 ax_a 是体质主轴")

    def test_absent_cell_listed_and_present_cell_missing(self):
        s, problems = one(cell(absent_by_default="true") + cell("d.y"), pop())
        self.assertProblem(problems, "population.variables[0].name: d.x 标了 absent_by_default: true，约定 5 第 4 条")
        self.assertProblem(problems, "a.yaml:3: variables[1]: d.y 没有标 absent_by_default: true，人群起点里却没有它")
        self.assertNotIn("d.x", s.pop)

    def test_entry_written_twice(self):
        _, problems = one(cell(), pop() + pop())
        self.assertProblem(problems, "population.variables[1].name: 这一格在人群起点里写了两次（另一处在 model/patient_schema/p.yaml:6）")

    def test_distribution_rules(self):
        _, problems = one(cell(), pop(distribution="logit_normal"))
        self.assertProblem(problems, "distribution: logit_normal 是给 0 到 1 的比例格用的")
        _, problems = one(cell(), pop(distribution="lognormal"))
        self.assertProblem(problems, "distribution: 不在约定 5 分布的名单里：'lognormal'（最像：logit_normal）")
        _, problems = one(cell(category="fraction"), pop(distribution="logit_normal", mean="3"))
        self.assertEqual(problems, [])

    def test_mean_outside_domain(self):
        _, problems = one(cell(), pop(mean="-1"))
        self.assertProblem(problems, "mean: mean -1 在这一格的定义域（不为负）之外")
        _, problems = one(cell(category="fraction"), pop(mean="1.5"))
        self.assertProblem(problems, "mean: mean 1.5 在这一格的定义域（0 到 1）之外")
        _, problems = one(cell(scale="log", category="load"), pop(mean="-40"))
        self.assertEqual(problems, [])

    def test_reference_age(self):
        _, problems = one(cell(), pop(), {"patient_schema/q.yaml": "population:\n  reference_age_years: 30\n"})
        self.assertProblem(problems, "reference_age_years: 各处的 reference_age_years 不一样：20.0, 30")
        tree, s = run({"patient_schema/a.yaml": "variables:\n" + cell()})
        self.assertIn("(全部文件): 没有找到 population（约定 5），也就没有人群起点", [p.text() for p in s.problems])
        # Found on Gemini's first pass: the age is written once, other files carry population blocks
        # with only variables.  The convention does not ask every block for the age.
        s2, problems = one(cell(), "    []\n", {"patient_schema/q.yaml": "population:\n  variables:\n" + pop()})
        self.assertEqual(problems, [])
        self.assertIn("d.x", s2.pop)
        tree, s3 = run({"patient_schema/a.yaml": "variables:\n" + cell() + "population:\n  variables:\n" + pop()})
        self.assertIn("population 写了，但 patient_schema/ 的文件里都没有 reference_age_years（约定 5 第 2 条",
                      " ".join(p.text() for p in s3.problems))
        # 约定 5 第 2 条 (t3): the one required age is counted over patient_schema/ files only.
        _, s4 = run({"patient_schema/a.yaml": "variables:\n" + cell() + "population:\n  variables:\n" + pop(),
                     "background_mechanisms/b.yaml": "population:\n  reference_age_years: 20.0\n"})
        text = " ".join(p.text() for p in s4.problems)
        self.assertIn("patient_schema/ 的文件里都没有 reference_age_years", text)
        self.assertIn("写在别处的：model/background_mechanisms/b.yaml:2", text)

    def test_module_id_and_layer_only_document(self):
        # 约定 1 注 (t3): module_id and layer are recognised, not checked for meaning.
        s, problems = one(cell(layer="Q9") + cell("d.y", layer="[1, 2]"), pop() + pop("d.y"),
                          {"patient_schema/m.yaml": "module_id: [not, text]\nvariables: []\n"})
        self.assertEqual(problems, [])
        _, problems = one(cell(scale="log", category="load", absent_by_default="true"), "    []\n")
        self.assertEqual(problems, [])      # 1.3 (t3): extinction_log is optional

    def test_all_problems_collected_at_once(self):
        _, problems = one(cell(unit="1", scale="lin") + cell("d.y", wieght="3"), pop(mean="x") + pop("d.z"))
        self.assertGreaterEqual(len(problems), 6)


class DomainTable(unittest.TestCase):
    """约定 1.2, entry by entry (an independent copy of the convention's table)."""

    TABLE = {
        "mass": "nonneg", "volume": "nonneg", "concentration": "nonneg", "count": "nonneg", "flow": "nonneg",
        "pressure_abs": "nonneg", "resistance": "nonneg", "area": "nonneg", "load": "nonneg", "rate": "nonneg",
        "time_constant": "nonneg",
        "fraction": "unit", "occupancy": "unit", "probability": "unit",
        "capacity": "free", "gain": "free", "pressure_rel": "free", "temperature": "free", "ph": "free",
        "balance": "free", "score": "free",
    }

    def test_every_category(self):
        self.assertEqual(set(schema.CATEGORY_DOMAIN), set(self.TABLE))
        for category, domain in self.TABLE.items():
            with self.subTest(category=category):
                self.assertEqual(schema.CATEGORY_DOMAIN[category], domain)
                s, _ = one(cell(category=category), pop(mean="0.5"))
                self.assertEqual(s.cells["d.x"].domain, domain)

    def test_scales(self):
        self.assertEqual(schema.SCALES, ("linear", "log", "log_capacity", "signed"))


if __name__ == "__main__":
    unittest.main()
