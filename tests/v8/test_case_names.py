"""The three name tables a case is read against (写法约定 t5d §6.1, §8, §9): read from the model files, the same on
a second read, and nothing in them that the files do not say."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from test_background_schema import INPUTS
from test_observe import GOOD
from test_treatment_schema import model as tx_model
from v8 import case_names


def model(observations: str = GOOD):
    """Observations (test_observe), treatments (test_treatment_schema) and background inputs
    (test_background_schema) in one directory; fixtures only, no medical content."""
    m = tx_model()
    m.cell("a.x", mean=1.0).cell("a.b", scale="log", category="load", absent=True)
    m.mech("  - {target: a.x, role: clearance, source: a.x, kernel: linear, weight: 1.0}\n"
           "  - {target: a.b, role: clearance, weight: 1.0}\n", ["a.x", "a.b"], file="mechanisms/o.yaml")
    m.files["observations/o.yaml"] = observations
    m.bg(INPUTS)
    return m


def names(observations: str = GOOD) -> case_names.Names:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        model(observations).write(root)
        return case_names.load(root)


class Tables(unittest.TestCase):
    def test_read_twice_the_same(self):
        a, b = names(), names()
        self.assertEqual(a.problems, [])
        self.assertEqual(a.tables, b.tables)
        self.assertEqual(case_names.render(a.tables), case_names.render(b.tables))

    def test_rows_are_the_files(self):
        t = names().tables
        self.assertEqual([r.id for r in t.observations], ["crea", "load", "culture", "dipstick"])   # the file's order
        crea = t.observations[0]
        self.assertEqual((crea.name_ja, crea.name_en, crea.kind, crea.unit, crea.other_units),
                         ("血清クレアチニン", "Serum creatinine", "continuous", "mg/dL", ("umol/L",)))
        self.assertEqual(t.observations[3].levels, ("negative", "trace", "1+"))
        self.assertEqual({r.name: r.numbers for r in t.background},
                         {"bg.allergen": ("hours_before_presentation",), "bg.ckd": ("duration_years",),
                          "bg.old_mi": ("years_ago",), "bg.preg": ("duration_h",), "bg.sex_female": (),
                          "bg.smoke": ("segments", "pack_years", "start_age_years", "currently_active",
                                       "quit_duration_years")})     # t6d 6.4 第 2 条
        self.assertIn("pack_years：一个数", case_names.render(t)["背景表.md"])
        self.assertEqual([(r.id, r.mode, r.dose_unit) for r in t.treatments],
                         [("drug_a", "continuous", "mg"), ("proc_b", "pulse_and_hold", None),
                          ("proc_c", "continuous", None)])

    def test_a_renamed_entry_shows_as_renamed(self):
        t = names(GOOD.replace("observation_id: crea", "observation_id: crea2")).tables
        self.assertIn("crea2", [r.id for r in t.observations])
        self.assertIn("`crea2`", case_names.render(t)["检查表.md"])

    def test_render_lists_every_row(self):
        t = names().tables
        files = case_names.render(t)
        self.assertEqual(sorted(files), sorted(["检查表.md", "背景表.md", "治疗表.md"]))
        for r in t.observations:
            self.assertIn(f"`{r.id}` ｜ {r.name_ja} ｜ {r.name_en}", files["检查表.md"])
        for r in t.background:
            self.assertIn(f"`{r.name}` ｜ {r.name_ja}", files["背景表.md"])
        for r in t.treatments:
            self.assertIn(f"`{r.id}` ｜ {r.name_ja}", files["治疗表.md"])
        self.assertIn('["negative", "trace", "1+"]', files["检查表.md"])


if __name__ == "__main__":
    unittest.main()
