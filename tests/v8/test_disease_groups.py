"""The optional post-hoc groups file (写法约定 t6b §7.4, disease_groups.read): absent = no word and no groups; present
= members checked against the loaded diseases by name, a disease in zero, one or several groups.  Toy files only
(test_disease's toy model; every name is toy_*)."""
from __future__ import annotations

import unittest

from test_disease import TOY_A, texts, with_files
from v8 import disease_groups as G

TOY_B = TOY_A.replace("disease_id: toy_a", "disease_id: toy_b").replace("玩具A", "玩具B").replace("Toy A", "Toy B")
TOY_C = TOY_A.replace("disease_id: toy_a", "disease_id: toy_c").replace("玩具A", "玩具C").replace("Toy A", "Toy C")

GOOD = """groups:
  - group_id: g_ab
    name_ja: 玩具組AB
    name_en: Toy group AB
    members:
      - toy_a
      - toy_b
  - group_id: g_b
    name_ja: 玩具組B
    name_en: Toy group B
    members: [toy_b]
"""


def read(groups: str | None):
    files = {"diseases__a_yaml": TOY_A, "diseases__b_yaml": TOY_B, "diseases__c_yaml": TOY_C}
    if groups is not None:
        files["disease_groups_yaml"] = groups
    dm = with_files(**files)
    return dm, G.read(dm.model.loaded.tree, dm.diseases)


class Groups(unittest.TestCase):
    def test_no_file_no_word_no_groups(self):
        dm, g = read(None)
        self.assertEqual((g.file, g.groups, g.problems, g.table()), (None, (), [], {}))
        self.assertEqual(texts(dm), [])

    def test_read_and_one_disease_in_several_groups_or_none(self):
        dm, g = read(GOOD)
        self.assertEqual(texts(dm), [])              # the model's own reading says nothing about the file
        self.assertEqual(g.problems, [])
        self.assertEqual(g.file, "model/disease_groups.yaml")
        self.assertEqual(g.table(), {"g_ab": ("toy_a", "toy_b"), "g_b": ("toy_b",)})   # toy_c in none, toy_b in two
        self.assertEqual([(x.name_ja, x.name_en, x.line) for x in g.groups],
                         [("玩具組AB", "Toy group AB", 2), ("玩具組B", "Toy group B", 8)])

    def test_a_member_not_loaded_stops_by_name(self):
        _, g = read(GOOD.replace("      - toy_b\n", "      - toy_bb\n"))
        self.assertEqual(g.groups, ())
        self.assertEqual([p.text() for p in g.problems],
                         ["model/disease_groups.yaml:7: groups[0].members[1]: 'toy_bb' 不是已加载的 disease_id"
                          "（最像：toy_b）（约定 7.4）"])

    def test_shape_fields_and_a_repeated_group_id_stop_by_name(self):
        _, g = read(GOOD.replace("group_id: g_b", "group_id: g_ab").replace("    name_en: Toy group B\n", "")
                    + "  - group_id: g_x\n    name_ja: x\n    name_en: x\n    members: toy_a\n    parent: g_ab\nextra: 1\n")
        self.assertEqual(g.groups, ())
        self.assertEqual([p.text() for p in g.problems], [
            "model/disease_groups.yaml:16: extra: 认不出的字段 'extra'（只认 groups）（约定 7.4）",
            "model/disease_groups.yaml:8: groups[1].name_en: 要写 name_en（一个名字），写的是 None（约定 7.4）",
            "model/disease_groups.yaml:8: groups[1].group_id: group_id 'g_ab' 写了两遍（第一次在第 2 行）：组靠它分开（约定 7.4）",
            "model/disease_groups.yaml:15: groups[2].parent: 认不出的字段 'parent'（能写：group_id, name_ja, name_en, members）（约定 7.4）",
            "model/disease_groups.yaml:14: groups[2].members: 要写 members（一串 disease_id），写的是 'toy_a'（约定 7.4）"])
        _, g = read("- toy_a\n")
        self.assertEqual([p.text() for p in g.problems],
                         ["model/disease_groups.yaml:1: groups: 文件要写成 groups: 下面一串组（约定 7.4）"])


if __name__ == "__main__":
    unittest.main()
