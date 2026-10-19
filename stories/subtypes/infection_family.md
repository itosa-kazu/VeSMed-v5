# Infection family: leaf split for the story generator

Family: 発熱・感染症（敗血症の感染源） / Fever and infection (sources of sepsis)

Date: 2026-10-19. Vocabulary: `vocab/core_vocab.json` v0.1 (277 items). Drivers and action ids: `engine/schema.py` (`DRIVERS`, `KNOWN_ACTIONS`).

Medical input: the seven parent disease names only, plus clinical knowledge. No cases, stories, old distillations or web sources were read. All numbers are rough population ranges from clinical knowledge. They are guidance for splitting, not story parameters. The story distillers set their own numbers from the disease name alone.

## Conventions used below

- Timing is read the way `stories/STORY_CN.md` defines it. `onset_window_days` is when the driver switches on, relative to the presentation day (negative = before). `rise_days` runs from driver-on to the item's peak. `recovery_half_life_days` runs after the driver is switched off. `plateau_days` applies only to `self_limited`.
- Magnitudes are in the vocabulary's units. Notes for structurers of Japanese cases:
  - CRP reported in mg/dL is multiplied by 10 to get mg/L.
  - WBC reported per µL is multiplied by 10^-3 to get 10^9/L.
  - Platelets reported as 10^4/µL are multiplied by 10 to get 10^9/L.
  - ALP: Japanese labs switched from the JSCC method to the IFCC method in 2020. JSCC values run about 3× IFCC values (JSCC reference about 106–322 U/L, IFCC about 38–113 U/L). The vocabulary range (44–147 U/L) is on the IFCC scale.
- `p` is the probability that a binary item is present when the driver is fully on. `fraction` is `fraction_affected`.
- The severity blank already covers grade gradients: A-DROP for pneumonia, the Tokyo Guidelines Grades I–III for biliary infection, and qSOFA / septic shock in general. A **mode** is listed only when it changes *which* items move, not just how much they move.
- **Shared kinetics.** These apply to every leaf unless a block says otherwise. They are also why next-test choice differs by day.
  - `serum_procalcitonin` rises within 0.25–0.5 d of driver-on. Its half-life after source control is about 1 d.
  - `serum_crp` lags by 0.5–1.5 d and peaks around day 2. It falls with a half-life of 1–2 d after control.
  - `white_blood_cell_count` moves within hours.
  - Fever falls within 1–3 d of effective control. The exceptions are noted per leaf.
  - Imaging opacities (`pulmonary_consolidation`, `ground_glass_opacity`) clear over weeks (decay_scale about 5–10).
  - `erythrocyte_sedimentation_rate` and the `hemoglobin` of anemia of inflammation recover slowly (decay_scale about 3–6).
  - Pyuria and bacteremia clear within 1–3 d of effective antibiotics. Bacteremia from *Staphylococcus aureus* (黄色ブドウ球菌) endocarditis takes 3–7 d.

## 1. Leaf table

| story_id | parent | name_en | name_ja | driver | relieving_actions | rough share of parent (Japan, acute care) | common-critical? |
|---|---|---|---|---|---|---|---|
| `bacterial_pneumonia` | `pneumonia` | Bacterial pneumonia (typical) | 細菌性肺炎（定型肺炎） | persistent_lesion | start_antibiotics | 65–75% (includes aspiration / NHCAP / HAP) | yes; the leading sepsis source, dominated by elderly aspiration |
| `legionella_pneumonia` | `pneumonia` | Legionella pneumonia | レジオネラ肺炎 | persistent_lesion | start_antibiotics (Legionella-active agent only) | 1–4% of hospitalized CAP; 5–10% of ICU CAP | yes; a top cause of fatal CAP, and β-lactam (β-ラクタム系薬) fails |
| `atypical_pneumonia` | `pneumonia` | Atypical pneumonia (Mycoplasma / Chlamydophila type) | 非定型肺炎（マイコプラズマ・クラミドフィラ型） | self_limited | start_antibiotics (macrolide / tetracycline / quinolone; shortens the plateau) | 5–10% (up to 20–30% of CAP under 60 years, epidemic years) | common, rarely critical |
| `viral_pneumonia` | `pneumonia` | Viral pneumonia (influenza, COVID-19, RSV) | ウイルス性肺炎（インフルエンザ・COVID-19・RSウイルス） | self_limited | start_antivirals (partial; early only) | 10–15% (strongly seasonal) | yes; common, and ARDS in a subset |
| `pneumocystis_pneumonia` | `pneumonia` | Pneumocystis pneumonia | ニューモシスチス肺炎 | persistent_lesion | start_antibiotics (sulfamethoxazole-trimethoprim / ST合剤) | 1–2% overall; a large share of hypoxemic pneumonia in immunosuppressed hosts | critical; common only in immunosuppressed hosts |
| `pyelonephritis_nonobstructive` | `pyelonephritis` | Acute pyelonephritis without urinary obstruction | 急性腎盂腎炎（非閉塞性） | persistent_lesion | start_antibiotics | 80–85% | common; critical when bacteremic |
| `pyelonephritis_obstructive` | `pyelonephritis` | Obstructive pyelonephritis | 閉塞性腎盂腎炎 | persistent_lesion | urinary_obstruction_relief (antibiotics alone do not switch it off) | 15–20% of admissions; 30–40% of ICU urosepsis | yes; the classic urologic septic-shock emergency |
| `acute_cholangitis` | `cholangitis` | Acute cholangitis | 急性胆管炎 | persistent_lesion | ercp_biliary_drainage (primary); start_antibiotics (partial, Grade I only) | 100% | yes; Reynolds pentad / Tokyo Grade III |
| `acute_cholecystitis` | `cholecystitis` | Acute cholecystitis | 急性胆嚢炎 | persistent_lesion | cholecystectomy_or_gallbladder_drainage (primary); start_antibiotics (partial; most Grade I) | 100% | common; critical when gangrenous or perforated |
| `cellulitis` | `skin_soft_tissue_infection` | Cellulitis / erysipelas | 蜂窩織炎・丹毒 | persistent_lesion | start_antibiotics | about 95% | common, rarely critical |
| `necrotizing_soft_tissue_infection` | `skin_soft_tissue_infection` | Necrotizing soft-tissue infection (necrotizing fasciitis) | 壊死性軟部組織感染症（壊死性筋膜炎） | persistent_lesion | source_control_drainage (surgical debridement; antibiotics alone do not switch it off) | 2–5% of hospitalized soft-tissue infection | yes; hours matter; STSS surge in Japan 2023–2024 |
| `acute_bacterial_meningitis` | `bacterial_meningitis` | Acute bacterial meningitis | 急性細菌性髄膜炎 | persistent_lesion | start_antibiotics | 100% | yes; uncommon, but minutes-to-hours critical |
| `infective_endocarditis_acute` | `infective_endocarditis` | Acute infective endocarditis | 急性感染性心内膜炎 | persistent_lesion | start_antibiotics; valve_surgery | about 40% | yes; S. aureus type, shock / emboli / acute heart failure |
| `infective_endocarditis_subacute` | `infective_endocarditis` | Subacute infective endocarditis | 亜急性感染性心内膜炎 | persistent_lesion | start_antibiotics; valve_surgery | about 60% | critical (embolic stroke); presents as fever of unknown origin (不明熱) |

Total: 14 leaves (the cap). One leaf is borderline: `legionella_pneumonia`, see its block. Folding it into `bacterial_pneumonia` as a mode gives 13.

The parent ids are deliberately distinct from every leaf id, so `Story.parent` never collides with a `story_id`. I did not check these ids against the existing `stories/*.json` (reading them is forbidden for this task). The caller should check for collisions.

## 2. Leaf blocks

### 2.1 `bacterial_pneumonia`: Bacterial pneumonia (typical) / 細菌性肺炎（定型肺炎）

- **Why a leaf:** the reference leaf of the parent. Pathogen identity is merged: *Streptococcus pneumoniae* (肺炎球菌), *Haemophilus influenzae* (インフルエンザ菌), *Moraxella*, *Klebsiella*, *S. aureus* and the aspiration flora all follow the same course.
- **Timing:** `onset_window_days` [-7, 0] (usually 1–3 d before presentation). `rise_days` [0.5, 3]. `recovery_half_life_days` [1.5, 5]. Opacities have decay_scale 5–10.
- **Discriminating items:**
  - `pulmonary_consolidation` present, p 0.9 (lobar or segmental, usually unilateral)
  - `purulent_sputum` present, p 0.6
  - `crackles` present, p 0.75
  - `white_blood_cell_count` up, 12–25 ×10^9/L, fraction 0.8 (falls below 4 in 5–10% of severe or elderly cases)
  - `neutrophil_fraction` up, 80–92%; `band_neutrophil_fraction` up, fraction 0.4
  - `serum_crp` up, 100–350 mg/L
  - `serum_procalcitonin` up, 0.5–10 ng/mL, fraction 0.7 (above 10 when bacteremic)
  - `chills_rigors` p 0.4; `pleuritic_chest_pain` p 0.3
  - `oxygen_saturation` down, 86–94%; `respiratory_rate` up, 22–32
  - `blood_urea_nitrogen` up, 21–40 mg/dL, fraction 0.5 (the A-DROP "D")
- **Nearest neighbours:**
  - `legionella_pneumonia`, separated by `serum_sodium`, `serum_creatine_kinase`, `serum_ldh`, `serum_ast`/`serum_alt`, `diarrhea`, `altered_mental_status`, and `heart_rate` that is low for the temperature.
  - `atypical_pneumonia`, separated by `white_blood_cell_count`, `purulent_sputum`, `crackles`, `serum_procalcitonin`, consolidation vs `ground_glass_opacity`, and onset abruptness.
  - `viral_pneumonia`, separated by `absolute_lymphocyte_count`, `serum_procalcitonin`, `ground_glass_opacity`, `myalgia`, and the driver (self-limited).
  - Outside the family: acute heart failure (急性心不全; `brain_natriuretic_peptide`, `pulmonary_edema`), pulmonary embolism (肺塞栓症; `d_dimer`, `pulmonary_embolus_on_cta`), aspiration pneumonitis (誤嚥性肺臓炎; see "Not split").
- **Candidate modes:**
  - *Parapneumonic effusion*: `pleural_effusion` p 0.6, `decreased_breath_sounds`, `pleuritic_chest_pain`. Empyema (膿胸) cannot be told from a simple effusion with v0.1 items (see vocab gaps).
  - *Bacteremic / septic*: `shock`, `mean_arterial_pressure` down, `serum_lactate` up, `platelet_count` down, `serum_creatinine` up, `blood_culture_positivity` p 0.6, `serum_procalcitonin` above 10.
  - *Aspiration in the frail elderly* (誤嚥性肺炎): `dysphagia`, `altered_mental_status`, `vomiting`, a lower `body_temperature` peak, `purulent_sputum` less often reported, onset sometimes witnessed.
  - *Cavitating / necrotizing* (*Klebsiella*, PVL-positive *S. aureus*, anaerobes): `cavitary_pulmonary_lesion`, slower defervescence.
- **Context priors:** `dysphagia`, `harmful_alcohol_use`, `diabetes_mellitus`, `recent_antibiotic_exposure` (HAP / NHCAP).

### 2.2 `legionella_pneumonia`: Legionella pneumonia / レジオネラ肺炎

- **Why a leaf (borderline):**
  - It has the same driver and action id as `bacterial_pneumonia`, so a literal reading of rule 4 would make it a mode.
  - I split it under rule 1. Clinicians separate it from typical pneumonia on cheap items alone, without the urinary antigen (尿中抗原). The Legionella prediction score is built from male sex, no cough, dyspnea, CRP ≥187 mg/L, LDH ≥260 U/L and Na <131 mmol/L.
  - The item differences are a correlated multi-organ cluster, not one local add-on. Per-item `fraction_affected` mixes items independently, so as a mode the cluster would be smeared and lose its power.
  - Its course on the usual first-line β-lactam (β-ラクタム系薬) also differs: it keeps progressing. See the action note in section 6.
- **Timing:** `onset_window_days` [-6, 0]. `rise_days` [1, 3] (rapid radiographic progression). `recovery_half_life_days` [2, 7]. Defervescence takes 3–5 d even on a macrolide (マクロライド系薬) or quinolone (キノロン系薬).
- **Discriminating items:**
  - `serum_sodium` down, 124–133 mmol/L, fraction 0.55
  - `serum_creatine_kinase` up, 300–5000 U/L, fraction 0.35
  - `serum_ldh` up, 300–800 U/L, fraction 0.7
  - `serum_crp` up, 200–450 mg/L
  - `serum_ast` / `serum_alt` up, 60–250 U/L, fraction 0.5
  - `body_temperature` up, 39–40.5 °C, with `heart_rate` up only to 85–110 (relative bradycardia, 比較的徐脈), fraction 0.4
  - `diarrhea` p 0.35; `altered_mental_status` p 0.35; `headache` p 0.4
  - `cough` p 0.6 (often dry early); `purulent_sputum` p 0.2
  - `serum_phosphate` down, 1.2–2.4 mg/dL, fraction 0.3; `serum_creatinine` up, 1.5–4 mg/dL, fraction 0.35
  - `pulmonary_consolidation` p 0.95; `urine_rbc_per_hpf` up, 5–30, fraction 0.25; `serum_procalcitonin` up, 1–30 ng/mL
- **Nearest neighbours:**
  - `bacterial_pneumonia` (items as listed above).
  - `atypical_pneumonia`: Legionella has a far higher `serum_crp`, `serum_procalcitonin` and `serum_ldh`, plus hyponatremia, CK rise and severity. Mycoplasma is mild, with a normal `white_blood_cell_count`.
  - `viral_pneumonia`: `serum_procalcitonin`, `absolute_lymphocyte_count`, consolidation vs bilateral `ground_glass_opacity`.
- **Candidate modes:**
  - *Severe*: `shock`, `pao2_fio2_ratio` below 200, rhabdomyolysis with AKI (`serum_creatine_kinase` above 5000, `serum_creatinine`, `dark_urine`).
  - *Neurologic-dominant*: `altered_mental_status`, `headache`, `glasgow_coma_scale` down.
- **Context priors:** hot-spring or circulating-bath aerosol exposure is the key prior, and the vocabulary lacks it (see gaps). Also `harmful_alcohol_use`, `immunosuppression`, smoking (not in vocab).

### 2.3 `atypical_pneumonia`: Atypical pneumonia (Mycoplasma / Chlamydophila type) / 非定型肺炎（マイコプラズマ・クラミドフィラ型）

- **Why a leaf:**
  - The Japanese Respiratory Society (日本呼吸器学会) table separating atypical from bacterial pneumonia is built from exactly the vocabulary-visible course items (stubborn cough, poor auscultation findings, no sputum, WBC <10 ×10^9/L) plus age and comorbidity.
  - The natural course is self-limited over 1–3 weeks, a different driver from `bacterial_pneumonia`.
  - *Chlamydophila pneumoniae* (肺炎クラミドフィラ) is merged in: the vocabulary cannot separate it.
- **Timing:** `onset_window_days` [-14, -2] (gradual; presents after 3–10 d of symptoms). `rise_days` [2, 7]. `plateau_days` [7, 21]. `recovery_half_life_days` [3, 10]. The cough outlasts the fever (cough decay_scale about 3).
- **Discriminating items:**
  - `cough` p 0.95 (dry, stubborn, persists after the fever)
  - `purulent_sputum` p 0.1
  - `crackles` p 0.35 (exam findings poor relative to the imaging)
  - `white_blood_cell_count` mostly stays at 4–10 ×10^9/L (up to 10–13 in only about 15%)
  - `serum_procalcitonin` up only to 0.05–0.25 ng/mL
  - `serum_crp` up, 20–150 mg/L
  - `pulmonary_infiltrate` p 0.9; `ground_glass_opacity` p 0.5; `pulmonary_consolidation` p 0.35 (bronchopneumonic, usually unilateral lower zone)
  - `headache` p 0.45; `sore_throat` p 0.4; `myalgia` p 0.2
  - `oxygen_saturation` mildly down, 92–97%, fraction 0.4
  - `serum_ast` / `serum_alt` up, 50–150 U/L, fraction 0.2
- **Nearest neighbours:**
  - `bacterial_pneumonia` (see 2.1).
  - `viral_pneumonia`: gradual vs abrupt onset; `absolute_lymphocyte_count`; how deep `oxygen_saturation` falls; bilateral `ground_glass_opacity`; `myalgia`.
  - `legionella_pneumonia` (see 2.2).
- **Candidate modes:**
  - *Extrapulmonary, mucocutaneous* (Mycoplasma-induced rash and mucositis, マイコプラズマ関連皮膚粘膜疹): `rash`, `oral_ulcer`, `conjunctivitis`.
  - *Hemolytic* (cold agglutinin, 寒冷凝集素): `direct_coombs_positivity`, `serum_haptoglobin` down, `serum_ldh` up, `serum_bilirubin_indirect` up.
  - *Hepatitic*: `serum_alt` up.
- **Driver note:** if the engine cannot let a relieving action end a `self_limited` plateau early, fall back to `persistent_lesion` with `recovery_half_life_days` of at least 3. Either way, an ineffective β-lactam must not be recorded as the relieving action (section 6).

### 2.4 `viral_pneumonia`: Viral pneumonia (influenza, COVID-19, RSV) / ウイルス性肺炎（インフルエンザ・COVID-19・RSウイルス）

- **Why a leaf:**
  - The driver differs (self-limited).
  - The items differ: lymphopenia, low procalcitonin, bilateral ground-glass opacity, myalgia.
  - The decision it serves ("antibiotics or not") is the most frequent one in the parent.
  - The three viruses are merged (rule 3). See the modes for the one course difference.
- **Timing:** `onset_window_days` [-10, -1] (onset of the influenza-like illness). `rise_days` [1, 5]. `plateau_days` [5, 14]. `recovery_half_life_days` [3, 10]. Desaturation lag (`oxygen_saturation` `lag_days`) differs: 1–3 d for influenza, 5–10 d for COVID-19 (新型コロナウイルス感染症).
- **Discriminating items:**
  - `absolute_lymphocyte_count` down, 0.3–0.9 ×10^9/L
  - `white_blood_cell_count` normal or down, 2.5–8 ×10^9/L
  - `serum_procalcitonin` stays at 0.05–0.3 ng/mL (below 0.5 without bacterial co-infection)
  - `ground_glass_opacity` p 0.85 (bilateral, peripheral); `pulmonary_consolidation` p 0.3
  - `oxygen_saturation` down, 84–93%; `pao2_fio2_ratio` down, 120–300 mmHg
  - `myalgia` p 0.6; `headache` p 0.45; `sore_throat` p 0.4; `fever_history` p 0.95
  - `cough` p 0.8; `purulent_sputum` p 0.1
  - `serum_ldh` up, 250–600 U/L
  - `serum_ferritin` up, 300–1500 ng/mL, fraction 0.5; `d_dimer` up, 0.5–3 µg/mL FEU, fraction 0.5
  - `serum_crp` up, 10–120 mg/L; `serum_creatine_kinase` up, 300–3000 U/L, fraction 0.15 (influenza myositis)
- **Nearest neighbours:**
  - `pneumocystis_pneumonia`: viral pneumonia has `myalgia`, `sore_throat` and `headache`. It is self-limited rather than progressive, and its `serum_ldh` is lower. `immunosuppression` acts as a prior.
  - `atypical_pneumonia` (see 2.3).
  - `bacterial_pneumonia`: `serum_procalcitonin`, `white_blood_cell_count`, `neutrophil_fraction`, `purulent_sputum`, lobar consolidation.
- **Candidate modes:**
  - *Influenza-type*: early desaturation (lag 1–3 d), high `myalgia`, `serum_creatine_kinase` up.
  - *COVID-19-type*: late desaturation (lag 5–10 d), `d_dimer` and `serum_ferritin` up, deeper lymphopenia, `deep_venous_thrombosis` / `pulmonary_embolus_on_cta` in a minority.
  - *ARDS*: `pao2_fio2_ratio` below 150, `arterial_ph` and lactate changes.
  - Influenza followed by secondary bacterial pneumonia is a comorbid combination, not a mode.
- **Split watch:** if blind cases show a bimodal desaturation lag that the onset blank cannot absorb, split influenza from COVID-19. Not now (rule 7).

### 2.5 `pneumocystis_pneumonia`: Pneumocystis pneumonia / ニューモシスチス肺炎

- **Why a leaf:** rule 6's own example. The course itself differs: subacute and progressive, with no self-limitation, slow response, and frequent worsening in the first 3–5 d of therapy. Driver and timing therefore cannot share a leaf with `viral_pneumonia` or `bacterial_pneumonia`.
- **Timing:** `onset_window_days` [-28, -2]. In non-HIV hosts the onset is 3–10 d before presentation, often after a corticosteroid (副腎皮質ステロイド) taper. In HIV it is 2–4 weeks. `rise_days` [3, 14]. `recovery_half_life_days` [4, 14].
- **Discriminating items:**
  - `immunosuppression` p 0.95 (context; works as a prior)
  - `ground_glass_opacity` p 0.95 (bilateral, diffuse or perihilar)
  - `oxygen_saturation` down, 80–92%; `pao2_fio2_ratio` down, 100–300 mmHg; `arterial_paco2` down, 28–35 mmHg
  - `serum_ldh` up, 350–900 U/L, fraction 0.9
  - `dyspnea` p 0.9; `cough` p 0.8 (dry); `crackles` p 0.3; `purulent_sputum` p 0.05
  - `serum_procalcitonin` 0.05–0.3 ng/mL; `serum_crp` up, 30–150 mg/L
  - Key negatives against `viral_pneumonia`: `myalgia` p 0.05, `sore_throat` p 0.05, `headache` p 0.1
  - `absolute_lymphocyte_count` down, 0.2–0.8 ×10^9/L; `cd4_t_cell_count` down, 20–200 cells/µL (HIV mode)
  - `pulmonary_consolidation` p 0.2; `pleural_effusion` p 0.05
- **Nearest neighbours:**
  - `viral_pneumonia` (see 2.4).
  - `bacterial_pneumonia`: `purulent_sputum`, lobar consolidation, `white_blood_cell_count`, `serum_procalcitonin`.
  - Outside the family, and the real competitors: drug-induced pneumonitis (薬剤性肺炎), cytomegalovirus pneumonia (サイトメガロウイルス肺炎), acute exacerbation of interstitial pneumonia (間質性肺炎急性増悪). Their best separators, β-D-glucan (β-D-グルカン) and KL-6, are not in v0.1.
- **Candidate modes:**
  - *Non-HIV*: fulminant, 3–7 d, severe hypoxemia, higher mortality.
  - *HIV-associated*: indolent, 2–4 weeks, milder hypoxemia, `cd4_t_cell_count` below 200.

### 2.6 `pyelonephritis_nonobstructive`: Acute pyelonephritis without urinary obstruction / 急性腎盂腎炎（非閉塞性）

- **Why a leaf:** the reference leaf of the parent. Catheter-associated infection (カテーテル関連尿路感染症) and febrile urinary tract infection in men are modes. The catheter is a prior.
- **Timing:** `onset_window_days` [-4, 0]. Cystitis symptoms may precede by 1–3 d. `rise_days` [0.5, 2]. `recovery_half_life_days` [1, 3]. Defervescence within 48–72 h is expected, and its absence is itself a signal of obstruction or abscess.
- **Discriminating items:**
  - `urine_wbc_per_hpf` up, 20 to over 100/HPF, fraction 0.95
  - `urine_leukocyte_esterase_positivity` p 0.9; `urine_nitrite_positivity` p 0.6
  - `cva_tenderness` p 0.8; `flank_pain` p 0.8
  - `dysuria` p 0.5; `urinary_frequency_urgency` p 0.5
  - `body_temperature` up, 38.5–40 °C; `chills_rigors` p 0.6
  - `urine_culture_positivity` p 0.9; `gram_negative_bacteremia` p 0.2
  - `serum_crp` up, 80–300 mg/L; `serum_procalcitonin` up, 0.3–5 ng/mL
  - `white_blood_cell_count` up, 11–20 ×10^9/L
  - Key negative: `hydronephrosis_urinary_obstruction` stays at its healthy prevalence
  - `shock` p 0.05; `serum_creatinine` up, 1.2–1.8 mg/dL, fraction 0.2
- **Nearest neighbours:**
  - `pyelonephritis_obstructive`: `hydronephrosis_urinary_obstruction` decides it. The obstructive leaf also has more `shock`, `platelet_count` down, `serum_creatinine` up, higher `serum_procalcitonin`, more `urine_rbc_per_hpf`, and *weaker* pyuria and `dysuria`. In time: no defervescence until relief.
  - `acute_cholecystitis` / `acute_cholangitis` for right-sided pain: urinalysis items, `cva_tenderness` vs `right_upper_quadrant_tenderness`, liver tests.
  - Outside the family: renal abscess (腎膿瘍), acute appendicitis (急性虫垂炎), pelvic inflammatory disease (骨盤内炎症性疾患).
- **Candidate modes:**
  - *Catheter-associated*: `indwelling_urinary_catheter_present`; `dysuria`, `flank_pain` and `cva_tenderness` are less frequent.
  - *Male febrile UTI / acute bacterial prostatitis* (急性細菌性前立腺炎): `urinary_retention`, `suprapubic_pain` / `pelvic_pain`, `cva_tenderness` absent.
  - *Bacteremic / septic*: `gram_negative_bacteremia` p 0.6, `shock`, `serum_lactate`, `platelet_count` down.
- **Context priors:** `pregnancy_postpartum`, `diabetes_mellitus`, `indwelling_urinary_catheter_present`.

### 2.7 `pyelonephritis_obstructive`: Obstructive pyelonephritis / 閉塞性腎盂腎炎

- **Why a leaf:**
  - The relieving action differs (`urinary_obstruction_relief`).
  - The time course differs: antibiotics alone do not switch the driver off, and the patient deteriorates over hours.
  - A vocabulary item decides it (`hydronephrosis_urinary_obstruction`).
- **Timing:** `onset_window_days` [-3, 0], often preceded by renal colic (腎疝痛). `rise_days` [0.25, 1.5]. `recovery_half_life_days` [0.75, 3] after decompression.
- **Discriminating items:**
  - `hydronephrosis_urinary_obstruction` p 0.95
  - `shock` p 0.35; `mean_arterial_pressure` down, 50–70 mmHg, fraction 0.4
  - `serum_procalcitonin` up, 2–50 ng/mL
  - `platelet_count` down, 40–130 ×10^9/L, fraction 0.5
  - `serum_creatinine` up, 1.4–3.5 mg/dL, fraction 0.6
  - `serum_lactate` up, 2.5–6 mmol/L, fraction 0.5
  - `urine_rbc_per_hpf` up, 10–100/HPF, fraction 0.6; `gross_hematuria` p 0.15
  - `urine_wbc_per_hpf` up, but fraction only 0.75 (the bladder urine can be bland when the kidney is fully obstructed); `dysuria` p 0.25
  - `flank_pain` p 0.85 (colicky onset); `vomiting` p 0.4
  - `gram_negative_bacteremia` p 0.5; `prothrombin_time_inr` up, 1.3–1.8, fraction 0.3 (sepsis-associated coagulopathy / DIC)
- **Nearest neighbours:** `pyelonephritis_nonobstructive` (see 2.6).
- **Candidate modes:**
  - *Ureteral stone* (尿管結石): `urine_rbc_per_hpf`, `gross_hematuria`, colic.
  - *Malignant / stricture / stent obstruction*: `recent_surgery_instrumentation`, no colic.
  - *Pyonephrosis* (膿腎症): the same items at higher severity.
  - Emphysematous pyelonephritis (気腫性腎盂腎炎) is not a mode, because the vocabulary cannot see renal gas (see "Not split").

### 2.8 `acute_cholangitis`: Acute cholangitis / 急性胆管炎

- **Why a leaf:** a single parent with a single leaf. The cause (stone, stricture, stent) only changes which items move, so it is a set of modes.
- **Timing:** `onset_window_days` [-3, 0]. `rise_days` [0.25, 2]. `recovery_half_life_days` [1, 4] after drainage. Bilirubin decay_scale about 2; ALP and GGT decay_scale 3–4.
- **Discriminating items:**
  - `serum_bilirubin_total` up, 2–8 mg/dL, direct-dominant (`serum_bilirubin_direct` up, 1.5–6)
  - `serum_alkaline_phosphatase` up, 200–800 U/L (IFCC scale)
  - `serum_gamma_glutamyl_transferase` up, 150–900 U/L
  - `serum_alt` / `serum_ast` spike to 150–800 U/L in the stone mode, with `adapt_half_life_days` 1–3 (the spike fades while the obstruction persists)
  - `biliary_duct_dilation` p 0.85
  - `chills_rigors` p 0.7; `body_temperature` up, 38.5–40 °C
  - `jaundice` p 0.6; `right_upper_quadrant_pain` p 0.7
  - `gram_negative_bacteremia` p 0.4 (`blood_culture_positivity` p 0.45)
  - `serum_procalcitonin` up, 1–20 ng/mL; `white_blood_cell_count` up, 12–20 ×10^9/L, fraction 0.75; `serum_crp` up, 50–250 mg/L (lags about 1 d)
  - Negatives against cholecystitis: `gallbladder_wall_thickening` p 0.2, `pericholecystic_fluid` p 0.05
- **Nearest neighbours:**
  - `acute_cholecystitis`: bilirubin, ALP, GGT, `biliary_duct_dilation` and `jaundice` point to cholangitis; `gallbladder_wall_thickening`, `pericholecystic_fluid` and the Murphy-type `right_upper_quadrant_tenderness` point to cholecystitis.
  - `pyelonephritis_nonobstructive` (right side): urinalysis.
  - Outside the family: uninfected biliary obstruction (胆道閉塞), which lacks `body_temperature`, `chills_rigors`, `serum_procalcitonin` and `gram_negative_bacteremia`. Liver abscess (肝膿瘍), seen as `hepatic_abscess_collection`. Cholestatic drug-induced liver injury (胆汁うっ滞型薬物性肝障害), which has no duct dilation and usually no rigors.
- **Candidate modes:**
  - *Choledocholithiasis* (総胆管結石): ALT/AST spike, pain, mild `serum_lipase` / `serum_amylase` rise (fraction 0.15).
  - *Malignant or benign stricture*: higher bilirubin (5–20 mg/dL), no ALT spike, little pain. Cholestasis usually starts before the fever. A single driver fits this poorly, and it is close to a comorbid combination of obstruction plus infection; expect weak fits.
  - *Stent occlusion* (ステント閉塞): `recent_surgery_instrumentation`.
  - *Grade III*: `shock`, `altered_mental_status`, `platelet_count` down, `prothrombin_time_inr` up, `serum_creatinine` up, `pao2_fio2_ratio` down.
- **Action note:** many Grade I cases settle on antibiotics plus spontaneous stone passage. If the engine treats every listed action as fully relieving, listing `start_antibiotics` would wrongly switch the driver off in Grade II and III. See section 6.

### 2.9 `acute_cholecystitis`: Acute cholecystitis / 急性胆嚢炎

- **Why a leaf:** a single parent with a single leaf. Acalculous and gangrenous forms are modes or priors, because they share the driver and the action.
- **Timing:** `onset_window_days` [-4, 0] (pain lasting more than 6 h; typically 1–2 d before presentation). `rise_days` [0.5, 2]. `recovery_half_life_days` [1.5, 5].
- **Discriminating items:**
  - `right_upper_quadrant_tenderness` p 0.85 (Murphy sign, Murphy徴候)
  - `right_upper_quadrant_pain` p 0.9 (continuous)
  - `gallbladder_wall_thickening` p 0.85
  - `pericholecystic_fluid` p 0.4
  - Key negative: `biliary_duct_dilation` p 0.05
  - `serum_bilirubin_total` mostly normal; up to 1.3–3 mg/dL in a fraction of 0.3 (compression or Mirizzi-type)
  - `serum_alkaline_phosphatase` / `serum_gamma_glutamyl_transferase` mildly up, fraction 0.3
  - `serum_crp` up, 30–300 mg/L (the high end suggests gangrene); `white_blood_cell_count` up, 11–18 ×10^9/L
  - `body_temperature` up, 37.8–38.8 °C, p 0.6; `chills_rigors` p 0.2
  - `nausea` p 0.6; `vomiting` p 0.4; `blood_culture_positivity` p 0.1
- **Nearest neighbours:**
  - `acute_cholangitis` (see 2.8).
  - `pyelonephritis_nonobstructive` (right side).
  - Outside the family: biliary colic (胆石疝痛), which is self-limited within hours and has no `serum_crp` or `white_blood_cell_count` rise. Acute pancreatitis (急性膵炎), seen as `serum_lipase` and `pancreatic_inflammatory_change`. Peptic ulcer perforation (消化性潰瘍穿孔). Acute hepatitis (急性肝炎).
- **Candidate modes:**
  - *Gangrenous / perforated* (壊疽性胆嚢炎・胆嚢穿孔): `peritoneal_signs`, `pericholecystic_fluid`, `shock`, `serum_crp` above 200, `white_blood_cell_count` above 18.
  - *Acalculous* (無石胆嚢炎): ICU host, `altered_mental_status` (pain not reportable), `recent_surgery_instrumentation`, more `shock`. The vocabulary cannot see the absence of stones.
  - *Emphysematous* (気腫性胆嚢炎): `diabetes_mellitus` prior. The gas is not visible to v0.1.

### 2.10 `cellulitis`: Cellulitis / erysipelas / 蜂窩織炎・丹毒

- **Why a leaf:** the reference leaf of the parent. Erysipelas is merged, because the vocabulary cannot see demarcation or depth.
- **Timing:** `onset_window_days` [-7, 0]. `rise_days` [1, 3]. `recovery_half_life_days` [2, 6]; local signs have decay_scale about 2. Erythema often extends for 24–48 h after effective antibiotics start. The engine has no carry-over for `persistent_lesion`, so expect a small misfit there.
- **Discriminating items:**
  - `skin_soft_tissue_infection_signs` p 0.98
  - Key negative: `pain_out_of_proportion` p 0.05
  - `vesicular_bullous_rash` p 0.07; `skin_ulcer_necrosis` p 0.1 (portal ulcer, not necrosis)
  - `soft_tissue_gas` stays at its healthy prevalence
  - `body_temperature` up, 37.8–39.5 °C, p 0.6; `chills_rigors` p 0.3
  - `white_blood_cell_count` up, 10–15 ×10^9/L, fraction 0.5
  - `serum_crp` up, 30–200 mg/L
  - LRINEC-type negatives: `serum_creatine_kinase`, `serum_sodium` and `serum_creatinine` unaffected
  - `shock` p 0.03; `serum_procalcitonin` 0.05–0.5 ng/mL; `lymphadenopathy` p 0.2 (regional)
- **Nearest neighbours:**
  - `necrotizing_soft_tissue_infection`. The LRINEC items are all in v0.1: `serum_crp` ≥150 mg/L, `white_blood_cell_count` >15, `hemoglobin` <13.5, `serum_sodium` <135, `serum_creatinine` >1.6, `serum_glucose` >180. Add `pain_out_of_proportion`, `vesicular_bullous_rash`, `skin_ulcer_necrosis`, `soft_tissue_gas`, `shock` and `serum_creatine_kinase`. In time, the necrotizing leaf progresses over hours despite antibiotics.
  - Outside the family: deep venous thrombosis (深部静脈血栓症; `deep_venous_thrombosis`, `d_dimer`, usually afebrile), gout / pseudogout (痛風・偽痛風; `joint_swelling`, `serum_uric_acid`, synovial items), septic arthritis (化膿性関節炎), stasis dermatitis (うっ滞性皮膚炎).
- **Candidate modes:**
  - *Erysipelas-type*: abrupt high fever with `chills_rigors`.
  - *Bullous*: `vesicular_bullous_rash`.
  - *Bacteremic* (group A or G streptococcus, elderly): `blood_culture_positivity` p 0.2, `shock` p 0.1.
- **Context priors:** `diabetes_mellitus`, `peripheral_edema` (lymphedema or venous insufficiency as the substrate).

### 2.11 `necrotizing_soft_tissue_infection`: Necrotizing soft-tissue infection (necrotizing fasciitis) / 壊死性軟部組織感染症（壊死性筋膜炎）

- **Why a leaf:**
  - The relieving action differs (surgical debridement, `source_control_drainage`).
  - The course differs: progression over hours, with no response to antibiotics alone.
  - Many vocabulary items differ.
- **Timing:** `onset_window_days` [-3, 0]. `rise_days` [0.25, 1.5]. `recovery_half_life_days` [2, 7] after debridement, which is often repeated. `skin_ulcer_necrosis` and `vesicular_bullous_rash` lag 0.5–2 d behind the pain.
- **Discriminating items:**
  - `pain_out_of_proportion` p 0.75
  - `vesicular_bullous_rash` p 0.35 (hemorrhagic bullae, 血疱); `skin_ulcer_necrosis` p 0.4
  - `soft_tissue_gas` p 0.3 (up to 0.8 in the polymicrobial and clostridial modes)
  - `shock` p 0.45; `serum_lactate` up, 3–8 mmol/L
  - `serum_crp` up, 150–400 mg/L
  - `white_blood_cell_count` up, 15–30 ×10^9/L, fraction 0.8 (leukopenia in fulminant streptococcal disease)
  - `serum_sodium` down, 126–134 mmol/L, fraction 0.5
  - `serum_creatinine` up, 1.6–4 mg/dL, fraction 0.6
  - `serum_creatine_kinase` up, 500–20000 U/L, fraction 0.5; `hemoglobin` down, 9–13 g/dL, fraction 0.5; `serum_glucose` up, 180–400 mg/dL, fraction 0.4
  - `platelet_count` down, 30–120 ×10^9/L, fraction 0.5; `prothrombin_time_inr` up, 1.3–2, fraction 0.4
- **Nearest neighbours:**
  - `cellulitis` (see 2.10).
  - Outside the family: pyomyositis (化膿性筋炎), streptococcal toxic shock without a soft-tissue focus, compartment syndrome (コンパートメント症候群), phlegmasia (有痛性青股腫).
- **Candidate modes:** all share the driver and debridement.
  - *Type I polymicrobial / Fournier gangrene* (フルニエ壊疽): `diabetes_mellitus`, `scrotal_pain_swelling`, `soft_tissue_gas` p 0.7, slower (1–3 d).
  - *Type II group A streptococcal / STSS* (劇症型溶血性レンサ球菌感染症): healthy host, fastest course, `shock`, `serum_creatinine`, `diarrhea` / `vomiting`, erythroderma (`rash`), little gas.
  - *Vibrio vulnificus* (ビブリオ・バルニフィカス感染症): `harmful_alcohol_use` / cirrhosis prior, hemorrhagic bullae, shock within 24 h.
  - *Clostridial myonecrosis / gas gangrene* (ガス壊疽): `soft_tissue_gas` p 0.9, hemolysis (`hemoglobin` down, `serum_ldh` up, `serum_bilirubin_indirect` up, `dark_urine`).

### 2.12 `acute_bacterial_meningitis`: Acute bacterial meningitis / 急性細菌性髄膜炎

- **Why a leaf:** a single parent with a single leaf. The pathogens are modes (rule 3), and post-neurosurgical meningitis is a prior.
- **Timing:** `onset_window_days` [-3, 0] (under 24 h when fulminant). `rise_days` [0.25, 1.5]. `recovery_half_life_days` [1.5, 5]. CSF items have decay_scale 2–4, and `csf_protein` 4–8. Sequelae (`hearing_loss`, `focal_neurologic_deficit`) do not decay. A story cannot express that, so give them low p.
- **Discriminating items:**
  - `csf_wbc_count` up, 500–10000 cells/µL
  - `csf_neutrophil_fraction` up, 80–95% (`csf_lymphocyte_fraction` down, 5–20%)
  - `csf_glucose` down, 5–35 mg/dL
  - `csf_protein` up, 100–500 mg/dL
  - `csf_opening_pressure` up, 25–45 cmH2O
  - `neck_stiffness` p 0.75; `headache` p 0.85; `photophobia` p 0.3
  - `altered_mental_status` p 0.7; `glasgow_coma_scale` down, 8–13 points, fraction 0.7; `seizure` p 0.2
  - `body_temperature` up, 38.5–40 °C, p 0.9; `serum_procalcitonin` up, 1–20 ng/mL; `serum_crp` up, 80–300 mg/L
  - `blood_culture_positivity` p 0.6; `white_blood_cell_count` up, 12–25 ×10^9/L
  - `petechiae_purpura` p 0.1 (0.6 in the meningococcal mode); `focal_neurologic_deficit` p 0.2; `cranial_nerve_palsy` p 0.1; `serum_sodium` down, 128–134 mmol/L, fraction 0.3
- **Nearest neighbours:**
  - In the family: `infective_endocarditis_acute`, through embolic meningoencephalitis. It shows modest CSF pleocytosis (usually under 500 cells/µL) with near-normal `csf_glucose`, plus `cardiac_vegetation`, `cardiac_murmur` and `brain_mri_abnormality`.
  - Outside the family, and the real competitors: aseptic (viral) meningitis (無菌性髄膜炎; `csf_wbc_count` 10–500, lymphocytic, normal `csf_glucose`, low `serum_procalcitonin`). Herpes simplex encephalitis (単純ヘルペス脳炎; `temporal_lobe_lesion`, `csf_viral_pcr_positivity`, `csf_red_blood_cell_count`). Brain abscess (脳膿瘍; `ring_enhancing_lesion`). Subarachnoid hemorrhage (くも膜下出血; `csf_red_blood_cell_count`, `brain_ct_acute_abnormality`). Tuberculous and cryptococcal meningitis (結核性髄膜炎・クリプトコックス髄膜炎), which are subacute.
- **Candidate modes:**
  - *Pneumococcal* (肺炎球菌性): elderly, `sinusitis_on_imaging` or concurrent pneumonia, deeper coma, very high `csf_protein`.
  - *Meningococcal* (髄膜炎菌性): `petechiae_purpura`, `shock`, `platelet_count` down, `prothrombin_time_inr` up, under 24 h. This is the purpura fulminans pattern (電撃性紫斑病).
  - *Listeria* (リステリア): elderly or `immunosuppression`; `csf_lymphocyte_fraction` higher, `csf_glucose` often normal; `cranial_nerve_palsy` with brainstem `brain_mri_abnormality` (rhombencephalitis, 菱脳炎); onset over 1–4 d.
  - *Partially treated*: `recent_antibiotic_exposure`, less neutrophilic CSF, `blood_culture_positivity` low.

### 2.13 `infective_endocarditis_acute`: Acute infective endocarditis / 急性感染性心内膜炎

- **Why a leaf:**
  - Same driver and actions as the subacute leaf, but the time course differs by an order of magnitude (days vs weeks to months). One onset window and rise range cannot hold both without becoming meaningless.
  - The items differ: sepsis, shock and metastatic abscess here; anemia, ESR and immune phenomena in the subacute leaf.
- **Timing:** `onset_window_days` [-14, 0]. `rise_days` [1, 4]. `recovery_half_life_days` [3, 10]. Defervescence takes 5–7 d with *S. aureus*. Valve damage does not reverse with antibiotics: `cardiac_murmur` and `cardiac_vegetation` have decay_scale of 10 or more.
- **Discriminating items:**
  - `blood_culture_positivity` p 0.95 (persistent)
  - `cardiac_vegetation` p 0.75 (transthoracic plus transesophageal echocardiography)
  - `cardiac_murmur` p 0.6 (new regurgitant murmur)
  - `shock` p 0.25; `serum_lactate` up, fraction 0.3
  - `focal_neurologic_deficit` p 0.25; `brain_mri_abnormality` p 0.4 (including silent emboli)
  - `pulmonary_edema` p 0.25; `brain_natriuretic_peptide` up, 300–2000 pg/mL (or `nt_pro_bnp` up), fraction 0.35
  - `splenic_lesion` p 0.15; `vertebral_osteomyelitis_on_imaging` p 0.1; `spinal_epidural_collection` p 0.05
  - `platelet_count` down, 50–130 ×10^9/L, fraction 0.4; `serum_creatinine` up, 1.3–3 mg/dL, fraction 0.4
  - `serum_crp` up, 100–300 mg/L; `serum_procalcitonin` up, 1–20 ng/mL; `white_blood_cell_count` up, 12–25 ×10^9/L
  - `body_temperature` up, 38.5–40.5 °C, with `chills_rigors` p 0.6; key negative: `weight_loss` p 0.05
- **Nearest neighbours:**
  - `infective_endocarditis_subacute`: onset window and rise; `weight_loss`, `night_sweats`, `hemoglobin` down, `erythrocyte_sedimentation_rate`, `rheumatoid_factor_titer`, `complement_c3` and `splenomegaly` for subacute, against `shock`, `serum_procalcitonin`, metastatic abscesses and acute `pulmonary_edema` for acute.
  - `acute_bacterial_meningitis` (see 2.12).
  - Outside the family: *S. aureus* bacteremia without endocarditis and catheter-related bloodstream infection (黄色ブドウ球菌菌血症・カテーテル関連血流感染症). These have no `cardiac_vegetation` and no new `cardiac_murmur`, and cultures clear fast.
- **Candidate modes:**
  - *Left-sided with acute heart failure*: `pulmonary_edema`, `brain_natriuretic_peptide`, `cardiomegaly`, `dyspnea`.
  - *Embolic CNS*: `focal_neurologic_deficit`, `brain_mri_abnormality`, `altered_mental_status`, `seizure`.
  - *Right-sided* (右心系感染性心内膜炎; tricuspid; `central_venous_catheter_present` / `hemodialysis_access_present`): septic pulmonary emboli seen as `pulmonary_nodule` / `cavitary_pulmonary_lesion`, plus `pleuritic_chest_pain`.
  - *Perivalvular abscess* (弁輪部膿瘍): persistent fever; needs `valve_surgery`. The vocabulary cannot see it (section 4).
- **Context priors:** `hemodialysis_access_present`, `central_venous_catheter_present`, `recent_surgery_instrumentation`. A prosthetic valve is the main prior, and it is missing from v0.1.

### 2.14 `infective_endocarditis_subacute`: Subacute infective endocarditis / 亜急性感染性心内膜炎

- **Why a leaf:** see 2.13. This is the textbook course split.
- **Timing:** `onset_window_days` [-120, -10] (median 4–8 weeks of symptoms). `rise_days` [7, 30]. `recovery_half_life_days` [5, 20]. `hemoglobin` and `erythrocyte_sedimentation_rate` have decay_scale 3–5.
- **Discriminating items:**
  - Timing: an onset window of weeks to months is the strongest single separator.
  - `hemoglobin` down, 8–11.5 g/dL, fraction 0.7
  - `erythrocyte_sedimentation_rate` up, 50–110 mm/h
  - `serum_crp` up, 20–100 mg/L; `serum_procalcitonin` 0.1–0.8 ng/mL; `white_blood_cell_count` 6–13 ×10^9/L (up in a fraction of 0.4)
  - `weight_loss` p 0.45; `night_sweats` p 0.4; `fatigue_malaise` p 0.8; `anorexia_poor_oral_intake` p 0.5
  - `cardiac_murmur` p 0.85; `cardiac_vegetation` p 0.85
  - `blood_culture_positivity` p 0.85 (lower after `recent_antibiotic_exposure`)
  - `splenomegaly` p 0.3
  - Immune-complex items: `urine_rbc_per_hpf` up, 5–50/HPF, fraction 0.45; `urine_protein_dipstick` up, 1–2, fraction 0.3; `complement_c3` down, 50–85 mg/dL, fraction 0.3; `rheumatoid_factor_titer` up, 20–200 IU/mL, fraction 0.45
  - `focal_neurologic_deficit` p 0.2; `petechiae_purpura` p 0.2; `body_temperature` up only to 37.5–38.8 °C (low-grade); `shock` p 0.03
- **Nearest neighbours:**
  - `infective_endocarditis_acute` (see 2.13).
  - Outside the family (causes of fever of unknown origin, 不明熱): systemic lupus erythematosus and vasculitis (全身性エリテマトーデス・血管炎; `ana_positivity`, `anti_dsdna_antibody_titer`, both `complement_c3` and `complement_c4` low). Lymphoma (悪性リンパ腫; `serum_ldh`, `lymphadenopathy`, negative cultures). Tuberculosis (結核). Cardiac myxoma (心臓粘液腫).
- **Candidate modes:**
  - *Culture-negative after prior antibiotics* (血液培養陰性心内膜炎): `recent_antibiotic_exposure`, `blood_culture_positivity` p 0.3.
  - *Immune-complex glomerulonephritis*: `urine_rbc_per_hpf`, `urinary_casts`, `complement_c3` down, `serum_creatinine` up.
  - *Stroke-first presentation*: `focal_neurologic_deficit`, `brain_mri_abnormality`.
  - *Spondylodiscitis-first presentation* (化膿性脊椎炎), enterococcal or streptococcal: `back_pain`, `spinal_tenderness`, `vertebral_osteomyelitis_on_imaging`.

## 3. Parent table

| parent id | name_en | name_ja | leaves |
|---|---|---|---|
| `pneumonia` | Pneumonia | 肺炎 | `bacterial_pneumonia`, `legionella_pneumonia`, `atypical_pneumonia`, `viral_pneumonia`, `pneumocystis_pneumonia` |
| `pyelonephritis` | Acute pyelonephritis (incl. complicated UTI) | 急性腎盂腎炎（複雑性尿路感染症を含む） | `pyelonephritis_nonobstructive`, `pyelonephritis_obstructive` |
| `cholangitis` | Acute cholangitis | 急性胆管炎 | `acute_cholangitis` |
| `cholecystitis` | Acute cholecystitis | 急性胆嚢炎 | `acute_cholecystitis` |
| `skin_soft_tissue_infection` | Cellulitis and necrotizing soft-tissue infection | 蜂窩織炎・壊死性軟部組織感染症 | `cellulitis`, `necrotizing_soft_tissue_infection` |
| `bacterial_meningitis` | Bacterial meningitis | 細菌性髄膜炎 | `acute_bacterial_meningitis` |
| `infective_endocarditis` | Infective endocarditis | 感染性心内膜炎 | `infective_endocarditis_acute`, `infective_endocarditis_subacute` |

## 4. Vocab gaps

These are proposals only. Each one names the leaf or mode it would separate. None is needed for the 14 leaves above to load.

1. `pleural_fluid_ph`, `pleural_fluid_glucose`, `pleural_fluid_ldh`, `pleural_fluid_purulent` (胸水pH・胸水糖・胸水LDH・膿性胸水): separate empyema / complicated parapneumonic effusion (膿胸・複雑性肺炎随伴性胸水), which needs `source_control_drainage`, from the simple-effusion mode of `bacterial_pneumonia`.
2. `gallstones_on_imaging` (胆嚢結石・総胆管結石の画像所見): calculous vs acalculous cholecystitis (無石胆嚢炎), and stone vs stricture modes of `acute_cholangitis`.
3. `visceral_or_parenchymal_gas` (胆嚢壁内・腎実質内ガス): emphysematous cholecystitis (気腫性胆嚢炎) and emphysematous pyelonephritis (気腫性腎盂腎炎). `soft_tissue_gas` covers soft tissue only.
4. `cutaneous_abscess_fluctuance` (皮下膿瘍・波動): cutaneous abscess (皮膚膿瘍), which needs incision and drainage, vs `cellulitis`.
5. `serum_beta_d_glucan` (β-D-グルカン) and `serum_kl6` (KL-6): `pneumocystis_pneumonia` vs `viral_pneumonia` beyond the immunosuppression prior, and vs drug-induced pneumonitis (薬剤性肺炎).
6. `csf_lactate` (髄液乳酸): bacterial vs partially treated or aseptic meningitis (無菌性髄膜炎). The CSF/serum glucose ratio can be derived from existing items when both are drawn the same day.
7. `av_conduction_block_on_ecg` (房室伝導障害) and `perivalvular_abscess_on_echo` (弁輪部膿瘍): the perivalvular-abscess mode of `infective_endocarditis_acute`, which needs `valve_surgery`. v0.1 has no ECG items at all.
8. `prosthetic_valve_or_cardiac_device_present` (人工弁・心臓植込み型デバイス) and `recent_dental_procedure` (最近の歯科処置): the main endocarditis priors. `prosthetic_joint_present` exists, but no valve item.
9. `ie_peripheral_stigmata` (爪下線状出血・Janeway病変・Osler結節・Roth斑): splinter hemorrhages, Janeway lesions, Osler nodes and Roth spots for `infective_endocarditis_subacute` vs other fever of unknown origin. `petechiae_purpura` is a weak proxy.
10. `bilateral_pulmonary_opacity` and `dependent_segment_opacity` (両側性陰影・下葉背側優位陰影): opacity distribution. Bilateral separates viral and Pneumocystis from atypical pneumonia. Dependent-segment marks the aspiration mode of `bacterial_pneumonia`.
11. `tender_prostate_or_perineal_pain` (前立腺圧痛・会陰部痛): the acute bacterial prostatitis mode (急性細菌性前立腺炎) of `pyelonephritis_nonobstructive`.
12. `aerosolized_water_exposure` (温泉・循環式浴槽・冷却塔のエアロゾル曝露): the decisive prior for `legionella_pneumonia`.
13. `anosmia_ageusia` (嗅覚・味覚障害): the COVID-19 mode vs the influenza mode of `viral_pneumonia`.
14. `intramuscular_abscess_on_imaging` (筋内膿瘍): pyomyositis (化膿性筋炎) vs `necrotizing_soft_tissue_infection`.

Age is not a vocabulary item, but the atypical-pneumonia table uses age under 60. If age is held as a patient field outside the vocabulary, the engine should be able to use it as a prior.

## 5. Not split

| considered | merged into / disposition | reason |
|---|---|---|
| Aspiration pneumonia (誤嚥性肺炎), healthcare-associated pneumonia (医療・介護関連肺炎, NHCAP), hospital-acquired and ventilator-associated pneumonia (院内肺炎・人工呼吸器関連肺炎) | `bacterial_pneumonia` (mode / prior) | Same driver, action and course. The differences are host context (rule 6) and infiltrate location, which v0.1 cannot see (gap 10). |
| Pneumococcal vs *H. influenzae* vs *Klebsiella* vs *S. aureus* vs *Pseudomonas* pneumonia | `bacterial_pneumonia` | Rule 3. Cavitation is a mode. |
| Empyema / complicated parapneumonic effusion (膿胸) | not a leaf now | Needs drainage, so it cannot be a mode under rule 4. But v0.1 cannot tell it from a simple effusion (gap 1), so rule 2 forbids a split. A failure to defervesce plus `pleural_effusion` should come out as `expand_list`. |
| Lung abscess (肺膿瘍) | not a leaf now | Subacute (weeks) and not common-critical. `cavitary_pulmonary_lesion` exists, so it can be added later. |
| *Chlamydophila pneumoniae* vs *Mycoplasma pneumoniae* | `atypical_pneumonia` | No vocabulary difference. |
| Influenza vs COVID-19 vs RSV pneumonia | `viral_pneumonia` (modes) | Same driver and items; the desaturation lag differs. Candidate split if blind cases show it. |
| Influenza followed by secondary bacterial pneumonia (インフルエンザ後細菌性肺炎) | none | Comorbid combination (rule 5). |
| Aspiration pneumonitis / Mendelson syndrome (誤嚥性肺臓炎・メンデルソン症候群) | out of family | Non-infectious and self-limited within 24–72 h without antibiotics. Recommended as a leaf in a respiratory-failure family; it is the natural "no antibiotics needed" neighbour of the aspiration mode. |
| Pulmonary tuberculosis (肺結核) | out of family | Chronic course; belongs with fever of unknown origin / chronic infection. |
| Pontiac fever (ポンティアック熱) | none | Non-pneumonic, self-limited, rare. |
| Acute cystitis (急性膀胱炎) | out of scope | Afebrile and not a sepsis source. |
| Catheter-associated UTI (カテーテル関連尿路感染症) | `pyelonephritis_nonobstructive` (prior + mode) | Rule 6. |
| Acute bacterial prostatitis (急性細菌性前立腺炎) | `pyelonephritis_nonobstructive` (mode) | Same driver and action. The items that separate it are missing (gap 11). |
| Renal / perinephric abscess (腎膿瘍・腎周囲膿瘍) | not a leaf now | Uncommon. Large ones need drainage, so not a mode. `renal_abscess_collection` and `perinephric_collection` exist, so it is the first candidate if the cap is raised. Until then the expected output is `expand_list`. |
| Emphysematous pyelonephritis (気腫性腎盂腎炎) | none | Rare, and v0.1 cannot see the gas (gap 3). |
| Pyonephrosis (膿腎症) | `pyelonephritis_obstructive` | Same driver and action. |
| Cholangitis by cause: stone, malignant, benign stricture, stent | `acute_cholangitis` (modes) | Same driver and action. |
| Tokyo Guidelines Grades I–III (重症度分類) | severity blank + Grade III mode | Grade is severity, not a leaf. |
| Liver abscess (肝膿瘍) | out of the listed parents | Recommended as a leaf in a hepatobiliary / abdominal family. `hepatic_abscess_collection` exists. |
| Acalculous, gangrenous and emphysematous cholecystitis (無石・壊疽性・気腫性胆嚢炎) | `acute_cholecystitis` (modes) | Same driver and action. The stones and gas are invisible to v0.1 (gaps 2 and 3). |
| Mirizzi syndrome, cholecystitis with choledocholithiasis, gallstone pancreatitis | none | Comorbid combinations. |
| Erysipelas (丹毒) | `cellulitis` | No vocabulary difference in depth or demarcation. |
| Cutaneous abscess (皮膚膿瘍) | out of the listed parents | Not a listed parent, and v0.1 cannot see it (gap 4). |
| STSS, *Vibrio vulnificus*, Fournier gangrene, clostridial gas gangrene | `necrotizing_soft_tissue_infection` (modes) | Same driver and debridement; rule 3 for the pathogen labels. |
| STSS without a soft-tissue focus (劇症型溶血性レンサ球菌感染症・感染巣不明) | out of family | Toxin-mediated shock with no source to debride; a different relieving action. |
| Pyomyositis (化膿性筋炎) | none | Rare, and v0.1 cannot separate it (gap 14). |
| Meningitis by pathogen (*S. pneumoniae*, *Neisseria meningitidis*, *H. influenzae*, group B streptococcus, *Listeria*) | `acute_bacterial_meningitis` (modes) | Rule 3. The Listeria course differs only modestly. |
| Post-neurosurgical / shunt meningitis (脳神経外科術後髄膜炎・シャント感染) | `acute_bacterial_meningitis` (prior) | Rule 6. It is more indolent, but within the timing ranges. |
| Aseptic (viral) meningitis, HSV encephalitis, tuberculous / cryptococcal meningitis, brain abscess | out of the listed parent | They are the real neighbours of `acute_bacterial_meningitis` and are recommended as a CNS-infection family. Until they exist the meningitis leaf has no close in-family neighbour, and only `expand_list` protects it. |
| Native vs prosthetic valve endocarditis (人工弁感染性心内膜炎), cardiac device infection (心臓デバイス感染) | priors on the two endocarditis leaves | Rule 6. Early prosthetic valve endocarditis follows the acute course, late follows the subacute course. The prior item is missing (gap 8). |
| Right-sided endocarditis (右心系感染性心内膜炎) | `infective_endocarditis_acute` (mode) | Same driver and actions. |
| Culture-negative endocarditis (血液培養陰性心内膜炎) | `infective_endocarditis_subacute` (mode) | A state of the culture item, not a course. |
| *S. aureus* bacteremia / catheter-related bloodstream infection without endocarditis | out of the listed parents | An important neighbour of `infective_endocarditis_acute`. Recommended as a leaf (relieving action: `start_antibiotics` plus catheter removal, which has no action id yet). |
| Non-bacterial thrombotic endocarditis (非細菌性血栓性心内膜炎) | out of family | Non-infectious. |
| "Sepsis of unknown source" (感染巣不明の敗血症) | none | Not a disease course. The engine's `expand_list` covers it. |

## 6. Action-id notes (no edits made)

- `start_antibiotics` means "effective antibiotics", but case reports usually record whichever agent was started. For `legionella_pneumonia`, `atypical_pneumonia` and `pneumocystis_pneumonia`, a β-lactam (β-ラクタム系薬) start is *not* the relieving action. Structurers must record the start of the organism-active agent: a macrolide (マクロライド系薬), tetracycline (テトラサイクリン系薬), quinolone (キノロン系薬) or ST合剤 (sulfamethoxazole-trimethoprim). Otherwise these leaves will misfit. An alternative is an action split by spectrum.
- Several leaves have a primary relieving action and a partial one: biliary drainage vs antibiotics in `acute_cholangitis` and `acute_cholecystitis`, debridement in `necrotizing_soft_tissue_infection`, decompression in `pyelonephritis_obstructive`. If every listed action fully switches the driver off, list only the primary action for the obstructive and necrotizing leaves.
- There is no action id for removing an infected device or catheter (カテーテル抜去). It would be needed for catheter-related bloodstream infection and device endocarditis.
