"""VeSMed Step 2 第三段成品块与四张体检表自动化单元测试。"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import numpy as np

from v6.schema import load_v6_vocab
from v7.block_io import DEFAULT_BLOCKS_DIR, load_v7_system, verify_v7_blocks_manifest
from v7.build_and_validate_diseases import run_disease_pharmacology_checks
from v7.engine_blocks import (
    SlotSpec,
    StateManual,
    TreatmentEvent,
    V7System,
)
from v7.engine_forward import forward_simulate
from v7.selfcheck_v7 import run_synthetic_selfcheck
from v7.validate_block import run_four_health_tables


class TestStep3FilledBlocks(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.vocab = load_v6_vocab()
        cls.blocks_dir = DEFAULT_BLOCKS_DIR
        cls.system = load_v7_system(cls.blocks_dir)

    def test_manifest_verification_passes(self) -> None:
        ok, msgs, bundle_sha = verify_v7_blocks_manifest(self.blocks_dir)
        self.assertTrue(ok, f"Manifest verification failed: {msgs}")
        raw = json.loads((self.blocks_dir / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(raw["bundle_sha256"], bundle_sha)
        self.assertEqual(len(bundle_sha), 64)
        for key in ("state_manual", "patient_block", "mechanism_block", "readout_block"):
            self.assertIn(key, raw["shared_blocks"])
        for did in ("bacterial_pneumonia", "legionella_pneumonia", "acute_cholangitis"):
            self.assertIn(did, raw["disease_blocks"])

    def test_block_dimensions_and_input_limits(self) -> None:
        self.assertEqual(self.system.manual.state_dim, 24)
        self.assertEqual(self.system.manual.dt_h, 2.0)
        self.assertEqual(
            set(self.system.disease_blocks.keys()),
            {"bacterial_pneumonia", "legionella_pneumonia", "acute_cholangitis"},
        )
        for sb in self.system.mechanism_block.subblocks:
            self.assertLessEqual(sb.net.n_in, 8)
        for rh in self.system.readout_block.heads.values():
            self.assertLessEqual(rh.net.n_in, 8)
        for db in self.system.disease_blocks.values():
            self.assertLessEqual(db.core_net.n_in, 8)
            for fh in db.focal_heads.values():
                self.assertIn(fh.item_id, self.vocab.items)
                self.assertLessEqual(fh.net.n_in, 8)

    def test_append_only_slot_invariance_on_real_blocks(self) -> None:
        """在真实填好的 D=24 成品块末尾加第 25 格（旧块不碰新格），三张病块逐时刻轨迹与 D=24 完全一致。"""
        manual_25 = StateManual(
            slots=self.system.manual.slots
            + (
                SlotSpec(
                    slot_id=24,
                    hint="test_future_slot_24",
                    added_on="2026-12-13",
                    default_tau_h=12.0,
                ),
            ),
            dt_h=self.system.manual.dt_h,
            max_lag_h=self.system.manual.max_lag_h,
            h_dim=self.system.manual.h_dim,
        )
        t_h = np.arange(-24.0, 96.0 + 1e-6, 2.0, dtype=np.float64)
        pat_feat = np.asarray([[0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]], dtype=np.float64)
        tx = (TreatmentEvent("abx", 24.0, None, "step", 1.0, "etio", 0),)

        for did, db in self.system.disease_blocks.items():
            fw24 = forward_simulate(
                manual=self.system.manual,
                patient_block=self.system.patient_block,
                mechanism_block=self.system.mechanism_block,
                readout_block=self.system.readout_block,
                diseases=(db,),
                vocab=self.vocab,
                t_h=t_h,
                patient_features=pat_feat,
                onset_h_per_disease=(np.asarray([-24.0]),),
                severity_per_disease=(np.asarray([1.0]),),
                treatments=tx,
                enable_feedback=True,
            )
            fw25 = forward_simulate(
                manual=manual_25,
                patient_block=self.system.patient_block,
                mechanism_block=self.system.mechanism_block,
                readout_block=self.system.readout_block,
                diseases=(db,),
                vocab=self.vocab,
                t_h=t_h,
                patient_features=pat_feat,
                onset_h_per_disease=(np.asarray([-24.0]),),
                severity_per_disease=(np.asarray([1.0]),),
                treatments=tx,
                enable_feedback=True,
            )
            np.testing.assert_allclose(fw25.state_history[:, :24, :], fw24.state_history, rtol=0.0, atol=1e-12)
            np.testing.assert_allclose(fw25.state_history[:, 24, :], 0.0, rtol=0.0, atol=1e-12)
            for iid in fw24.readout_expected:
                np.testing.assert_allclose(
                    fw25.readout_expected[iid], fw24.readout_expected[iid], rtol=0.0, atol=1e-12,
                    err_msg=f"Append-only invariance broken for {did} item {iid}",
                )

    def test_four_health_tables_and_pharmacology_pass(self) -> None:
        report = run_four_health_tables(self.system, self.vocab, tag="unittest", enable_feedback=True)
        failed = [c for c in report["checks"] if not c["passed"]]
        self.assertEqual(failed, [], f"Health table checks failed: {failed}")

        pharm = run_disease_pharmacology_checks(self.system, self.vocab)
        self.assertEqual(len(pharm), 2)
        for pc in pharm:
            self.assertTrue(pc["passed"], f"Pharmacology check failed: {pc}")

    def test_synthetic_selfcheck_and_open_world_rejection(self) -> None:
        rep = run_synthetic_selfcheck(self.system, self.vocab)
        s = rep["summary"]
        self.assertTrue(s["all_in_deck_top1_pass"], f"In-deck selfcheck failed: {s}")
        self.assertTrue(s["all_leave_parent_rejected_pass"], f"Leave-parent-out rejection failed: {s}")
        self.assertEqual(s["leave_leaf_out_false_coronation"], "0/9", f"Leave-leaf-out false coronation: {s}")


if __name__ == "__main__":
    unittest.main()
