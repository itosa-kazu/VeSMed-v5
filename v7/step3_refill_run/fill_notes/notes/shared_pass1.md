# 共享三块第一趟重核改动记录 / Shared Blocks Pass 1 Revision Notes

> 对照 `blocks/state_manual.json`（24 格状态标尺、患者特征与 `h` 向量语义、机制子块接口、读数头接口）与教科书生理学逐项重核。
> 遵循规矩第 6 条：`readout_block.json` 中所有项的 `half_life_h`、`lag_h` 均未改动；手册中已有数值及块接口结构均未改动。
> 总改动数：**158 个数**（`patient_block.json` 7 个、`mechanism_block.json` 46 个、`readout_block.json` 105 个）。

---

## 1. `blocks/patient_block.json`（7 个数）

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 1 | `h_net.weights[0][6][2]` | `0.0` → `0.45` | 肝硬変 / cirrhosis 伴有内脏血管扩张与高动力循环，败血症时循環予備能 / hemodynamic reserve 显著降低，更易发生敗血症性ショック / septic shock。 |
| 2 | `h_net.weights[1][0][4]` | `0.0` → `0.35` | 免疫抑制 / immunosuppression 宿主（慢性ステロイド / corticosteroids 或免疫抑制薬）感染时発熱反応 / febrile response 亦呈钝麻。 |
| 3 | `h_net.weights[1][4][1]` | `0.0` → `0.4` | 肝硬変 / cirrhosis 患者在感染应激下极易诱发肝性脳症・敗血症性脳症 / encephalopathy 与肝腎症候群様 AKI / acute kidney injury，应计入脆弱性 `h[4]`。 |
| 4 | `baseline_net.weights[1][1][3]` | `0.0` → `4.0` | 高齢者 / elderly（85歳，`age_norm=1.0`）随生理性 GFR 下降，基线 BUN 轻度升高（+4 mg/dL），与既有 Cr 基线偏移（+0.15）相配。 |
| 5 | `baseline_net.weights[1][3][0]` | `1.2` → `1.8` | 肝硬変 / cirrhosis（`x[2]=1.0`）基线総ビリルビン / T-Bil 约 3.0 mg/dL 时，直接ビリルビン / D-Bil 应占约 45%（~1.3 mg/dL，混合型高ビリルビン血症），原 `1.2` 仅 ~0.73 mg/dL（25%）偏低。 |
| 6 | `baseline_net.weights[1][7][0]` | `0.0` → `-1.2` | 肝硬変 / cirrhosis 的脾機能亢進 / hypersplenism 除血小板減少 / thrombocytopenia 外，亦常伴轻度基线白血球減少 / leukopenia（WBC -1.2×10³/μL）。 |
| 7 | `baseline_net.weights[1][8][0]` | `0.0` → `-0.8` | 同上，脾機能亢進 / hypersplenism 对应基线好中球数 / ANC 轻度降低（-0.8×10³/μL）。 |

---

## 2. `blocks/mechanism_block.json`（46 个数）

### 2.1 `subblocks[0]` (`mech_0_inflammation`)（6 个数）

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 1 | `subblocks[0].net.weights[0][2][0]` | `0.65` → `0.55` | 避免中等度感染（`s[0]=1, du[2]=1`）下 IL-6 与直接発熱ドライブ / pyrogenic drive 叠加过度（原合计 1.50 使中等度感染即达 39.3°C），微调为 0.55 使纯 IL-6 致低热（~37.9°C）而典型感染居中（~39.0°C）。 |
| 2 | `subblocks[0].net.weights[0][2][4]` | `0.85` → `0.8` | 同上，与 `s[0]` 共同驱动視床下部発熱ドライブ / hypothalamic pyrexia drive（`s[2]`），与手册标尺 `1=38.7°C, 2=39.9°C` 对齐。 |
| 3 | `subblocks[0].net.weights[0][6][0]` | `0.65` → `0.55` | 与单位 2 对应的饱和折点单元（单位 6）权重同步。 |
| 4 | `subblocks[0].net.weights[0][6][4]` | `0.85` → `0.8` | 与单位 2 对应的饱和折点单元（单位 6）权重同步。 |
| 5 | `subblocks[0].net.film_w_gamma[4][1]` | `0.06` → `0.12` | 饱和折点单元的 FiLM `gamma` 与线性主单元（单位 0：`0.12`）保持一致，确保個体炎症反応強度 / individual inflammatory reactivity (`h[5]`) 在高状态段按同比例缩放而不扭曲斜率。 |
| 6 | `subblocks[0].net.film_w_gamma[6][0]` | `-0.125` → `-0.25` | 饱和折点单元的 FiLM `gamma` 与线性主单元（单位 2：`-0.25`）保持一致，防止高齢発熱鈍麻 / geriatric pyrexia blunting (`h[0]`) 在高状态段产生斜率失真。 |

### 2.2 `subblocks[1]` (`mech_1_hemodynamics`)（14 个数）

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 7 | `subblocks[1].net.weights[0][2][2]` | `0.62` → `0.72` | 配合新增的臓器自己調節 / organ autoregulation 阈值（`biases[0][2] = -0.22`），保证重度血管拡張 / vasodilation 时組織低灌流 / tissue hypoperfusion (`s[6]`) 充分上升至敗血症性ショック / septic shock 水平。 |
| 8 | `subblocks[1].net.weights[0][2][3]` | `0.55` → `0.62` | 同上，保证重度有効循環血漿量不足 / hypovolemia 突破代偿阈值后充分驱动組織低灌流 / tissue hypoperfusion。 |
| 9 | `subblocks[1].net.weights[0][3][1]` | `0.45` → `0.55` | 发热诱发頻脈 / tachycardia 按 Liebermeister 规律约 10–15 /min/°C（+1.7°C 约 +16–17 /min），略提 `s[2] -> s[7]` 权重。 |
| 10 | `subblocks[1].net.weights[0][6][2]` | `0.62` → `0.72` | 与单位 2 对应的饱和折点单元（单位 6）权重同步。 |
| 11 | `subblocks[1].net.weights[0][6][3]` | `0.55` → `0.62` | 与单位 2 对应的饱和折点单元（单位 6）权重同步。 |
| 12 | `subblocks[1].net.weights[0][7][1]` | `0.45` → `0.55` | 与单位 3 对应的饱和折点单元（单位 7）权重同步。 |
| 13 | `subblocks[1].net.biases[0][2]` | `0.0` → `-0.22` | 正常循環予備能・臓器自己調節 / circulatory reserve & autoregulation 在轻度血管扩张/脱水时维持组织灌流，避免軽症肺炎等无休克状态下乳酸 / lactate 过早升高。 |
| 14 | `subblocks[1].net.biases[0][6]` | `-2.2` → `-2.42` | 随单位 2 阈值 `-0.22` 同步平移饱和折点，保持折点位于有效输出 `2.2` 处。 |
| 15 | `subblocks[1].net.film_w_gamma[0][0]` | `0.35` → `0.3` | 顆粒球減少 / neutropenia (`h[3]`) 已在 `mech_5` 显著放大菌血症 / bacteremia (`+0.55`)，进而推动 `s[4]`，略降此处增益避免过度重复叠加。 |
| 16 | `subblocks[1].net.film_w_gamma[2][0]` | `0.35` → `0.15` | 同上，`s[6]` 已读取被 `h[3]` 放大后的 `s[4]`，将直接增益从 `0.35` 调至 `0.15` 避免三次重复放大，同时保留好中球減少性敗血症 / neutropenic sepsis 易休克特征。 |
| 17 | `subblocks[1].net.film_w_gamma[4][0]` | `0.175` → `0.3` | 饱和折点单元 FiLM `gamma` 与主单元 0 同步。 |
| 18 | `subblocks[1].net.film_w_gamma[4][1]` | `0.075` → `0.15` | 饱和折点单元 FiLM `gamma` 与主单元 0 同步。 |
| 19 | `subblocks[1].net.film_w_gamma[6][0]` | `0.175` → `0.15` | 饱和折点单元 FiLM `gamma` 与主单元 2 同步。 |
| 20 | `subblocks[1].net.film_w_gamma[6][1]` | `0.075` → `0.15` | 饱和折点单元 FiLM `gamma` 与主单元 2 同步。 |

### 2.3 `subblocks[2]` (`mech_2_respiratory`)（2 个数）

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 21 | `subblocks[2].net.weights[0][2][3]` | `0.5` → `0.65` | 代謝性アシドーシス / metabolic acidosis 驱动的呼吸代偿（頻呼吸 / compensatory tachypnea）在无原发肺实质病变时（如重症急性胆管炎 / severe acute cholangitis）亦可使呼吸数 / RR 升至 ~28–35 /min。 |
| 22 | `subblocks[2].net.weights[0][6][3]` | `0.5` → `0.65` | 与单位 2 对应的饱和折点单元（单位 6）权重同步。 |

### 2.4 `subblocks[3]` (`mech_3_hepatobiliary`)（7 个数）

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 23 | `subblocks[3].net.weights[0][0][0]` | `0.3` → `0.45` | 重症敗血症性ショック・組織低灌流 / tissue hypoperfusion (`s[6]`) 可引起明显的虚血性肝炎 / hypoxic hepatitis（AST/ALT 升至数百 U/L），原 `0.30` 偏弱。 |
| 24 | `subblocks[3].net.weights[0][2][2]` | `0.2` → `0.1` | 降低单纯胆汁うっ滞 / biliary cholestasis (`s[13]`) 对胆道菌血症移行 / biliary sepsis translocation (`s[14]`) 的耦合，防止无感染的悪性胆道閉塞 / sterile malignant biliary obstruction 误触发菌血症与右上腹部痛。 |
| 25 | `subblocks[3].net.weights[0][3][2]` | `0.0` → `0.15` | 閉塞性黄疸・胆汁うっ滞 / obstructive cholestasis 引起ビタミンK / vitamin K 吸收障碍，轻度削弱肝凝固因子合成并延长 PT-INR。 |
| 26 | `subblocks[3].net.weights[0][4][0]` | `0.3` → `0.45` | 与单位 0 对应的饱和折点单元（单位 4）权重同步。 |
| 27 | `subblocks[3].net.weights[0][6][2]` | `0.2` → `0.1` | 与单位 2 对应的饱和折点单元（单位 6）权重同步。 |
| 28 | `subblocks[3].net.weights[0][7][2]` | `0.0` → `0.15` | 与单位 3 对应的饱和折点单元（单位 7）权重同步。 |
| 29 | `subblocks[3].net.film_w_gamma[7][0]` | `0.225` → `0.45` | 饱和折点单元 FiLM `gamma` 与主单元 3（`0.45`）同步，保持肝硬変 / cirrhosis (`h[1]`) 对肝合成能低下 / hepatic synthetic dysfunction 的等比例放大。 |

### 2.5 `subblocks[4]` (`mech_4_renal_electrolyte`)（4 个数）

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 30 | `subblocks[4].net.weights[0][2][3]` | `0.15` → `0.25` | 肺実質浸潤 / alveolar consolidation (`s[8]`) 经肺源性 SIADH 在中等〜重症細菌性肺炎 / bacterial pneumonia 中常伴轻度低ナトリウム血症 / hyponatremia（Na ~135–137 mEq/L），原 `0.15` 仅降 1.5–3 mEq/L 偏弱。 |
| 31 | `subblocks[4].net.weights[0][6][3]` | `0.15` → `0.25` | 与单位 2 对应的饱和折点单元（单位 6）权重同步。 |
| 32 | `subblocks[4].net.film_w_gamma[4][0]` | `0.25` → `0.5` | 饱和折点单元 FiLM `gamma` 与主单元 0（CKD `h[2]`：`0.5`）同步。 |
| 33 | `subblocks[4].net.film_w_gamma[4][1]` | `0.125` → `0.25` | 饱和折点单元 FiLM `gamma` 与主单元 0（高齢虚弱 `h[4]`：`0.25`）同步。 |

### 2.6 `subblocks[5]` (`mech_5_coag_neuro_bacteremia`)（13 个数）

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 34 | `subblocks[5].net.weights[0][1][0]` | `0.22` → `0.25` | 配合脑功能储备阈值（`biases[0][1] = -0.45`），保持重度全身炎症对敗血症関連脳症 / sepsis-associated encephalopathy 的驱动。 |
| 35 | `subblocks[5].net.weights[0][1][1]` | `0.45` → `0.55` | 配合阈值 `-0.45`，保持重度低灌流 / hypoperfusion 时的意識障害 / encephalopathy 深度。 |
| 36 | `subblocks[5].net.weights[0][1][2]` | `0.4` → `0.48` | 配合阈值 `-0.45`，保持重度低酸素血症 / hypoxemia 时的意識障害 / encephalopathy 深度。 |
| 37 | `subblocks[5].net.weights[0][1][4]` | `0.45` → `0.65` | 急性低ナトリウム血症 / acute hyponatremia（如レジオネラ肺炎 / Legionella pneumonia）是独立且早期导致錯乱・せん妄 / confusion & delirium 的重要机制，提高 `s[18] -> s[21]` 权重。 |
| 38 | `subblocks[5].net.weights[0][5][0]` | `0.22` → `0.25` | 与单位 1 对应的饱和折点单元（单位 5）权重同步。 |
| 39 | `subblocks[5].net.weights[0][5][1]` | `0.45` → `0.55` | 与单位 1 对应的饱和折点单元（单位 5）权重同步。 |
| 40 | `subblocks[5].net.weights[0][5][2]` | `0.4` → `0.48` | 与单位 1 对应的饱和折点单元（单位 5）权重同步。 |
| 41 | `subblocks[5].net.weights[0][5][4]` | `0.45` → `0.65` | 与单位 1 对应的饱和折点单元（单位 5）权重同步。 |
| 42 | `subblocks[5].net.biases[0][1]` | `0.0` → `-0.45` | 健康中年成人具中枢神经储备，軽症肺炎时意識清明 / GCS 15，突破代偿阈值后才出现意識障害 / encephalopathy。 |
| 43 | `subblocks[5].net.biases[0][5]` | `-2.2` → `-2.65` | 随单位 1 阈值 `-0.45` 同步平移饱和折点，保持折点位于有效输出 `2.2` 处。 |
| 44 | `subblocks[5].net.film_w_gamma[5][1]` | `0.225` → `0.45` | 饱和折点单元 FiLM `gamma` 与主单元 1（`h[4]`：`0.45`）同步。 |
| 45 | `subblocks[5].net.film_w_gamma[7][0]` | `0.275` → `0.55` | 饱和折点单元 FiLM `gamma` 与主单元 3（`h[3]`：`0.55`）同步。 |
| 46 | `subblocks[5].net.film_w_beta[1][1]` | `0.0` → `0.25` | 高齢虚弱・肝硬変 / geriatric frailty & cirrhosis (`h[4]`) 降低せん妄・脳症 / delirium & encephalopathy 发作阈值（在健康态 `s=0` 时前激活仍严格 `<0`，不产生假阳性）。 |

---

## 3. `blocks/readout_block.json`（105 个数）

> 重要共性修正说明：
> 1. **连续头非线性曲线修正**：旧版大量连续头套用了统一的凹折点 `w1 = -0.35 * w0`，导致生理上呈**双曲线/凸增长**的指标（血清クレアチニン / creatinine ∝ 1/GFR、乳酸 / lactate、PT-INR ∝ 1/活性、動脈血 pH、SpO2 氧解离曲线陡降段、GCS 昏迷进展）在 `s = 2.0` 处严重偏离 `state_manual.json` 标尺与生理规律；另有 AST/ALT/T-Bil/ALP 在 `s = 2.0` 处过度压低。
> 2. **FiLM 折点非单调性缺陷修复**：旧版把折点单元（row 1）的 `film_w_gamma` 设为线性主单元（row 0）的一半，导致负向 FiLM（肝硬変 CRP、好中球減少 WBC/ANC/Neut%）在 `s > knee` 时净斜率反转成**负值**（更重的炎症反而测出更低的 CRP 或 WBC）。统一令 `gamma[1] = gamma[0]`，并将好中球減少 FiLM 从 `-1.26` 调整为 `-1.18`，同时防止极端 `h[3]` 下使 `1 + g*h < 0` 反转负偏置。
> 3. **二值头折点过早截断修复**：旧版在 `b_out = -4.6 ~ -5.3` 的二值头上把 `biases[0][1]` 设为 `-4.5`，使折点制动在 logit 过零前即启动，导致 `s=1` 时黄疸 / jaundice、意識障害 / altered mental status、肺浸潤影 / pulmonary infiltrate 等核心体征检出概率仅 32–54%。将折点移至 `-6.5 ~ -7.0` 并校准斜率，保持健康态基线不变而使 `s=1, 2` 灵敏度合乎教科书。

| # | JSON 路径 | 旧值 → 新值 | 理由（生理 / 教科书） |
|---|---|---|---|
| 1 | `heads.absolute_neutrophil_count.net.weights[1][0][0]` | `8.0` → `7.8` | 与手册 `s1=1: WBC~15k` 配套（ANC ~12.3k，约占 WBC 81%）。 |
| 2 | `heads.absolute_neutrophil_count.net.weights[1][0][1]` | `-2.8` → `-0.5` | 与手册 `s1=2: WBC~23k` 配套（ANC ~19.6k，约占 WBC 86%），解除过强凹压制。 |
| 3 | `heads.absolute_neutrophil_count.net.film_w_gamma[0][0]` | `-1.26` → `-1.18` | 保证极端好中球減少＋免疫抑制（`h[3]` 最高 ~0.80）下 `1 + g*h > 0`，防止反转负偏置激活，同时维持 ~88–95% 的反応鈍麻。 |
| 4 | `heads.absolute_neutrophil_count.net.film_w_gamma[1][0]` | `-0.63` → `-1.18` | 与 row 0 一致，修复好中球減少患者在 `s1 > 1.05` 时 ANC 随细菌负荷升高反降的数学错误。 |
| 5 | `heads.altered_mental_status.net.weights[0][0][0]` | `4.6` → `6.5` | 配合折点后移，使手册 `s21=1`（GCS 13 / 錯乱）检出率达 ~77%（旧值仅 32%），`s21=2`（GCS 9 / 昏睡）达 ~98%。 |
| 6 | `heads.altered_mental_status.net.weights[0][1][0]` | `4.6` → `6.5` | 与单位 0 同步。 |
| 7 | `heads.altered_mental_status.net.biases[0][1]` | `-4.5` → `-7.0` | 修复折点低于 `|b_out|=5.29` 导致的过早截断。 |
| 8 | `heads.arterial_ph.net.weights[1][0][0]` | `-0.095` → `-0.09` | 精确对齐手册 `s19=1: pH 7.31`（7.40 - 0.09 = 7.31）。 |
| 9 | `heads.arterial_ph.net.weights[1][0][1]` | `0.03325` → `-0.042` | 依据 Henderson-Hasselbalch 对数关系，HCO3 越低时等量下降引起 pH 降幅越大（凸向下），对齐手册 `s19=2: pH 7.18`（旧值 7.24）。 |
| 10 | `heads.biliary_duct_dilation.net.weights[0][0][0]` | `4.8` → `6.2` | 使中等度胆道閉塞（`s13=1`, T-Bil 3.8）下胆管拡張 / biliary duct dilation 检出率达 ~83%（旧值仅 50%），重度达 ~98%。 |
| 11 | `heads.biliary_duct_dilation.net.weights[0][1][0]` | `4.8` → `6.2` | 与单位 0 同步。 |
| 12 | `heads.biliary_duct_dilation.net.biases[0][1]` | `-4.5` → `-6.5` | 修复折点过早截断（`b_out=-4.60`）。 |
| 13 | `heads.blood_urea_nitrogen.net.weights[1][0][1]` | `-7.35` → `5.0` | 反映 GFR 下降时 BUN 同步呈轻度凸增（`s16=1: ~35`, `s16=2: ~61 mg/dL`），与 Cr 3.7 维持合理 BUN/Cr 比值 ~16–18。 |
| 14 | `heads.blood_urea_nitrogen.net.film_w_gamma[1][0]` | `0.275` → `0.55` | 与 row 0（CKD `h[2]`：`0.55`）同步，保证等比例缩放。 |
| 15 | `heads.body_temperature.net.weights[1][0][0]` | `1.65` → `1.7` | 精确对齐手册 `s2=1: 38.7°C`（37.0 + 1.7）。 |
| 16 | `heads.body_temperature.net.weights[1][0][1]` | `-0.5775` → `-0.52` | 精确对齐手册 `s2=2: 39.9°C`（37.0 + 3.4 - 0.49 = 39.91°C），保留下丘脑体温上限的生理性凹饱和。 |
| 17 | `heads.body_temperature.net.film_w_gamma[0][0]` | `-0.58` → `-0.42` | `mech_0` 已有 `-0.25` 高齢発熱鈍麻，读数层调至 `-0.42` 使 85歳中等度感染约 37.9°C、重症约 38.6°C，同时避免青年（`age_norm<0`）体温过度飙升。 |
| 18 | `heads.body_temperature.net.film_w_gamma[1][0]` | `-0.29` → `-0.42` | 与 row 0 同步，消除高热段斜率扭曲。 |
| 19 | `heads.body_temperature.net.film_w_gamma[1][1]` | `0.05` → `0.1` | 与 row 0（`h[5]`：`0.1`）同步。 |
| 20 | `heads.cva_tenderness.net.weights[0][0][0]` | `5.2` → `6.5` | 使急性腎盂腎炎（`s17=1`）肋骨脊柱角叩打痛 / CVA tenderness 检出率达 ~77%（旧值仅 37%）。 |
| 21 | `heads.cva_tenderness.net.weights[0][1][0]` | `5.2` → `6.5` | 与单位 0 同步。 |
| 22 | `heads.cva_tenderness.net.biases[0][1]` | `-4.5` → `-7.0` | 修复折点过早截断（`b_out=-5.29`）。 |
| 23 | `heads.dark_urine.net.weights[0][0][0]` | `4.2` → `5.5` | 使直接ビリルビン優位黄疸（`s13=1`, T-Bil 3.8）下濃褐色尿 / dark urine 检出率达 ~71%（旧值仅 40%）。 |
| 24 | `heads.dark_urine.net.weights[0][1][0]` | `4.2` → `5.5` | 与单位 0 同步。 |
| 25 | `heads.dark_urine.net.biases[0][1]` | `-4.5` → `-6.5` | 修复折点过早截断（`b_out=-4.60`）。 |
| 26 | `heads.diastolic_blood_pressure.net.weights[1][0][1]` | `4.9` → `2.5` | 减轻 `s4=2` 处过早平坦化，使重症敗血症性ショック DBP 降至 ~49 mmHg，与 SBP ~74、MAP ~58 一致。 |
| 27 | `heads.fever_history.net.weights[0][0][0]` | `4.8` → `6.0` | 使 `s2=1`（38.7°C）下発熱既往 / fever history 阳性率达 ~89%（旧值仅 67%）。 |
| 28 | `heads.fever_history.net.weights[0][1][0]` | `4.8` → `6.0` | 与单位 0 同步。 |
| 29 | `heads.fever_history.net.biases[0][1]` | `-4.5` → `-6.5` | 修复折点过早截断。 |
| 30 | `heads.flank_pain.net.weights[0][0][0]` | `5.2` → `6.0` | 使急性腎盂腎炎（`s17=1`）側腹部痛 / flank pain 检出率达 ~80%（旧值仅 55%）。 |
| 31 | `heads.flank_pain.net.weights[0][1][0]` | `5.2` → `6.0` | 与单位 0 同步。 |
| 32 | `heads.flank_pain.net.biases[0][1]` | `-4.5` → `-6.5` | 修复折点过早截断。 |
| 33 | `heads.glasgow_coma_scale.net.weights[1][0][0]` | `-2.4` → `-2.0` | 精确对齐手册 `s21=1: GCS 13`（15 - 2 = 13）。 |
| 34 | `heads.glasgow_coma_scale.net.weights[1][0][1]` | `0.84` → `-2.1` | 脑症从錯乱进展至昏睡 / coma 时 GCS 跌幅加速，精确对齐手册 `s21=2: GCS 9`（旧值 11.0）。 |
| 35 | `heads.glasgow_coma_scale.net.film_w_gamma[1][0]` | `0.175` → `0.35` | 与 row 0（`h[4]`：`0.35`）同步。 |
| 36 | `heads.gram_negative_bacteremia.net.biases[0][1]` | `-4.5` → `-7.0` | 修复折点过早截断，使重症急性胆管炎伴菌血症（`s23=2, s14=2`）阳性率达 ~95%（同时保留轻中度低假阳性）。 |
| 37 | `heads.heart_rate.net.weights[1][0][0]` | `29.0` → `30.0` | 精确对齐手册 `s7=1: HR 105 /min`（75 + 30）。 |
| 38 | `heads.heart_rate.net.weights[1][0][1]` | `-10.15` → `-2.0` | 精确对齐手册 `s7=2: HR 133 /min`（75 + 60 - 1.9 = 133.1；旧值被压至 123.4）。 |
| 39 | `heads.heart_rate.net.film_w_gamma[1][0]` | `0.05` → `0.1` | 与 row 0（`h[6]`：`0.1`）同步。 |
| 40 | `heads.jaundice.net.weights[0][0][0]` | `5.2` → `6.5` | 使手册 `s13=1`（T-Bil 3.8 mg/dL，临床明显眼球黄染）黄疸 / jaundice 检出率达 ~77%（旧值仅 37%），`s13=2`（T-Bil 10）达 ~98%。 |
| 41 | `heads.jaundice.net.weights[0][1][0]` | `5.2` → `6.5` | 与单位 0 同步。 |
| 42 | `heads.jaundice.net.biases[0][1]` | `-4.5` → `-7.0` | 修复折点过早截断（`b_out=-5.29`）。 |
| 43 | `heads.mean_arterial_pressure.net.weights[1][0][0]` | `-16.0` → `-16.7` | 严格满足 `MAP = (SBP + 2*DBP)/3`：`(-22 + 2*(-14))/3 = -16.7`。 |
| 44 | `heads.mean_arterial_pressure.net.weights[1][0][1]` | `5.6` → `2.0` | 与 SBP/DBP 折点同步，使 `s4=2` 时 MAP 达 ~58.5 mmHg（符合敗血症性ショック `<65 mmHg` 定义）。 |
| 45 | `heads.mean_arterial_pressure.net.weights[1][0][3]` | `20.0` → `18.0` | 昇圧薬 / vasopressors（ノルアドレナリン / norepinephrine）效应严格满足 `(SBP +26 + 2*DBP +14)/3 = +18.0 mmHg`。 |
| 46 | `heads.mean_arterial_pressure.net.film_w_gamma[1][0]` | `0.075` → `0.15` | 与 row 0（`h[6]`：`0.15`）同步。 |
| 47 | `heads.neutrophil_fraction.net.weights[1][0][1]` | `-8.4` → `-14.0` | 好中球比 / neutrophil fraction 存在生理上限（~94–95%），避免在 `s1=2` 时硬顶 100%。 |
| 48 | `heads.neutrophil_fraction.net.film_w_gamma[0][0]` | `-1.26` → `-1.18` | 防止极端 `h[3]` 时 `1 + g*h < 0` 反转负偏置。 |
| 49 | `heads.neutrophil_fraction.net.film_w_gamma[1][0]` | `-0.63` → `-1.18` | 与 row 0 同步，修复好中球減少时 `s1 > 1.05` 斜率反转负值错误。 |
| 50 | `heads.oxygen_saturation.net.weights[1][0][1]` | `2.625` → `-0.5` | 氧-血红蛋白解离曲线在 SpO2 <90%（PaO2 <60 mmHg）进入陡降段，SpO2 随分流加重下降更快而非更慢；精确对齐手册 `s9=1: 90%, s9=2: 82%`（旧值 85%）。 |
| 51 | `heads.pao2_fio2_ratio.net.weights[1][0][1]` | `61.25` → `47.0` | 对齐手册 `s9=2: PF 140`（`445 - 350 + 44.7 ≈ 140`，旧值 153），保持 `s9=1: PF 270`。 |
| 52 | `heads.prothrombin_time_inr.net.weights[1][0][0]` | `0.42` → `0.4` | 精确对齐手册 `s15=1: INR 1.45`（1.05 + 0.40）。 |
| 53 | `heads.prothrombin_time_inr.net.weights[1][0][1]` | `-0.147` → `0.37` | 因 INR 近似与凝固因子活性成反比（1/活性），肝合成能低下/DIC 加重时 INR 呈凸上升；精确对齐手册 `s15=2: INR 2.20`（旧值仅 1.75）。 |
| 54 | `heads.prothrombin_time_seconds.net.weights[1][0][1]` | `-1.575` → `4.0` | 与 PT-INR 凸上升同步（`s15=1: ~16.5s`, `s15=2: ~24.8s`）。 |
| 55 | `heads.pulmonary_consolidation.net.weights[0][0][0]` | `4.6` → `6.5` | 使大葉性実変（`s8=1`）浸潤影・実変 / pulmonary consolidation 检出率达 ~77%（旧值仅 32%），広範両側実変（`s8=2`）达 ~98%。 |
| 56 | `heads.pulmonary_consolidation.net.weights[0][1][0]` | `4.6` → `6.5` | 与单位 0 同步。 |
| 57 | `heads.pulmonary_consolidation.net.biases[0][1]` | `-4.5` → `-7.0` | 修复折点过早截断（`b_out=-5.29`）。 |
| 58 | `heads.pulmonary_infiltrate.net.weights[0][0][0]` | `5.2` → `6.5` | 使大葉・区域浸潤（`s8=1`）胸部浸潤影 / pulmonary infiltrate 检出率达 ~87%（旧值仅 54%），`s8=2` 达 ~99%。 |
| 59 | `heads.pulmonary_infiltrate.net.weights[0][1][0]` | `5.2` → `6.5` | 与单位 0 同步。 |
| 60 | `heads.pulmonary_infiltrate.net.biases[0][1]` | `-4.5` → `-7.0` | 修复折点过早截断（`b_out=-4.60`）。 |
| 61 | `heads.respiratory_rate.net.weights[1][0][1]` | `-3.325` → `0.0` | 精确对齐手册 `s10=1: RR 25, s10=2: RR 35 /min`（`16 + 19 = 35`，旧值 31.8）；呼吸驱动在中重度呼吸窘迫区间近似线性增长。 |
| 62 | `heads.right_upper_quadrant_pain.net.weights[0][0][0]` | `5.0` → `6.0` | 使急性胆管炎（`s14=1`）右上腹部痛 / RUQ pain 检出率达 ~80%（旧值仅 52%，教科书约 70–80%）。 |
| 63 | `heads.right_upper_quadrant_pain.net.weights[0][1][0]` | `5.0` → `6.0` | 与单位 0 同步。 |
| 64 | `heads.right_upper_quadrant_pain.net.biases[0][1]` | `-4.5` → `-6.5` | 修复折点过早截断（`b_out=-4.60`）。 |
| 65 | `heads.right_upper_quadrant_tenderness.net.weights[0][0][0]` | `5.0` → `6.4` | 使急性胆管炎（`s14=1`）右上腹部圧痛 / RUQ tenderness 检出率达 ~75%（旧值仅 35%）。 |
| 66 | `heads.right_upper_quadrant_tenderness.net.weights[0][1][0]` | `5.0` → `6.4` | 与单位 0 同步。 |
| 67 | `heads.right_upper_quadrant_tenderness.net.biases[0][1]` | `-4.5` → `-7.0` | 修复折点过早截断（`b_out=-5.29`）。 |
| 68 | `heads.serum_alkaline_phosphatase.net.weights[1][0][1]` | `-0.740323` → `-0.45` | 对齐手册 `s13=2: ALP ~840 U/L`（基线 ~88 U/L，`88*e^2.25 = 835`，旧值仅 625），保持 `s13=1: 340 U/L`。 |
| 69 | `heads.serum_alt.net.weights[0][0][1]` | `0.416667` → `0.35` | 配合主权重上调，略降胆汁うっ滞 (`s13`) 交叉权重，防止纯胆汁淤积时 ALT 过高。 |
| 70 | `heads.serum_alt.net.weights[0][1][1]` | `0.416667` → `0.35` | 与单位 0 同步。 |
| 71 | `heads.serum_alt.net.weights[1][0][0]` | `1.8` → `2.14` | 精确对齐手册 `s12=0: 20, s12=1: ~170 U/L`（`20*e^2.14 = 170`，旧值仅 121）。 |
| 72 | `heads.serum_alt.net.weights[1][0][1]` | `-0.988235` → `-0.53` | 精确对齐手册 `s12=2: ~850 U/L`（`20*e^3.75 = 850`，旧值仅 272 严重偏低）。 |
| 73 | `heads.serum_ast.net.weights[0][0][1]` | `0.428571` → `0.35` | 与 `serum_alt` 同步，控制纯胆汁淤积交叉贡献。 |
| 74 | `heads.serum_ast.net.weights[0][1][1]` | `0.428571` → `0.35` | 与单位 0 同步。 |
| 75 | `heads.serum_ast.net.weights[1][0][0]` | `1.75` → `2.14` | 精确对齐手册 `s12=0: 20, s12=1: ~170 U/L`（旧值仅 115）。 |
| 76 | `heads.serum_ast.net.weights[1][0][1]` | `-0.98` → `-0.53` | 精确对齐手册 `s12=2: ~850 U/L`（旧值仅 249 严重偏低）。 |
| 77 | `heads.serum_bicarbonate.net.weights[1][0][0]` | `-6.5` → `-7.5` | 精确对齐手册 `s19=0: 25.5, s19=1: 18.0 mEq/L`（旧值 19.0）。 |
| 78 | `heads.serum_bicarbonate.net.weights[1][0][1]` | `2.275` → `0.5` | 精确对齐手册 `s19=2: 11.0 mEq/L`（`25.5 - 15.0 + 0.48 = 10.98`，旧值 14.7）。 |
| 79 | `heads.serum_bilirubin_direct.net.weights[1][0][1]` | `-1.383051` → `-1.22` | 随総ビリルビン / T-Bil 在 `s13=2` 升至 10 mg/dL，使直接ビリルビン / D-Bil 达 ~7.8 mg/dL（占 75–78%，合乎重症閉塞性黄疸直接優位）。 |
| 80 | `heads.serum_bilirubin_total.net.weights[0][0][1]` | `0.266667` → `0.35` | 使重度肝細胞障害・虚血性肝炎 (`s12`) 伴发更符合教科书的轻中度高ビリルビン血症（~2 mg/dL）。 |
| 81 | `heads.serum_bilirubin_total.net.weights[0][1][1]` | `0.266667` → `0.35` | 与单位 0 同步。 |
| 82 | `heads.serum_bilirubin_total.net.weights[1][0][1]` | `-0.868421` → `-0.535` | 精确对齐手册 `s13=2: Bil ~10 mg/dL`（`0.85*e^2.465 = 10.0`，旧值仅 7.2），保持 `s13=1: 3.8 mg/dL`。 |
| 83 | `heads.serum_creatine_kinase.net.weights[1][0][0]` | `1.65` → `1.75` | 令 `s22=1`（軽度 CK 上昇）达 ~575 U/L（基线 ~100 U/L），符合中等度レジオネラ肺炎。 |
| 84 | `heads.serum_creatine_kinase.net.weights[1][0][1]` | `-0.5775` → `-0.1` | 令 `s22=2`（横紋筋融解 / rhabdomyolysis）达 ~3,000 U/L（旧值仅 1,570 U/L 偏低）。 |
| 85 | `heads.serum_creatinine.net.weights[1][0][0]` | `1.05` → `1.0` | 精确对齐手册 `s16=0: 0.9, s16=1: 1.9 mg/dL`。 |
| 86 | `heads.serum_creatinine.net.weights[1][0][1]` | `-0.3675` → `0.85` | 肾生理中 `Cr ∝ 1/GFR` 为双曲线凸函数（GFR 100→50→25 时 Cr 0.9→1.8→3.6），旧凹折点违反肾生理且在 `s16=2` 仅达 2.65；改凸折点后精确达手册 `3.7 mg/dL`。 |
| 87 | `heads.serum_creatinine.net.film_w_gamma[0][0]` | `0.75` → `0.5` | 配合新增的凸 Cr 曲线及 `mech_4` 中 CKD `+0.50` 增益，避免急性増悪 CKD（acute-on-chronic AKI）时 Cr 过冲，保持典型 ~4–6 mg/dL。 |
| 88 | `heads.serum_creatinine.net.film_w_gamma[1][0]` | `0.375` → `0.5` | 与 row 0 同步，保持等比例缩放。 |
| 89 | `heads.serum_crp.net.weights[1][0][1]` | `-4.35` → `-4.65` | 使 `s0=1 -> s0=2` 的 CRP 倍增比由 `4.26x` 调至 `3.16x`，更接近手册 `100 -> 280`（`2.8x`），避免重症段过度膨胀至 475+ mg/L。 |
| 90 | `heads.serum_crp.net.film_w_gamma[0][0]` | `-0.6` → `-0.3` | 关键修复：`serum_crp` 位于自然对数空间，旧 `-0.6` 把 Child C 肝硬変 CRP 压缩 88–97%（重症仅 ~9 mg/L），且因 `row0=-0.6 < row1=-0.3` 导致 `s0>0.75` 后 CRP 随炎症加重反而**下降**；改 `-0.3/-0.3` 后单调递增且合乎教科书（肝硬変重症 CRP 约 35–85 mg/L）。 |
| 91 | `heads.serum_crp.net.film_w_gamma[1][1]` | `0.07` → `0.14` | 与 row 0（`h[5]`：`0.14`）同步。 |
| 92 | `heads.serum_lactate.net.weights[1][0][0]` | `2.25` → `2.15` | 精确对齐手册 `s6=0: 1.25, s6=1: 3.40 mmol/L`。 |
| 93 | `heads.serum_lactate.net.weights[1][0][1]` | `-0.7875` → `1.65` | 重度休克时无氧酵解叠加肝乳酸清除饱和，乳酸呈超线性（凸）飙升；精确对齐手册 `s6=2: 7.12 mmol/L`（旧凹折点停在 5.0）。 |
| 94 | `heads.serum_potassium.net.weights[1][0][1]` | `-0.2275` → `0.0` | 重症 AKI 合并代謝性アシドーシス时高カリウム血症 / hyperkalemia 达 ~5.9–6.0 mEq/L，解除人为平坦压制。 |
| 95 | `heads.serum_procalcitonin.net.film_w_gamma[1][0]` | `0.06` → `0.12` | 与 row 0（`h[5]`：`0.12`）同步。 |
| 96 | `heads.serum_sodium.net.weights[1][0][1]` | `3.5` → `0.5` | 精确对齐手册 `s18=2: Na 120.5 mEq/L`（旧值 123.3）。 |
| 97 | `heads.serum_sodium.net.film_w_gamma[1][0]` | `0.125` → `0.25` | 与 row 0（`h[7]`：`0.25`）同步。 |
| 98 | `heads.shock.net.biases[0][1]` | `-4.5` → `-7.0` | 修复折点过早截断，使明显敗血症性ショック（`s4=2, s6=1.8`）检出率达 ~97%（旧值 86%），同时维持休克前期低概率。 |
| 99 | `heads.systolic_blood_pressure.net.weights[1][0][1]` | `7.7` → `1.5` | 对齐手册 `s4=2: SBP ~74 mmHg`（单 `s4=2` 约 77，伴轻度脱水约 72；旧值停在 83.3）。 |
| 100 | `heads.systolic_blood_pressure.net.film_w_gamma[1][0]` | `0.075` → `0.15` | 与 row 0（`h[6]`：`0.15`）同步。 |
| 101 | `heads.white_blood_cell_count.net.weights[1][0][0]` | `8.5` → `8.2` | 对齐手册 `s1=1: WBC ~15k`（`7.0 + 8.2 = 15.2k`）。 |
| 102 | `heads.white_blood_cell_count.net.weights[1][0][1]` | `-2.975` → `-0.5` | 对齐手册 `s1=2: WBC ~23k`（`7.0 + 16.4 - 0.5 = 22.9k`，旧值 21.2k）。 |
| 103 | `heads.white_blood_cell_count.net.film_w_gamma[0][0]` | `-1.26` → `-1.18` | 防止极端好中球減少＋免疫抑制时 `1 + g*h < 0` 反转负偏置激活，保留 ~88–95% 骨髄抑制钝麻。 |
| 104 | `heads.white_blood_cell_count.net.film_w_gamma[1][0]` | `-0.63` → `-1.18` | 与 row 0 同步，修复好中球減少患者在 `s1 > 1.05` 时 WBC 随感染加重反降的数学错误。 |
| 105 | `heads.white_blood_cell_count.net.film_w_gamma[1][1]` | `0.075` → `0.15` | 与 row 0（`h[5]`：`0.15`）同步。 |

---

## 4. 拿不准 / 留待后续模拟核对的要点

1. **レジオネラ肺炎 / Legionella pneumonia 的相対的徐脈 / relative bradycardia (Faget sign)**：当前 `state_manual.json` 中 `mech_1_hemodynamics` 的 `drive_slots` 只有 `[4, 5]`（无 `du[7]`），因此病卡无法直接向 `slot 7 (sympathetic_drive)` 写入负向驱动；下一趟填レジオネラ肺炎病卡时，需决定是否仅靠局所 `heart_rate` focal head 实现相対的徐脈，或未来在手册中开放 `du[7]`。
2. **非肺源性敗血症的 ARDS（如重症急性胆管炎 / severe acute cholangitis 的低酸素血症）**：当前 `mech_2_respiratory` 的 `read_slots` 为 `[2, 8, 9, 19]`，未读入 `s[0]`（全身炎症）或 `s[4]`（血管透過性亢進 / capillary leak）；因此重症急性胆管炎若要表现 TG18 Grade III 的 `PaO2/FiO2 < 300`，下一趟需在病卡高重症折点向 `du[9]` 写入，或评估是否调整机制块接口。
3. **重症敗血症的矛盾性低体温 / hypothermia 与白血球減少 / leukopenia**：24 格状态线是单向非负 `[0, 4]`，当前 `body_temperature` 与 `white_blood_cell_count` 读数头为单调递增，尚不能表现极重症敗血症性ショック时的低体温（`<36.0°C`）或骨髓消耗性白血球減少（`<4,000 /μL`），属于当前标尺框架的结构限制。
4. **`serum_crp` 的精确健康基线常数**：从 `readout_block.json` 与手册反推健康基线 CRP 约 `0.8–1.0 mg/L`（若基线为 `0.9 mg/L`，当前 `w0=5.8, w1=-4.65` 对应 `s0=1 -> ~94 mg/L`、`s0=2 -> ~296 mg/L`；若基线为 `0.5 mg/L` 则偏低）。待下一趟看到 `courses/` 模拟曲线后即可精确确认基线并微调。
5. **高齢・若年対称 `tanh` 在 `h[0]` / `h[4]` 中的行为**：`patient_block.json` 的 `h_net` 使用 `tanh` 激活，因此若年者（25歳、`age_norm=-0.5`）的 `h[0]` 为负值（约 `-0.54`），在体温上会产生轻度高于 45歳的发热反应（中等度约 39.3°C）；是否符合预期或需改为只对高齢（`age_norm > 0`）钝麻，待模拟曲线核对。
