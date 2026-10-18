"""把 Opus 起草的 core_vocab.json（0.1-draft）修订并冻结为 0.1。

修订内容（2026-10-18 审查）：
- GCS、尿蛋白定性：ordinal → continuous（引擎把非二值项都当连续量处理）
- CSF/关节液/腹水细胞计数：健康值可为 0 的对数项加 log_offset=1
- 两个"持续天数"项移出词表：它们是起病时间的证据，不是故事预测的观察项（以后由 adapter 转成 onset 约束）
- 补派生标志 schistocytes_present
- 补盲测病例暴露出的同义写法为别名（粗化到父项的记 note）
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "vocab" / "core_vocab.json"
d = json.loads(P.read_text(encoding="utf-8"))
items = {it["id"]: it for it in d["items"]}
flags = {f["flag"]: f for f in d["derived_flags"]}

# 1. ordinal → continuous
g = items["glasgow_coma_scale"]
g.update({"kind": "continuous", "unit": "points", "log_scale": False, "healthy_range": [14, 15], "uln": None, "lln": 15})
g.pop("ordinal_levels", None); g.pop("healthy_level", None)
u = items["urine_protein_dipstick"]
u.update({"kind": "continuous", "unit": "grade_0_4", "log_scale": False, "healthy_range": [0, 0.5], "uln": 0.5, "lln": None,
          "note": "negative=0, trace=0.5, 1+=1 … 4+=4"})
u.pop("ordinal_levels", None); u.pop("healthy_level", None)
u.setdefault("aliases", [])
for a in ("urine_dipstick_protein_grade",):
    if a not in u["aliases"]:
        u["aliases"].append(a)

# 2. log_offset for zero-inclusive counts
for i in ("csf_wbc_count", "synovial_fluid_wbc_count", "ascitic_fluid_pmn_count"):
    items[i]["log_offset"] = 1.0

# 3. durations out
removed = []
for i in ("time_from_symptom_onset_days", "current_fever_duration_days"):
    if i in items:
        removed.append(items.pop(i))

# 4. extra flag
flags["schistocytes_present"] = {"flag": "schistocytes_present", "from": "schistocyte_fraction", "rule": "above", "threshold": 1.0,
                                 "aliases": ["schistocytes_presence", "schistocyte_presence", "schistocytes_activity"]}

# 5. aliases（item id -> 新别名）
ALIASES = {
    "generalized_lymphadenopathy": ["generalized_lymphadenopathy_presence", "generalized_lymphadenopathy_activity"],
    "lymphadenopathy": ["tender_lymphadenopathy_presence"],
    "brain_mri_abnormality": ["brain_mri_abnormality_presence", "brain_mri_contrast_enhancement_presence", "mri_brainstem_lesion_presence",
                              "mri_cerebellar_lesions_presence", "mri_periventricular_lesions_presence"],
    "brain_ct_acute_abnormality": ["head_ct_acute_abnormality_presence"],
    "skin_soft_tissue_infection_signs": ["skin_soft_tissue_infection_presence"],
    "neck_stiffness": ["meningeal_irritation_presence"],
    "rash": ["skin_lesion_presence", "eczematous_rash_presence", "scaly_rash_presence"],
    "pustular_rash": ["papulopustular_skin_lesion_presence"],
    "vesicular_bullous_rash": ["cutaneous_blister_presence"],
    "altered_mental_status": ["lethargy_presence"],
    "dehydration_signs": ["dry_mucous_membranes_presence", "sunken_eyes_presence", "dry_skin_presence"],
    "intra_abdominal_abscess_collection": ["intra_abdominal_fluid_collection_presence"],
    "abdominal_tenderness": ["diffuse_abdominal_tenderness_presence"],
    "dyspnea": ["exertional_dyspnea_presence"],
    "peripheral_edema": ["lower_extremity_edema_presence"],
    "prosthetic_joint_present": ["total_knee_arthroplasty_presence", "total_hip_arthroplasty_presence"],
    "arterial_ph": ["venous_ph"],
    "arterial_paco2": ["venous_pco2"],
}
NOTES = {
    "arterial_ph": "venous_ph 作为别名近似（静脉 pH 约低 0.03）",
    "arterial_paco2": "venous_pco2 作为别名近似（静脉 pCO2 约高 5 mmHg）",
    "brain_mri_abnormality": "具体部位的 MRI 病变（脑干/小脑/脑室周围/增强）粗化到本项；细节留原文",
}
FLAG_ALIASES = {
    "hypoxemia": ["supplemental_oxygen_requirement_presence", "oxygen_requirement_presence"],
}
taken = set()
for it in items.values():
    taken.add(it["id"]); taken.update(it.get("aliases", []))
for f in flags.values():
    taken.add(f["flag"]); taken.update(f.get("aliases", []))
for iid, al in ALIASES.items():
    it = items[iid]
    it.setdefault("aliases", [])
    for a in al:
        if a not in taken:
            it["aliases"].append(a); taken.add(a)
    if iid in NOTES:
        it["note"] = NOTES[iid]
for fid, al in FLAG_ALIASES.items():
    f = flags[fid]
    f.setdefault("aliases", [])
    for a in al:
        if a not in taken:
            f["aliases"].append(a); taken.add(a)

d["items"] = list(items.values())
d["derived_flags"] = list(flags.values())
d["version"] = "0.1"
d["frozen_on"] = "2026-10-18"
d["note"] = "Closed clinical vocabulary v0.1 (frozen 2026-10-18). Drafted from 479 real PMC case reports; see vocab/VOCAB_CN.md. Revisions append only."
d["revision_log"] = [
    {"version": "0.1", "date": "2026-10-18", "change": "freeze; GCS/urine dipstick to continuous; log_offset for zero-inclusive counts; durations removed; schistocytes flag; aliases from 18 blind cases", "removed": [r["id"] for r in removed]},
]
P.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print("items", len(d["items"]), "flags", len(d["derived_flags"]), "removed", [r["id"] for r in removed])
