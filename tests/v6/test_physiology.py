"""V6 生理浴缸层与报名表合同硬性单元测试（U1–U10 + 肝酵素清除分离 + 胆道圧迫一過性尖峰 + ショック雪崩）。"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from vocab.vocab import load_vocab
from v6.boxes import BoxFormatError, DISEASE_BOX_INPUTS, DiseaseMechanismBox, ORGAN_CHANNELS
from v6.physiology import (
    BATHTUB_SPECS,
    CHANNELS,
    CRP_HALF_LIFE_H,
    HostModifiers,
    compute_organ_trajectories,
    exact_bathtub_integrate,
    get_organ_faucet_bank,
    verify_organ_hard_constraints,
)
from v6.schema import load_disease_card


class TestPhysiologyBathtubs(unittest.TestCase):
    def test_u1_crp_locked_19h_half_life(self) -> None:
        """U1 (硬): 产量突然归回基线后，CRP 过量部分每 19 小时精确减半（误差 < 1%）。"""
        self.assertEqual(CRP_HALF_LIFE_H, 19.0)
        dt_h = 0.5
        basal = BATHTUB_SPECS["serum_crp"].basal
        s = np.full(120, basal, dtype=np.float64)
        c0 = 201.0  # 过量 200 mg/L
        traj = exact_bathtub_integrate(s, dt_h=dt_h, half_life_h=CRP_HALF_LIFE_H, c0=c0)
        idx_19h = int(round(19.0 / dt_h))
        idx_38h = int(round(38.0 / dt_h))
        excess_19 = traj[idx_19h] - basal
        excess_38 = traj[idx_38h] - basal
        self.assertAlmostEqual(excess_19 / 200.0, 0.5, places=6)
        self.assertAlmostEqual(excess_38 / 200.0, 0.25, places=6)

    def test_u2_to_u10_hard_constraints_scan(self) -> None:
        """U2, U5, U8a, U9, U10 (硬): 健康稳态、单调性网格扫描与トシリズマブ阻断阈值。"""
        violations = verify_organ_hard_constraints()
        self.assertEqual(violations, [], f"Hard constraint violations: {violations}")

    def test_u6_u7_sle_brake_vs_superimposed_bacterial_infection(self) -> None:
        """U6 & U7: 高 IFN-α 刹車（SLE 活動期样）压低 CRP < 10 mg/L；叠加細菌性強推力后 CRP 自然涌现 >= 45 mg/L。"""
        dt_h = 1.0
        t_steps = 120
        u_sle = np.zeros((len(CHANNELS), t_steps))
        u_sle[0, :] = 0.04  # 軽度 IL-6
        u_sle[1, :] = 1.10  # 強 IFN-α 刹車
        sle_traj = compute_organ_trajectories(u_sle, dt_h)
        self.assertLess(float(np.max(sle_traj["serum_crp"])), 10.0)
        self.assertGreater(float(np.max(sle_traj["body_temperature"])), 37.8)  # 仍発熱

        u_bact = np.zeros((len(CHANNELS), t_steps))
        u_bact[0, :] = 0.95  # 細菌感染推力叠加
        # 多病并存：上游信号直接相加
        combined = compute_organ_trajectories(u_sle + u_bact, dt_h)
        self.assertGreaterEqual(float(np.max(combined["serum_crp"])), 45.0)

    def test_wbc_recovers_faster_than_crp_and_ast_faster_than_alt(self) -> None:
        """解决 Round 2 核心痛点：同一病灶火熄灭后，WBC(8h) 比 CRP(6h lag + 19h) 回落快；AST(17h) 比 ALT(47h) 和 ALP(120h) 回落快。"""
        dt_h = 1.0
        u = np.zeros((len(CHANNELS), 180))
        # 前 72 小时病灶全开，第 72 小时起完全解除
        u[0, :72] = 1.1   # il6_push
        u[2, :72] = 1.0   # hepatocyte_necrosis
        u[3, :72] = 1.0   # biliary_stasis
        traj = compute_organ_trajectories(u, dt_h)

        # 解除后 24 小时（t=96h）剩余过量比例
        def rem_frac(item_id: str) -> float:
            b = BATHTUB_SPECS[item_id].basal
            peak = float(traj[item_id][71]) - b
            at_24h = float(traj[item_id][95]) - b
            return at_24h / max(peak, 1e-9)

        self.assertLess(rem_frac("white_blood_cell_count"), rem_frac("serum_crp"))
        self.assertLess(rem_frac("serum_ast"), rem_frac("serum_alt"))
        self.assertLess(rem_frac("serum_alt"), rem_frac("serum_alkaline_phosphatase"))

    def test_biliary_pressure_transient_alt_spike_and_septic_shock_domino(self) -> None:
        """两个公共生理骨牌：
        1. 純粋胆道閉塞早期 ALT 尖峰后在閉塞持续时自行回落，而 ALP 持续上升；
        2. 劇症炎症越过红线自动触发ショック雪崩（乳酸上昇、血圧低下、虚血性肝障害）。"""
        dt_h = 2.0
        u_bil = np.zeros((len(CHANNELS), 160))  # 320 hours
        u_bil[3, 10:] = 1.2  # 持续胆道閉塞
        t_bil = compute_organ_trajectories(u_bil, dt_h)
        alt_early_peak = float(np.max(t_bil["serum_alt"][10:55]))
        alt_late = float(t_bil["serum_alt"][-1])
        self.assertGreater(alt_early_peak, 120.0)
        self.assertLess(alt_late, 0.72 * alt_early_peak)
        self.assertGreater(float(t_bil["serum_alkaline_phosphatase"][-1]), float(t_bil["serum_alkaline_phosphatase"][40]))

        # ショック雪崩对比
        u_mod = np.zeros((len(CHANNELS), 60))
        u_mod[0, :] = 0.9
        u_fulm = np.zeros((len(CHANNELS), 60))
        u_fulm[0, :] = 2.1
        t_mod = compute_organ_trajectories(u_mod, dt_h)
        t_fulm = compute_organ_trajectories(u_fulm, dt_h)
        self.assertLess(float(t_mod["serum_lactate"][-1]), 2.0)
        self.assertGreater(float(t_fulm["serum_lactate"][-1]), 3.5)
        self.assertLess(float(t_fulm["systolic_blood_pressure"][-1]), 100.0)
        self.assertGreater(float(t_fulm["serum_alt"][-1]), 150.0)

    def test_organ_faucets_are_genuine_neural_weight_boxes(self) -> None:
        """确认器官水龙头层由纯 JSON 神经网络权重矩阵 (W, b) 驱动，而非写死的代数公式。"""
        bank = get_organ_faucet_bank()
        self.assertGreater(bank.total_params(), 150)
        for sub in (bank.shock_domino, bank.inflammation_marrow, bank.hepatobiliary, bank.cardiorespiratory_renal):
            self.assertGreaterEqual(len(sub.net.weights), 2, f"{sub.name} should be a multi-layer neural network")

    def test_disease_mechanism_box_biphasic_neural_expressivity(self) -> None:
        """确认疾病 MLP 权重盒能表达旧单峰折线绝对画不出的【严重度依赖双相错峰】：
        轻症 (sev=0.6)：早期高 IFN-α 刹車、全程低 IL-6；
        重症 (sev=1.8)：早期高 IFN-α 刹車，第 5~8 天 (tau_week ~ 0.8) IFN-α 消退同时爆发高 IL-6 + 肺シャント。"""
        raw_box = {
            "form": "nn",
            "description": "Two-layer ReLU circuit encoding early IFN-alpha viral phase followed by severity-gated delayed IL-6 and alveolar shunt hyperinflammatory phase.",
            "activation": "relu",
            "inputs": list(DISEASE_BOX_INPUTS),
            "outputs": list(ORGAN_CHANNELS),
            "active_channels": ["il6_push", "ifna_brake", "alveolar_shunt"],
            "layers": [
                {
                    # inputs: [tau_week, tau_log_month, severity, lesion_drive, untreated_integral]
                    "W": [
                        [-1.5, 0.0, 0.25, 0.0, 0.0],   # h0: early IFN-alpha window (peaks at tau_week=0, fades by ~0.85 wk)
                        [0.0, 0.0, 0.30, 0.0, 0.0],    # h1: mild baseline IL-6
                        [2.0, 0.0, 1.40, 0.0, 0.40],   # h2: delayed severe storm onset (activates when tau_week >= 0.45 & sev >= 1.3)
                        [2.0, 0.0, 0.0, 0.0, 0.0],     # h3: cap delayed storm ramp after tau_week > 1.1
                    ],
                    "b": [1.05, -0.05, -2.90, -2.20],
                },
                {
                    # outputs: [il6_push, ifna_brake, hepatocyte_necrosis, biliary_stasis, alveolar_shunt, direct_shock]
                    "W": [
                        [0.0, 1.0, 1.0, -1.0],
                        [1.0, 0.0, -0.35, 0.35],
                        [0.0, 0.0, 0.0, 0.0],
                        [0.0, 0.0, 0.0, 0.0],
                        [0.0, 0.3, 1.05, -1.05],
                        [0.0, 0.0, 0.0, 0.0],
                    ],
                    "b": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
                },
            ],
        }
        box = DiseaseMechanismBox.from_json(raw_box, where="test_biphasic")
        taus = np.array([[0.15, 0.85], [0.15, 0.85]], dtype=np.float64)  # Day 1 vs Day 6
        sevs = np.array([0.60, 1.80], dtype=np.float64)
        ones = np.ones_like(taus)
        u = box.evaluate_channels(taus, np.log1p(taus), sevs, ones, np.array([[0.2, 0.8], [0.2, 0.8]]))
        # Mild: Day 1 IFN-alpha > 0.8, Day 6 IL-6 stays low (< 0.3)
        self.assertGreater(float(u[0, 1, 0]), 0.80)
        self.assertLess(float(u[0, 0, 1]), 0.30)
        # Severe: Day 1 IFN-alpha > Day 1 IL-6, then Day 6 flips to high IL-6 (> 1.2) and low IFN-alpha (< 0.3)!
        self.assertGreater(float(u[1, 1, 0]), float(u[1, 0, 0]))
        self.assertGreater(float(u[1, 0, 1]), 1.20)
        self.assertLess(float(u[1, 1, 1]), 0.30)
        self.assertGreater(float(u[1, 4, 1]), 1.00)

    def test_registration_contract_and_neural_box_enforced(self) -> None:
        """1. 缺少神经网络 mechanism_box 的旧式卡片直接报错；2. 漏掉任何一个非浴缸词表项加载即报错。"""
        vocab = load_vocab()
        legacy_card = {
            "disease_id": "test_no_nn",
            "parent_group": "test",
            "name_ja": "テスト疾患",
            "name_en": "Test disease",
            "vocab_version": vocab.version,
            "driver_mode": "persistent_lesion",
            "timing_hours": {"onset_window_h": [-72, -12], "ramp_up_h": [6, 24], "fire_decay_hl_h": [6, 18]},
            "channel_drives": {"il6_push": [0.5, 1.2]},
            "action_effects": {},
            "focal_readouts": {},
            "unaffected": list(set(vocab.items.keys()) - set(BATHTUB_SPECS.keys())),
        }
        bad_vocab_card = {
            "disease_id": "test_incomplete",
            "parent_group": "test",
            "name_ja": "テスト疾患",
            "name_en": "Test disease",
            "vocab_version": vocab.version,
            "driver_mode": "persistent_lesion",
            "timing_hours": {"onset_window_h": [-72, -12], "ramp_up_h": [6, 24], "fire_decay_hl_h": [6, 18]},
            "mechanism_box": {
                "form": "nn",
                "description": "Minimal valid ReLU weight box for testing the 277-item registration contract check.",
                "activation": "relu",
                "active_channels": ["il6_push"],
                "layers": [
                    {"W": [[0.0, 0.0, 1.0, 0.0, 0.0]], "b": [0.0]},
                    {"W": [[0.8], [0.0], [0.0], [0.0], [0.0], [0.0]], "b": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]},
                ],
            },
            "action_effects": {},
            "focal_readouts": {},
            "unaffected": ["cough"],  # 故意漏掉其余两百多项
        }
        with tempfile.TemporaryDirectory() as td:
            p_leg = Path(td) / "legacy.json"
            p_leg.write_text(json.dumps(legacy_card), encoding="utf-8")
            with self.assertRaises(BoxFormatError):
                load_disease_card(p_leg, vocab)

            p_bad = Path(td) / "bad.json"
            p_bad.write_text(json.dumps(bad_vocab_card), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_disease_card(p_bad, vocab)


if __name__ == "__main__":
    unittest.main()
