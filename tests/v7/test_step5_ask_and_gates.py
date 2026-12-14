"""第五步：手册治疗表、卡上起病网格、机械关卡、丢病例入口（只测软件行为，不测任何数合不合医学）。"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from v6.schema import V6ActionEvent, V6Observation, V6Patient, load_v6_vocab
from v7 import engine_inference as ei
from v7.vocab_overlay import load_v7_vocab
from v7.block_io import DEFAULT_BLOCKS_DIR, load_disease_block, load_state_manual, load_v7_system, parse_treatment_table
from v7.mechanical_check import run_mechanical_checks

ROOT = Path(__file__).resolve().parents[2]
PRACTICE_CASE = ROOT / "research" / "infection_family" / "cases" / "PNEUMONIA_BACTERIAL_CAP_PMC13402538.json"


class TestTreatmentTable(unittest.TestCase):
    def test_new_format_entries_map_actions_and_old_ones_fall_back(self) -> None:
        table = parse_treatment_table([
            {"id": "old_style", "waveform": "step", "target": "etio", "channel_idx": 0},
            {"id": "anticoag", "action_ids": ["start_test_anticoagulation"],
             "channels": [{"target": "etio", "channel_idx": 5, "waveform": "step"},
                          {"target": "readout", "channel_idx": 4, "waveform": "pulse", "pulse_duration_h": 12}]},
        ])
        self.assertEqual(set(table), {"start_test_anticoagulation"})
        pat = V6Patient(case_id="t", observations=(), actions=(
            V6ActionEvent("start_test_anticoagulation", 10.0), V6ActionEvent("start_betalactam_antibiotics", 4.0)))
        ev = ei.map_v6_actions_to_v7_treatments(pat, table)
        got = sorted((e.target, e.channel_idx, e.waveform, e.t_start_h) for e in ev)
        self.assertIn(("etio", 5, "step", 10.0), got)
        self.assertIn(("readout", 4, "pulse", 10.0), got)
        self.assertIn(("etio", 0, "step", 4.0), got)  # 手册没声明的动作照旧对照
        # 没有新写法条目时与旧对照逐条一致
        self.assertEqual(ei.map_v6_actions_to_v7_treatments(pat), ei.map_v6_actions_to_v7_treatments(pat, {}))

    def test_manual_overrides_builtin_mapping_for_declared_action(self) -> None:
        table = parse_treatment_table([{"id": "x", "action_ids": ["start_betalactam_antibiotics"],
                                        "channels": [{"target": "etio", "channel_idx": 3}]}])
        pat = V6Patient(case_id="t", observations=(), actions=(V6ActionEvent("start_betalactam_antibiotics", 0.0),))
        ev = ei.map_v6_actions_to_v7_treatments(pat, table)
        self.assertEqual([(e.target, e.channel_idx) for e in ev], [("etio", 3)])

    def test_bad_entries_rejected(self) -> None:
        for bad in (
            [{"action_ids": ["a"], "channels": []}],
            [{"action_ids": ["a"], "channels": [{"target": "brain", "channel_idx": 0}]}],
            [{"action_ids": ["a"], "channels": [{"target": "etio", "channel_idx": -1}]}],
            [{"action_ids": "a", "channels": [{"target": "etio", "channel_idx": 0}]}],
        ):
            with self.assertRaises(ValueError):
                parse_treatment_table(bad)

    def test_live_manual_loads_table(self) -> None:
        m = load_state_manual(DEFAULT_BLOCKS_DIR / "state_manual.json")
        self.assertIsInstance(dict(m.treatment_table), dict)


class TestCardOnsetGrid(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(DEFAULT_BLOCKS_DIR, self.tmp / "blocks")
        self.bd = self.tmp / "blocks"
        # 第六步之二：按名字排第一的卡换成了 acute_aortic_dissection（只给体温的病人对它不起作用）；固定用以前那张 acute_cholangitis
        ch = self.bd / "diseases" / "acute_cholangitis.json"
        self.card = ch if ch.exists() else sorted((self.bd / "diseases").glob("*.json"))[0]

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _set(self, value) -> None:
        obj = json.loads(self.card.read_text(encoding="utf-8"))
        obj["onset_grid_h"] = value
        self.card.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    def test_valid_grid_loads_and_bad_grid_rejected(self) -> None:
        self._set([-720.0, -240.0, -96.0, -24.0])
        self.assertEqual(load_disease_block(self.card).onset_grid_h, (-720.0, -240.0, -96.0, -24.0))
        for bad in ([5.0, -6.0], [-3000.0], []):
            self._set(bad)
            with self.assertRaises(ValueError):
                load_disease_block(self.card)

    def test_inference_uses_card_grid(self) -> None:
        vocab = load_v7_vocab(DEFAULT_BLOCKS_DIR)
        pat = V6Patient(case_id="t", observations=(V6Observation("body_temperature", 0.0, 38.5),))
        sys0 = load_v7_system(self.bd)
        r0 = ei.infer_v7(sys0, pat, vocab, top_k_coarse=len(sys0.disease_blocks), top_k_fine=len(sys0.disease_blocks))
        self._set([-1200.0, -600.0, -240.0, -48.0])
        sys1 = load_v7_system(self.bd)
        r1 = ei.infer_v7(sys1, pat, vocab, top_k_coarse=len(sys1.disease_blocks), top_k_fine=len(sys1.disease_blocks))
        did = self.card.stem
        self.assertNotAlmostEqual(r0.log_marginal_liks[did], r1.log_marginal_liks[did], places=6)
        self.assertAlmostEqual(sum(r1.posterior.values()), 1.0, places=9)


class TestMechanicalGate(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(DEFAULT_BLOCKS_DIR, self.tmp / "blocks")
        self.bd = self.tmp / "blocks"
        self.card = sorted((self.bd / "diseases").glob("*.json"))[0]
        self.vocab = load_v7_vocab(DEFAULT_BLOCKS_DIR)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _edit(self, fn) -> None:
        obj = json.loads(self.card.read_text(encoding="utf-8"))
        fn(obj)
        self.card.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=True), encoding="utf-8")

    def test_live_blocks_pass(self) -> None:
        probs, n = run_mechanical_checks(DEFAULT_BLOCKS_DIR, self.vocab)
        self.assertEqual(probs, [])
        self.assertGreater(n, 50)

    def test_catches_unreadable_json(self) -> None:
        self.card.write_text("{not json", encoding="utf-8")
        probs, _ = run_mechanical_checks(self.bd, self.vocab)
        self.assertTrue(any("JSON 读不了" in p["error"] for p in probs))

    def test_catches_nan(self) -> None:
        self._edit(lambda o: o["core_net"]["biases"][0].__setitem__(0, float("nan")))
        probs, _ = run_mechanical_checks(self.bd, self.vocab)
        self.assertTrue(any("有限" in p["error"] for p in probs))

    def test_catches_unknown_item_and_shape(self) -> None:
        def f(o):
            k = next(iter(o["focal_heads"]))
            fh = o["focal_heads"].pop(k)
            fh["item_id"] = "no_such_item_xyz"
            o["focal_heads"]["no_such_item_xyz"] = fh
        self._edit(f)
        probs, _ = run_mechanical_checks(self.bd, self.vocab)
        self.assertTrue(any("不在词表里" in p["error"] for p in probs))

    def test_catches_dead_drive_wire(self) -> None:
        mb = json.loads((self.bd / "mechanism_block.json").read_text(encoding="utf-8"))
        card = json.loads(self.card.read_text(encoding="utf-8"))
        slot = card["write_drive_slots"][0]
        for sb in mb["subblocks"]:
            if slot in sb["drive_slots"]:
                # 把这格从所有子块的 drive_slots 拿掉（同时去掉对应输入列，保持形状对）
                i = len(sb["read_slots"]) + sb["drive_slots"].index(slot)
                sb["drive_slots"].remove(slot)
                sb["net"]["weights"][0] = [row[:i] + row[i + 1:] for row in sb["net"]["weights"][0]]
        (self.bd / "mechanism_block.json").write_text(json.dumps(mb, ensure_ascii=False), encoding="utf-8")
        probs, _ = run_mechanical_checks(self.bd, self.vocab)
        self.assertTrue(any("没有任何机制子块" in p["error"] for p in probs), probs)


class TestAskEntry(unittest.TestCase):
    def test_structured_case_runs_and_has_all_sections(self) -> None:
        from v7.ask import run

        tmp = Path(tempfile.mkdtemp())
        try:
            out = tmp / "r.txt"
            text = run(PRACTICE_CASE, out, DEFAULT_BLOCKS_DIR, cutoff_day=1.0)
            for h in ("一、读到了什么", "二、最像哪个病", "三、凭什么", "四、它认为病人身体现在的状态",
                      "五、往后几天", "六、它最想补的检查", "七、用时"):
                self.assertIn(h, text)
            self.assertEqual(out.read_text(encoding="utf-8"), text)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_too_short_text_gives_plain_sentence(self) -> None:
        from v7.ask import main

        tmp = Path(tempfile.mkdtemp())
        try:
            src = tmp / "c.txt"
            src.write_text("发热", encoding="utf-8")
            out = tmp / "r.txt"
            rc = main(["--case-file", str(src), "--out", str(out)])
            self.assertEqual(rc, 2)
            msg = out.read_text(encoding="utf-8")
            self.assertTrue(msg.startswith("VeSMed："))
            self.assertNotIn("Traceback", msg)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_feature_overrides_none_is_identical(self) -> None:
        vocab = load_v7_vocab(DEFAULT_BLOCKS_DIR)
        system = load_v7_system(DEFAULT_BLOCKS_DIR)
        pat = V6Patient(case_id="t", observations=(V6Observation("body_temperature", 0.0, 38.5),))
        n = len(system.disease_blocks)
        a = ei.infer_v7(system, pat, vocab, top_k_coarse=n, top_k_fine=n)
        b = ei.infer_v7(system, pat, vocab, top_k_coarse=n, top_k_fine=n, patient_feature_overrides={})
        self.assertEqual(a.posterior, b.posterior)


if __name__ == "__main__":
    unittest.main()
