"""第六步：块目录里可选的词表追加（vocab_additions.json）——只查读得进、只追加、指纹带上它、关卡认它。"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from v6.schema import load_v6_vocab
from v7.block_io import DEFAULT_BLOCKS_DIR, refresh_v7_blocks_manifest, verify_v7_blocks_manifest
from v7.mechanical_check import run_mechanical_checks
from v7.vocab_overlay import VOCAB_ADDITIONS_NAME, apply_vocab_additions, check_vocab_additions, load_v7_vocab

GOOD = {
    "items": [
        {"id": "zz_test_binary_sign", "name_ja": "テスト所見", "name_en": "Test sign", "category": "physical",
         "kind": "binary", "unit": None, "log_scale": False, "healthy_range": None, "healthy_prevalence": 0.02,
         "aliases": ["zz_test_binary_alias"]},
        {"id": "zz_test_cont_lab", "name_ja": "テスト検査", "name_en": "Test lab", "category": "lab_other",
         "kind": "continuous", "unit": "U/L", "log_scale": True, "healthy_range": [1.0, 10.0],
         "healthy_prevalence": None, "aliases": []},
    ]
}


def _copy_blocks(dst: Path) -> None:
    shutil.copytree(DEFAULT_BLOCKS_DIR, dst)
    (dst / "manifest.json").unlink(missing_ok=True)


class TestStep6VocabAdditions(unittest.TestCase):
    def test_absent_file_equals_base_vocab(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            v = load_v7_vocab(Path(td))
        base = load_v6_vocab()
        self.assertEqual(set(v.items), set(base.items))
        self.assertEqual(v.alias_to_item, base.alias_to_item)

    def test_good_additions_load_and_resolve_aliases(self) -> None:
        v = apply_vocab_additions(load_v6_vocab(), json.loads(json.dumps(GOOD)))
        self.assertEqual(v.items["zz_test_binary_sign"].kind, "binary")
        self.assertAlmostEqual(v.items["zz_test_binary_sign"].healthy_prevalence, 0.02)
        self.assertEqual(v.items["zz_test_cont_lab"].healthy_range, (1.0, 10.0))
        self.assertTrue(v.items["zz_test_cont_lab"].log_scale)
        self.assertEqual(v.resolve("zz_test_binary_alias"), ("item", "zz_test_binary_sign"))

    def test_rewrites_and_unrunnable_entries_are_refused(self) -> None:
        base = load_v6_vocab()
        bad = {"items": [
            {"id": "hemoglobin", "name_ja": "x", "name_en": "x", "category": "lab_cbc", "kind": "continuous",
             "unit": "g/dL", "healthy_range": [1, 2]},
            {"id": "zz_a", "name_ja": "x", "name_en": "x", "category": "physical", "kind": "binary", "healthy_prevalence": 1.0},
            {"id": "zz_b", "name_ja": "x", "name_en": "x", "category": "lab_other", "kind": "continuous", "healthy_range": [5, 5]},
            {"id": "zz_c", "name_ja": "x", "name_en": "x", "category": "lab_other", "kind": "continuous",
             "log_scale": True, "healthy_range": [0, 5]},
            {"id": "zz_d", "name_ja": "x", "name_en": "x", "category": "physical", "kind": "ordinal"},
            {"id": "Bad-Id", "name_ja": "x", "name_en": "x", "category": "physical", "kind": "binary", "healthy_prevalence": 0.1},
        ]}
        errs = check_vocab_additions(bad, base)
        joined = " | ".join(f"{w} {e}" for w, e in errs)
        for frag in ("hemoglobin", "zz_a", "zz_b", "zz_c", "zz_d", "Bad-Id"):
            self.assertIn(frag, joined)
        with self.assertRaises(ValueError):
            apply_vocab_additions(base, bad)

    def test_manifest_includes_additions_only_when_present(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "blocks"
            _copy_blocks(d)
            (d / VOCAB_ADDITIONS_NAME).unlink(missing_ok=True)  # 第六步之二起真块里有这个文件；先测「没有」时
            m0 = refresh_v7_blocks_manifest(d)
            self.assertNotIn("vocab_additions", m0["shared_blocks"])
            (d / VOCAB_ADDITIONS_NAME).write_text(json.dumps(GOOD, ensure_ascii=False), encoding="utf-8")
            ok, errs, _ = verify_v7_blocks_manifest(d)
            self.assertFalse(ok)  # 文件在、manifest 没记它
            m1 = refresh_v7_blocks_manifest(d)
            self.assertIn("vocab_additions", m1["shared_blocks"])
            self.assertNotEqual(m0["bundle_sha256"], m1["bundle_sha256"])
            ok, errs, bundle = verify_v7_blocks_manifest(d)
            self.assertTrue(ok, errs)
            self.assertEqual(bundle, m1["bundle_sha256"])

    def test_mechanical_gate_reports_bad_additions_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "blocks"
            _copy_blocks(d)
            (d / VOCAB_ADDITIONS_NAME).write_text(json.dumps({"items": [
                {"id": "serum_crp", "name_ja": "x", "name_en": "x", "category": "lab_inflammation", "kind": "continuous",
                 "unit": "mg/dL", "healthy_range": [0, 1]}]}), encoding="utf-8")
            probs, _n = run_mechanical_checks(d)
            self.assertTrue(probs)
            self.assertTrue(all(p["file"] == VOCAB_ADDITIONS_NAME for p in probs))
            (d / VOCAB_ADDITIONS_NAME).write_text("{not json", encoding="utf-8")
            probs, _n = run_mechanical_checks(d)
            self.assertEqual(probs[0]["file"], VOCAB_ADDITIONS_NAME)


SPLIT = {
    "splits": {"crackles": ["zz_fine_crackles", "zz_coarse_crackles"]},
    "items": [
        {"id": "zz_fine_crackles", "name_ja": "捻髪音テスト", "name_en": "Fine crackles test", "category": "physical",
         "kind": "binary", "healthy_prevalence": 0.02},
        {"id": "zz_coarse_crackles", "name_ja": "水泡音テスト", "name_en": "Coarse crackles test", "category": "physical",
         "kind": "binary", "healthy_prevalence": 0.02},
        {"id": "zz_ecg_sign", "name_ja": "心電図テスト", "name_en": "ECG test", "category": "ecg",
         "kind": "binary", "healthy_prevalence": 0.01},
        {"id": "zz_smoking_history", "name_ja": "喫煙歴テスト", "name_en": "Smoking test", "category": "context",
         "kind": "binary", "healthy_prevalence": 0.2},
    ],
}


class TestStep6cSplitsAndNewCategories(unittest.TestCase):
    def test_splits_load_old_id_still_resolves(self) -> None:
        from v7.vocab_overlay import vocab_splits
        v = apply_vocab_additions(load_v6_vocab(), json.loads(json.dumps(SPLIT)))
        self.assertEqual(vocab_splits(v), {"crackles": ["zz_fine_crackles", "zz_coarse_crackles"]})
        self.assertIn("crackles", v.items)  # 旧病例还用旧 id，照旧读得进
        self.assertEqual(v.items["zz_ecg_sign"].category, "ecg")

    def test_bad_splits_are_refused(self) -> None:
        base = load_v6_vocab()
        bad = json.loads(json.dumps(SPLIT))
        bad["splits"] = {"no_such_old_id": ["zz_fine_crackles"], "crackles": ["zz_missing_new"], "fever": []}
        joined = " | ".join(f"{w} {e}" for w, e in check_vocab_additions(bad, base))
        for frag in ("no_such_old_id", "zz_missing_new", "fever"):
            self.assertIn(frag, joined)

    def test_extraction_vocab_hides_split_old_ids_and_shows_new_categories(self) -> None:
        from v7.ask import _render_vocab_md
        v = apply_vocab_additions(load_v6_vocab(), json.loads(json.dumps(SPLIT)))
        md = _render_vocab_md(v)
        self.assertNotIn("`crackles`", md)
        for iid in ("zz_fine_crackles", "zz_coarse_crackles", "zz_ecg_sign", "zz_smoking_history"):
            self.assertIn(f"`{iid}`", md)
        self.assertIn("## ecg", md)
        self.assertIn("## context", md)
        md0 = _render_vocab_md(load_v6_vocab())
        self.assertIn("`crackles`", md0)  # 没有 splits 时照旧列


if __name__ == "__main__":
    unittest.main()
