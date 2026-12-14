"""v8 name table: duplicates name both places, unknown names get a hint only, numbering by name."""
from __future__ import annotations

import unittest

from v8.names import NameTable, Place


def table(rows):
    t = NameTable()
    for kind, name, file, line in rows:
        t.add(kind, name, Place(file, line, f"variables[{line}].name"))
    return t


class Names(unittest.TestCase):
    def test_duplicate_reports_both_places(self):
        t = table([("variable", "a.x", "m/2.yaml", 9), ("variable", "a.x", "m/1.yaml", 4),
                   ("axis", "a.x", "m/3.yaml", 1)])
        self.assertEqual([p.text() for p in t.problems()], [
            "m/2.yaml:9: variables[9].name: 名字 a.x 重复（另一处在 m/1.yaml:4）",
            "m/3.yaml:1: variables[1].name: 名字 a.x 重复（另一处在 m/1.yaml:4，那里是格、这里是体质主轴）",
        ])

    def test_unknown_reference_hint_only(self):
        t = table([("variable", "renal.effective_gfr_ml_min", "m/a.yaml", 1),
                   ("variable", "chem.serum_creatinine_mg_dl", "m/a.yaml", 2)])
        place = Place("m/b.yaml", 47, "fluxes[3].gates[1].var")
        entry, problem = t.resolve("renal.efective_gfr", place, ["variable"])
        self.assertIsNone(entry)
        self.assertEqual(problem.text(), "m/b.yaml:47: fluxes[3].gates[1].var: "
                                         "名字 renal.efective_gfr 不存在（最像：renal.effective_gfr_ml_min）")
        _, problem = t.resolve("zzz", place, ["variable"])
        self.assertEqual(problem.message, "名字 zzz 不存在")
        self.assertEqual(t.names(), ["chem.serum_creatinine_mg_dl", "renal.effective_gfr_ml_min"])

    def test_wrong_kind_and_not_text(self):
        t = table([("axis", "ax_size", "m/p.yaml", 3)])
        place = Place("m/q.yaml", 5, "x")
        self.assertIn("是体质主轴（m/p.yaml:3），这里要的是格", t.resolve("ax_size", place, ["variable"])[1].message)
        self.assertEqual(t.resolve("ax_size", place, ["axis"])[0].place.line, 3)
        self.assertIn("读到的是 0.001", t.resolve(0.001, place, ["variable"])[1].message)
        t.add("variable", False, place)
        t.add("variable", "", place)
        self.assertEqual([p.message for p in t.problems()], ["名字要是文字，读到的是 False", "名字是空的"])

    def test_numbering_by_name_not_by_file_order(self):
        rows = [("variable", "b.y", "m/1.yaml", 1), ("variable", "a.z", "m/2.yaml", 1),
                ("axis", "ax_b", "m/1.yaml", 2), ("variable", "a.a", "m/3.yaml", 1), ("axis", "ax_a", "m/9.yaml", 1)]
        first = table(rows)
        second = table(list(reversed(rows)))
        for t in (first, second):
            self.assertEqual(t.index("variable"), {"a.a": 0, "a.z": 1, "b.y": 2})
            self.assertEqual(t.index("axis"), {"ax_a": 0, "ax_b": 1})
            self.assertEqual(t.index("disease"), {})

    def test_unknown_kind_is_a_program_error(self):
        with self.assertRaises(ValueError):
            NameTable().add("organ", "x", Place("f", 1, ""))


if __name__ == "__main__":
    unittest.main()
