# Story distillation: Necrotizing soft-tissue infection (necrotizing fasciitis) / 壊死性軟部組織感染症（壊死性筋膜炎）

You are distilling the natural history of ONE disease into a "story" JSON for a diagnostic generator.
The only medical input you receive is the disease name above (English / 日本語). Use your own clinical knowledge.
Do not read any case files, other story files, or disease distillations in the repository; do not search the web.

Write the result to `stories/necrotizing_soft_tissue_infection.json` and nothing else. Then validate it with the command at the end and fix every error.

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

Actions the engine knows (use these ids only):

- `stop_suspected_drug`: 被疑薬の中止 / stop the suspected drug
- `ercp_biliary_drainage`: ERCP・胆道ドレナージ / ERCP or biliary drainage
- `start_antibiotics`: 抗菌薬の開始・種類不明または有効と判明 / start antibiotics (class not named, or known to be effective for this disease)
- `start_betalactam_antibiotics`: β-ラクタム系薬の開始 / start a beta-lactam (penicillin, cephalosporin, carbapenem)
- `start_atypical_coverage`: マクロライド・テトラサイクリン・キノロン系薬の開始 / start a macrolide, tetracycline or fluoroquinolone (atypical coverage)
- `start_anti_pneumocystis_therapy`: ST合剤の開始 / start sulfamethoxazole-trimethoprim
- `source_control_drainage`: 膿瘍・膿胸・膿腎などのドレナージ / drainage or surgical source control
- `cholecystectomy_or_gallbladder_drainage`: 胆嚢摘出・胆嚢ドレナージ / cholecystectomy or gallbladder drainage
- `urinary_obstruction_relief`: 尿路閉塞の解除（ステント・腎瘻） / relief of urinary obstruction
- `start_antivirals`: 抗ウイルス薬の開始 / start antivirals
- `valve_surgery`: 弁手術 / valve surgery

Two ways an action can enter a story:
- `relieving_actions`: a list of action ids that switch the driver OFF (e.g. biliary drainage for cholangitis, debridement for necrotizing infection, effective antibiotics for a bacterial infection that antibiotics alone cure). `[]` if none.
- `partial_actions`: an object `{"<action_id>": <fraction of the drive that REMAINS after the action>}` for actions that only damp the disease (e.g. antibiotics in cholangitis before drainage, macrolides shortening a self-limited atypical pneumonia). 0.0 would equal full relief, 1.0 means no effect; use values in between. Omit or `{}` if none.
An action may appear in only one of the two.

## Timing (population ranges, every value `[low, high]`, days)

- `onset_lag_days` (exposure only) or `onset_window_days` (other drivers; e.g. `[-21, 0]` = started up to three weeks before presentation)
- `rise_days`: days from driver-on until an item reaches most of its peak (default for all items; per-item `rise_scale` multiplies it)
- `recovery_half_life_days`: days for the abnormality to halve once the driver is off (per-item `decay_scale` multiplies it)
- `carryover_after_stop_days` (exposure only), `plateau_days` (self_limited only)

Real courses vary several-fold between patients, so give WIDE ranges (the engine fits one value per patient inside your range). A range that is too narrow makes the story reject real patients; a range that is too wide only costs a little discrimination.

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
- `lag_days` shifts an item's whole response in time, both when the driver turns on and when a treatment turns it off. A readout without lag starts falling the moment the driver stops, which real patients do not do. Use it for anything known to lag: acute-phase reactants (CRP, procalcitonin, ESR, fibrinogen, ferritin) peak 1–2 days after the driver changes; imaging opacities lag days; antibodies lag 1–3 weeks.
- `peak_value_range` should span the patients who get admitted with this disease, including the severe end, not only the median patient; the engine treats the range as roughly a 95% interval and rejects a story whose claimed items fall far outside it.
- Nonspecific symptoms (fever, fatigue, nausea, anorexia...) belong in `readouts` with honest probabilities when the disease commonly causes them.
- Context items (pregnancy, diabetes, immunosuppression, catheters...): `present` with `p_present` = how common that context is among patients with this disease, only if it is enriched relative to the general population; otherwise `unaffected`.
- Imaging items: `present` with the probability the finding is seen when imaging is done during active disease.
- Do not add items that are not in the vocabulary. Do not invent treatment-preference labels. Do not write disease names into item ids.
- `unaffected` = every remaining vocabulary id (a plain list). readouts + unaffected must cover all 277 ids exactly once.

## Output file skeleton

```json
{
  "story_id": "necrotizing_soft_tissue_infection",
  "name_en": "Necrotizing soft-tissue infection (necrotizing fasciitis)",
  "name_ja": "壊死性軟部組織感染症（壊死性筋膜炎）",
  "parent": "skin_soft_tissue_infection",
  "vocab_version": "0.1",
  "distilled_from": "disease name only; vocab/core_vocab.json 0.1; 2026-10-19",
  "driver": "exposure | persistent_lesion | self_limited",
  "timing": { ... },
  "relieving_actions": [ ... ],
  "partial_actions": { ... },
  "readouts": { ... },
  "unaffected": [ ... ]
}
```

## Vocabulary (0.1; 277 items)

Columns: id | kind | unit | healthy range or healthy prevalence | English name / 日本語名


### vital
- `body_temperature` | continuous | degC | 36.5-37.5 (ULN 37.5) (LLN 36.5) | Body temperature / 体温
- `heart_rate` | continuous | beats_per_min | 60-90 (ULN 100) (LLN 60) | Heart rate / 心拍数
- `respiratory_rate` | continuous | breaths_per_min | 12-20 (ULN 20) (LLN 12) | Respiratory rate / 呼吸数
- `systolic_blood_pressure` | continuous | mmHg | 100-140 (ULN 140) (LLN 90) | Systolic blood pressure / 収縮期血圧
- `diastolic_blood_pressure` | continuous | mmHg | 60-90 (ULN 90) (LLN 60) | Diastolic blood pressure / 拡張期血圧
- `mean_arterial_pressure` | continuous | mmHg | 70-100 (LLN 65) | Mean arterial pressure / 平均動脈圧
- `oxygen_saturation` | continuous | % | 95-100 (LLN 94) | Peripheral oxygen saturation (SpO2) / 経皮的酸素飽和度
- `urine_output` | continuous | mL/kg/hr | 0.5-1.5 (LLN 0.5) | Urine output / 尿量

### neuro
- `glasgow_coma_scale` | continuous | points | 14-15 (LLN 15) | Glasgow Coma Scale / グラスゴー・コーマ・スケール

### lab_cbc
- `white_blood_cell_count` | continuous | 10^9/L | 4-10 (ULN 10) (LLN 4) | White blood cell count / 白血球数
- `absolute_neutrophil_count` | continuous | 10^9/L | 2-7 (ULN 7) (LLN 2) | Absolute neutrophil count / 好中球数
- `neutrophil_fraction` | continuous | percent | 40-75 (ULN 75) (LLN 40) | Neutrophil fraction / 好中球分画
- `band_neutrophil_fraction` | continuous | percent | 0-5 (ULN 5) | Band neutrophil fraction / 桿状核球分画
- `absolute_lymphocyte_count` | continuous | 10^9/L | 1-4 (ULN 4) (LLN 1) | Absolute lymphocyte count / リンパ球数
- `lymphocyte_fraction` | continuous | percent | 20-45 (ULN 45) (LLN 20) | Lymphocyte fraction / リンパ球分画
- `absolute_eosinophil_count` | continuous | 10^9/L | 0-0.5 (ULN 0.5) | Absolute eosinophil count / 好酸球数
- `eosinophil_fraction` | continuous | percent | 0-6 (ULN 6) | Eosinophil fraction / 好酸球分画
- `monocyte_fraction` | continuous | percent | 2-10 (ULN 10) (LLN 2) | Monocyte fraction / 単球分画
- `basophil_fraction` | continuous | percent | 0-2 (ULN 2) | Basophil fraction / 好塩基球分画
- `hemoglobin` | continuous | g/dL | 12-17 (ULN 17) (LLN 12) | Hemoglobin / ヘモグロビン
- `hematocrit` | continuous | percent | 36-50 (ULN 50) (LLN 36) | Hematocrit / ヘマトクリット
- `mean_corpuscular_volume` | continuous | fL | 80-100 (ULN 100) (LLN 80) | Mean corpuscular volume / 平均赤血球容積
- `platelet_count` | continuous | 10^9/L | 150-350 (ULN 450) (LLN 150) | Platelet count / 血小板数
- `reticulocyte_percentage` | continuous | percent | 0.5-2.5 (ULN 2.5) (LLN 0.5) | Reticulocyte percentage / 網赤血球比率
- `reticulocyte_count` | continuous | 10^9/L | 25-100 (ULN 100) (LLN 25) | Absolute reticulocyte count / 網赤血球数（絶対数）
- `schistocyte_fraction` | continuous | percent_red_cells | 0-0.5 (ULN 1) | Schistocyte fraction / 破砕赤血球比率
- `peripheral_blood_blast_fraction` | continuous | percent_leukocytes | 0-0.5 (ULN 0.5) | Peripheral blood blast fraction / 末梢血芽球比率
- `atypical_lymphocyte_fraction` | continuous | percent | 0-5 (ULN 5) | Atypical lymphocyte fraction / 異型リンパ球分画

### lab_inflammation
- `serum_crp` | continuous | mg/L | 0.2-5 (ULN 5) | C-reactive protein / CRP
- `erythrocyte_sedimentation_rate` | continuous | mm_per_hr | 0-20 (ULN 20) | Erythrocyte sedimentation rate / 赤血球沈降速度
- `serum_procalcitonin` | continuous | ng/mL | 0.02-0.1 (ULN 0.1) | Procalcitonin / プロカルシトニン
- `serum_ferritin` | continuous | ng/mL | 20-250 (ULN 250) (LLN 20) | Ferritin / フェリチン
- `serum_il6` | continuous | pg/mL | 0.5-7 (ULN 7) | Interleukin-6 / インターロイキン6
- `serum_amyloid_a` | continuous | mg/L | 0.5-8 (ULN 8) | Serum amyloid A / 血清アミロイドA

### lab_chem
- `serum_creatinine` | continuous | mg/dL | 0.6-1.2 (ULN 1.2) (LLN 0.6) | Creatinine / クレアチニン
- `blood_urea_nitrogen` | continuous | mg/dL | 7-20 (ULN 20) (LLN 7) | Blood urea nitrogen / 尿素窒素
- `serum_sodium` | continuous | mmol/L | 135-145 (ULN 145) (LLN 135) | Sodium / ナトリウム
- `serum_potassium` | continuous | mmol/L | 3.5-5 (ULN 5) (LLN 3.5) | Potassium / カリウム
- `serum_chloride` | continuous | mmol/L | 98-107 (ULN 107) (LLN 98) | Chloride / クロール
- `serum_bicarbonate` | continuous | mmol/L | 22-29 (ULN 29) (LLN 22) | Bicarbonate / 重炭酸
- `anion_gap` | continuous | mmol/L | 8-16 (ULN 16) | Anion gap / アニオンギャップ
- `serum_calcium` | continuous | mg/dL | 8.5-10.5 (ULN 10.5) (LLN 8.5) | Calcium / カルシウム
- `serum_magnesium` | continuous | mg/dL | 1.7-2.4 (ULN 2.4) (LLN 1.7) | Magnesium / マグネシウム
- `serum_phosphate` | continuous | mg/dL | 2.5-4.5 (ULN 4.5) (LLN 2.5) | Phosphate / リン
- `serum_glucose` | continuous | mg/dL | 70-140 (ULN 140) (LLN 70) | Glucose / 血糖
- `serum_osmolality` | continuous | mOsm/kg | 275-295 (ULN 295) (LLN 275) | Serum osmolality / 血清浸透圧
- `serum_uric_acid` | continuous | mg/dL | 3.5-7.2 (ULN 7.2) | Uric acid / 尿酸
- `hemoglobin_a1c` | continuous | percent | 4-5.6 (ULN 5.6) | Hemoglobin A1c / HbA1c

### lab_liver
- `serum_ast` | continuous | U/L | 10-40 (ULN 40) | Aspartate aminotransferase / AST
- `serum_alt` | continuous | U/L | 7-56 (ULN 56) | Alanine aminotransferase / ALT
- `serum_alkaline_phosphatase` | continuous | U/L | 44-147 (ULN 147) | Alkaline phosphatase / ALP
- `serum_gamma_glutamyl_transferase` | continuous | U/L | 9-48 (ULN 48) | Gamma-glutamyl transferase / γ-GTP
- `serum_bilirubin_total` | continuous | mg/dL | 0.3-1.2 (ULN 1.2) | Total bilirubin / 総ビリルビン
- `serum_bilirubin_direct` | continuous | mg/dL | 0.05-0.3 (ULN 0.3) | Direct bilirubin / 直接ビリルビン
- `serum_bilirubin_indirect` | continuous | mg/dL | 0.1-1 (ULN 1) | Indirect bilirubin / 間接ビリルビン
- `serum_albumin` | continuous | g/dL | 3.5-5 (ULN 5) (LLN 3.5) | Albumin / アルブミン
- `serum_total_protein` | continuous | g/dL | 6-8.3 (ULN 8.3) (LLN 6) | Total protein / 総蛋白
- `serum_ammonia` | continuous | umol/L | 11-35 (ULN 35) | Ammonia / アンモニア

### lab_other
- `serum_creatine_kinase` | continuous | U/L | 30-200 (ULN 200) | Creatine kinase / CK
- `serum_ldh` | continuous | U/L | 120-240 (ULN 240) | Lactate dehydrogenase / LDH
- `serum_troponin` | continuous | ng/mL | 0.001-0.04 (ULN 0.04) | Cardiac troponin / トロポニン
- `brain_natriuretic_peptide` | continuous | pg/mL | 5-100 (ULN 100) | B-type natriuretic peptide / BNP
- `nt_pro_bnp` | continuous | pg/mL | 10-125 (ULN 125) | NT-proBNP / NT-proBNP
- `serum_lipase` | continuous | U/L | 10-60 (ULN 60) | Lipase / リパーゼ
- `serum_amylase` | continuous | U/L | 30-110 (ULN 110) | Amylase / アミラーゼ
- `serum_lactate` | continuous | mmol/L | 0.5-2 (ULN 2) | Lactate / 乳酸
- `serum_triglycerides` | continuous | mg/dL | 50-150 (ULN 150) | Triglycerides / 中性脂肪
- `serum_myoglobin` | continuous | ng/mL | 25-72 (ULN 72) | Myoglobin / ミオグロビン
- `serum_haptoglobin` | continuous | mg/dL | 30-200 (ULN 200) (LLN 30) | Haptoglobin / ハプトグロビン
- `cd4_t_cell_count` | continuous | cells_per_uL | 500-1500 (LLN 500) | CD4 T-cell count / CD4陽性T細胞数
- `thyroid_stimulating_hormone` | continuous | mIU/L | 0.4-4.5 (ULN 4.5) (LLN 0.4) | Thyroid-stimulating hormone / TSH
- `free_thyroxine` | continuous | ng/dL | 0.8-1.8 (ULN 1.8) (LLN 0.8) | Free thyroxine / 遊離T4

### lab_coag
- `prothrombin_time_inr` | continuous | INR | 0.9-1.2 (ULN 1.2) | Prothrombin time INR / PT-INR
- `prothrombin_time_seconds` | continuous | seconds | 11-13.5 (ULN 13.5) | Prothrombin time (seconds) / プロトロンビン時間
- `activated_partial_thromboplastin_time` | continuous | seconds | 25-40 (ULN 40) | Activated partial thromboplastin time / APTT
- `serum_fibrinogen` | continuous | mg/dL | 200-400 (ULN 400) (LLN 200) | Fibrinogen / フィブリノゲン
- `d_dimer` | continuous | ug/mL_FEU | 0.05-0.5 (ULN 0.5) | D-dimer / Dダイマー

### blood_gas
- `arterial_ph` | continuous | pH | 7.35-7.45 (ULN 7.45) (LLN 7.35) | Arterial pH / 動脈血pH
- `arterial_paco2` | continuous | mmHg | 35-45 (ULN 45) (LLN 35) | Arterial PaCO2 / 動脈血二酸化炭素分圧
- `arterial_pao2` | continuous | mmHg | 80-100 (LLN 80) | Arterial PaO2 / 動脈血酸素分圧
- `pao2_fio2_ratio` | continuous | mmHg | 400-500 (LLN 400) | PaO2/FiO2 ratio / P/F比
- `base_excess` | continuous | mmol/L | -2-2 (ULN 2) (LLN -2) | Base excess / 塩基過剰
- `blood_ketone_positivity` | binary | - | prev 0.02 | Blood ketones (ketonemia) / 血中ケトン体陽性

### immunology
- `ana_positivity` | binary | - | prev 0.1 | Antinuclear antibody positivity / 抗核抗体陽性
- `anti_dsdna_antibody_titer` | continuous | IU/mL | 1-10 (ULN 30) | Anti-dsDNA antibody / 抗dsDNA抗体
- `rheumatoid_factor_titer` | continuous | IU/mL | 0-14 (ULN 14) | Rheumatoid factor / リウマトイド因子
- `complement_c3` | continuous | mg/dL | 90-180 (ULN 180) (LLN 90) | Complement C3 / 補体C3
- `complement_c4` | continuous | mg/dL | 10-40 (ULN 40) (LLN 10) | Complement C4 / 補体C4
- `direct_coombs_positivity` | binary | - | prev 0.01 | Direct antiglobulin (Coombs) test positivity / 直接クームス試験陽性
- `cryoglobulin_positivity` | binary | - | prev 0.02 | Cryoglobulin positivity / クリオグロブリン陽性

### urinalysis
- `urine_rbc_per_hpf` | continuous | RBC_per_HPF | 0-2 (ULN 2) | Urine RBC per high-power field / 尿沈渣赤血球
- `gross_hematuria` | binary | - | prev 0.005 | Gross (visible) hematuria / 肉眼的血尿
- `urine_protein_dipstick` | continuous | grade_0_4 | 0-0.5 (ULN 0.5) | Urine protein (dipstick) / 尿蛋白（定性）
- `urine_protein_creatinine_ratio` | continuous | g_per_g_creatinine | 0.02-0.15 (ULN 0.15) | Urine protein/creatinine ratio / 尿蛋白/クレアチニン比
- `urine_protein_24h` | continuous | g_per_day | 0.03-0.15 (ULN 0.15) | 24-hour urine protein / 24時間尿蛋白
- `urine_wbc_per_hpf` | continuous | WBC_per_HPF | 0-5 (ULN 5) | Urine WBC per high-power field / 尿沈渣白血球
- `urine_leukocyte_esterase_positivity` | binary | - | prev 0.03 | Urine leukocyte esterase positivity / 尿中白血球エステラーゼ陽性
- `urine_nitrite_positivity` | binary | - | prev 0.02 | Urine nitrite positivity / 尿亜硝酸塩陽性
- `urinary_casts` | binary | - | prev 0.01 | Pathologic urinary casts / 病的円柱
- `urine_ketone` | binary | - | prev 0.02 | Urine ketones / 尿ケトン体
- `dark_urine` | binary | - | prev 0.01 | Dark urine / hemoglobinuria / 暗色尿・ヘモグロビン尿

### csf
- `csf_wbc_count` | continuous | cells_per_uL | 0-5 (ULN 5) | CSF white cell count / 髄液細胞数
- `csf_protein` | continuous | mg/dL | 15-45 (ULN 45) | CSF protein / 髄液蛋白
- `csf_glucose` | continuous | mg/dL | 45-80 (LLN 45) | CSF glucose / 髄液糖
- `csf_neutrophil_fraction` | continuous | percent | 0-6 (ULN 6) | CSF neutrophil fraction / 髄液好中球分画
- `csf_lymphocyte_fraction` | continuous | percent | 40-80 (ULN 80) (LLN 40) | CSF lymphocyte fraction / 髄液リンパ球分画
- `csf_red_blood_cell_count` | continuous | cells_per_uL | 0-5 (ULN 5) | CSF red cell count / 髄液赤血球数
- `csf_opening_pressure` | continuous | cmH2O | 10-20 (ULN 20) (LLN 6) | CSF opening pressure / 髄液初圧

### other_fluid
- `synovial_fluid_wbc_count` | continuous | cells_per_uL | 0-200 (ULN 200) | Synovial fluid WBC count / 関節液白血球数
- `synovial_fluid_neutrophil_fraction` | continuous | percent | 0-25 (ULN 25) | Synovial fluid neutrophil fraction / 関節液好中球分画
- `ascitic_fluid_pmn_count` | continuous | cells_per_uL | 0-100 (ULN 250) | Ascitic fluid PMN count / 腹水好中球数

### microbiology_presentation
- `blood_culture_positivity` | binary | - | prev 0.01 | Blood culture positivity / 血液培養陽性
- `gram_negative_bacteremia` | binary | - | prev 0.002 | Gram-negative organism in blood culture / 血液培養グラム陰性菌 [child of blood_culture_positivity]
- `urine_culture_positivity` | binary | - | prev 0.03 | Urine culture positivity / 尿培養陽性
- `csf_viral_pcr_positivity` | binary | - | prev 0.001 | CSF viral PCR positivity / 髄液ウイルスPCR陽性

### symptom
- `fever_history` | binary | - | prev 0.02 | Reported fever / 発熱の訴え
- `chills_rigors` | binary | - | prev 0.02 | Chills / rigors / 悪寒・戦慄
- `night_sweats` | binary | - | prev 0.03 | Night sweats / 寝汗
- `diaphoresis` | binary | - | prev 0.03 | Diaphoresis (sweating) / 発汗
- `fatigue_malaise` | binary | - | prev 0.1 | Fatigue / malaise / 倦怠感
- `weight_loss` | binary | - | prev 0.02 | Weight loss / 体重減少
- `anorexia_poor_oral_intake` | binary | - | prev 0.03 | Anorexia / poor oral intake / 食欲不振
- `headache` | binary | - | prev 0.05 | Headache / 頭痛
- `photophobia` | binary | - | prev 0.01 | Photophobia / 羞明
- `altered_mental_status` | binary | - | prev 0.005 | Altered mental status / confusion / 意識障害・錯乱
- `agitation` | binary | - | prev 0.01 | Agitation / 興奮・不穏
- `seizure` | binary | - | prev 0.002 | Seizure / 痙攣発作
- `focal_neurologic_deficit` | binary | - | prev 0.005 | Focal neurologic deficit / 局所神経脱落症状
- `syncope` | binary | - | prev 0.01 | Syncope / presyncope / 失神・前失神
- `dyspnea` | binary | - | prev 0.03 | Dyspnea / 呼吸困難
- `cough` | binary | - | prev 0.05 | Cough / 咳嗽
- `purulent_sputum` | binary | - | prev 0.01 | Purulent sputum / 膿性痰 [child of cough]
- `hemoptysis` | binary | - | prev 0.002 | Hemoptysis / 喀血
- `chest_pain` | binary | - | prev 0.02 | Chest pain / 胸痛
- `pleuritic_chest_pain` | binary | - | prev 0.005 | Pleuritic chest pain / 胸膜性胸痛 [child of chest_pain]
- `palpitations` | binary | - | prev 0.03 | Palpitations / 動悸
- `abdominal_pain` | binary | - | prev 0.03 | Abdominal pain / 腹痛
- `right_upper_quadrant_pain` | binary | - | prev 0.01 | Right upper quadrant pain / 右季肋部痛 [child of abdominal_pain]
- `epigastric_pain` | binary | - | prev 0.01 | Epigastric pain / 心窩部痛 [child of abdominal_pain]
- `right_lower_quadrant_pain` | binary | - | prev 0.01 | Right lower quadrant pain / 右下腹部痛 [child of abdominal_pain]
- `left_lower_quadrant_pain` | binary | - | prev 0.01 | Left lower quadrant pain / 左下腹部痛 [child of abdominal_pain]
- `lower_abdominal_pain` | binary | - | prev 0.01 | Lower abdominal pain / 下腹部痛 [child of abdominal_pain]
- `flank_pain` | binary | - | prev 0.01 | Flank pain / 側腹部痛 [child of abdominal_pain]
- `suprapubic_pain` | binary | - | prev 0.01 | Suprapubic pain / 恥骨上部痛 [child of abdominal_pain]
- `pelvic_pain` | binary | - | prev 0.01 | Pelvic pain / 骨盤痛 [child of abdominal_pain]
- `nausea` | binary | - | prev 0.03 | Nausea / 悪心
- `vomiting` | binary | - | prev 0.01 | Vomiting / 嘔吐
- `diarrhea` | binary | - | prev 0.03 | Diarrhea / 下痢
- `bloody_diarrhea` | binary | - | prev 0.002 | Bloody diarrhea / 血性下痢 [child of diarrhea]
- `gastrointestinal_bleeding` | binary | - | prev 0.003 | Gastrointestinal bleeding (hematemesis / melena / hematochezia) / 消化管出血（吐血・下血・血便）
- `dysuria` | binary | - | prev 0.02 | Dysuria / 排尿時痛
- `urinary_frequency_urgency` | binary | - | prev 0.03 | Urinary frequency / urgency / 頻尿・尿意切迫
- `urinary_retention` | binary | - | prev 0.003 | Urinary retention / 尿閉
- `polyuria` | binary | - | prev 0.01 | Polyuria / 多尿
- `polydipsia` | binary | - | prev 0.01 | Polydipsia / 口渇・多飲
- `myalgia` | binary | - | prev 0.03 | Myalgia / 筋肉痛
- `arthralgia` | binary | - | prev 0.05 | Arthralgia / 関節痛
- `back_pain` | binary | - | prev 0.05 | Back pain / 背部痛
- `sore_throat` | binary | - | prev 0.03 | Sore throat / 咽頭痛
- `pruritus` | binary | - | prev 0.03 | Pruritus / 掻痒感
- `jaundice` | binary | - | prev 0.002 | Jaundice / scleral icterus / 黄疸
- `visual_disturbance` | binary | - | prev 0.01 | Visual disturbance / 視覚障害
- `diplopia` | binary | - | prev 0.003 | Diplopia / 複視 [child of visual_disturbance]
- `hearing_loss` | binary | - | prev 0.03 | Hearing loss / 難聴
- `dysphagia` | binary | - | prev 0.01 | Dysphagia / 嚥下困難
- `vaginal_bleeding` | binary | - | prev 0.02 | Abnormal vaginal bleeding / 不正性器出血
- `vaginal_discharge` | binary | - | prev 0.03 | Abnormal vaginal discharge / 帯下異常
- `scrotal_pain_swelling` | binary | - | prev 0.005 | Scrotal / testicular pain or swelling / 陰嚢・精巣の疼痛腫脹
- `raynaud_phenomenon` | binary | - | prev 0.04 | Raynaud phenomenon / レイノー現象

### physical
- `shock` | binary | - | prev 0.0005 | Clinical shock (hypoperfusion) / ショック
- `abdominal_tenderness` | binary | - | prev 0.02 | Abdominal tenderness / 腹部圧痛
- `peritoneal_signs` | binary | - | prev 0.002 | Peritoneal signs (guarding / rebound / rigidity) / 腹膜刺激徴候 [child of abdominal_tenderness]
- `right_upper_quadrant_tenderness` | binary | - | prev 0.005 | Right upper quadrant tenderness / 右季肋部圧痛 [child of abdominal_tenderness]
- `cva_tenderness` | binary | - | prev 0.005 | Costovertebral angle tenderness / 肋骨脊柱角叩打痛
- `abdominal_distension` | binary | - | prev 0.02 | Abdominal distension / 腹部膨満
- `hepatomegaly` | binary | - | prev 0.02 | Hepatomegaly (exam or imaging) / 肝腫大
- `splenomegaly` | binary | - | prev 0.02 | Splenomegaly (exam or imaging) / 脾腫
- `lymphadenopathy` | binary | - | prev 0.03 | Peripheral lymphadenopathy / リンパ節腫脹
- `generalized_lymphadenopathy` | binary | - | prev 0.005 | Generalized lymphadenopathy / 全身性リンパ節腫脹 [child of lymphadenopathy]
- `cervical_lymphadenopathy` | binary | - | prev 0.03 | Cervical lymphadenopathy / 頸部リンパ節腫脹 [child of lymphadenopathy]
- `pallor` | binary | - | prev 0.03 | Pallor / 蒼白
- `cyanosis` | binary | - | prev 0.002 | Cyanosis / チアノーゼ
- `dehydration_signs` | binary | - | prev 0.02 | Signs of dehydration / 脱水所見
- `petechiae_purpura` | binary | - | prev 0.005 | Petechiae / purpura / 点状出血・紫斑
- `palpable_purpura` | binary | - | prev 0.001 | Palpable purpura / 触知可能な紫斑 [child of petechiae_purpura]
- `ecchymosis` | binary | - | prev 0.02 | Ecchymosis / 斑状出血
- `mucosal_bleeding` | binary | - | prev 0.02 | Mucosal bleeding (epistaxis / gingival) / 粘膜出血
- `rash` | binary | - | prev 0.03 | Rash / 皮疹
- `maculopapular_rash` | binary | - | prev 0.005 | Maculopapular rash / 斑状丘疹状皮疹 [child of rash]
- `urticarial_rash` | binary | - | prev 0.005 | Urticarial rash / 蕁麻疹様皮疹 [child of rash]
- `vesicular_bullous_rash` | binary | - | prev 0.005 | Vesicular / bullous rash / 水疱性皮疹 [child of rash]
- `pustular_rash` | binary | - | prev 0.005 | Pustular / papulopustular rash / 膿疱性皮疹 [child of rash]
- `palmoplantar_rash` | binary | - | prev 0.005 | Palmoplantar rash / 手掌足底の皮疹 [child of rash]
- `evanescent_rash` | binary | - | prev 0.005 | Evanescent rash / 一過性皮疹 [child of rash]
- `oral_ulcer` | binary | - | prev 0.03 | Oral ulcer / 口腔潰瘍
- `genital_ulcer` | binary | - | prev 0.003 | Genital ulcer / 陰部潰瘍
- `conjunctivitis` | binary | - | prev 0.02 | Conjunctival injection / conjunctivitis / 結膜充血・結膜炎
- `pharyngeal_exudate` | binary | - | prev 0.005 | Pharyngotonsillar exudate / 咽頭・扁桃滲出物
- `cardiac_murmur` | binary | - | prev 0.03 | Cardiac murmur / 心雑音
- `jugular_venous_distension` | binary | - | prev 0.01 | Jugular venous distension / 頸静脈怒張
- `crackles` | binary | - | prev 0.02 | Crackles / 断続性ラ音
- `decreased_breath_sounds` | binary | - | prev 0.01 | Decreased breath sounds / 呼吸音減弱
- `peripheral_edema` | binary | - | prev 0.04 | Peripheral edema / 末梢浮腫
- `periorbital_edema` | binary | - | prev 0.01 | Periorbital edema / 眼瞼周囲浮腫
- `joint_swelling` | binary | - | prev 0.01 | Joint swelling (arthritis) / 関節腫脹（関節炎）
- `joint_erythema` | binary | - | prev 0.003 | Joint erythema / warmth / 関節の発赤・熱感 [child of joint_swelling]
- `tenosynovitis` | binary | - | prev 0.003 | Tenosynovitis / 腱鞘滑膜炎
- `spinal_tenderness` | binary | - | prev 0.01 | Spinal tenderness / 脊椎叩打痛
- `muscle_weakness` | binary | - | prev 0.01 | Muscle weakness (proximal) / 筋力低下（近位筋）
- `neck_stiffness` | binary | - | prev 0.005 | Neck stiffness / meningismus / 項部硬直・髄膜刺激徴候
- `cranial_nerve_palsy` | binary | - | prev 0.002 | Cranial nerve palsy / 脳神経麻痺
- `papilledema` | binary | - | prev 0.001 | Papilledema / うっ血乳頭
- `tremor` | binary | - | prev 0.03 | Tremor / 振戦
- `muscle_rigidity` | binary | - | prev 0.005 | Generalized muscle rigidity / 筋強剛
- `skin_soft_tissue_infection_signs` | binary | - | prev 0.005 | Local skin/soft-tissue erythema, warmth, swelling, induration / 皮膚軟部組織の発赤・熱感・腫脹
- `pain_out_of_proportion` | binary | - | prev 0.001 | Pain out of proportion to exam / 所見に比して強い疼痛 [child of skin_soft_tissue_infection_signs]
- `skin_ulcer_necrosis` | binary | - | prev 0.005 | Skin ulcer / necrosis / eschar / 皮膚潰瘍・壊死・痂皮
- `cervical_motion_tenderness` | binary | - | prev 0.005 | Cervical motion tenderness / 子宮頸部移動痛
- `uterine_tenderness` | binary | - | prev 0.005 | Uterine tenderness / 子宮圧痛
- `adnexal_tenderness` | binary | - | prev 0.005 | Adnexal tenderness / 付属器圧痛

### imaging
- `pulmonary_consolidation` | binary | - | prev 0.005 | Pulmonary consolidation / 肺浸潤影（コンソリデーション）
- `pulmonary_infiltrate` | binary | - | prev 0.01 | Pulmonary infiltrate / opacity / 肺陰影
- `ground_glass_opacity` | binary | - | prev 0.01 | Ground-glass opacity / すりガラス影
- `pulmonary_nodule` | binary | - | prev 0.05 | Pulmonary nodule / 肺結節
- `cavitary_pulmonary_lesion` | binary | - | prev 0.001 | Cavitary pulmonary lesion / 空洞性肺病変
- `pleural_effusion` | binary | - | prev 0.005 | Pleural effusion / 胸水
- `pericardial_effusion` | binary | - | prev 0.005 | Pericardial effusion / 心嚢液貯留
- `cardiomegaly` | binary | - | prev 0.02 | Cardiomegaly / 心拡大
- `pulmonary_edema` | binary | - | prev 0.002 | Pulmonary edema / 肺水腫
- `mediastinal_lymphadenopathy` | binary | - | prev 0.01 | Mediastinal / hilar lymphadenopathy / 縦隔・肺門リンパ節腫大
- `interstitial_lung_disease` | binary | - | prev 0.01 | Interstitial lung abnormality / 間質性肺陰影
- `left_ventricular_ejection_fraction` | continuous | percent | 55-70 (LLN 50) | Left ventricular ejection fraction / 左室駆出率
- `right_ventricular_dysfunction` | binary | - | prev 0.005 | Right ventricular dilation / dysfunction / 右室拡大・機能低下
- `cardiac_vegetation` | binary | - | prev 0.0005 | Valvular vegetation on echocardiography / 心エコー上の疣腫
- `pulmonary_hypertension_on_echo` | binary | - | prev 0.01 | Pulmonary hypertension on echocardiography / 心エコー上の肺高血圧
- `hepatic_abscess_collection` | binary | - | prev 0.0005 | Hepatic abscess / fluid collection / 肝膿瘍・肝内液体貯留
- `biliary_duct_dilation` | binary | - | prev 0.01 | Biliary duct dilation / 胆管拡張
- `gallbladder_wall_thickening` | binary | - | prev 0.01 | Gallbladder wall thickening / 胆嚢壁肥厚
- `pericholecystic_fluid` | binary | - | prev 0.002 | Pericholecystic fluid / 胆嚢周囲液体貯留 [child of gallbladder_wall_thickening]
- `pancreatic_inflammatory_change` | binary | - | prev 0.002 | Pancreatic enlargement / peripancreatic fat stranding / 膵腫大・膵周囲脂肪織濃度上昇
- `intra_abdominal_abscess_collection` | binary | - | prev 0.0005 | Intra-abdominal abscess / collection / 腹腔内膿瘍・液体貯留
- `bowel_wall_thickening` | binary | - | prev 0.01 | Bowel wall thickening / 腸管壁肥厚
- `ileus` | binary | - | prev 0.002 | Ileus / イレウス
- `ascites` | binary | - | prev 0.005 | Ascites (exam or imaging) / 腹水
- `hydronephrosis_urinary_obstruction` | binary | - | prev 0.005 | Hydronephrosis / urinary tract obstruction / 水腎症・尿路閉塞
- `renal_abscess_collection` | binary | - | prev 0.0002 | Renal parenchymal abscess / collection / 腎実質内膿瘍・液体貯留
- `perinephric_collection` | binary | - | prev 0.0002 | Perinephric collection / 腎周囲液体貯留
- `complex_adnexal_mass` | binary | - | prev 0.01 | Complex adnexal mass / collection / 複雑性付属器腫瘤
- `pelvic_free_fluid` | binary | - | prev 0.05 | Pelvic free fluid / 骨盤内液体貯留
- `retained_products_of_conception` | binary | - | prev 0.001 | Retained intrauterine products / 子宮内遺残物
- `brain_mri_abnormality` | binary | - | prev 0.03 | Brain MRI abnormality / 頭部MRI異常
- `ring_enhancing_lesion` | binary | - | prev 0.0005 | Ring-enhancing brain lesion / 頭部リング状増強病変 [child of brain_mri_abnormality]
- `temporal_lobe_lesion` | binary | - | prev 0.001 | Temporal lobe / limbic signal abnormality / 側頭葉・辺縁系信号異常 [child of brain_mri_abnormality]
- `brain_ct_acute_abnormality` | binary | - | prev 0.01 | Acute abnormality on brain CT / 頭部CT急性異常
- `cerebral_edema` | binary | - | prev 0.0005 | Cerebral edema / 脳浮腫
- `spinal_epidural_collection` | binary | - | prev 0.0001 | Spinal epidural collection / 脊髄硬膜外液体貯留
- `vertebral_osteomyelitis_on_imaging` | binary | - | prev 0.0005 | Vertebral body / disc infection pattern on imaging / 椎体・椎間板の炎症性画像所見
- `joint_effusion` | binary | - | prev 0.02 | Joint effusion on imaging / 関節液貯留
- `deep_venous_thrombosis` | binary | - | prev 0.002 | Deep venous thrombosis on imaging / 深部静脈血栓
- `pulmonary_embolus_on_cta` | binary | - | prev 0.001 | Pulmonary embolus on CT angiography / 造影CT上の肺動脈塞栓
- `sinusitis_on_imaging` | binary | - | prev 0.05 | Paranasal sinus opacification / 副鼻腔炎所見
- `splenic_lesion` | binary | - | prev 0.005 | Focal splenic lesion / 脾臓限局性病変
- `soft_tissue_gas` | binary | - | prev 0.0001 | Soft-tissue gas on imaging / 軟部組織内ガス

### context
- `pregnancy_postpartum` | binary | - | prev 0.03 | Pregnant or postpartum / 妊娠中・産褥期
- `immunosuppression` | binary | - | prev 0.03 | Immunosuppressed host / 免疫抑制状態
- `diabetes_mellitus` | binary | - | prev 0.1 | Diabetes mellitus / 糖尿病
- `harmful_alcohol_use` | binary | - | prev 0.05 | Harmful alcohol use / 有害な飲酒
- `solid_organ_transplant` | binary | - | prev 0.002 | Solid organ transplant recipient / 固形臓器移植後
- `central_venous_catheter_present` | binary | - | prev 0.005 | Central venous catheter in place / 中心静脈カテーテル留置
- `indwelling_urinary_catheter_present` | binary | - | prev 0.005 | Indwelling urinary catheter / 尿道カテーテル留置
- `prosthetic_joint_present` | binary | - | prev 0.02 | Prosthetic joint / 人工関節
- `hemodialysis_access_present` | binary | - | prev 0.002 | Hemodialysis access / 透析用バスキュラーアクセス
- `recent_transfusion` | binary | - | prev 0.005 | Recent blood component transfusion / 最近の輸血
- `endemic_area_exposure` | binary | - | prev 0.05 | Endemic-area residence or travel / 流行地域への滞在・渡航
- `recent_surgery_instrumentation` | binary | - | prev 0.02 | Recent surgery or instrumentation / 最近の手術・器具操作
- `recent_sexual_exposure` | binary | - | prev 0.05 | Recent unprotected sexual exposure / 最近の無防備な性交渉
- `recent_antibiotic_exposure` | binary | - | prev 0.05 | Recent antibiotic exposure / 最近の抗菌薬使用

## Validate (run from the repository root; fix every error, then re-run until it prints OK)

```
python -c "from vocab.vocab import load_vocab; from engine.schema import load_story; s=load_story('stories/necrotizing_soft_tissue_infection.json', load_vocab()); print('OK', s.story_id, 'readouts', len(s.readouts), 'unaffected', len(s.unaffected))"
```

Final report: driver chosen, number of readouts, the 10 items you consider most discriminating for this disease, and anything you were unsure about.
Name every disease, drug, and finding in the report in English and 日本語 (never in Chinese).
