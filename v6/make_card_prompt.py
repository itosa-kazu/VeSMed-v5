"""生成只含病名（English + 日本語）与神经网络权重盒规格的 V6 疾病卡盲蒸提示词，并提供带前向生理探针的校验器。"""
from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np

from vocab.vocab import Vocab, load_vocab

from .boxes import DISEASE_BOX_INPUTS, ORGAN_CHANNELS
from .fast_kernel import LatentGridSpec, simulate_card_batch
from .physiology import BATHTUB_SPECS
from .schema import (
    DiseaseCard,
    MICROBE_GROUP_IDS,
    MICROBE_GROUP_LABELS,
    V6ActionEvent,
    V6Exposure,
    V6_ACTIONS,
    V6Patient,
    load_disease_card,
    load_v6_vocab,
)


def build_prompt(disease_id: str, name_en: str, name_ja: str, parent_group: str) -> str:
    vocab = load_v6_vocab()
    bathtub_lines = [
        f"  - {k}: half_life={s.half_life_h}h, lag={s.lag_h}h, basal={s.basal} ({vocab.items[k].unit}, {vocab.items[k].name_ja} / {vocab.items[k].name_en})"
        for k, s in BATHTUB_SPECS.items()
    ]
    non_bathtub_cont = []
    non_bathtub_bin = []
    for k, it in vocab.items.items():
        if k in BATHTUB_SPECS:
            continue
        if it.kind == "continuous":
            non_bathtub_cont.append(
                f"  - {k} ({it.unit}, healthy={it.healthy_range}, log={it.log_scale}): {it.name_ja} / {it.name_en}"
            )
        elif it.kind == "binary":
            non_bathtub_bin.append(f"  - {k} (prev={it.healthy_prevalence}): {it.name_ja} / {it.name_en}")

    actions_lines = [
        f"  - {aid}: {a.name_ja} / {a.name_en}"
        for aid, a in V6_ACTIONS.items()
    ]
    microbe_lines = [
        f"  - {mid}: {MICROBE_GROUP_LABELS[mid][0]} / {MICROBE_GROUP_LABELS[mid][1]}"
        for mid in MICROBE_GROUP_IDS
    ]
    context_lines = [
        f"  - {k} (prev={it.healthy_prevalence}): {it.name_ja} / {it.name_en}"
        for k, it in vocab.items.items()
        if it.category == "context"
    ]

    return f"""# VeSMed V6 Weight-Space Neural Disease Box Distillation (Blind — Disease Name Only)

Target disease ONLY:
- disease_id: `{disease_id}`
- parent_group: `{parent_group}`
- name_en: "{name_en}"
- name_ja: "{name_ja}"

STRICT BLINDNESS & WEIGHT-SPACE RULES:
1. Do NOT read any patient case files (`research/`, `distillations/cases/`, `experiments/`), other disease cards, `stories/`, or `RESULTS*.md`. Use ONLY your own medical & physiological knowledge of `{name_ja} / {name_en}`.
2. Write ONLY `v6/cards/{disease_id}.json`. Do NOT include `first_line`, `preferred`, or any therapy preference label.
3. No optimizer / no gradient fitting on data: author the neural network weight matrices (`W`, `b`) inside `"mechanism_box"` directly by Weight-Space Programming!
4. Run `python -m v6.make_card_prompt --validate v6/cards/{disease_id}.json` to inspect the forward trajectory probe table (mild / moderate / severe / post-treatment channels & organ labs) and verify all hard constraints; refine your weights (`W`, `b`) until the forward physiological behavior matches textbook pathophysiology of `{name_ja} / {name_en}`.

## Neural Grey-Box Wiring (`mechanism_box`)

Inside `"mechanism_box"`, you author an MLP (`"form": "nn"`, `"activation": "relu"` or `"tanh"`, 1–2 hidden layers of width 6–24, plus output layer of size 6):
- **5 Named Inputs (`inputs`, in exact order)**:
  0. `tau_week`: `min(max(t - t_onset, 0) / 168.0, 4.0)` in `[0, 4.0]` (acute day-to-week clock: `0.14` = 24h, `0.43` = Day 3, `1.0` = Day 7, `2.0` = Day 14).
  1. `tau_log_month`: `ln(1 + max(t - t_onset, 0) / 168.0)` in `[0, ~3.5]` (subacute-to-multi-month clock: `0.69` = 1 wk, `1.61` = 1 mo, `2.56` = 3 mo).
  2. `severity`: latent episode severity (`0.55` mild, `1.00~1.15` typical hospitalized moderate, `1.55~2.10` severe/critical).
  3. `lesion_drive`: active causal lesion/exposure state in `[0, 1]` (ramps up after onset; drops toward `residual_drive` when relieved by an effective doctor action).
  4. `untreated_integral`: 96h leaky integral of active lesion persistence in `[0, 1]` (rises toward `1.0` when disease persists unrelieved over several days).
- **6 Named Upstream Physiological Channels (`outputs`, in exact order)**:
  0. `il6_push` (systemic IL-6/TNF-alpha inflammatory drive)
  1. `ifna_brake` (Type-I IFN-alpha viral/autoimmune brake)
  2. `hepatocyte_necrosis` (hepatocellular membrane leak / necrosis)
  3. `biliary_stasis` (cholestasis / biliary outflow obstruction pressure)
  4. `alveolar_shunt` (pulmonary consolidation/edema gas-exchange impairment)
  5. `direct_shock` (direct toxin/distributive circulatory shock drive)
- **Causal Outer Gate (fixed code)**:
  `u_c(t) = clip(lesion_drive(t) * relu(MLP(x(t))_c) * active_mask_c, 0.0, 3.0)`
  Only channels listed in `"active_channels"` are unmasked; every declared channel in `"active_channels"` MUST reach `>= 0.04` somewhere on the physiological grid, and total peak drive at `severity = 1.85` must be `>=` peak drive at `severity = 0.60`.

### Weight-Space Circuit Idioms (How to use hidden ReLU/tanh neurons)
Unlike rigid 1D curves, your hidden neurons (`W1, b1`, `W2, b2`) can express rich clinical dynamics:
- **Biphasic / Phase-Shifted Channels** (e.g. early `ifna_brake` peaking Days 1–4 then waning, while `il6_push` & `alveolar_shunt` surge in Days 5–10 ONLY when `severity > 1.1`): use hidden ReLU hinges like `relu(1.2 - 1.3 * tau_week)` for early phase and `relu(1.4 * (tau_week - 0.35) + 1.1 * (severity - 1.0)) - relu(1.4 * (tau_week - 1.3))` for delayed severe hyperinflammatory phase!
- **Severity-Thresholded Complications** (e.g. secondary `hepatocyte_necrosis` or `direct_shock` appearing predominantly in severe disease or prolonged `untreated_integral`, while mild cases stay near 0): use `relu(a * (severity - 1.05) + b * untreated_integral)`.
- **Acute vs Slow-Cumulative Trajectories** (e.g. DILI or biliary obstruction): combine acute sensitivity on `lesion_drive` + progressive accumulation on `tau_log_month` and `untreated_integral` so both rapid-onset and multi-week courses generate realistic enzyme magnitudes.

## Organ Faucet Reference Magnitudes (Downstream of your 6 channels)
- `il6_push`: `0.3` -> CRP ~50 mg/L, WBC ~11; `0.85` -> CRP ~160 mg/L, WBC ~16.5, PCT ~3.5; `1.5+` -> CRP ~280+ mg/L, triggers septic-shock domino (`il6 > 1.35`).
- `ifna_brake`: `1.0` suppresses hepatic CRP by ~50% and PCT by ~80% and restrains marrow WBC (even mild leukopenia) while still driving fever (~38.7 degC).
- `hepatocyte_necrosis`: `0.3` -> ALT ~320 U/L; `1.0` -> ALT ~1150 U/L, AST ~1050 U/L; `1.8` -> ALT ~2200+ U/L, elevated bilirubin & PT-INR.
- `biliary_stasis`: `0.4` -> ALP ~300 U/L, T-Bil ~3.5 mg/dL; `1.0` -> ALP ~600 U/L, GGT ~480 U/L, T-Bil ~8.2 mg/dL (also automatically triggers transient early ALT/AST back-pressure spike via 60h organ adaptation).
- `alveolar_shunt`: `0.5` -> SpO2 ~93%, P/F ~320; `1.0` -> SpO2 ~89%, P/F ~265, RR ~23; `1.7` -> ARDS range P/F < 160, SpO2 < 83%.
- `direct_shock`: `0.5` -> lactate ~3.8, SBP ~95; `1.2` -> lactate ~8+, SBP < 80.

## Exact JSON Schema

```json
{{
  "disease_id": "{disease_id}",
  "parent_group": "{parent_group}",
  "name_ja": "{name_ja}",
  "name_en": "{name_en}",
  "vocab_version": "{vocab.version}",
  "distilled_from": "disease name only; v6 weight-space neural grey-box + vocab/core_vocab.json {vocab.version}",
  "mechanism_summary": "1-2 sentence bilingual summary (日本語 / English)",
  "driver_mode": "persistent_lesion | self_limited | exposure",
  "timing_hours": {{
    "onset_window_h": [-240.0, -12.0],
    "ramp_up_h": [6.0, 36.0],
    "fire_decay_hl_h": [6.0, 24.0],
    "plateau_h": [72.0, 192.0],
    "carryover_h": [12.0, 48.0]
  }},
  "mechanism_box": {{
    "form": "nn",
    "description": "Explain what each hidden neuron group computes physiologically for {name_ja} / {name_en}...",
    "activation": "relu",
    "inputs": {json.dumps(list(DISEASE_BOX_INPUTS))},
    "outputs": {json.dumps(list(ORGAN_CHANNELS))},
    "active_channels": ["il6_push"],
    "layers": [
      {{"W": [[0.0, 0.0, 1.0, 0.0, 0.0]], "b": [0.0]}},
      {{"W": [[1.0], [0.0], [0.0], [0.0], [0.0], [0.0]], "b": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]}}
    ]
  }},
  "action_effects": {{
    "<action_id>": {{"residual_drive": 0.0, "p_effective": 0.90, "lag_h": 4.0}}
  }},
  "pathogen_distribution": {{}},
  "context_priors": {{
    "<context_item_id>": 1.00
  }},
  "focal_readouts": {{
    "<binary_item_id>": {{"kind": "binary", "p_present": 0.75, "lag_h": 0.0}},
    "<cont_item_id>": {{"kind": "continuous_up", "peak_range": [low, high], "fraction_affected": 0.4, "half_life_h": 24.0, "lag_h": 0.0}}
  }},
  "unaffected": ["<all remaining non-bathtub vocab item ids>"]
}}
```
Timing notes:
- If `driver_mode == "exposure"`, provide `"onset_lag_h": [low_h, high_h]` and `"carryover_h"` instead of `"onset_window_h"`.
- If `driver_mode == "self_limited"`, `"plateau_h"` is REQUIRED.

Locked organ bathtub items (27 items — NEVER put these in `focal_readouts`):
{chr(10).join(bathtub_lines)}

## Closed Doctor Actions (`action_effects`)
{chr(10).join(actions_lines)}

## Closed 8-Group Textbook Microbial Distribution (`pathogen_distribution`)
Use `{{"<group_id>": prob, ...}}` summing to `1.0` for bacterial infections, or `{{}}` for non-bacterial diseases (never name drugs or preferences):
{chr(10).join(microbe_lines)}

## Closed 14-Item Upstream Context Priors (`context_priors`)
Provide all {len(context_lines)} closed `context` items in `"context_priors"` with upstream Relative Susceptibility / Prior Odds Multipliers `RR` in `[0.20, 10.0]` (`1.00` = neutral baseline; `> 1.00` = textbook causal/epidemiological predisposition). Keep all `context` items in `"unaffected"` as well so the downstream readout registration contract remains 100% intact:
{chr(10).join(context_lines)}

## Full-Vocabulary Registration Contract (250 Non-Bathtub Items)
Every item below MUST appear in EITHER `focal_readouts` OR `unaffected`.
Do NOT put host comorbidities (`diabetes_mellitus`, `serum_glucose`, `hemoglobin_a1c`, `pregnancy_postpartum`, etc.) or ultra-rare non-specific findings (`p_present < 0.12`) in `focal_readouts` — put them in `unaffected`.

Non-bathtub continuous items ({len(non_bathtub_cont)}):
{chr(10).join(non_bathtub_cont)}

Non-bathtub binary items ({len(non_bathtub_bin)}):
{chr(10).join(non_bathtub_bin)}
"""


def _print_forward_probe(card: DiseaseCard, vocab: Vocab) -> None:
    """运行纯前向探针（不碰任何真实病例），把该疾病卡 MLP 权重生成的不同严重度与治疗后轨迹打印出来供写手核查。"""
    assert card.mechanism_box is not None
    dt_h = 2.0
    t_h = np.arange(0.0, 340.0, dt_h, dtype=np.float64)
    probe_hours = (12.0, 36.0, 72.0, 144.0, 240.0)
    probe_Labs = (
        "serum_crp",
        "serum_procalcitonin",
        "white_blood_cell_count",
        "body_temperature",
        "serum_alt",
        "serum_alkaline_phosphatase",
        "serum_bilirubin_total",
        "oxygen_saturation",
        "serum_lactate",
    )

    exps = (V6Exposure("suspected_drug", 0.0, None),) if card.driver_mode == "exposure" else ()
    pat_untreated = V6Patient(case_id="FORWARD_PROBE", observations=(), exposures=exps, now_h=336.0)
    onset_val = 6.0 if card.driver_mode == "exposure" else 0.0
    third_val = (
        card.plateau_h.mid(log=True)
        if (card.driver_mode == "self_limited" and card.plateau_h is not None)
        else card.fire_decay_hl_h.mid(log=True)
    )

    sevs = np.array([0.65, 1.15, 1.80], dtype=np.float64)
    grid = LatentGridSpec(
        onset_h=np.full(3, onset_val, dtype=np.float64),
        severity=sevs,
        decay_or_plateau_h=np.full(3, third_val, dtype=np.float64),
        action_mask=np.zeros((3, 0), dtype=bool),
        relevant_actions=(),
        prior_weights=np.full(3, 1.0 / 3.0, dtype=np.float64),
    )
    trajs, _ = simulate_card_batch(card, pat_untreated, grid, t_h, vocab, only_items=probe_Labs)

    print(f"\n--- Forward Trajectory Probe: {card.name_ja} / {card.name_en} ({card.disease_id}, {card.mechanism_box.net.n_params()} NN params) ---")
    for s_idx, s_lbl in enumerate(("Mild (sev=0.65)", "Moderate (sev=1.15)", "Severe (sev=1.80)")):
        print(f"  [{s_lbl} — Untreated]")
        for ph in probe_hours:
            k = int(round(ph / dt_h))
            vals = (
                f"CRP={trajs['serum_crp'][s_idx, k]:5.1f}  "
                f"PCT={trajs['serum_procalcitonin'][s_idx, k]:5.2f}  "
                f"WBC={trajs['white_blood_cell_count'][s_idx, k]:4.1f}  "
                f"Temp={trajs['body_temperature'][s_idx, k]:4.1f}  "
                f"ALT={trajs['serum_alt'][s_idx, k]:6.1f}  "
                f"ALP={trajs['serum_alkaline_phosphatase'][s_idx, k]:5.1f}  "
                f"TBil={trajs['serum_bilirubin_total'][s_idx, k]:4.2f}  "
                f"SpO2={trajs['oxygen_saturation'][s_idx, k]:4.1f}%  "
                f"Lac={trajs['serum_lactate'][s_idx, k]:4.2f}"
            )
            print(f"    t={ph:5.0f}h: {vals}")

    # 如果有有效解除动作，探针展示 t=72h 介入后 t=96h / 120h / 168h 的恢复轨迹
    best_acts = [aid for aid, eff in card.action_effects.items() if eff.residual_drive <= 0.35]
    if best_acts:
        aid = sorted(best_acts, key=lambda a: card.action_effects[a].residual_drive)[0]
        exps_tx = (V6Exposure("suspected_drug", 0.0, 72.0),) if aid == "stop_suspected_drug" else exps
        acts_tx = (V6ActionEvent(aid, 72.0),)
        pat_tx = V6Patient(case_id="FORWARD_PROBE_TX", observations=(), exposures=exps_tx, actions=acts_tx, now_h=240.0)
        grid_tx = LatentGridSpec(
            onset_h=np.array([onset_val]),
            severity=np.array([1.15]),
            decay_or_plateau_h=np.array([third_val]),
            action_mask=np.array([[True]]),
            relevant_actions=acts_tx,
            prior_weights=np.array([1.0]),
        )
        t_tx, _ = simulate_card_batch(card, pat_tx, grid_tx, t_h, vocab, only_items=probe_Labs)
        print(f"  [Moderate (sev=1.15) — Relieving Action `{aid}` applied at t=72h]")
        for ph in (72.0, 96.0, 120.0, 168.0):
            k = int(round(ph / dt_h))
            print(
                f"    t={ph:5.0f}h: CRP={t_tx['serum_crp'][0, k]:5.1f}  WBC={t_tx['white_blood_cell_count'][0, k]:4.1f}  "
                f"ALT={t_tx['serum_alt'][0, k]:6.1f}  ALP={t_tx['serum_alkaline_phosphatase'][0, k]:5.1f}  "
                f"SpO2={t_tx['oxygen_saturation'][0, k]:4.1f}%"
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate blind neural weight-space prompt or validate V6 cards.")
    parser.add_argument(
        "--validate",
        nargs="*",
        help="Path(s) or glob(s) to card JSON file(s) to validate and forward-probe (defaults to all v6/cards/*.json if omitted)",
    )
    parser.add_argument("disease_id", nargs="?", help="Disease ID")
    parser.add_argument("name_en", nargs="?", help="English disease name")
    parser.add_argument("name_ja", nargs="?", help="Japanese disease name")
    parser.add_argument("--parent", default="", help="Parent group ID")
    args = parser.parse_args(argv)

    vocab = load_v6_vocab()
    if args.validate is not None:
        raw_targets = args.validate if args.validate else [str(Path(__file__).resolve().parent / "cards" / "*.json")]
        paths: list[Path] = []
        for pat in raw_targets:
            if any(ch in pat for ch in ("*", "?", "[")):
                paths.extend(sorted(Path(p) for p in glob.glob(pat)))
            else:
                paths.append(Path(pat))
        if not paths:
            parser.error(f"No card files matched {raw_targets!r}")
        expected_context_ids = {k for k, it in vocab.items.items() if it.category == "context"}
        for cpath in paths:
            card = load_disease_card(cpath, vocab)
            assert card.mechanism_box is not None
            missing_ctx = sorted(expected_context_ids - set(card.context_priors.keys()))
            if missing_ctx:
                raise ValueError(
                    f"{card.disease_id} ({cpath}): context_priors missing {len(missing_ctx)}/14 context items: {missing_ctx}"
                )
            print(
                json.dumps(
                    {
                        "status": "OK",
                        "disease_id": card.disease_id,
                        "name_ja": card.name_ja,
                        "name_en": card.name_en,
                        "driver_mode": card.driver_mode,
                        "nn_params": card.mechanism_box.net.n_params(),
                        "active_channels_max": {k: round(v, 3) for k, v in card.mechanism_box.max_channel_drives().items()},
                        "active_bathtubs": len(card.active_bathtub_items()),
                        "pathogen_distribution": card.pathogen_distribution,
                        "context_priors": len(card.context_priors),
                        "focal_readouts": len(card.focal_readouts),
                        "unaffected": len(card.unaffected),
                    },
                    ensure_ascii=False,
                )
            )
            _print_forward_probe(card, vocab)
        return 0

    if not (args.disease_id and args.name_en and args.name_ja):
        parser.error("Provide disease_id name_en name_ja, or --validate <card.json>")
    print(build_prompt(args.disease_id, args.name_en, args.name_ja, args.parent or args.disease_id))
    return 0


if __name__ == "__main__":
    sys.exit(main())
