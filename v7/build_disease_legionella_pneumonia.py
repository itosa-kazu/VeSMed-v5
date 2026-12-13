"""Build the isolated V7 DiseaseBlock for レジオネラ肺炎 / Legionella pneumonia.

[历史快照说明（2026-12-13 第三步起）]
从第三步起，病卡数值改由直接编辑 `v7/blocks/diseases/legionella_pneumonia.json` 维护，
并经 `python -m v7.block_io --refresh-manifest` 刷新指纹；本文件内数值仅为第二步历史快照（保留不删）。

Pure textbook clinical physiology & pharmacology (no optimizers, no case data):
- Pathogen: Legionella pneumophila (intracellular alveolar macrophage replication).
- Intrinsic beta-lactam resistance: etio_treatment_channels = (2, 1), so beta-lactam
  monotherapy (etio ch 0) has zero clearance effect, whereas atypical coverage
  (macrolide / respiratory fluoroquinolone, etio ch 2) or broad empiric antibiotics
  (etio ch 0 & 2) rapidly clears z0 (tau = 10h) and resolves z1 (tau = 36h) to 0.000.
- State-line drives (8 slots):
    0  il6_acute_phase          (strong CRP / ferritin acute-phase surge)
    1  bacterial_pamp_neutrophil (moderate WBC / PCT elevation)
    2  hypothalamic_fever       (high unremitting fever ~39.3-40.0 degC)
    5  hypovolemia              (mild-moderate dehydration from fever + diarrhea)
    8  alveolar_consolidation   (lobar/multilobar infiltrate -> hypoxemia/tachypnea)
    12 hepatocellular_injury    (mild-moderate transaminitis AST/ALT ~80-220 U/L)
    18 siadh_hyponatremia       (classic SIADH hyponatremia Na ~126-132 mmol/L)
    22 gi_myocyte_injury        (watery diarrhea & myocyte CK elevation)
- Focal heads (6 binary + 2 continuous, all verified in vocab/core_vocab.json):
    Binary: diarrhea, headache, myalgia, ground_glass_opacity,
            pulmonary_consolidation, crackles
    Continuous: serum_sodium (linear, lag 12h, t1/2 24h),
                serum_creatine_kinase (log, lag 6h, t1/2 24h)
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from v7.block_io import DEFAULT_BLOCKS_DIR, save_disease_block
from v7.engine_blocks import DiseaseBlock, FocalHead, SparseMLPBlock


def _make_binary_focal_head(
    item_id: str,
    *,
    w_z0: float,
    w_z1: float,
    slope: float,
    sat_knee: float,
    sat_sub: float,
    b_out: float = -5.0,
    lag_h: float = 0.0,
    half_life_h: float = 12.0,
) -> FocalHead:
    """Construct a 4->2->1 ReLU binary FocalHead driven solely by (z0, z1).

    Input x_fh = [z0, z1, sev, tau_log]. Columns for sev and tau_log are strictly 0
    so that when z0 == 0 and z1 == 0 (healthy / cured), logit == b_out (~ -5.0),
    yielding focal probability sigmoid(-5.0) = 0.0067 < 0.01.
    """
    w1 = np.array(
        [
            [w_z0, w_z1, 0.0, 0.0],
            [w_z0, w_z1, 0.0, 0.0],
        ],
        dtype=np.float64,
    )
    b1 = np.array([0.0, -sat_knee], dtype=np.float64)
    w2 = np.array([[slope, -sat_sub]], dtype=np.float64)
    b2 = np.array([b_out], dtype=np.float64)
    return FocalHead(
        item_id=item_id,
        kind="binary",
        net=SparseMLPBlock(weights=(w1, w2), biases=(b1, b2), activation="relu"),
        lag_h=lag_h,
        half_life_h=half_life_h,
    )


def _make_continuous_focal_head(
    item_id: str,
    *,
    dz_slope: float,
    dz_sat_sub: float,
    p_slope: float,
    p_sat_sub: float,
    sat_knee: float = 1.5,
    p_bias: float = -5.0,
    lag_h: float = 12.0,
    half_life_h: float = 24.0,
) -> FocalHead:
    """Construct a 4->2->2 ReLU continuous FocalHead driven solely by z0.

    Output is [delta_z, p_logit]. Output bias for delta_z is strictly 0.0 and
    h0 = ReLU(z0), h1 = ReLU(z0 - sat_knee), guaranteeing delta_z == 0.0 exactly
    and sigmoid(p_logit) < 0.01 whenever z0 == 0 (healthy / cured).
    """
    w1 = np.array(
        [
            [1.0, 0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0, 0.0],
        ],
        dtype=np.float64,
    )
    b1 = np.array([0.0, -sat_knee], dtype=np.float64)
    w2 = np.array(
        [
            [dz_slope, -dz_sat_sub],
            [p_slope, -p_sat_sub],
        ],
        dtype=np.float64,
    )
    b2 = np.array([0.0, p_bias], dtype=np.float64)
    return FocalHead(
        item_id=item_id,
        kind="continuous",
        net=SparseMLPBlock(weights=(w1, w2), biases=(b1, b2), activation="relu"),
        lag_h=lag_h,
        half_life_h=half_life_h,
    )


def build_legionella_pneumonia_block() -> DiseaseBlock:
    """Construct the textbook V7 DiseaseBlock for レジオネラ肺炎 / Legionella pneumonia."""
    # Inputs to core_net (n_in = 7 <= 8):
    #   [0] z0      : intracellular Legionella pulmonary replication (tau = 10h)
    #   [1] z1      : alveolar & extrapulmonary inflammatory burden (tau = 36h)
    #   [2] sev     : disease severity (mild=0.6, moderate=1.0, severe=1.8)
    #   [3] tau_log : log1p(elapsed_h / 24.0)
    #   [4] a0      : etio ch 2 (atypical macrolide / fluoroquinolone)
    #   [5] a1      : etio ch 1 (drainage; 0 weight for Legionella pneumonia)
    #   [6] s6      : read_global_slots[0] = slot 6 (tissue_hypoperfusion)
    read_global_slots = (6,)
    write_drive_slots = (0, 1, 2, 5, 8, 12, 18, 22)

    # Hidden units (H = 8, activation = "relu"):
    #   h0: active intracellular replication ramp (z0, sev, tau_log, extinguished by a0)
    #   h1: tau_log saturation cap at tau_log >= 1.25 (~Day 2.5) so z0 reaches stable plateau
    #   h2: alveolar & extrapulmonary inflammatory target (z0, z1, mild s6, extinguished by a0)
    #   h3: acute pathogen-driven pyrexia & PAMP drive (0.70*z0 + 0.30*z1)
    #   h4: sustained macrophage IL-6 & alveolar consolidation drive (0.35*z0 + 0.65*z1)
    #   h5: classic SIADH hyponatremia drive (0.40*z0 + 0.60*z1)
    #   h6: extrapulmonary hepatocellular + GI/myocyte + hypovolemia drive (0.45*z0 + 0.55*z1)
    #   h7: severe-disease progression threshold (ReLU(0.50*z0 + 0.50*z1 - 1.10))
    w1 = np.array(
        [
            #   z0,    z1,   sev, tau_log,    a0,   a1,    s6
            [ 0.25,  0.00,  0.72,    0.08, -5.00, 0.00,  0.00],  # h0: acute intracellular replication (zero startup deadzone)
            [ 0.00,  0.00,  0.00,    1.00, -5.00, 0.00,  0.00],  # h1: tau_log plateau cap
            [ 0.82,  0.22,  0.00,    0.00, -3.20, 0.00,  0.08],  # h2: alveolar/extrapulm inflamm
            [ 0.75,  0.25,  0.00,    0.00,  0.00, 0.00,  0.00],  # h3: fast acute-phase IL-6, pyrexia & PAMP
            [ 0.45,  0.55,  0.00,    0.00,  0.00, 0.00,  0.00],  # h4: alveolar consolidation burden
            [ 0.55,  0.45,  0.00,    0.00,  0.00, 0.00,  0.00],  # h5: SIADH hyponatremia
            [ 0.55,  0.45,  0.00,    0.00,  0.00, 0.00,  0.00],  # h6: hepatic / GI-CK / volume
            [ 0.50,  0.50,  0.00,    0.00,  0.00, 0.00,  0.00],  # h7: severe decomp threshold
        ],
        dtype=np.float64,
    )
    b1 = np.array(
        [0.00, -1.25, 0.00, 0.00, 0.00, 0.00, 0.00, -1.10],
        dtype=np.float64,
    )

    # Outputs (n_out = 10):
    #   [0] z0_target
    #   [1] z1_target
    #   [2] du[0]  il6_acute_phase
    #   [3] du[1]  bacterial_pamp_neutrophil
    #   [4] du[2]  hypothalamic_fever
    #   [5] du[5]  hypovolemia
    #   [6] du[8]  alveolar_consolidation
    #   [7] du[12] hepatocellular_injury
    #   [8] du[18] siadh_hyponatremia
    #   [9] du[22] gi_myocyte_injury
    w2 = np.array(
        [
            #   h0,    h1,   h2,   h3,   h4,   h5,   h6,   h7
            [ 1.00, -0.08, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00],  # z0_target
            [ 0.00,  0.00, 1.00, 0.00, 0.00, 0.00, 0.00, 0.00],  # z1_target
            [ 0.28, -0.02, 0.00, 1.00, 0.00, 0.00, 0.00, 0.15],  # du[0]  IL-6 / CRP / ferritin (fast innate h0 + z0; strictly 0 when a0=1)
            [ 0.15, -0.01, 0.00, 0.72, 0.00, 0.00, 0.00, 0.10],  # du[1]  WBC / PCT (moderate bacterial)
            [ 0.20, -0.02, 0.00, 1.12, 0.00, 0.00, 0.00, 0.00],  # du[2]  high fever (~39.3-40C)
            [ 0.00,  0.00, 0.00, 0.00, 0.00, 0.00, 0.52, 0.22],  # du[5]  mild-mod hypovolemia
            [ 0.00,  0.00, 0.00, 0.00, 1.15, 0.00, 0.00, 0.22],  # du[8]  alveolar consolidation
            [ 0.00,  0.00, 0.00, 0.00, 0.00, 0.00, 0.72, 0.12],  # du[12] mild-mod transaminitis
            [ 0.00,  0.00, 0.00, 0.00, 0.00, 0.80, 0.00, 0.10],  # du[18] SIADH hyponatremia
            [ 0.00,  0.00, 0.00, 0.00, 0.00, 0.00, 0.85, 0.28],  # du[22] GI diarrhea & myocyte CK
        ],
        dtype=np.float64,
    )
    b2 = np.zeros(10, dtype=np.float64)

    # FiLM host modulation on h_indices = (4, 5, 7):
    #   h[4]: geriatric frailty / susceptibility
    #   h[5]: individual inflammatory reactivity
    #   h[7]: hyponatremia & fluid vulnerability
    # Note: h0 and h1 share identical FiLM gamma so tau_log cap stays drift-free for all h;
    # film_w_beta is strictly 0 so cure-to-zero (a0=1 -> z=0 -> du=0) holds for all hosts.
    film_h_indices = (4, 5, 7)
    film_w_gamma = np.array(
        [
            # h[4], h[5], h[7]
            [ 0.10, 0.00, 0.00],  # h0: frail hosts sustain modestly higher intracellular load
            [ 0.10, 0.00, 0.00],  # h1: matched to h0 to preserve exact tau_log plateau
            [ 0.08, 0.15, 0.00],  # h2: frailty + inflammatory reactivity modulate z1
            [ 0.00, 0.15, 0.00],  # h3: inflammatory reactivity modulates pyrexia/PAMP
            [ 0.08, 0.15, 0.00],  # h4: inflammatory reactivity modulates IL-6/consolidation
            [ 0.05, 0.00, 0.22],  # h5: hyponatremia vulnerability amplifies SIADH
            [ 0.08, 0.05, 0.00],  # h6: frailty mildly amplifies extrapulmonary GI/CK/liver
            [ 0.10, 0.10, 0.00],  # h7: severe decompensation sensitivity
        ],
        dtype=np.float64,
    )
    film_w_beta = np.zeros_like(film_w_gamma)

    core_net = SparseMLPBlock(
        weights=(w1, w2),
        biases=(b1, b2),
        activation="relu",
        film_h_indices=film_h_indices,
        film_w_gamma=film_w_gamma,
        film_w_beta=film_w_beta,
    )

    # Focal heads (all item_ids verified in vocab/core_vocab.json):
    focal_heads: dict[str, FocalHead] = {
        # Extrapulmonary GI / neuro / myocyte clinical signature
        "diarrhea": _make_binary_focal_head(
            "diarrhea",
            w_z0=0.55,
            w_z1=0.45,
            slope=7.2,
            sat_knee=0.80,
            sat_sub=5.6,
            b_out=-5.0,
            lag_h=0.0,
            half_life_h=12.0,
        ),
        "headache": _make_binary_focal_head(
            "headache",
            w_z0=0.60,
            w_z1=0.40,
            slope=7.2,
            sat_knee=0.80,
            sat_sub=5.8,
            b_out=-5.0,
            lag_h=0.0,
            half_life_h=12.0,
        ),
        "myalgia": _make_binary_focal_head(
            "myalgia",
            w_z0=0.50,
            w_z1=0.50,
            slope=7.4,
            sat_knee=0.80,
            sat_sub=5.8,
            b_out=-5.0,
            lag_h=0.0,
            half_life_h=12.0,
        ),
        # Pulmonary radiographic & auscultatory signature
        "ground_glass_opacity": _make_binary_focal_head(
            "ground_glass_opacity",
            w_z0=0.45,
            w_z1=0.55,
            slope=8.2,
            sat_knee=0.80,
            sat_sub=6.4,
            b_out=-5.0,
            lag_h=4.0,
            half_life_h=24.0,
        ),
        "pulmonary_consolidation": _make_binary_focal_head(
            "pulmonary_consolidation",
            w_z0=0.30,
            w_z1=0.70,
            slope=6.2,
            sat_knee=1.0,
            sat_sub=4.2,
            b_out=-5.0,
            lag_h=4.0,
            half_life_h=24.0,
        ),
        "crackles": _make_binary_focal_head(
            "crackles",
            w_z0=0.35,
            w_z1=0.65,
            slope=5.6,
            sat_knee=1.0,
            sat_sub=3.8,
            b_out=-5.0,
            lag_h=2.0,
            half_life_h=12.0,
        ),
        # Continuous focal heads reinforcing classic Legionella hyponatremia & CK elevation
        "serum_sodium": _make_continuous_focal_head(
            "serum_sodium",
            dz_slope=-3.4,
            dz_sat_sub=-1.2,  # effective output: -3.4*ReLU(z0) + 1.2*ReLU(z0 - 1.5)
            p_slope=5.8,
            p_sat_sub=3.0,
            sat_knee=1.5,
            p_bias=-5.0,
            lag_h=12.0,
            half_life_h=24.0,
        ),
        "serum_creatine_kinase": _make_continuous_focal_head(
            "serum_creatine_kinase",
            dz_slope=0.55,
            dz_sat_sub=0.10,  # effective output (ln scale): +0.55*ReLU(z0) - 0.10*ReLU(z0 - 1.5)
            p_slope=4.8,
            p_sat_sub=2.4,
            sat_knee=1.5,
            p_bias=-5.0,
            lag_h=6.0,
            half_life_h=24.0,
        ),
    }

    return DiseaseBlock(
        disease_id="legionella_pneumonia",
        parent_group="pneumonia",
        name_ja="レジオネラ肺炎",
        name_en="Legionella pneumonia",
        read_global_slots=read_global_slots,
        write_drive_slots=write_drive_slots,
        core_net=core_net,
        tau_z_h=(3.0, 18.0),
        etio_treatment_channels=(2, 1),
        focal_heads=focal_heads,
    )


def _standalone_lesion_rollout(
    db: DiseaseBlock,
    *,
    sev: float,
    tx_ch: int | None = None,
    tx_start_h: float = 48.0,
    end_h: float = 384.0,
    dt_h: float = 2.0,
) -> tuple[float, float, np.ndarray]:
    """Pure standalone ODE check of (z0, z1) & du using only the DiseaseBlock itself."""
    z = np.zeros((1, 2), dtype=np.float64)
    h = np.zeros((1, 8), dtype=np.float64)
    z_dec = np.array(
        [[math.exp(-dt_h / db.tau_z_h[0]), math.exp(-dt_h / db.tau_z_h[1])]],
        dtype=np.float64,
    )
    c0, c1 = db.etio_treatment_channels
    du_last = np.zeros(len(db.write_drive_slots), dtype=np.float64)
    n_steps = int(round(end_h / dt_h)) + 1
    for step in range(n_steps):
        t_h = step * dt_h
        tau_log = math.log1p(t_h / 24.0)
        a0 = 1.0 if (tx_ch == c0 and t_h >= tx_start_h - 1e-9) else 0.0
        a1 = 1.0 if (tx_ch == c1 and t_h >= tx_start_h - 1e-9) else 0.0
        x = np.array([[z[0, 0], z[0, 1], sev, tau_log, a0, a1, 0.0]], dtype=np.float64)
        out = db.core_net.forward(x, h)
        z_target = np.clip(out[:, :2], 0.0, 4.0)
        z = z_dec * z + (1.0 - z_dec) * z_target
        du_last = out[0, 2:]
    return float(z[0, 0]), float(z[0, 1]), du_last


def main() -> None:
    db = build_legionella_pneumonia_block()
    out_path = Path(DEFAULT_BLOCKS_DIR) / "diseases" / f"{db.disease_id}.json"
    notes = {
        "authored_from": "pure_textbook_clinical_physiology",
        "clinical_summary": (
            "レジオネラ肺炎 / Legionella pneumonia: intracellular alveolar macrophage "
            "infection intrinsically resistant to beta-lactams (etio ch 0) and cleared by "
            "atypical coverage (macrolide/fluoroquinolone, etio ch 2). Characterized by "
            "high fever, marked CRP/ferritin elevation, lobar/GGO consolidation, SIADH "
            "hyponatremia, mild-moderate hepatocellular transaminitis, watery diarrhea, "
            "headache, myalgia, and CK elevation."
        ),
        "etio_treatment_channels": "a0=ch2 (atypical antimicrobial), a1=ch1 (drainage, 0 weight)",
    }
    sha = save_disease_block(db, out_path, notes=notes)

    print(f"Saved: {out_path}")
    print(f"SHA256: {sha}")
    print(f"Total params: {db.n_params()} (core_net={db.core_net.n_params()}, focal_heads={sum(fh.n_params() for fh in db.focal_heads.values())})")
    for sev in (0.6, 1.0, 1.8):
        z0_u, z1_u, du_u = _standalone_lesion_rollout(db, sev=sev, tx_ch=None)
        z0_bl, z1_bl, _ = _standalone_lesion_rollout(db, sev=sev, tx_ch=0, tx_start_h=48.0)
        z0_at, z1_at, _ = _standalone_lesion_rollout(db, sev=sev, tx_ch=2, tx_start_h=48.0)
        print(
            f"sev={sev:.1f} Day16 | untreated z=({z0_u:.3f},{z1_u:.3f}) "
            f"| beta-lactam(ch0) z=({z0_bl:.3f},{z1_bl:.3f}) "
            f"| atypical(ch2) z=({z0_at:.4f},{z1_at:.4f})"
        )
        print(f"        untreated du({list(db.write_drive_slots)}): {np.round(du_u, 2).tolist()}")

    # Verify cured zero behavior on all focal heads
    x_zero = np.array([[0.0, 0.0, 1.0, 2.5]], dtype=np.float64)
    for iid, fh in sorted(db.focal_heads.items()):
        out_f = fh.net.forward(x_zero)
        if fh.kind == "binary":
            p0 = 1.0 / (1.0 + math.exp(-float(out_f[0, 0])))
            assert p0 < 0.01, f"{iid}: cured p={p0:.4f} >= 0.01"
        else:
            dz0 = float(out_f[0, 0])
            p0 = 1.0 / (1.0 + math.exp(-float(out_f[0, 1])))
            assert abs(dz0) < 1e-12, f"{iid}: cured delta_z={dz0} != 0"
            assert p0 < 0.01, f"{iid}: cured p={p0:.4f} >= 0.01"
    print("Focal-head cured zero checks: ALL PASS")


if __name__ == "__main__":
    main()
