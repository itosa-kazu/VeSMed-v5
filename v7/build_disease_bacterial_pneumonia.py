"""Build isolated V7 DiseaseBlock for bacterial_pneumonia (細菌性肺炎（定型肺炎）).

[历史快照说明（2026-12-13 第三步起）]
从第三步起，病卡数值改由直接编辑 `v7/blocks/diseases/bacterial_pneumonia.json` 维护，
并经 `python -m v7.block_io --refresh-manifest` 刷新指纹；本文件内数值仅为第二步历史快照（保留不删）。

Authored purely from textbook clinical physiology and v7/blocks/state_manual.json:
- Lesion internal state z0 (tau = 8.0h): alveolar bacterial replication / pathogen load.
- Lesion internal state z1 (tau = 32.0h): lobar alveolar consolidation / neutrophilic exudate.
- Etiologic treatment channels (0, 1):
    * ch 0 (a0): beta-lactam / broad-spectrum antimicrobial -> rapidly eradicates z0 (and z1 clears behind it).
    * ch 1 (a1): drainage / source control (e.g., parapneumonic effusion/empyema) -> partially lowers z0 and accelerates z1 resolution.
- Host FiLM modulation on h_indices = (3, 4):
    * h[3] (neutropenia / marrow suppression): worsens alveolar bacterial replication and bacteremia spillover, mildly blunts neutrophilic alveolar consolidation.
    * h[4] (geriatric frailty): mildly worsens bacterial burden, consolidation persistence, hypovolemia, and bacteremia spillover.
- Driven state-line slots: (0, 1, 2, 5, 8, 11, 23)
    * 0: il6_acute_phase
    * 1: bacterial_pamp_neutrophil
    * 2: hypothalamic_fever
    * 5: hypovolemia
    * 8: alveolar_consolidation (mech_2_respiratory couples this into slot 9 hypoxemia & slot 10 tachypnea)
    * 11: airway_pleural_irritation
    * 23: bacteremia_load (thresholded on high alveolar bacterial burden z0 > 0.65)
- Focal binary heads (all verified in vocab/core_vocab.json, driven solely by z0/z1 with negative output bias -5.0 so cured probability < 0.01):
    * purulent_sputum, pleuritic_chest_pain, pulmonary_consolidation,
      crackles, decreased_breath_sounds, pleural_effusion (lag_h=12.0), chills_rigors.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from .block_io import DEFAULT_BLOCKS_DIR, save_disease_block
from .engine_blocks import DiseaseBlock, FocalHead, SparseMLPBlock


def _make_binary_focal_head(
    item_id: str,
    *,
    w_z0: float,
    w_z1: float,
    w_out: float,
    bias_out: float = -5.0,
    lag_h: float = 0.0,
    half_life_h: float = 12.0,
) -> FocalHead:
    """Create a 4->1->1 tanh binary FocalHead driven solely by (z0, z1).

    Input layout: x_fh = [z0, z1, sev, tau_log] (4 dims).
    When z0 = z1 = 0 (cured), tanh(0) = 0 so logit = bias_out (e.g., -5.0 -> p = 0.0067 < 0.01).
    """
    w0 = np.asarray([[w_z0, w_z1, 0.0, 0.0]], dtype=np.float64)
    b0 = np.asarray([0.0], dtype=np.float64)
    w1 = np.asarray([[w_out]], dtype=np.float64)
    b1 = np.asarray([bias_out], dtype=np.float64)
    net = SparseMLPBlock(
        weights=(w0, w1),
        biases=(b0, b1),
        activation="tanh",
    )
    return FocalHead(
        item_id=item_id,
        kind="binary",
        net=net,
        lag_h=lag_h,
        half_life_h=half_life_h,
    )


def build_bacterial_pneumonia_block() -> DiseaseBlock:
    """Construct the V7 DiseaseBlock for typical bacterial pneumonia (細菌性肺炎（定型肺炎）)."""
    # core_net input (6 dims): [z0, z1, sev, tau_log, a0 (beta-lactam), a1 (drainage)]
    # Hidden units (8, activation="relu"):
    #   u0: alveolar bacterial replication drive (suppressed to 0 by beta-lactam a0=1.0)
    #   u1: carrying-capacity saturation knee for z0 (prevents runaway / ceiling lock at 4.0)
    #   u2: lobar consolidation / neutrophilic exudate formation driven by z0 (attenuated by drainage a1)
    #   u3: active bacterial burden passthrough (z0)
    #   u4: active consolidation burden passthrough (z1)
    #   u5: high-burden alveolar-capillary spillover knee (z0 > 0.65 -> bacteremia & septic volume loss)
    #   u6: extensive consolidation knee (z1 > 0.80 -> severe shunt/consolidation & hypovolemia)
    #   u7: systemic inflammatory saturation knee (0.60*z0 + 0.40*z1 > 1.10 -> caps extreme pyrexia/IL-6)
    w0 = np.asarray(
        [
            #   z0,    z1,   sev, tau_log,    a0,    a1
            [0.16,  0.00,  0.82,    0.05, -3.60, -0.28],  # u0: bacterial replication drive
            [0.16,  0.00,  0.82,    0.05, -3.60, -0.28],  # u1: saturation knee (b = -1.35)
            [0.95,  0.05,  0.00,    0.00,  0.00, -0.30],  # u2: consolidation/exudate drive
            [1.00,  0.00,  0.00,    0.00,  0.00,  0.00],  # u3: z0 passthrough
            [0.00,  1.00,  0.00,    0.00,  0.00,  0.00],  # u4: z1 passthrough
            [1.00,  0.00,  0.00,    0.00,  0.00,  0.00],  # u5: bacteremia / spillover knee (b = -0.65)
            [0.00,  1.00,  0.00,    0.00,  0.00,  0.00],  # u6: extensive consolidation knee (b = -0.80)
            [0.60,  0.40,  0.00,    0.00,  0.00,  0.00],  # u7: systemic inflammation saturation (b = -1.10)
        ],
        dtype=np.float64,
    )
    b0 = np.asarray(
        [0.00, -1.35, 0.00, 0.00, 0.00, -0.65, -0.80, -1.10],
        dtype=np.float64,
    )

    # FiLM modulation on host vector h_indices = (3, 4):
    #   h[3] = neutropenia / marrow suppression
    #   h[4] = geriatric frailty / susceptibility
    # Keep film_w_beta = 0.0 so host modulation scales active physiological drives without
    # reactivating negative/suppressed units during antimicrobial cure (a0 = 1.0).
    film_h_indices = (3, 4)
    film_w_gamma = np.asarray(
        [
            # h[3],  h[4]
            [ 0.22,  0.10],  # u0: neutropenia/frailty increase bacterial burden
            [ 0.22,  0.10],  # u1: matched scaling on saturation knee
            [-0.15,  0.05],  # u2: neutropenia mildly blunts neutrophilic exudate; frailty slows clearance
            [ 0.00,  0.00],  # u3: z0 passthrough
            [ 0.00,  0.00],  # u4: z1 passthrough
            [ 0.20,  0.15],  # u5: neutropenia/frailty amplify bacteremia & spillover
            [ 0.00,  0.15],  # u6: frailty worsens extensive consolidation impact
            [ 0.00,  0.00],  # u7: inflammation saturation knee
        ],
        dtype=np.float64,
    )
    film_w_beta = np.zeros((8, 2), dtype=np.float64)

    # core_net outputs (9 dims):
    #   [z0_target, z1_target, du_0, du_1, du_2, du_5, du_8, du_11, du_23]
    write_drive_slots = (0, 1, 2, 5, 8, 11, 23)
    w1 = np.asarray(
        [
            #  u0,    u1,   u2,   u3,   u4,   u5,   u6,    u7
            [1.00, -0.40, 0.00, 0.00, 0.00, 0.00, 0.00,  0.00],  # z0_target (bacterial replication)
            [0.00,  0.00, 1.00, 0.00, 0.00, 0.00, 0.00,  0.00],  # z1_target (lobar consolidation)
            [0.25, -0.10, 0.00, 0.68, 0.16, 0.00, 0.00, -0.16],  # slot 0: il6_acute_phase (fast innate TLR/IL-6 + z0; strictly 0 when a0=1)
            [0.15, -0.06, 0.00, 0.78, 0.08, 0.00, 0.00, -0.15],  # slot 1: bacterial_pamp_neutrophil
            [0.15, -0.06, 0.00, 0.68, 0.12, 0.00, 0.00, -0.22],  # slot 2: hypothalamic_fever
            [0.00,  0.00, 0.00, 0.10, 0.05, 0.25, 0.18,  0.00],  # slot 5: hypovolemia
            [0.00,  0.00, 0.00, 0.14, 0.74, 0.00, 0.18,  0.00],  # slot 8: alveolar_consolidation
            [0.00,  0.00, 0.00, 0.35, 0.75, 0.00, 0.00,  0.00],  # slot 11: airway_pleural_irritation
            [0.00,  0.00, 0.00, 0.00, 0.00, 0.75, 0.00,  0.00],  # slot 23: bacteremia_load
        ],
        dtype=np.float64,
    )
    b1 = np.zeros(2 + len(write_drive_slots), dtype=np.float64)

    core_net = SparseMLPBlock(
        weights=(w0, w1),
        biases=(b0, b1),
        activation="relu",
        film_h_indices=film_h_indices,
        film_w_gamma=film_w_gamma,
        film_w_beta=film_w_beta,
    )

    focal_heads: dict[str, FocalHead] = {
        "purulent_sputum": _make_binary_focal_head(
            "purulent_sputum",
            w_z0=0.55,
            w_z1=0.95,
            w_out=7.40,
            bias_out=-5.0,
            lag_h=2.0,
            half_life_h=12.0,
        ),
        "pleuritic_chest_pain": _make_binary_focal_head(
            "pleuritic_chest_pain",
            w_z0=0.25,
            w_z1=0.95,
            w_out=6.20,
            bias_out=-5.0,
            lag_h=2.0,
            half_life_h=12.0,
        ),
        "pulmonary_consolidation": _make_binary_focal_head(
            "pulmonary_consolidation",
            w_z0=0.15,
            w_z1=1.35,
            w_out=7.40,
            bias_out=-5.0,
            lag_h=4.0,
            half_life_h=12.0,
        ),
        "crackles": _make_binary_focal_head(
            "crackles",
            w_z0=0.15,
            w_z1=1.15,
            w_out=6.80,
            bias_out=-5.0,
            lag_h=2.0,
            half_life_h=12.0,
        ),
        "decreased_breath_sounds": _make_binary_focal_head(
            "decreased_breath_sounds",
            w_z0=0.10,
            w_z1=1.10,
            w_out=6.60,
            bias_out=-5.0,
            lag_h=4.0,
            half_life_h=12.0,
        ),
        "pleural_effusion": _make_binary_focal_head(
            "pleural_effusion",
            w_z0=0.05,
            w_z1=0.85,
            w_out=5.90,
            bias_out=-5.0,
            lag_h=12.0,
            half_life_h=12.0,
        ),
        "chills_rigors": _make_binary_focal_head(
            "chills_rigors",
            w_z0=1.25,
            w_z1=0.10,
            w_out=6.60,
            bias_out=-5.0,
            lag_h=0.0,
            half_life_h=12.0,
        ),
    }

    return DiseaseBlock(
        disease_id="bacterial_pneumonia",
        parent_group="pneumonia",
        name_ja="細菌性肺炎（定型肺炎）",
        name_en="Bacterial pneumonia (typical)",
        read_global_slots=(),
        write_drive_slots=write_drive_slots,
        core_net=core_net,
        tau_z_h=(3.0, 16.0),
        etio_treatment_channels=(0, 1),
        focal_heads=focal_heads,
    )


def _standalone_lesion_check(db: DiseaseBlock) -> None:
    """Verify lesion steady states, cure-to-zero, and focal probabilities without external files."""
    dt_h = 2.0
    n_steps = int(round(16.0 * 24.0 / dt_h)) + 1
    d0 = math.exp(-dt_h / db.tau_z_h[0])
    d1 = math.exp(-dt_h / db.tau_z_h[1])
    h_zero = np.zeros((1, 8), dtype=np.float64)

    def rollout(sev: float, tx_day: float | None = None, h_vec: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        z = np.zeros((1, 2), dtype=np.float64)
        h_use = h_zero if h_vec is None else h_vec
        last_du = np.zeros((1, len(db.write_drive_slots)), dtype=np.float64)
        for step in range(n_steps):
            t_h = step * dt_h
            tau_log = math.log1p(t_h / 24.0)
            a0 = 1.0 if (tx_day is not None and t_h >= tx_day * 24.0) else 0.0
            x = np.asarray([[z[0, 0], z[0, 1], sev, tau_log, a0, 0.0]], dtype=np.float64)
            out = db.core_net.forward(x, h_use)
            z_tgt = np.clip(out[:, :2], 0.0, 4.0)
            z[0, 0] = d0 * z[0, 0] + (1.0 - d0) * z_tgt[0, 0]
            z[0, 1] = d1 * z[0, 1] + (1.0 - d1) * z_tgt[0, 1]
            last_du = out[:, 2:]
        return z[0], last_du[0]

    for sev in (0.6, 1.0, 1.8):
        z_un, du_un = rollout(sev, tx_day=None)
        z_tx, _ = rollout(sev, tx_day=3.0)
        du_map = {s: round(float(v), 3) for s, v in zip(db.write_drive_slots, du_un)}
        print(
            f"sev={sev:.1f} | untreated D16 z=({z_un[0]:.3f}, {z_un[1]:.3f}) du={du_map} "
            f"| Abx@D3 -> D16 z=({z_tx[0]:.4f}, {z_tx[1]:.4f})"
        )

    h_frail = np.zeros((1, 8), dtype=np.float64)
    h_frail[0, 3] = 0.8
    h_frail[0, 4] = 0.7
    z_hf, _ = rollout(1.8, tx_day=None, h_vec=h_frail)
    z_hf_tx, _ = rollout(1.8, tx_day=3.0, h_vec=h_frail)
    print(
        f"sev=1.8 (neutropenia+frailty) | untreated D16 z=({z_hf[0]:.3f}, {z_hf[1]:.3f}) "
        f"| Abx@D3 -> D16 z=({z_hf_tx[0]:.4f}, {z_hf_tx[1]:.4f})"
    )

    x_cured = np.asarray([[0.0, 0.0, 1.0, 2.83]], dtype=np.float64)
    x_mod = np.asarray([[1.06, 1.06, 1.0, 1.39]], dtype=np.float64)
    for iid, fh in sorted(db.focal_heads.items()):
        p_cured = 1.0 / (1.0 + math.exp(-float(fh.net.forward(x_cured)[0, 0])))
        p_mod = 1.0 / (1.0 + math.exp(-float(fh.net.forward(x_mod)[0, 0])))
        print(f"focal {iid:26s} | p(mod)={p_mod:.3f} | p(cured)={p_cured:.4f} | lag_h={fh.lag_h}")


def main() -> None:
    db = build_bacterial_pneumonia_block()
    out_path: Path = DEFAULT_BLOCKS_DIR / "diseases" / "bacterial_pneumonia.json"
    notes = {
        "authored_from": "pure textbook clinical physiology + v7/blocks/state_manual.json",
        "lesion_states": {
            "z0": "alveolar bacterial replication (tau=8.0h)",
            "z1": "lobar alveolar consolidation / neutrophilic exudate (tau=32.0h)",
        },
        "etio_channels": {
            "ch0": "start_betalactam_antibiotics / start_antibiotics (rapidly clears z0)",
            "ch1": "source_control_drainage (assists parapneumonic/empyema z0 & z1 resolution)",
        },
        "film_host_indices": {
            "h[3]": "neutropenia / marrow suppression",
            "h[4]": "geriatric frailty / susceptibility",
        },
    }
    sha = save_disease_block(db, out_path, notes=notes)
    print(f"Saved: {out_path}")
    print(f"SHA256: {sha}")
    print(
        f"Params: total={db.n_params()} "
        f"(core_net={db.core_net.n_params()}, focal_heads={sum(fh.n_params() for fh in db.focal_heads.values())})"
    )
    _standalone_lesion_check(db)


if __name__ == "__main__":
    main()
