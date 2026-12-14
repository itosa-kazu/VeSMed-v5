"""v8 YAML loader: each known trap, C vs pure-Python equality, golden problem lines."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from v8.problems import Problem, render
from v8.yaml_load import (YMap, YSeq, c_parser_available, canonical_bytes, load_tree,
                          parse_bytes)

PARSERS = ("c", "python") if c_parser_available() else ("python",)


def read(text: str | bytes, parser: str = "python"):
    data = text.encode("utf-8") if isinstance(text, str) else text
    return parse_bytes(data, "m/t.yaml", parser)


class Traps(unittest.TestCase):
    def test_exponent_without_dot_is_a_number(self):
        for p in PARSERS:
            doc, problems = read("a: 1e-3\nb: 1.0e-3\nc: -2.5E+4\n", p)
            self.assertEqual(problems, [])
            self.assertEqual(doc, {"a": 0.001, "b": 0.001, "c": -25000.0})
            self.assertIsInstance(doc["a"], float)

    def test_integers_follow_yaml_1_2(self):
        doc, _ = read("a: 105\nb: -2\nc: 012\nd: 0o17\ne: 0x1F\nf: 1_000\ng: 1:30\n")
        self.assertEqual(doc, {"a": 105, "b": -2, "c": 12, "d": 15, "e": 31, "f": "1_000", "g": "1:30"})
        self.assertIsInstance(doc["a"], int)

    def test_yes_no_on_off_are_text(self):
        for p in PARSERS:
            doc, _ = read("a: no\nb: yes\nc: on\nd: off\ne: true\nf: False\ng: NO\n", p)
            self.assertEqual(doc, {"a": "no", "b": "yes", "c": "on", "d": "off",
                                   "e": True, "f": False, "g": "NO"})

    def test_dates_and_merge_key_are_left_as_written(self):
        doc, problems = read("a: 2026-12-14\n<<: {b: 1}\n")
        self.assertEqual(problems, [])
        self.assertEqual(doc, {"a": "2026-12-14", "<<": {"b": 1}})

    def test_text_where_a_number_belongs_stays_text(self):
        doc, problems = read("sd: 0.2 前後\nk: 1/24\nn: '3'\n")
        self.assertEqual(problems, [])
        self.assertEqual(doc, {"sd": "0.2 前後", "k": "1/24", "n": "3"})

    def test_duplicate_keys_all_reported_with_both_lines(self):
        for p in PARSERS:
            doc, problems = read("x: 1\nx: 2\ny:\n  z: 1\n  w: 2\n  z: 3\n", p)
            self.assertEqual([q.text() for q in problems], [
                "m/t.yaml:2: 键 'x' 重复（第一次在第 1 行）",
                "m/t.yaml:6: 键 'z' 重复（第一次在第 4 行）",
            ])

    def test_empty_and_comment_only_files_are_reported(self):
        for p in PARSERS:
            for text in ("", "# 注释だけ\n", "\n\n"):
                doc, problems = read(text, p)
                self.assertIsNone(doc)
                self.assertEqual([q.text() for q in problems],
                                 ["m/t.yaml: 文件里没有内容（空文件或只有注释）"])

    def test_tab_indentation_is_reported_with_line(self):
        for p in PARSERS:
            doc, problems = read("variables:\n  - name: a\n\tunit: x\n", p)
            self.assertIsNone(doc)
            self.assertEqual(len(problems), 1)
            self.assertEqual(problems[0].line, 3)
            self.assertIn("读不了（YAML 解析器原话：", problems[0].message)
            self.assertIn("'\\t'", problems[0].message)

    def test_unknown_tags_and_bad_bytes_are_reported(self):
        for text in (b"a: !!binary aGk=\n", b"a: !foo x\n", b"a: !!bool yes\n", b"a: \xff\n"):
            doc, problems = read(text)
            self.assertIsNone(doc)
            self.assertEqual([q.line for q in problems], [1])

    def test_line_numbers(self):
        doc, _ = read("# c\nvariables:\n  - name: a\n    population:\n      sd: 2\n  - name: b\n")
        self.assertIsInstance(doc, YMap)
        seq = doc["variables"]
        self.assertIsInstance(seq, YSeq)
        self.assertEqual((doc.line, doc.key_lines["variables"], seq.item_lines), (2, 2, [3, 6]))
        pop = seq[0]["population"]
        self.assertEqual((pop.line, pop.key_lines["sd"], pop.value_lines["sd"]), (5, 5, 5))


CORPUS = [
    "a: 1e-3\nb: 1.0e-3\nc: no\nd: on\ne: 0x1F\nf: 1_000\ng: 012\nh: 2026-12-14\ni: TRUE\nj: .inf\nk: -.Inf\nl: .nan\n",
    "x: 1\nx: 2\ny:\n  z: 1\n  z: 3\n", "", "# only\n", "a:\n\tb: 1\n",
    "- 1\n- [2, 3]\n- {k: v, k: w}\n", "a: !!binary aGk=\n", "a: 1\n---\nb: 2\n",
    "a: 1\r\nb:\r\n  - 2\r\n", "a: 1\rb: 2\r", "a: x\u2028b: 2\n", "\ufeffa: 1\n", "? [1]\n: 2\n",
    "a: &r {b: 1}\nc: *r\n", "a: |\n  文字\n  二行目\nb: >\n  folded\n  text\n", "a: [1, 2\n",
    "名前: 日本語\nname_en: \"quoted: 1e-3\"\n", "a: 'it''s'\nb: \"\\u00e9\"\n", "a: ~\nb:\nc: null\n",
]


class CMatchesPython(unittest.TestCase):
    @unittest.skipUnless(c_parser_available(), "libyaml C parser not installed")
    def test_corpus_identical(self):
        texts = [t.encode("utf-8") for t in CORPUS] + [b"a: \xff\n", b"a: \x07\n", "a: 1\n".encode("utf-16")]
        texts.append(big_file().encode("utf-8"))
        for data in texts:
            out = []
            for p in ("c", "python"):
                doc, problems = parse_bytes(data, "m/t.yaml", p)
                out.append((None if doc is None else canonical_bytes(doc), render(problems)))
            self.assertEqual(out[0], out[1], data[:60])


def big_file() -> str:
    lines = ["module_id: big", "variables:"]
    for i in range(400):
        lines += [f"  - name: d{i % 7}.v_{i:04d}", f"    unit: u{i % 3}",
                  f"    scale: {'log' if i % 2 else 'linear'}",
                  f"    population: {{mean: {i * 0.37:.6g}, sd: {1e-3 * (i + 1):.6g}, loadings: {{ax_{i % 5}: -{i}e-2}}}}"]
    lines.append("  - {name: dup, name: dup2}")
    return "\n".join(lines) + "\n"


class Golden(unittest.TestCase):
    def test_problem_line_formats(self):
        problems = [
            Problem("model/mechanisms/mech_x.yaml", 47, "fluxes[3].gates[1].var",
                    "名字 a.b 不存在（最像：a.bc）"),
            Problem("model/patient_schema/03_x.yaml", 212, "variables[18].population.sd",
                    "要一个数，读到的是文字 '0.2 前後'"),
            Problem("model/a.yaml", None, "", "文件里没有内容（空文件或只有注释）"),
            Problem("model/a.yaml", 3, "", "读不了（YAML 解析器原话：x）"),
        ]
        self.assertEqual(render(problems), (
            "model/a.yaml: 文件里没有内容（空文件或只有注释）\n"
            "model/a.yaml:3: 读不了（YAML 解析器原话：x）\n"
            "model/mechanisms/mech_x.yaml:47: fluxes[3].gates[1].var: 名字 a.b 不存在（最像：a.bc）\n"
            "model/patient_schema/03_x.yaml:212: variables[18].population.sd: 要一个数，读到的是文字 '0.2 前後'\n"))

    def test_tab_error_golden(self):
        _, problems = read("a:\n\tb: 1\n")
        self.assertEqual(render(problems),
                         "m/t.yaml:2: 读不了（YAML 解析器原话：while scanning for the next token; "
                         "found character '\\t' that cannot start any token，第 1 列）\n")


class Trees(unittest.TestCase):
    def test_all_files_all_problems_sorted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "model"
            (root / "b").mkdir(parents=True)
            (root / "b" / "z.yaml").write_bytes(b"k: 1\nk: 2\n")
            (root / "a.yaml").write_bytes(b"x:\n\ty: 1\n")
            (root / "note.txt").write_bytes(b"memo\n")
            (root / "ok.yml").write_bytes(b"v: 1e-3\n")
            tree = load_tree(root)
            self.assertEqual(sorted(tree.docs), ["model/a.yaml", "model/b/z.yaml", "model/ok.yml"])
            self.assertEqual(tree.docs["model/ok.yml"], {"v": 0.001})
            lines = render(tree.problems).splitlines()
            self.assertEqual([ln.split(": ")[0] for ln in lines],
                             ["model/a.yaml:2", "model/b/z.yaml:2", "model/note.txt"])
            self.assertTrue(lines[2].endswith("不是 .yaml 文件，程序没有读它"))


if __name__ == "__main__":
    unittest.main()
