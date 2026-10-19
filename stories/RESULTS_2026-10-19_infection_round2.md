# 発熱・感染症家族 第二轮（2026-10-19，重蒸后）

第一轮（`RESULTS_2026-10-19_infection.md`）看过失败后做了四件事，这一轮用 9 份新病例盲测它们。
**盲测数只来自 `research/infection_family/cases_blind2/`，故事（commit `a9ee488`）与引擎常数（`eaf70c7`）都在看到这些病例之前冻结；
真值 `truth_blind2.json` 在跑引擎之前写下（`9525bd8`、`cf117d3`、`8395a96`）。第一轮的 10 份病例这一轮是校准集，它们的数不是盲测数。**

## 这一轮改了什么

1. **重蒸 14 片叶**：蒸馏 prompt 补了两条通用说明（急性期反应物 / 影像 / 抗体的滞后；峰值范围要覆盖住院人群含重症端），一叶一个 agent **只拿叶名**重蒸。
   带 `lag_days` 的 readouts 从第一轮的几乎为 0 变成每叶 18–54 项（下表）。
2. **结构化规范**（`research/infection_family/CASE_SPEC.md` §4）：原文写明"无"的关键阴性所见（皮肤、項部硬直、心雑音、排尿症状、右季肋部圧痛……）必须记为 0；"沉默"不算阴性。
3. **adapter 两处修复**（`9525bd8`）：`">300"` / `"<0.5"` 这类截断字符串按阈值一侧计分（以前被丢掉）；连续项的 `"decreased"` / `"low"` 是低于 LLN（以前误走 POSITIVE_WORDS 被当成高于 ULN；二值项不变）。单元测试已加。
4. **常数扫描**（`engine/sweep.py`，表在 `stories/sweep_2026-10-19.md`）：幅度空格上限 1.5 → **3.0**，`RANGE_DIV` **保持 4**。取舍见下。

| story_id | 日本語 / English | readouts | 带 lag | relieving | partial |
|---|---|---|---|---|---|
| bacterial_pneumonia | 細菌性肺炎 / Bacterial pneumonia | 111 | 41 | 抗菌薬, β-ラクタム | 非定型カバー 0.3, ST合剤 0.4 |
| legionella_pneumonia | レジオネラ肺炎 / Legionella pneumonia | 103 | 47 | 非定型カバー, 抗菌薬 | β-ラクタム 1.0（无效） |
| atypical_pneumonia | 非定型肺炎 / Atypical pneumonia | 83 | 44 | （自限） | 非定型カバー 0.35, 抗菌薬 0.5 |
| viral_pneumonia | ウイルス性肺炎 / Viral pneumonia | 110 | 51 | （自限） | 抗ウイルス薬 0.6 |
| pneumocystis_pneumonia | ニューモシスチス肺炎 / Pneumocystis pneumonia | 64 | 54 | ST合剤 | 抗菌薬 0.7 |
| pyelonephritis_nonobstructive | 急性腎盂腎炎（非閉塞性） / Acute pyelonephritis | 102 | 25 | 抗菌薬 4 种 | — |
| pyelonephritis_obstructive | 閉塞性腎盂腎炎 / Obstructive pyelonephritis | 116 | 24 | 尿路閉塞解除, ドレナージ | 抗菌薬 0.45–0.65 |
| acute_cholangitis | 急性胆管炎 / Acute cholangitis | 95 | 31 | ERCP, ドレナージ | 抗菌薬 0.45, 非定型カバー 0.7 |
| acute_cholecystitis | 急性胆嚢炎 / Acute cholecystitis | 92 | 35 | 胆嚢摘出・ドレナージ | 抗菌薬 0.3, 非定型カバー 0.75, ドレナージ 0.3 |
| cellulitis | 蜂窩織炎・丹毒 / Cellulitis | 59 | 18 | 抗菌薬, β-ラクタム | 非定型カバー 0.4, ST合剤 0.5 |
| necrotizing_soft_tissue_infection | 壊死性軟部組織感染症 / NSTI | 119 | 46 | ドレナージ（デブリードマン） | 抗菌薬 0.6, β-ラクタム 0.65 |
| acute_bacterial_meningitis | 急性細菌性髄膜炎 / Acute bacterial meningitis | 111 | 37 | 抗菌薬, β-ラクタム | 非定型カバー 0.6, ST合剤 0.7 |
| infective_endocarditis_acute | 急性感染性心内膜炎 / Acute IE | 95 | 36 | 抗菌薬, 弁手術 | β-ラクタム 0.3 |
| infective_endocarditis_subacute | 亜急性感染性心内膜炎 / Subacute IE | 62 | 51 | 抗菌薬, β-ラクタム | 非定型カバー 0.6, 弁手術 0.5 |

## 故事互认自检（合成数据，不是盲测）

`python -m engine.selfcheck_stories --ppc 0 --seeds 2`：18 个故事 × 2 个种子，认回自己 36/36，父层 36/36，错加冕 0。

## 常数扫描（合成自检 + 感染 10 份 + 肝病 9 份校准病例；第 3 天 / 第 14 天窗口；ppc 100）

| sev_max | range_div | 合成 top1 | 合成 删真组→expand / 假加冕 | 感染 叶top1 | 感染 加冕对 | 感染 split/expand | 感染 删真组→expand / 假加冕 | 肝病 叶top1 | 肝病 假加冕 | 肝病 删真组→expand / 假加冕 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1.5 | 2 | 17/18 | 3/18 / **10** | 9/10 | 2/10 | 5/3 | 8/10 / 0 | 1/7 | **2/9** | 3/7 / **2** |
| 1.5 | 3 | 18/18 | 3/18 / **9** | 9/10 | 2/10 | 4/4 | 9/10 / 0 | 2/7 | 1/9 | 4/7 / **1** |
| 1.5 | 4（上轮设定） | 18/18 | 3/18 / **9** | 9/10 | 1/10 | 2/7 | 9/10 / 0 | 2/7 | 1/9 | 5/7 / 0 |
| 2 | 2 / 3 / 4 | 与 1.5 各列完全相同 | | | | | | | | |
| 3 | 2 | 17/18 | 3/18 / **10** | 9/10 | 2/10 | 5/3 | 8/10 / 0 | 1/7 | **2/9** | 3/7 / **2** |
| 3 | 3 | 18/18 | 3/18 / **9** | 9/10 | 2/10 | 4/4 | **10/10** / 0 | 2/7 | 1/9 | 4/7 / **1** |
| **3** | **4（采用）** | 18/18 | 3/18 / **9** | **10/10** | 1/10 | 2/7 | **10/10** / 0 | 2/7 | 1/9 | 5/7 / 0 |

取舍：

- 幅度上限 1.5 → 3.0 是白送的：感染校准集叶层排第一 9/10 → 10/10（急性胆嚢炎 / acute cholecystitis 病例回到第一名），删真组后 expand 9/10 → 10/10，别的数一个都没变。2.0 什么都不改。
- `RANGE_DIV` 2 或 3 多拿 1 次加冕，但肝病集上多出删真组后的假加冕（2 / 1 次）。"只划掉不加冕"优先，所以保持 4。
- **扫描暴露的更大问题：合成删真组自检里 18 个假病人只有 3 个判 expand_list，9–10 个被别的故事加冕，而且与这两个常数无关。** 第一轮报的"删真组后 expand 9/10"是真病例上几乎所有故事都过不了拟合检验的副产品，不是判别力。见失败分类第 3 条。

## 校准集复评（第一轮的 10 份；最终设定；不是盲测）

| 窗口 | 叶层排第一 | 父层排第一 | 加冕且正确 | 假加冕（叶/父） | split / expand | 删真组后 expand | 删真组后假加冕 |
|---|---|---|---|---|---|---|---|
| 第 3 天（第一轮） | 8/10 | 9/10 | 1/10 | 0 / 0 | 2 / 7 | 9/10 | 0 |
| 第 3 天（本轮） | **10/10** | **10/10** | 1/10 | 0 / 0 | 2 / 7 | **10/10** | 0 |
| 全程（第一轮） | 5/10 | 7/10 | 1/10 | 0 / 0 | 2 / 7 | 7/10 | 1 |
| 全程（本轮） | **7/10** | **8/10** | 1/10 | 0 / 0 | 3 / 6 | 8/10 | 1（同一份：COVID 删肺炎组后 → 急性感染性心内膜炎 / acute IE） |

重蒸把排序修好了（重症肺炎球菌性肺炎、急性胆嚢炎两份第一轮排错的都回到第一），但加冕数没变：对的故事排第一却过不了声称项的拟合检验。两份看过残差：

- 肺炎球菌性髄膜炎 / pneumococcal meningitis：故事后验 1.00、log BF 243，败在 `white_blood_cell_count` p=0.00——WBC 25.8 → 10.7 两天掉六成，而拟合为迁就 CRP 滞后与髄液项取了恢复半衰期 5 天。一个"恢复速度"空格供所有项共用，各项的回落速度只能靠蒸馏时写死的 `decay_scale`。
- 急性胆嚢炎 / acute cholecystitis（PTGBD）：抗菌薬第 0 天开始后体温 38.7 ℃、WBC 11.4 → 15.6 继续升到第 2 天，PTGBD 后才掉。故事说"抗菌薬把驱动力压到 0.3"是写死的常数，这个病人身上抗菌薬没起作用；引擎没有"压下去了没有"这个空格，于是所有故事的体温项都 p=0.00。

## 盲测（9 份新病例）

病例与真值：`research/infection_family/cases_blind2/`、`truth_blind2.json`。三个 agent 只拿病名、不读故事，读了约 100 篇全文。
**两轮都没找到可用典型病例的目标**：蜂窩織炎 / cellulitis（24 篇全文，没有一份典型肢体蜂窩織炎有 ≥2 个化验点）、閉塞性腎盂腎炎 / obstructive pyelonephritis；本轮还没找到 インフルエンザ肺炎 / influenza pneumonia、亜急性心内膜炎 / subacute endocarditis、新的 急性胆管炎 / cholangitis。

| 病例 | 论文诊断 | 真叶 | 数据 |
|---|---|---|---|
| PNEUMONIA_BACTERIAL_CAP_LOBAR_PMC11948154 | 細菌性市中肺炎（右下葉）・新規心房粗動で ICU / bacterial lobar CAP, ICU for atrial flutter | bacterial_pneumonia | 5 天 |
| PNEUMONIA_MYCOPLASMA_ADOLESCENT_PMC10570831 | マイコプラズマ肺炎（マクロライド不応、16 歳） / Mycoplasma pneumonia | atypical_pneumonia | 4 点 |
| PNEUMONIA_PNEUMOCYSTIS_NONHIV_LYMPHOMA_PMC10265330 | 非 HIV ニューモシスチス肺炎・ARDS / non-HIV PCP after R-CHOP | pneumocystis_pneumonia | 8 点；ST合剤 第 7 天 |
| PNEUMONIA_LEGIONELLA_SPA_ADULT_PMC13118817 | レジオネラ肺炎（温泉クラスター） / Legionella pneumonia | legionella_pneumonia | 3 点 |
| PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164 | 急性腎盂腎炎（AFBN 像）・大腸菌菌血症・腎尿管全摘後単腎 / E. coli pyelonephritis, solitary kidney | pyelonephritis_nonobstructive | 5 点；无体温、无尿检数值 |
| CHOLECYSTITIS_CALCULOUS_LAP_CHOLECYSTOSTOMY_PMC6997644 | 急性結石性胆嚢炎 grade III・胆嚢瘻造設 / acute calculous cholecystitis | acute_cholecystitis | **2 点（低于数据门槛）** |
| NSTI_GROUP_A_STREP_HAND_PMC12451225 | A群レンサ球菌壊死性筋膜炎（手）・STSS / GAS necrotizing fasciitis, 17 歳 | necrotizing_soft_tissue_infection | 3 点；无体温 |
| BACTERIAL_MENINGITIS_LISTERIA_ELDERLY_PMC13664562 | リステリア髄膜脳炎 / Listeria meningoencephalitis, 76 歳 | acute_bacterial_meningitis | 4–5 点 |
| INFECTIVE_ENDOCARDITIS_STAPH_AUREUS_ACUTE_MITRAL_PMC12685560 | CA-MRSA 急性僧帽弁心内膜炎・脳脾腎塞栓 / acute MRSA mitral IE with emboli | infective_endocarditis_acute | 5 点；弁手術 约第 2 天 |

### 信息截止就诊后第 3 天

| 病例 | 真叶 | 叶层判决 | 父层判决 | 第一名（后验） | 真叶名次 | 父层对 | 删真组后 |
|---|---|---|---|---|---|---|---|
| BACTERIAL_MENINGITIS_LISTERIA_ELDERLY_PMC13664562 | acute_bacterial_meningitis | **identified** | identified | acute_bacterial_meningitis (1.0) 对 | 1 | 对 | split |
| CHOLECYSTITIS_CALCULOUS_LAP_CHOLECYSTOSTOMY_PMC6997644 | acute_cholecystitis | expand_list | expand_list | acute_bacterial_meningitis (0.67) 错 | 5 | 错 | expand_list |
| INFECTIVE_ENDOCARDITIS_STAPH_AUREUS_ACUTE_MITRAL_PMC12685560 | infective_endocarditis_acute | split | **identified（父层假加冕 → 皮膚軟部組織感染症）** | necrotizing_soft_tissue_infection (0.98) 错 | 6 | 错 | split |
| NSTI_GROUP_A_STREP_HAND_PMC12451225 | necrotizing_soft_tissue_infection | expand_list | expand_list | necrotizing_soft_tissue_infection (0.87) 对 | 1 | 对 | expand_list |
| PNEUMONIA_BACTERIAL_CAP_LOBAR_PMC11948154 | bacterial_pneumonia | split | split | pyelonephritis_nonobstructive (1.0) 错 | 7 | 错 | split |
| PNEUMONIA_LEGIONELLA_SPA_ADULT_PMC13118817 | legionella_pneumonia | **identified** | identified | legionella_pneumonia (0.99) 对 | 1 | 对 | split |
| PNEUMONIA_MYCOPLASMA_ADOLESCENT_PMC10570831 | atypical_pneumonia | expand_list | expand_list | necrotizing_soft_tissue_infection (0.57) 错 | 9 | 错 | expand_list |
| PNEUMONIA_PNEUMOCYSTIS_NONHIV_LYMPHOMA_PMC10265330 | pneumocystis_pneumonia | **identified** | identified | pneumocystis_pneumonia (0.94) 对 | 1 | 对 | expand_list |
| PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164 | pyelonephritis_nonobstructive | expand_list | expand_list | pyelonephritis_nonobstructive (0.94) 对 | 1 | 对 | expand_list |

汇总：叶层排第一 5/9，父层 5/9；**加冕且正确 3/9**（第一轮 1/10）；叶层假加冕 0/9；**父层假加冕 1/9**；split 2；expand_list 4；删真组后 expand 5/9、假加冕 0/9。

### 全程

| 病例 | 真叶 | 叶层判决 | 父层判决 | 第一名（后验） | 真叶名次 | 父层对 | 删真组后 |
|---|---|---|---|---|---|---|---|
| BACTERIAL_MENINGITIS_LISTERIA_ELDERLY_PMC13664562 | acute_bacterial_meningitis | expand_list | expand_list | acute_bacterial_meningitis (1.0) 对 | 1 | 对 | expand_list |
| CHOLECYSTITIS_CALCULOUS_LAP_CHOLECYSTOSTOMY_PMC6997644 | acute_cholecystitis | expand_list | expand_list | acute_bacterial_meningitis (0.67) 错 | 5 | 错 | expand_list |
| INFECTIVE_ENDOCARDITIS_STAPH_AUREUS_ACUTE_MITRAL_PMC12685560 | infective_endocarditis_acute | expand_list | expand_list | acute_bacterial_meningitis (1.0) 错 | 14 | 错 | expand_list |
| NSTI_GROUP_A_STREP_HAND_PMC12451225 | necrotizing_soft_tissue_infection | expand_list | expand_list | necrotizing_soft_tissue_infection (0.64) 对 | 1 | 对 | expand_list |
| PNEUMONIA_BACTERIAL_CAP_LOBAR_PMC11948154 | bacterial_pneumonia | split | split | pyelonephritis_nonobstructive (1.0) 错 | 7 | 错 | split |
| PNEUMONIA_LEGIONELLA_SPA_ADULT_PMC13118817 | legionella_pneumonia | expand_list | expand_list | legionella_pneumonia (0.95) 对 | 1 | 对 | expand_list |
| PNEUMONIA_MYCOPLASMA_ADOLESCENT_PMC10570831 | atypical_pneumonia | expand_list | expand_list | acute_bacterial_meningitis (1.0) 错 | 6 | 错 | expand_list |
| PNEUMONIA_PNEUMOCYSTIS_NONHIV_LYMPHOMA_PMC10265330 | pneumocystis_pneumonia | expand_list | expand_list | legionella_pneumonia (1.0) 错 | 3 | 对 | expand_list |
| PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164 | pyelonephritis_nonobstructive | expand_list | expand_list | pyelonephritis_nonobstructive (0.88) 对 | 1 | 对 | expand_list |

汇总：叶层排第一 4/9，父层 5/9；加冕且正确 0/9；假加冕 0/9；split 1；expand_list 8；删真组后 expand 8/9、假加冕 0/9。

### 只量的四个数（这一轮能量到的两个）

- **校准的扩名单**：名单上有答案时叶层假加冕 0/9，但父层假加冕 1/9（心内膜炎 → 皮膚軟部組織感染症组）；删掉答案后扩名单 5/9（第 3 天）、8/9（全程），假加冕 0。第 3 天删真组后 4 份判 split 而不是 expand：有别的故事过了两道检验，只是后验没集中。
- **近邻区分**：第 3 天叶层排第一 5/9（第一轮 8/10）。三份排错不是近邻问题，是跨家族的宽故事抢走了（见失败分类第 1 条）；一份是低于数据门槛的胆嚢炎。
- 顺着模拟、选下一项检查：仍没量（动作都在第 0–2 天；PCP 病例 ST合剤 第 7 天是唯一的"动作前窗口"候选，下一轮用）。

## 失败分类（看过结果之后写的；从这里起这 9 份也是校准集）

1. **宽故事兜底换了主角，根子在似然的"宽尾"没有兜住轨迹形状。** 第一轮是 急性感染性心内膜炎 / acute IE（174 readouts）；重蒸后它收窄到 95，但 急性細菌性髄膜炎 / acute bacterial meningitis（111 readouts，大量 fraction 0.1–0.3 的败血症相关项）接棒：全程 3 份非髄膜炎盲例（胆嚢炎、心内膜炎、マイコプラズマ肺炎）都把它排第一。三份排错的第 3 天残差诊断（`fit_story` 只比较相关故事）指向同一个机制：
   - 心内膜炎 / IE 盲例（NSTI 0.98 vs IE acute；差 7 个对数单位）：IE acute 故事刻意写"尖"（PT-INR、AST/ALT、ビリルビン 放在 `unaffected`），病人 INR 1.37、AST 轻度升高两天，这两项各扣 IE 约 10 个对数单位；而 NSTI 解释不了的 心エコー疣腫 / vegetation、心雑音 / murmur、脾梗塞 / splenic infarct、頭部 CT 病変 四项"病名级"所见，每项只扣被夹在 0.05 的 3 个对数单位。写得尖的故事被罚，什么都声称的故事被奖。**父层假加冕的机制**：NSTI 自己拟合检验 p=0.015 没过，但同组的 蜂窩織炎 / cellulitis 过了（log BF 2.8、p 0.165）而后验≈0；现行规则"组后验 ≥ 0.9 且组内至少一叶通过"让一片没有后验的叶替有后验的叶背书。
   - 細菌性市中肺炎 / CAP 盲例（急性腎盂腎炎 1.0 vs 細菌性肺炎；差 40 个对数单位）：病人是未控制的糖尿病（血糖 515 → 198 mg/dL、尿ケトン、HCO3 17.7）。細菌性肺炎 故事把 `serum_glucose` 写成 145–320（应激性高血糖，40%），引擎把唯一的幅度空格拉到 3.0 去追血糖，CRP、アルブミン 跟着全部越界；血糖一项扣了 51 个对数单位。线性项的宽尾是 8 × 健康尺度（血糖 60 mg/dL），兜不住 515；腎盂腎炎 故事只是范围稍宽（145–380）就赢了，它解释不了的 肺浸潤影、断続性ラ音、呼吸困難、PaO2 66 每项只扣 3–5。
   - マイコプラズマ肺炎 盲例（NSTI 0.57 vs 非定型肺炎；差 32 个对数单位）：WBC 5.7 → 14.5（第 3 天）→ 6.7。非定型肺炎 故事说 WBC 通常正常（10–16，20%），这条"正常 → 升高 → 回落"的轨迹既不像故事、也不像健康，宽尾又只允许健康程度的形状起伏，一项扣 52 个对数单位；NSTI（WBC 11–40，85%，lag 0–1）吃下这条轨迹。
   
   三份合起来说的是同一件事：**报名表合同第 2 条"一条意外发现最多扣有限的分"目前只对"水平不对"成立，对"轨迹形状不对"和线性项的大偏离不成立**（`comp_o` 的形状分量按健康尺度给；线性项 `SIGMA_OUT_LIN_MULT=8`）。再加上二值项夹在 [0.05, 0.95] 每条最多 3 个对数单位，病名级的所见（疣腫、肺浸潤影）比一条偏离的化验轨迹便宜得多。这就是宽故事总能兜底的几何。
2. **拟合检验卡住对的故事（共同空格太少）。** 两种机制已在校准集看清：(a) 一个恢复速度空格供所有项共用，各项的真实回落速度差几倍（髄膜炎 WBC）；(b) `partial_actions` 是写死的常数，"抗菌薬压下去了没有"没有空格（胆嚢炎）。盲例里 リステリア髄膜炎、レジオネラ、腎盂腎炎、NSTI 全程都排第一却 expand_list，是同一类。
3. **"只划掉不加冕"在数据丰富时不成立。** 合成删真组自检假加冕 9–10/18，与两个常数无关。原因：声称项的拟合检验是全局统计量（-2 log lik 之和 vs 复制数据），一两个明显失配的项被几十个正常项的方差淹没；而"比未知好 log BF ≥ 2.3"对任何有发烧、CRP、WBC 的病人都轻易满足。逐项 p 值已经算了（`ppc_p_by_item`）但判决没用。
4. **数据稀疏 / 低于门槛。** 胆嚢炎盲例只有 2 个化验点（agent 已标明），expand_list 是诚实的输出；腎盂腎炎盲例没有体温也没有尿检数值，仍排第一。
5. **没被检验的叶。** cellulitis、pyelonephritis_obstructive 两轮都没有病例；viral_pneumonia 这轮没有新病例；infective_endocarditis_subacute 没有。四片叶至今只在校准集或从未被真病例碰过。

## 下一步（建议；第 1–3 条是设计决定，等用户点头再动；三条都是引擎 / 判决层，不碰故事）

1. **把合同第 2 条做实**：每个连续项的宽尾成分也允许宽的形状偏离（`s_dev_out = DEV_FRAC × s_out`，而不是健康尺度），线性项的宽尾按"病理范围"而不是 8 × 健康尺度给（或所有连续项统一到对数空间）；目标是任何一项、无论几条观察，最多扣 ≈ |log 0.05| + 常数。这会让"未知"零模型同时变强（它也用 `comp_o`），所以要和第 2 条一起定。
2. **判决规则两处**：(a) 在"比未知好 + 全局拟合"之外加逐项关卡——声称项里最差一项的 p 低于按项数折算的阈值就不过（`ppc_p_by_item` 已经算了）；(b) 父层 `group_ok` 改成"通过检验的叶合计后验 ≥ 0.9"，而不是"组内至少一叶通过"，堵住 cellulitis 替 NSTI 背书这条路。先在合成删真组自检上把 9/18 假加冕压到 0，再回校准集（现在 19 + 9 份）看加冕数掉多少，最后抽新盲例。
3. **引擎加两个空格**：(a) 每个 partial action "起效 / 没起效"二值空格（{故事值, 1.0}）；(b) 恢复速度按项类分两组（急性期反应物 / 器官损伤项）各一个空格，而不是全部共用。网格会大 2–4 倍。
4. **蒸馏规则补两句**：fraction_affected < 0.2 或 p_present < 0.15 的败血症并发项（ショック、乳酸、肝酵素、凝固……）除非是这个病的特征，否则写进 `unaffected`；宿主背景驱动的项（血糖、HbA1c、CD4）不写进 `readouts`——合并症不是叶，宿主背景改先验不改叶。但第 1 条做实之前，改这两句只会把罚从一边搬到另一边。
5. **病例来源**：蜂窩織炎、閉塞性腎盂腎炎要换到临床试验补充材料 / 教学病例 / case series 个体表；インフルエンザ肺炎 同理。
6. **顺着模拟与下一项检查**：用 PCP 盲例（ST合剤 第 7 天）按 `--now 6` 截到动作前评估；下一轮收病例时专门要"动作前有 ≥3 天数据"的病例。
