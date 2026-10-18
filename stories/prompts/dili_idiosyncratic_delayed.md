# Story distillation: Idiosyncratic drug-induced liver injury with delayed onset

You are distilling the natural history of ONE disease into a "story" JSON for a diagnostic generator.
The only medical input you receive is the disease name above. Use your own clinical knowledge.
Do not read any case files, other story files, or disease distillations in the repository; do not search the web.

Write the result to `stories/dili_idiosyncratic_delayed.json` and nothing else. Then validate it with the command at the end and fix every error.

## What a story is

A story says how this disease makes each item of a fixed clinical vocabulary move over time.
The engine fits three per-patient blanks (severity, onset time, recovery speed) and compares stories by how well
their curves explain an observed trajectory. Diagnosis asks the story backwards; treatment simulation asks it forwards.

Every vocabulary item must be answered: either it appears in `readouts` (the disease moves it) or in `unaffected`
(the disease usually leaves it within the healthy range). Unanswered items are a validation error.

## Driver (how the disease is switched on and off)

- `exposure`: driven by an external exposure (drug, toxin). Active from exposure start + `onset_lag_days` until exposure stop + `carryover_after_stop_days`.
- `persistent_lesion`: driven by a lesion/process that persists until relieved by an action (obstruction, abscess, ongoing infection). Active from `onset_window_days` (relative to presentation; negative = before) until a relieving action.
- `self_limited`: switches on, stays on for `plateau_days`, then resolves on its own.

Relieving actions the engine knows: `stop_suspected_drug`, `ercp_biliary_drainage`. Use `[]` if neither applies.

## Timing (population ranges, every value `[low, high]`, days)

- `onset_lag_days` (exposure only) or `onset_window_days` (other drivers; e.g. `[-21, 0]` = started up to three weeks before presentation)
- `rise_days`: time constant for an item to climb once the driver is on (default for all items; per-item `rise_scale` multiplies it)
- `recovery_half_life_days`: half-life of recovery once the driver is off (per-item `decay_scale` multiplies it)
- `carryover_after_stop_days` (exposure only), `plateau_days` (self_limited only)

## Readouts (one entry per affected vocabulary item)

```json
"<item_id>": {
  "effect": "up" | "down" | "present",
  "peak_value_range": [low, high],     // continuous items only, in the item's unit, ABSOLUTE values:
                                       //   "up" = typical peak range across affected patients; "down" = typical nadir range
  "p_present": 0.0-1.0,                // binary items only: probability the finding is present when the disease is fully active
  "fraction_affected": 0.0-1.0,        // continuous only, default 1.0: share of patients in whom this item becomes abnormal at all
  "lag_days": [low, high],             // optional, default [0,0]: delay of this item behind the driver
  "rise_scale": 1.0, "decay_scale": 1.0,  // optional multipliers of the story's rise/recovery speed for this item
  "adapt_half_life_days": [low, high], // optional: the item fades even while the driver stays on (e.g. a transient spike)
  "mechanism": "short label"           // optional, explanation only
}
```

Rules:
- Continuous items take `up`/`down` with `peak_value_range`; binary items take `present` with `p_present`. Never mix.
- Give wide ranges when uncertain; use `fraction_affected` < 1 for items that are abnormal only in a subset. Do not skip an item because you are unsure.
- Nonspecific symptoms (fever, fatigue, nausea, anorexia...) belong in `readouts` with honest probabilities when the disease commonly causes them.
- Context items (pregnancy, diabetes, immunosuppression, catheters...): `present` with `p_present` = how common that context is among patients with this disease, only if it is enriched relative to the general population; otherwise `unaffected`.
- Imaging items: `present` with the probability the finding is seen when imaging is done during active disease.
- Do not add items that are not in the vocabulary. Do not invent treatment-preference labels. Do not write disease names into item ids.
- `unaffected` = every remaining vocabulary id (a plain list). readouts + unaffected must cover all 277 ids exactly once.

## Output file skeleton

```json
{
  "story_id": "dili_idiosyncratic_delayed",
  "name_en": "Idiosyncratic drug-induced liver injury with delayed onset",
  "name_ja": "<Japanese disease name>",
  "vocab_version": "0.1",
  "distilled_from": "disease name only; vocab/core_vocab.json 0.1; 2026-10-18",
  "driver": "exposure | persistent_lesion | self_limited",
  "timing": { ... },
  "relieving_actions": [ ... ],
  "readouts": { ... },
  "unaffected": [ ... ]
}
```

## Vocabulary (0.1; 277 items)

Columns: id | kind | unit | healthy range or healthy prevalence | name


### vital
- `body_temperature` | continuous | degC | 36.5-37.5 (ULN 37.5) (LLN 36.5) | Body temperature
- `heart_rate` | continuous | beats_per_min | 60-90 (ULN 100) (LLN 60) | Heart rate
- `respiratory_rate` | continuous | breaths_per_min | 12-20 (ULN 20) (LLN 12) | Respiratory rate
- `systolic_blood_pressure` | continuous | mmHg | 100-140 (ULN 140) (LLN 90) | Systolic blood pressure
- `diastolic_blood_pressure` | continuous | mmHg | 60-90 (ULN 90) (LLN 60) | Diastolic blood pressure
- `mean_arterial_pressure` | continuous | mmHg | 70-100 (LLN 65) | Mean arterial pressure
- `oxygen_saturation` | continuous | % | 95-100 (LLN 94) | Peripheral oxygen saturation (SpO2)
- `urine_output` | continuous | mL/kg/hr | 0.5-1.5 (LLN 0.5) | Urine output

### neuro
- `glasgow_coma_scale` | continuous | points | 14-15 (LLN 15) | Glasgow Coma Scale

### lab_cbc
- `white_blood_cell_count` | continuous | 10^9/L | 4-10 (ULN 10) (LLN 4) | White blood cell count
- `absolute_neutrophil_count` | continuous | 10^9/L | 2-7 (ULN 7) (LLN 2) | Absolute neutrophil count
- `neutrophil_fraction` | continuous | percent | 40-75 (ULN 75) (LLN 40) | Neutrophil fraction
- `band_neutrophil_fraction` | continuous | percent | 0-5 (ULN 5) | Band neutrophil fraction
- `absolute_lymphocyte_count` | continuous | 10^9/L | 1-4 (ULN 4) (LLN 1) | Absolute lymphocyte count
- `lymphocyte_fraction` | continuous | percent | 20-45 (ULN 45) (LLN 20) | Lymphocyte fraction
- `absolute_eosinophil_count` | continuous | 10^9/L | 0-0.5 (ULN 0.5) | Absolute eosinophil count
- `eosinophil_fraction` | continuous | percent | 0-6 (ULN 6) | Eosinophil fraction
- `monocyte_fraction` | continuous | percent | 2-10 (ULN 10) (LLN 2) | Monocyte fraction
- `basophil_fraction` | continuous | percent | 0-2 (ULN 2) | Basophil fraction
- `hemoglobin` | continuous | g/dL | 12-17 (ULN 17) (LLN 12) | Hemoglobin
- `hematocrit` | continuous | percent | 36-50 (ULN 50) (LLN 36) | Hematocrit
- `mean_corpuscular_volume` | continuous | fL | 80-100 (ULN 100) (LLN 80) | Mean corpuscular volume
- `platelet_count` | continuous | 10^9/L | 150-350 (ULN 450) (LLN 150) | Platelet count
- `reticulocyte_percentage` | continuous | percent | 0.5-2.5 (ULN 2.5) (LLN 0.5) | Reticulocyte percentage
- `reticulocyte_count` | continuous | 10^9/L | 25-100 (ULN 100) (LLN 25) | Absolute reticulocyte count
- `schistocyte_fraction` | continuous | percent_red_cells | 0-0.5 (ULN 1) | Schistocyte fraction
- `peripheral_blood_blast_fraction` | continuous | percent_leukocytes | 0-0.5 (ULN 0.5) | Peripheral blood blast fraction
- `atypical_lymphocyte_fraction` | continuous | percent | 0-5 (ULN 5) | Atypical lymphocyte fraction

### lab_inflammation
- `serum_crp` | continuous | mg/L | 0.2-5 (ULN 5) | C-reactive protein
- `erythrocyte_sedimentation_rate` | continuous | mm_per_hr | 0-20 (ULN 20) | Erythrocyte sedimentation rate
- `serum_procalcitonin` | continuous | ng/mL | 0.02-0.1 (ULN 0.1) | Procalcitonin
- `serum_ferritin` | continuous | ng/mL | 20-250 (ULN 250) (LLN 20) | Ferritin
- `serum_il6` | continuous | pg/mL | 0.5-7 (ULN 7) | Interleukin-6
- `serum_amyloid_a` | continuous | mg/L | 0.5-8 (ULN 8) | Serum amyloid A

### lab_chem
- `serum_creatinine` | continuous | mg/dL | 0.6-1.2 (ULN 1.2) (LLN 0.6) | Creatinine
- `blood_urea_nitrogen` | continuous | mg/dL | 7-20 (ULN 20) (LLN 7) | Blood urea nitrogen
- `serum_sodium` | continuous | mmol/L | 135-145 (ULN 145) (LLN 135) | Sodium
- `serum_potassium` | continuous | mmol/L | 3.5-5 (ULN 5) (LLN 3.5) | Potassium
- `serum_chloride` | continuous | mmol/L | 98-107 (ULN 107) (LLN 98) | Chloride
- `serum_bicarbonate` | continuous | mmol/L | 22-29 (ULN 29) (LLN 22) | Bicarbonate
- `anion_gap` | continuous | mmol/L | 8-16 (ULN 16) | Anion gap
- `serum_calcium` | continuous | mg/dL | 8.5-10.5 (ULN 10.5) (LLN 8.5) | Calcium
- `serum_magnesium` | continuous | mg/dL | 1.7-2.4 (ULN 2.4) (LLN 1.7) | Magnesium
- `serum_phosphate` | continuous | mg/dL | 2.5-4.5 (ULN 4.5) (LLN 2.5) | Phosphate
- `serum_glucose` | continuous | mg/dL | 70-140 (ULN 140) (LLN 70) | Glucose
- `serum_osmolality` | continuous | mOsm/kg | 275-295 (ULN 295) (LLN 275) | Serum osmolality
- `serum_uric_acid` | continuous | mg/dL | 3.5-7.2 (ULN 7.2) | Uric acid
- `hemoglobin_a1c` | continuous | percent | 4-5.6 (ULN 5.6) | Hemoglobin A1c

### lab_liver
- `serum_ast` | continuous | U/L | 10-40 (ULN 40) | Aspartate aminotransferase
- `serum_alt` | continuous | U/L | 7-56 (ULN 56) | Alanine aminotransferase
- `serum_alkaline_phosphatase` | continuous | U/L | 44-147 (ULN 147) | Alkaline phosphatase
- `serum_gamma_glutamyl_transferase` | continuous | U/L | 9-48 (ULN 48) | Gamma-glutamyl transferase
- `serum_bilirubin_total` | continuous | mg/dL | 0.3-1.2 (ULN 1.2) | Total bilirubin
- `serum_bilirubin_direct` | continuous | mg/dL | 0.05-0.3 (ULN 0.3) | Direct bilirubin
- `serum_bilirubin_indirect` | continuous | mg/dL | 0.1-1 (ULN 1) | Indirect bilirubin
- `serum_albumin` | continuous | g/dL | 3.5-5 (ULN 5) (LLN 3.5) | Albumin
- `serum_total_protein` | continuous | g/dL | 6-8.3 (ULN 8.3) (LLN 6) | Total protein
- `serum_ammonia` | continuous | umol/L | 11-35 (ULN 35) | Ammonia

### lab_other
- `serum_creatine_kinase` | continuous | U/L | 30-200 (ULN 200) | Creatine kinase
- `serum_ldh` | continuous | U/L | 120-240 (ULN 240) | Lactate dehydrogenase
- `serum_troponin` | continuous | ng/mL | 0.001-0.04 (ULN 0.04) | Cardiac troponin
- `brain_natriuretic_peptide` | continuous | pg/mL | 5-100 (ULN 100) | B-type natriuretic peptide
- `nt_pro_bnp` | continuous | pg/mL | 10-125 (ULN 125) | NT-proBNP
- `serum_lipase` | continuous | U/L | 10-60 (ULN 60) | Lipase
- `serum_amylase` | continuous | U/L | 30-110 (ULN 110) | Amylase
- `serum_lactate` | continuous | mmol/L | 0.5-2 (ULN 2) | Lactate
- `serum_triglycerides` | continuous | mg/dL | 50-150 (ULN 150) | Triglycerides
- `serum_myoglobin` | continuous | ng/mL | 25-72 (ULN 72) | Myoglobin
- `serum_haptoglobin` | continuous | mg/dL | 30-200 (ULN 200) (LLN 30) | Haptoglobin
- `cd4_t_cell_count` | continuous | cells_per_uL | 500-1500 (LLN 500) | CD4 T-cell count
- `thyroid_stimulating_hormone` | continuous | mIU/L | 0.4-4.5 (ULN 4.5) (LLN 0.4) | Thyroid-stimulating hormone
- `free_thyroxine` | continuous | ng/dL | 0.8-1.8 (ULN 1.8) (LLN 0.8) | Free thyroxine

### lab_coag
- `prothrombin_time_inr` | continuous | INR | 0.9-1.2 (ULN 1.2) | Prothrombin time INR
- `prothrombin_time_seconds` | continuous | seconds | 11-13.5 (ULN 13.5) | Prothrombin time (seconds)
- `activated_partial_thromboplastin_time` | continuous | seconds | 25-40 (ULN 40) | Activated partial thromboplastin time
- `serum_fibrinogen` | continuous | mg/dL | 200-400 (ULN 400) (LLN 200) | Fibrinogen
- `d_dimer` | continuous | ug/mL_FEU | 0.05-0.5 (ULN 0.5) | D-dimer

### blood_gas
- `arterial_ph` | continuous | pH | 7.35-7.45 (ULN 7.45) (LLN 7.35) | Arterial pH
- `arterial_paco2` | continuous | mmHg | 35-45 (ULN 45) (LLN 35) | Arterial PaCO2
- `arterial_pao2` | continuous | mmHg | 80-100 (LLN 80) | Arterial PaO2
- `pao2_fio2_ratio` | continuous | mmHg | 400-500 (LLN 400) | PaO2/FiO2 ratio
- `base_excess` | continuous | mmol/L | -2-2 (ULN 2) (LLN -2) | Base excess
- `blood_ketone_positivity` | binary | - | prev 0.02 | Blood ketones (ketonemia)

### immunology
- `ana_positivity` | binary | - | prev 0.1 | Antinuclear antibody positivity
- `anti_dsdna_antibody_titer` | continuous | IU/mL | 1-10 (ULN 30) | Anti-dsDNA antibody
- `rheumatoid_factor_titer` | continuous | IU/mL | 0-14 (ULN 14) | Rheumatoid factor
- `complement_c3` | continuous | mg/dL | 90-180 (ULN 180) (LLN 90) | Complement C3
- `complement_c4` | continuous | mg/dL | 10-40 (ULN 40) (LLN 10) | Complement C4
- `direct_coombs_positivity` | binary | - | prev 0.01 | Direct antiglobulin (Coombs) test positivity
- `cryoglobulin_positivity` | binary | - | prev 0.02 | Cryoglobulin positivity

### urinalysis
- `urine_rbc_per_hpf` | continuous | RBC_per_HPF | 0-2 (ULN 2) | Urine RBC per high-power field
- `gross_hematuria` | binary | - | prev 0.005 | Gross (visible) hematuria
- `urine_protein_dipstick` | continuous | grade_0_4 | 0-0.5 (ULN 0.5) | Urine protein (dipstick)
- `urine_protein_creatinine_ratio` | continuous | g_per_g_creatinine | 0.02-0.15 (ULN 0.15) | Urine protein/creatinine ratio
- `urine_protein_24h` | continuous | g_per_day | 0.03-0.15 (ULN 0.15) | 24-hour urine protein
- `urine_wbc_per_hpf` | continuous | WBC_per_HPF | 0-5 (ULN 5) | Urine WBC per high-power field
- `urine_leukocyte_esterase_positivity` | binary | - | prev 0.03 | Urine leukocyte esterase positivity
- `urine_nitrite_positivity` | binary | - | prev 0.02 | Urine nitrite positivity
- `urinary_casts` | binary | - | prev 0.01 | Pathologic urinary casts
- `urine_ketone` | binary | - | prev 0.02 | Urine ketones
- `dark_urine` | binary | - | prev 0.01 | Dark urine / hemoglobinuria

### csf
- `csf_wbc_count` | continuous | cells_per_uL | 0-5 (ULN 5) | CSF white cell count
- `csf_protein` | continuous | mg/dL | 15-45 (ULN 45) | CSF protein
- `csf_glucose` | continuous | mg/dL | 45-80 (LLN 45) | CSF glucose
- `csf_neutrophil_fraction` | continuous | percent | 0-6 (ULN 6) | CSF neutrophil fraction
- `csf_lymphocyte_fraction` | continuous | percent | 40-80 (ULN 80) (LLN 40) | CSF lymphocyte fraction
- `csf_red_blood_cell_count` | continuous | cells_per_uL | 0-5 (ULN 5) | CSF red cell count
- `csf_opening_pressure` | continuous | cmH2O | 10-20 (ULN 20) (LLN 6) | CSF opening pressure

### other_fluid
- `synovial_fluid_wbc_count` | continuous | cells_per_uL | 0-200 (ULN 200) | Synovial fluid WBC count
- `synovial_fluid_neutrophil_fraction` | continuous | percent | 0-25 (ULN 25) | Synovial fluid neutrophil fraction
- `ascitic_fluid_pmn_count` | continuous | cells_per_uL | 0-100 (ULN 250) | Ascitic fluid PMN count

### microbiology_presentation
- `blood_culture_positivity` | binary | - | prev 0.01 | Blood culture positivity
- `gram_negative_bacteremia` | binary | - | prev 0.002 | Gram-negative organism in blood culture [child of blood_culture_positivity]
- `urine_culture_positivity` | binary | - | prev 0.03 | Urine culture positivity
- `csf_viral_pcr_positivity` | binary | - | prev 0.001 | CSF viral PCR positivity

### symptom
- `fever_history` | binary | - | prev 0.02 | Reported fever
- `chills_rigors` | binary | - | prev 0.02 | Chills / rigors
- `night_sweats` | binary | - | prev 0.03 | Night sweats
- `diaphoresis` | binary | - | prev 0.03 | Diaphoresis (sweating)
- `fatigue_malaise` | binary | - | prev 0.1 | Fatigue / malaise
- `weight_loss` | binary | - | prev 0.02 | Weight loss
- `anorexia_poor_oral_intake` | binary | - | prev 0.03 | Anorexia / poor oral intake
- `headache` | binary | - | prev 0.05 | Headache
- `photophobia` | binary | - | prev 0.01 | Photophobia
- `altered_mental_status` | binary | - | prev 0.005 | Altered mental status / confusion
- `agitation` | binary | - | prev 0.01 | Agitation
- `seizure` | binary | - | prev 0.002 | Seizure
- `focal_neurologic_deficit` | binary | - | prev 0.005 | Focal neurologic deficit
- `syncope` | binary | - | prev 0.01 | Syncope / presyncope
- `dyspnea` | binary | - | prev 0.03 | Dyspnea
- `cough` | binary | - | prev 0.05 | Cough
- `purulent_sputum` | binary | - | prev 0.01 | Purulent sputum [child of cough]
- `hemoptysis` | binary | - | prev 0.002 | Hemoptysis
- `chest_pain` | binary | - | prev 0.02 | Chest pain
- `pleuritic_chest_pain` | binary | - | prev 0.005 | Pleuritic chest pain [child of chest_pain]
- `palpitations` | binary | - | prev 0.03 | Palpitations
- `abdominal_pain` | binary | - | prev 0.03 | Abdominal pain
- `right_upper_quadrant_pain` | binary | - | prev 0.01 | Right upper quadrant pain [child of abdominal_pain]
- `epigastric_pain` | binary | - | prev 0.01 | Epigastric pain [child of abdominal_pain]
- `right_lower_quadrant_pain` | binary | - | prev 0.01 | Right lower quadrant pain [child of abdominal_pain]
- `left_lower_quadrant_pain` | binary | - | prev 0.01 | Left lower quadrant pain [child of abdominal_pain]
- `lower_abdominal_pain` | binary | - | prev 0.01 | Lower abdominal pain [child of abdominal_pain]
- `flank_pain` | binary | - | prev 0.01 | Flank pain [child of abdominal_pain]
- `suprapubic_pain` | binary | - | prev 0.01 | Suprapubic pain [child of abdominal_pain]
- `pelvic_pain` | binary | - | prev 0.01 | Pelvic pain [child of abdominal_pain]
- `nausea` | binary | - | prev 0.03 | Nausea
- `vomiting` | binary | - | prev 0.01 | Vomiting
- `diarrhea` | binary | - | prev 0.03 | Diarrhea
- `bloody_diarrhea` | binary | - | prev 0.002 | Bloody diarrhea [child of diarrhea]
- `gastrointestinal_bleeding` | binary | - | prev 0.003 | Gastrointestinal bleeding (hematemesis / melena / hematochezia)
- `dysuria` | binary | - | prev 0.02 | Dysuria
- `urinary_frequency_urgency` | binary | - | prev 0.03 | Urinary frequency / urgency
- `urinary_retention` | binary | - | prev 0.003 | Urinary retention
- `polyuria` | binary | - | prev 0.01 | Polyuria
- `polydipsia` | binary | - | prev 0.01 | Polydipsia
- `myalgia` | binary | - | prev 0.03 | Myalgia
- `arthralgia` | binary | - | prev 0.05 | Arthralgia
- `back_pain` | binary | - | prev 0.05 | Back pain
- `sore_throat` | binary | - | prev 0.03 | Sore throat
- `pruritus` | binary | - | prev 0.03 | Pruritus
- `jaundice` | binary | - | prev 0.002 | Jaundice / scleral icterus
- `visual_disturbance` | binary | - | prev 0.01 | Visual disturbance
- `diplopia` | binary | - | prev 0.003 | Diplopia [child of visual_disturbance]
- `hearing_loss` | binary | - | prev 0.03 | Hearing loss
- `dysphagia` | binary | - | prev 0.01 | Dysphagia
- `vaginal_bleeding` | binary | - | prev 0.02 | Abnormal vaginal bleeding
- `vaginal_discharge` | binary | - | prev 0.03 | Abnormal vaginal discharge
- `scrotal_pain_swelling` | binary | - | prev 0.005 | Scrotal / testicular pain or swelling
- `raynaud_phenomenon` | binary | - | prev 0.04 | Raynaud phenomenon

### physical
- `shock` | binary | - | prev 0.0005 | Clinical shock (hypoperfusion)
- `abdominal_tenderness` | binary | - | prev 0.02 | Abdominal tenderness
- `peritoneal_signs` | binary | - | prev 0.002 | Peritoneal signs (guarding / rebound / rigidity) [child of abdominal_tenderness]
- `right_upper_quadrant_tenderness` | binary | - | prev 0.005 | Right upper quadrant tenderness [child of abdominal_tenderness]
- `cva_tenderness` | binary | - | prev 0.005 | Costovertebral angle tenderness
- `abdominal_distension` | binary | - | prev 0.02 | Abdominal distension
- `hepatomegaly` | binary | - | prev 0.02 | Hepatomegaly (exam or imaging)
- `splenomegaly` | binary | - | prev 0.02 | Splenomegaly (exam or imaging)
- `lymphadenopathy` | binary | - | prev 0.03 | Peripheral lymphadenopathy
- `generalized_lymphadenopathy` | binary | - | prev 0.005 | Generalized lymphadenopathy [child of lymphadenopathy]
- `cervical_lymphadenopathy` | binary | - | prev 0.03 | Cervical lymphadenopathy [child of lymphadenopathy]
- `pallor` | binary | - | prev 0.03 | Pallor
- `cyanosis` | binary | - | prev 0.002 | Cyanosis
- `dehydration_signs` | binary | - | prev 0.02 | Signs of dehydration
- `petechiae_purpura` | binary | - | prev 0.005 | Petechiae / purpura
- `palpable_purpura` | binary | - | prev 0.001 | Palpable purpura [child of petechiae_purpura]
- `ecchymosis` | binary | - | prev 0.02 | Ecchymosis
- `mucosal_bleeding` | binary | - | prev 0.02 | Mucosal bleeding (epistaxis / gingival)
- `rash` | binary | - | prev 0.03 | Rash
- `maculopapular_rash` | binary | - | prev 0.005 | Maculopapular rash [child of rash]
- `urticarial_rash` | binary | - | prev 0.005 | Urticarial rash [child of rash]
- `vesicular_bullous_rash` | binary | - | prev 0.005 | Vesicular / bullous rash [child of rash]
- `pustular_rash` | binary | - | prev 0.005 | Pustular / papulopustular rash [child of rash]
- `palmoplantar_rash` | binary | - | prev 0.005 | Palmoplantar rash [child of rash]
- `evanescent_rash` | binary | - | prev 0.005 | Evanescent rash [child of rash]
- `oral_ulcer` | binary | - | prev 0.03 | Oral ulcer
- `genital_ulcer` | binary | - | prev 0.003 | Genital ulcer
- `conjunctivitis` | binary | - | prev 0.02 | Conjunctival injection / conjunctivitis
- `pharyngeal_exudate` | binary | - | prev 0.005 | Pharyngotonsillar exudate
- `cardiac_murmur` | binary | - | prev 0.03 | Cardiac murmur
- `jugular_venous_distension` | binary | - | prev 0.01 | Jugular venous distension
- `crackles` | binary | - | prev 0.02 | Crackles
- `decreased_breath_sounds` | binary | - | prev 0.01 | Decreased breath sounds
- `peripheral_edema` | binary | - | prev 0.04 | Peripheral edema
- `periorbital_edema` | binary | - | prev 0.01 | Periorbital edema
- `joint_swelling` | binary | - | prev 0.01 | Joint swelling (arthritis)
- `joint_erythema` | binary | - | prev 0.003 | Joint erythema / warmth [child of joint_swelling]
- `tenosynovitis` | binary | - | prev 0.003 | Tenosynovitis
- `spinal_tenderness` | binary | - | prev 0.01 | Spinal tenderness
- `muscle_weakness` | binary | - | prev 0.01 | Muscle weakness (proximal)
- `neck_stiffness` | binary | - | prev 0.005 | Neck stiffness / meningismus
- `cranial_nerve_palsy` | binary | - | prev 0.002 | Cranial nerve palsy
- `papilledema` | binary | - | prev 0.001 | Papilledema
- `tremor` | binary | - | prev 0.03 | Tremor
- `muscle_rigidity` | binary | - | prev 0.005 | Generalized muscle rigidity
- `skin_soft_tissue_infection_signs` | binary | - | prev 0.005 | Local skin/soft-tissue erythema, warmth, swelling, induration
- `pain_out_of_proportion` | binary | - | prev 0.001 | Pain out of proportion to exam [child of skin_soft_tissue_infection_signs]
- `skin_ulcer_necrosis` | binary | - | prev 0.005 | Skin ulcer / necrosis / eschar
- `cervical_motion_tenderness` | binary | - | prev 0.005 | Cervical motion tenderness
- `uterine_tenderness` | binary | - | prev 0.005 | Uterine tenderness
- `adnexal_tenderness` | binary | - | prev 0.005 | Adnexal tenderness

### imaging
- `pulmonary_consolidation` | binary | - | prev 0.005 | Pulmonary consolidation
- `pulmonary_infiltrate` | binary | - | prev 0.01 | Pulmonary infiltrate / opacity
- `ground_glass_opacity` | binary | - | prev 0.01 | Ground-glass opacity
- `pulmonary_nodule` | binary | - | prev 0.05 | Pulmonary nodule
- `cavitary_pulmonary_lesion` | binary | - | prev 0.001 | Cavitary pulmonary lesion
- `pleural_effusion` | binary | - | prev 0.005 | Pleural effusion
- `pericardial_effusion` | binary | - | prev 0.005 | Pericardial effusion
- `cardiomegaly` | binary | - | prev 0.02 | Cardiomegaly
- `pulmonary_edema` | binary | - | prev 0.002 | Pulmonary edema
- `mediastinal_lymphadenopathy` | binary | - | prev 0.01 | Mediastinal / hilar lymphadenopathy
- `interstitial_lung_disease` | binary | - | prev 0.01 | Interstitial lung abnormality
- `left_ventricular_ejection_fraction` | continuous | percent | 55-70 (LLN 50) | Left ventricular ejection fraction
- `right_ventricular_dysfunction` | binary | - | prev 0.005 | Right ventricular dilation / dysfunction
- `cardiac_vegetation` | binary | - | prev 0.0005 | Valvular vegetation on echocardiography
- `pulmonary_hypertension_on_echo` | binary | - | prev 0.01 | Pulmonary hypertension on echocardiography
- `hepatic_abscess_collection` | binary | - | prev 0.0005 | Hepatic abscess / fluid collection
- `biliary_duct_dilation` | binary | - | prev 0.01 | Biliary duct dilation
- `gallbladder_wall_thickening` | binary | - | prev 0.01 | Gallbladder wall thickening
- `pericholecystic_fluid` | binary | - | prev 0.002 | Pericholecystic fluid [child of gallbladder_wall_thickening]
- `pancreatic_inflammatory_change` | binary | - | prev 0.002 | Pancreatic enlargement / peripancreatic fat stranding
- `intra_abdominal_abscess_collection` | binary | - | prev 0.0005 | Intra-abdominal abscess / collection
- `bowel_wall_thickening` | binary | - | prev 0.01 | Bowel wall thickening
- `ileus` | binary | - | prev 0.002 | Ileus
- `ascites` | binary | - | prev 0.005 | Ascites (exam or imaging)
- `hydronephrosis_urinary_obstruction` | binary | - | prev 0.005 | Hydronephrosis / urinary tract obstruction
- `renal_abscess_collection` | binary | - | prev 0.0002 | Renal parenchymal abscess / collection
- `perinephric_collection` | binary | - | prev 0.0002 | Perinephric collection
- `complex_adnexal_mass` | binary | - | prev 0.01 | Complex adnexal mass / collection
- `pelvic_free_fluid` | binary | - | prev 0.05 | Pelvic free fluid
- `retained_products_of_conception` | binary | - | prev 0.001 | Retained intrauterine products
- `brain_mri_abnormality` | binary | - | prev 0.03 | Brain MRI abnormality
- `ring_enhancing_lesion` | binary | - | prev 0.0005 | Ring-enhancing brain lesion [child of brain_mri_abnormality]
- `temporal_lobe_lesion` | binary | - | prev 0.001 | Temporal lobe / limbic signal abnormality [child of brain_mri_abnormality]
- `brain_ct_acute_abnormality` | binary | - | prev 0.01 | Acute abnormality on brain CT
- `cerebral_edema` | binary | - | prev 0.0005 | Cerebral edema
- `spinal_epidural_collection` | binary | - | prev 0.0001 | Spinal epidural collection
- `vertebral_osteomyelitis_on_imaging` | binary | - | prev 0.0005 | Vertebral body / disc infection pattern on imaging
- `joint_effusion` | binary | - | prev 0.02 | Joint effusion on imaging
- `deep_venous_thrombosis` | binary | - | prev 0.002 | Deep venous thrombosis on imaging
- `pulmonary_embolus_on_cta` | binary | - | prev 0.001 | Pulmonary embolus on CT angiography
- `sinusitis_on_imaging` | binary | - | prev 0.05 | Paranasal sinus opacification
- `splenic_lesion` | binary | - | prev 0.005 | Focal splenic lesion
- `soft_tissue_gas` | binary | - | prev 0.0001 | Soft-tissue gas on imaging

### context
- `pregnancy_postpartum` | binary | - | prev 0.03 | Pregnant or postpartum
- `immunosuppression` | binary | - | prev 0.03 | Immunosuppressed host
- `diabetes_mellitus` | binary | - | prev 0.1 | Diabetes mellitus
- `harmful_alcohol_use` | binary | - | prev 0.05 | Harmful alcohol use
- `solid_organ_transplant` | binary | - | prev 0.002 | Solid organ transplant recipient
- `central_venous_catheter_present` | binary | - | prev 0.005 | Central venous catheter in place
- `indwelling_urinary_catheter_present` | binary | - | prev 0.005 | Indwelling urinary catheter
- `prosthetic_joint_present` | binary | - | prev 0.02 | Prosthetic joint
- `hemodialysis_access_present` | binary | - | prev 0.002 | Hemodialysis access
- `recent_transfusion` | binary | - | prev 0.005 | Recent blood component transfusion
- `endemic_area_exposure` | binary | - | prev 0.05 | Endemic-area residence or travel
- `recent_surgery_instrumentation` | binary | - | prev 0.02 | Recent surgery or instrumentation
- `recent_sexual_exposure` | binary | - | prev 0.05 | Recent unprotected sexual exposure
- `recent_antibiotic_exposure` | binary | - | prev 0.05 | Recent antibiotic exposure

## Validate (run from the repository root; fix every error, then re-run until it prints OK)

```
python -c "from vocab.vocab import load_vocab; from engine.schema import load_story; s=load_story('stories/dili_idiosyncratic_delayed.json', load_vocab()); print('OK', s.story_id, 'readouts', len(s.readouts), 'unaffected', len(s.unaffected))"
```

Final report: driver chosen, number of readouts, the 10 items you consider most discriminating for this disease, and anything you were unsure about.
