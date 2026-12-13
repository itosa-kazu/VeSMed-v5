"""VeSMed V7 孤立疾病块构造：急性胆管炎 / Acute cholangitis（纯教科书臨床生理 + TG18 病態生理）.

[历史快照说明（2026-12-13 第三步起）]
从第三步起，病卡数值改由直接编辑 `v7/blocks/diseases/acute_cholangitis.json` 维护，
并经 `python -m v7.block_io --refresh-manifest` 刷新指纹；本文件内数值仅为第二步历史快照（保留不删）。

厳格隔離設計（Zero-Patch, 最適化器不使用, 症例データ非参照）:
- 2 状態病巣モデル:
  - z0 (tau_z = 8.0 h): 上行性胆道細菌感染・敗血症負荷 (Ascending biliary bacterial infection / sepsis load)
  - z1 (tau_z = 20.0 h): 機械的胆道閉塞・胆管内圧上昇 (Mechanical biliary obstruction / intraductal hypertension)
- 治療チャネル etio_treatment_channels = (0, 1)（Tokyo Guidelines TG18 病態生理）:
  - a0 (etio ch 0 = β-ラクタム/広域抗菌薬): z0 を約 55–60% 部分抑制するが、機械的閉塞 z1 は解除しない。
  - a1 (etio ch 1 = ERCP 胆道ドレナージ / ソースコントロール): 機械的閉塞 z1 -> 0 を直ちに解除し、
    停滞胆汁の排除とともに上行性感染 z0 -> 0 も速やかに完全寛解させる（単独または抗菌薬併用で Day 16 に < 0.05）。
- 状態線推力 write_drive_slots = (0, 1, 2, 5, 12, 13, 14, 23):
  - 0: il6_acute_phase (全身 IL-6 / CRP)
  - 1: bacterial_pamp_neutrophil (グラム陰性菌 PAMP -> WBC / PCT)
  - 2: hypothalamic_fever (弛張熱・高熱, Charcot 三徴)
  - 5: hypovolemia (嘔吐・経口摂取低下・敗血症性体液喪失)
  - 12: hepatocellular_injury (総胆管結石嵌頓早期の一過性 AST/ALT 上昇 + 持続的うっ滞性肝障害)
  - 13: biliary_cholestasis (高度胆汁うっ滞 Bil / ALP / GGT, 主として z1 駆動)
  - 14: biliary_sepsis_translocation (胆管壁炎症・右季肋部痛・胆道静脈逆流)
  - 23: bacteremia_load (胆道内圧上昇＋感染の相乗による高負荷グラム陰性菌血症)
  - 肺スロット (8–11) および尿路スロット (17) には一切推力を出さない。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .block_io import DEFAULT_BLOCKS_DIR, save_disease_block
from .engine_blocks import DiseaseBlock, FocalHead, SparseMLPBlock


def _make_binary_focal_head(
    item_id: str,
    *,
    w_z0: float,
    w_z1: float,
    cap: float,
    slope: float,
    cap_slope: float,
    bias_out: float = -5.0,
    lag_h: float = 0.0,
    half_life_h: float = 12.0,
) -> FocalHead:
    """構築 4 -> (2,) -> 1 の区分線形飽和 ReLU 局所二値ヘッド（x_fh = [z0, z1, sev, tau_log]）.

    sev・tau_log への重みは厳密に 0 とし、出力バイアスを -4.9 ～ -5.1 に設定することで、
    治癒時 (z0 = z1 = 0) の局所確率を sigmoid(bias_out) < 0.01 に厳密保証する。
    """
    w1 = np.asarray(
        [
            [w_z0, w_z1, 0.0, 0.0],
            [w_z0, w_z1, 0.0, 0.0],
        ],
        dtype=np.float64,
    )
    b1 = np.asarray([0.0, -cap], dtype=np.float64)
    w2 = np.asarray([[slope, -cap_slope]], dtype=np.float64)
    b2 = np.asarray([bias_out], dtype=np.float64)
    net = SparseMLPBlock(
        weights=(w1, w2),
        biases=(b1, b2),
        activation="relu",
    )
    return FocalHead(
        item_id=item_id,
        kind="binary",
        net=net,
        lag_h=lag_h,
        half_life_h=half_life_h,
    )


def build_acute_cholangitis_block() -> DiseaseBlock:
    """急性胆管炎 (Acute cholangitis) の V7 DiseaseBlock を純教科書の病態生理から構築する。"""
    # core_net 入力 (6 維): [z0, z1, sev, tau_log, a0, a1]
    #   z0: 上行性細菌感染負荷
    #   z1: 機械的胆道閉塞・胆管内圧上昇
    #   sev: 重症度 (0.6=軽症 Grade I, 1.0=中等症 Grade II, 1.8=重症 Grade III)
    #   tau_log: log1p(発症後経過時間 / 24h)
    #   a0: etio ch 0 = β-ラクタム / 広域抗菌薬
    #   a1: etio ch 1 = ERCP 胆道ドレナージ / ソースコントロール
    #
    # 隠れ層 (9 ユニット, ReLU):
    #   h0: relu(sev)                                          線形重症度
    #   h1: relu(sev - 1.2)                                    重症域ソフト飽和キャップ
    #   h2: relu(z0)                                           現在の細菌感染負荷 (FiLM 修飾)
    #   h3: relu(z1)                                           現在の機械的胆道閉塞 (FiLM 修飾)
    #   h4: relu(a1)                                           ERCP ドレナージ介入
    #   h5: relu(0.25*sev + 0.42*z1 + 2.2*a0 - 2.2)            抗菌薬による z0 の約 57–60% 比例抑制
    #   h6: relu(0.75*z1 - 0.30*tau_log)                       結石嵌頓早期の急性肝細胞逸脱スパイク (AST/ALT)
    #   h7: relu(0.45*z0 + 0.45*z1 - 0.85)                     高内圧＋感染の胆道静脈逆流 (cholangio-venous reflux)
    #   h8: relu(z0 + z1 - 2.2)                                最重症域の全身炎症ソフト飽和ブレーキ
    w1 = np.asarray(
        [
            [0.00, 0.00, 1.00, 0.00, 0.00, 0.00],  # h0: sev
            [0.00, 0.00, 1.00, 0.00, 0.00, 0.00],  # h1: sev - 1.2
            [1.00, 0.00, 0.00, 0.00, 0.00, 0.00],  # h2: z0
            [0.00, 1.00, 0.00, 0.00, 0.00, 0.00],  # h3: z1
            [0.00, 0.00, 0.00, 0.00, 0.00, 1.00],  # h4: a1 (ERCP)
            [0.00, 0.42, 0.25, 0.00, 2.20, 0.00],  # h5: Abx proportional z0 suppression
            [0.00, 0.75, 0.00, -0.30, 0.00, 0.00],  # h6: early stone-impaction AST/ALT surge
            [0.45, 0.45, 0.00, 0.00, 0.00, 0.00],  # h7: cholangio-venous reflux synergy
            [1.00, 1.00, 0.00, 0.00, 0.00, 0.00],  # h8: high-severity systemic saturation brake
        ],
        dtype=np.float64,
    )
    b1 = np.asarray(
        [0.0, -1.2, 0.0, 0.0, 0.0, -2.2, 0.0, -0.85, -2.2],
        dtype=np.float64,
    )

    # FiLM 宿主修飾: h[1]=肝硬変予備能低下 (Kupffer 細胞クリアランス低下・うっ滞増悪),
    #               h[4]=高齢虚弱 (感染・菌血症脆弱性増大)。
    # beta は厳密に 0 に保ち、治癒時 (z0=z1=0) のゼロ帰着不変量を全宿主表現型で保証する。
    film_h_indices = (1, 4)
    film_w_gamma = np.asarray(
        [
            [0.00, 0.00],  # h0
            [0.00, 0.00],  # h1
            [0.10, 0.08],  # h2 (z0)
            [0.12, 0.04],  # h3 (z1)
            [0.00, 0.00],  # h4 (ERCP)
            [0.00, 0.00],  # h5 (Abx)
            [0.00, 0.00],  # h6
            [0.06, 0.06],  # h7 (reflux)
            [0.00, 0.00],  # h8
        ],
        dtype=np.float64,
    )
    film_w_beta = np.zeros_like(film_w_gamma)

    # 出力 (10 維): [z0_target, z1_target, du[0], du[1], du[2], du[5], du[12], du[13], du[14], du[23]]
    write_drive_slots = (0, 1, 2, 5, 12, 13, 14, 23)
    w2 = np.asarray(
        [
            # h0     h1     h2     h3     h4     h5     h6     h7     h8
            [0.85, -0.30, 0.00, 0.25, -1.50, -1.00, 0.00, 0.00, 0.00],  # z0_target (上行性感染: 快速起病 + 胆汁うっ滞維持)
            [1.15, -0.48, 0.00, 0.00, -3.50, 0.00, 0.00, 0.00, 0.00],   # z1_target (機械的閉塞; a0 非解除)
            [0.00, 0.00, 0.56, 0.06, 0.00, 0.00, 0.00, 0.00, -0.22],    # slot 0:  il6_acute_phase (Grade II textbook CRP ~170-200 mg/L, t50% ~46-50h)
            [0.00, 0.00, 0.90, 0.08, 0.00, 0.00, 0.00, 0.00, -0.14],    # slot 1:  bacterial_pamp_neutrophil
            [0.00, 0.00, 0.85, 0.00, 0.00, 0.00, 0.00, 0.00, -0.14],    # slot 2:  hypothalamic_fever
            [0.00, 0.00, 0.32, 0.16, 0.00, 0.00, 0.00, 0.00, -0.06],    # slot 5:  hypovolemia
            [0.00, 0.00, 0.15, 0.36, 0.00, 0.00, 0.85, 0.00, 0.00],     # slot 12: hepatocellular_injury
            [0.00, 0.00, 0.10, 1.05, 0.00, 0.00, 0.00, 0.00, 0.00],     # slot 13: biliary_cholestasis
            [0.00, 0.00, 0.55, 0.50, 0.00, 0.00, 0.00, 0.15, 0.00],     # slot 14: biliary_sepsis_translocation
            [0.00, 0.00, 0.55, 0.10, 0.00, 0.00, 0.00, 0.32, 0.00],     # slot 23: bacteremia_load
        ],
        dtype=np.float64,
    )
    b2 = np.zeros(2 + len(write_drive_slots), dtype=np.float64)

    core_net = SparseMLPBlock(
        weights=(w1, w2),
        biases=(b1, b2),
        activation="relu",
        film_h_indices=film_h_indices,
        film_w_gamma=film_w_gamma,
        film_w_beta=film_w_beta,
    )

    # 局所二値ヘッド（全 ID は vocab/core_vocab.json で確認済み）:
    # - 閉塞主導 (z1): biliary_duct_dilation, jaundice
    # - 感染主導 (z0): chills_rigors, gram_negative_bacteremia
    # - 閉塞＋炎症混合 (z0 + z1): right_upper_quadrant_pain, right_upper_quadrant_tenderness, nausea, vomiting
    focal_heads: dict[str, FocalHead] = {
        "biliary_duct_dilation": _make_binary_focal_head(
            "biliary_duct_dilation",
            w_z0=0.10,
            w_z1=1.00,
            cap=1.20,
            slope=7.80,
            cap_slope=4.50,
            bias_out=-5.00,
            lag_h=2.0,
        ),
        "jaundice": _make_binary_focal_head(
            "jaundice",
            w_z0=0.10,
            w_z1=1.00,
            cap=1.20,
            slope=6.40,
            cap_slope=3.50,
            bias_out=-5.00,
            lag_h=6.0,
        ),
        "right_upper_quadrant_pain": _make_binary_focal_head(
            "right_upper_quadrant_pain",
            w_z0=0.45,
            w_z1=0.65,
            cap=1.20,
            slope=6.80,
            cap_slope=4.00,
            bias_out=-5.00,
            lag_h=0.0,
        ),
        "right_upper_quadrant_tenderness": _make_binary_focal_head(
            "right_upper_quadrant_tenderness",
            w_z0=0.50,
            w_z1=0.60,
            cap=1.20,
            slope=6.60,
            cap_slope=3.80,
            bias_out=-5.00,
            lag_h=0.0,
        ),
        "chills_rigors": _make_binary_focal_head(
            "chills_rigors",
            w_z0=1.00,
            w_z1=0.10,
            cap=1.20,
            slope=6.20,
            cap_slope=3.50,
            bias_out=-5.00,
            lag_h=0.0,
        ),
        "gram_negative_bacteremia": _make_binary_focal_head(
            "gram_negative_bacteremia",
            w_z0=0.90,
            w_z1=0.15,
            cap=1.30,
            slope=5.40,
            cap_slope=2.80,
            bias_out=-5.10,
            lag_h=0.0,
        ),
        "nausea": _make_binary_focal_head(
            "nausea",
            w_z0=0.45,
            w_z1=0.55,
            cap=1.20,
            slope=5.60,
            cap_slope=3.20,
            bias_out=-4.90,
            lag_h=0.0,
        ),
        "vomiting": _make_binary_focal_head(
            "vomiting",
            w_z0=0.40,
            w_z1=0.55,
            cap=1.20,
            slope=5.20,
            cap_slope=3.00,
            bias_out=-5.00,
            lag_h=0.0,
        ),
    }

    return DiseaseBlock(
        disease_id="acute_cholangitis",
        parent_group="biliary_disease",
        name_ja="急性胆管炎",
        name_en="Acute cholangitis",
        read_global_slots=(),
        write_drive_slots=write_drive_slots,
        core_net=core_net,
        tau_z_h=(3.0, 10.0),
        etio_treatment_channels=(0, 1),
        focal_heads=focal_heads,
    )


def main() -> Path:
    db = build_acute_cholangitis_block()
    out_path = DEFAULT_BLOCKS_DIR / "diseases" / "acute_cholangitis.json"
    notes = {
        "authoring_mode": "isolated_textbook_physiology_zero_patch",
        "clinical_framework": "Tokyo Guidelines (TG18) / Charcot triad / Reynolds pentad",
        "lesion_states": {
            "z0": "Ascending biliary bacterial infection / sepsis load (tau=8h; partially suppressed ~57-60% by Abx ch 0; fully resolved with ERCP ch 1)",
            "z1": "Mechanical biliary obstruction / intraductal hypertension (tau=20h; unrelieved by Abx ch 0; relieved to 0 by ERCP ch 1)",
        },
        "etio_channels": {
            "0": "start_betalactam_antibiotics / start_antibiotics",
            "1": "ercp_biliary_drainage / source_control_drainage",
        },
    }
    sha = save_disease_block(db, out_path, notes=notes)
    print(f"Saved {out_path} (n_params={db.n_params()}, core={db.core_net.n_params()}, focal={len(db.focal_heads)}, sha256={sha[:12]})")
    return out_path


if __name__ == "__main__":
    main()
