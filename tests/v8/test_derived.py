"""Derived quantities (§4): fields, names, reading order, cycles named in full, values by hand."""
from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from _model import Model
from v8.derived import check_derived, dependency_order, evaluate_all
from v8.flux_schema import check_fluxes
from v8.schema import check_tree
from v8.yaml_load import load_tree

HEAD = "module_id: d\nderived:\n"


def entry(name: str, body: str) -> str:
    return f"  - name: {name}\n    name_ja: 量\n    name_en: Quantity\n    unit: u\n{body}"


def checked(derived_text: str, cells=(("a.x", "linear"), ("a.l", "log"))):
    m = Model()
    for name, scale in cells:
        m.cell(name, scale=scale, category="concentration")
    m.files["mechanisms/00_derived.yaml"] = HEAD + derived_text
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        m.write(root)
        tree = load_tree(root)
        s = check_tree(tree)
        fs = check_fluxes(tree, s)
        return check_derived(tree, s, fs)


def texts(ds) -> list[str]:
    return [p.text() for p in ds.problems]


class Values(unittest.TestCase):
    def test_reads_cells_and_other_derived_in_order(self):
        ds = checked(entry("b.sum", '    expr: "b.prod + a.x"\n')
                     + entry("b.prod", '    category: concentration\n    expr: "2 * exp(a.l) ^ 2"\n')
                     + entry("b.top", '    expr: "b.sum / b.prod"\n'))
        self.assertEqual(texts(ds), [])
        self.assertEqual(ds.order, ["b.prod", "b.sum", "b.top"])
        got = evaluate_all(ds, {"a.x": 3.0, "a.l": math.log(2.0)}.__getitem__)
        self.assertAlmostEqual(got["b.prod"], 8.0, places=14)
        self.assertAlmostEqual(got["b.sum"], 11.0, places=14)
        self.assertAlmostEqual(got["b.top"], 11.0 / 8.0, places=14)
        self.assertEqual(ds.entries["b.prod"].domain, "nonneg")
        self.assertIsNone(ds.entries["b.sum"].domain)

    def test_product_form(self):
        ds = checked(entry("b.spo2", "    category: fraction\n    product:\n"
                                     "      - {var: a.x, transform: hill, K: 2.0, n: 3.0}\n"
                                     "      - vars: [{var: a.l, transform: exp}, {var: a.x, weight: 0.5}]\n"
                                     "        transform: ratio_to_ref\n        ref: 4.0\n"))
        self.assertEqual(texts(ds), [])
        got = evaluate_all(ds, {"a.x": 2.0, "a.l": math.log(3.0)}.__getitem__)
        self.assertAlmostEqual(got["b.spo2"], 0.5 * (3.0 + 1.0) / 4.0, places=14)


class Fields(unittest.TestCase):
    def test_every_field_problem_is_named(self):
        ds = checked("  - name: b.one\n    name_en: One\n    exprr: \"1\"\n"
                     + entry("b.two", '    expr: "1"\n    product: [{var: a.x, transform: linear}]\n')
                     + entry("B.three", '    expr: "a.xx + 1"\n')
                     + entry("b.four", "    category: fractio\n    product:\n      - {var: a.x}\n")
                     + entry("a.x", '    expr: "2 **2"\n')
                     + entry("b.six", '    expr: 3\n'))
        f = "model/mechanisms/00_derived.yaml"
        self.assertEqual(sorted(texts(ds)), sorted([
            f"{f}:3: derived[0]: 缺 name_ja",
            f"{f}:3: derived[0]: 缺 unit",
            f"{f}:3: derived[0]: expr 和 product 要写且只写一个（约定 4）",
            f"{f}:5: derived[0].exprr: 认不出的字段 'exprr'（最像：expr）",
            f"{f}:6: derived[1]: expr 和 product 要写且只写一个（约定 4）",
            f"{f}:12: derived[2].name: 名字要写成「域.名字」，只用小写字母、数字、下划线、点（约定 0.2）：'B.three'",
            f"{f}:16: derived[2].expr: 名字 a.xx 不存在（最像：a.x）",
            f"{f}:21: derived[3].category: 不在约定 1.2 物理类别的名单里：'fractio'（最像：fraction）",
            f"{f}:23: derived[3].product[0]: 缺 transform",
            f"{f}:24: derived[4]: 名字 a.x 重复（另一处在 model/patient_schema/cells.yaml:3，那里是格、这里是代数量）",
            f"{f}:28: derived[4].expr: 式子读不了：第 3 个字符处写了 **；约定 4 的乘方写 ^",
            f"{f}:33: derived[5].expr: 要写成文字的式子，读到的是数 3",
        ]))


class Cycles(unittest.TestCase):
    def test_a_cycle_is_named_with_every_member_and_not_solved(self):
        ds = checked(entry("c.a", '    expr: "c.b + 1"\n') + entry("c.b", '    expr: "2 * c.c"\n')
                     + entry("c.c", '    expr: "c.a - a.x"\n') + entry("c.d", '    expr: "c.a"\n')
                     + entry("c.e", '    expr: "c.e * 0.5"\n') + entry("c.f", '    expr: "a.x"\n'))
        f = "model/mechanisms/00_derived.yaml"
        self.assertEqual(texts(ds), [
            f"{f}:3: derived[0]: 代数量成环（约定 4 要无环），环上的名字：c.a（{f}:3）、c.b（{f}:8）、c.c（{f}:13）。"
            f"c.a 读 c.b；c.b 读 c.c；c.c 读 c.a。程序不替它解环：要把其中至少一个改写成带时间常数的格",
            f"{f}:23: derived[4]: 代数量成环（约定 4 要无环），环上的名字：c.e（{f}:23）。"
            f"c.e 读 c.e。程序不替它解环：要把其中至少一个改写成带时间常数的格",
        ])
        self.assertEqual(ds.order, ["c.f"])          # c.d reads the cycle: not ordered, not called a cycle

    def test_order_is_by_name_among_ties_and_independent_of_input_order(self):
        deps = {"z": (), "m": ("z",), "a": ("m", "outside"), "b": ()}
        self.assertEqual(dependency_order(deps), (["b", "z", "m", "a"], []))
        self.assertEqual(dependency_order(dict(reversed(list(deps.items())))), (["b", "z", "m", "a"], []))
        _, cycles = dependency_order({"p": ("q",), "q": ("p",), "r": ("s",), "s": ("r", "p")})
        self.assertEqual(cycles, [["p", "q"], ["r", "s"]])


if __name__ == "__main__":
    unittest.main()
