"""v8 people drawn from the population start: reproducible, exactly the written formula."""
from __future__ import annotations

import math
import unittest

import numpy as np

from v8.population import chance_outside, draw, outside, physical
from v8.report_schema import check_report, name_report, people_report

from test_schema import POP_HEAD, cell, pop, run

FILES = {
    "patient_schema/a.yaml": "variables:\n" + cell("d.a") + cell("d.b", scale="log", category="load")
    + cell("d.c", category="fraction") + cell("d.z", absent_by_default="true"),
}


def schema():
    files = dict(FILES)
    files["patient_schema/p.yaml"] = (POP_HEAD + pop("d.a", mean="2", sd="0.5", loadings="{ax_a: 1.5}")
                                      + pop("d.b", mean="-1", sd="0")
                                      + pop("d.c", distribution="logit_normal", mean="0", sd="1", loadings="{ax_a: -1}"))
    tree, s = run(files)
    assert not tree.problems and not s.problems, [p.text() for p in tree.problems + s.problems]
    return tree, s


class Draw(unittest.TestCase):
    def test_same_seed_same_people(self):
        _, s = schema()
        a, b = draw(s, 8, 0), draw(s, 8, 0)
        self.assertEqual(a.stored.tobytes(), b.stored.tobytes())
        self.assertEqual(people_report(s, a, "t"), people_report(s, b, "t"))
        self.assertNotEqual(draw(s, 8, 1).stored.tobytes(), a.stored.tobytes())
        self.assertEqual((a.axes, a.cells), (("ax_a",), ("d.a", "d.b", "d.c")))

    def test_exactly_the_written_formula(self):
        _, s = schema()
        people = draw(s, 5, 7)
        rng = np.random.default_rng(7)
        z = rng.standard_normal((5, 1))
        own = rng.standard_normal((5, 3))
        np.testing.assert_array_equal(people.z, z)
        np.testing.assert_allclose(people.stored[:, 0], 2 + 1.5 * z[:, 0] + 0.5 * own[:, 0], rtol=0, atol=1e-15)
        np.testing.assert_array_equal(people.stored[:, 1], np.full(5, -1.0))
        np.testing.assert_allclose(people.stored[:, 2], 1 / (1 + np.exp(-(-z[:, 0] + own[:, 2]))), rtol=0, atol=1e-15)
        self.assertTrue(((people.stored[:, 2] > 0) & (people.stored[:, 2] < 1)).all())

    def test_units_and_domain(self):
        self.assertEqual(physical("log", -1.0), math.exp(-1.0))
        self.assertEqual(physical("log_capacity", 0.0), 1.0)
        self.assertEqual(physical("linear", -3.0), -3.0)
        self.assertTrue(outside("nonneg", "linear", -1e-9))
        self.assertFalse(outside("nonneg", "log", -5.0))
        self.assertTrue(outside("unit", "signed", 1.01))
        self.assertFalse(outside("free", "linear", -9.0))

    def test_chance_outside_is_exact(self):
        _, s = schema()
        self.assertAlmostEqual(chance_outside(s, "d.a"), 0.5 * math.erfc(2 / (math.sqrt(0.25 + 2.25) * math.sqrt(2))))
        self.assertIsNone(chance_outside(s, "d.b"))   # log scale: stored value is unconstrained
        self.assertIsNone(chance_outside(s, "d.c"))   # logit_normal stays inside (0, 1)

    def test_reports_name_things_in_gemini_terms(self):
        tree, s = schema()
        people = draw(s, 3, 0)
        text = people_report(s, people, "t")
        self.assertIn("随机种子 0", text)
        self.assertIn("d.z（ジャ，linear）", text)
        names = name_report(s, "t")
        self.assertIn("格 4 个（其中 absent_by_default: true 的 1 个）；体质主轴 1 条；人群起点写了 3 格", names)
        self.assertIn("没有问题。", check_report(tree, s, "t"))


if __name__ == "__main__":
    unittest.main()
