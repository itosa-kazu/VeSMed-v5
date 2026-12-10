# VeSMed V6 Wave-1/Wave-2 在线真实病例双盲测与 Phase-5 第一性原理涌现演进报告（2026-12-11）

本报告完整记录夜间自动化 Swarm 完成的 **“在线收盲测病例 $\rightarrow$ 1-Shot 零改动暴露问题 $\rightarrow$ 零补丁第一性原理涌现修复 + 独立 Zero-Patch 审计与哈希冻结 $\rightarrow$ 全新 Wave-2 在线真实病例 1-Shot 复验盲测”** 闭环。全程严格遵守 `AGENTS.md`：所有病例均来自真实开放获取 PubMed Central (PMC) 文献（全仓库历史零命中），所有医学名词均以 **日本語 + English (+ ID)** 书写，触发修复的 Wave-1 病例严格降为**校准集（Calibration Set）**，只有代码哈希冻结后零修改一发跑出的 **Wave-2** 数字作为 Post-Phase-5 盲测成绩。

---

## 一、Wave-1（6 例全新 PMC 纵向病例）修复前 1-Shot 盲测与 7 项结构缺口诊断

### 1. Wave-1 盲隔离文献列表（修复前 `git diff` 为空，零先验命中）

1. **`WAVE1A_ACUTE_CHOLECYSTITIS_PMC7461861.json`**（*Frontiers in Medicine* 2020; `PMC7461861` / `PMID: 33015080`, CC BY 4.0）：`サルモネラD群（Salmonella group D）による同時性急性壊疽性無石胆嚢炎および急性増悪慢性虫垂炎（菌血症・敗血症性ショック・急性腎障害合併） / Synchronous Salmonella group D acute gangrenous acalculous cholecystitis and appendicitis with bacteremia, septic shock, and AKI`（目标卡：`急性胆嚢炎 / Acute cholecystitis [acute_cholecystitis]`，5 个时间点，`55` 条观察）。
2. **`WAVE1A_ACUTE_PYELONEPHRITIS_PMC13626869.json`**（*Cureus* 2026; `PMC13626869` / `PMID: 42824002`, CC BY 4.0）：`生体腎移植レシピエントにおける仙髄帯状疱疹（S2–S4）神経因性排尿障害に続発したアンピシリン感性大腸菌（Escherichia coli）菌血症合併非閉塞性急性移植腎腎盂腎炎 / Non-obstructive bacteremic E. coli acute graft pyelonephritis secondary to sacral herpes zoster neurogenic voiding dysfunction`（目标卡：`非閉塞性急性腎盂腎炎 / Non-obstructive acute pyelonephritis [acute_pyelonephritis]`，4 个时间点，`38` 条观察）。
3. **`WAVE1A_HEPATOCELLULAR_DILI_PMC13265026.json`**（*Cureus* 2026; `PMC13265026` / `PMID: 42299164`, CC BY 4.0）：`フェンベンダゾール（fenbendazole）およびイベルメクチン（ivermectin）摂取による重症肝細胞障害型薬物性肝障害（R=37.5, RUCAM=9） / Severe hepatocellular drug-induced liver injury from fenbendazole and ivermectin`（目标卡：`肝細胞障害型薬物性肝障害 / Hepatocellular DILI [dili_hepatocellular]`，9 个时间点 `day 0..143`，`53` 条观察）。
4. **`WAVE1B_LEGIONELLA_PNEUMONIA_PMC11235156.json`**（*Cureus* 2024; `PMC11235156` / `PMID: 38989332`, CC BY 4.0）：`横紋筋融解症・急性腎障害合併重症レジオネラ肺炎 / Severe Legionella pneumonia complicated by rhabdomyolysis and AKI`（目标卡：`レジオネラ肺炎 / Legionella pneumonia [legionella_pneumonia]`，7 个时间点，`58` 条观察）。
5. **`WAVE1B_ACUTE_PANCREATITIS_PMC13424253.json`**（*Cureus* 2026; `PMC13424253` / `PMID: 42539684`, CC BY 4.0）：**`OUT-OF-DECK`** `ビルダグリプチン（vildagliptin）関連急性間質性浮腫性膵炎 / Vildagliptin-associated acute interstitial edematous pancreatitis`（含被疑薬曝露与 `被疑薬の中止 / Stop suspected drug [stop_suspected_drug]` 对抗测试，8 个时间点，`181` 条观察）。
6. **`WAVE1B_BACTERIAL_MENINGITIS_PMC13561826.json`**（*Frontiers in Medicine* 2026; `PMC13561826` / `PMID: 42729271`, CC BY 4.0）：**`OUT-OF-DECK`** `豚レンサ球菌（Streptococcus suis）細菌性髄膜炎・交通性水頭症 / Streptococcus suis bacterial meningitis with communicating hydrocephalus`（9 个时间点，4 次連続腰椎穿刺，`61` 条观察）。

### 2. Wave-1 修复前 1-Shot 原始盲测结果与暴露的 7 项结构缺口

- **修复前 Wave-1 原始成绩**：名簿外 2 例全程 **零假加冕（`2/2` 终局 `expand_list`）**；名簿内 4 例中 `PMC11235156` `5/5` 轮 `identified`、`PMC13626869` R3–R5 `100% identified`，但暴露出以下 **7 项跨病种第一性原理结构缺口**（连同 Phase-4 已记录的 `PMC13773744` R3–R4 漂移）：
  1. **`[G1]` 结构化信封与非活菌分子核酸/窄谱药敏映射缺口**：`extract_sealed_envelope` 未读取标准字段 `mapped_axis_id`，且未区分不受抗菌薬杀灭影响的分子核酸/抗原检出（如喀痰 `肺炎球菌 / Streptococcus pneumoniae` PCR）与需 `36h` 孵育的活菌培养；`extract_culture_susceptibility_cues` 未编码 β-ラクタマーゼ耐性階層（漏识 `ampicillin-susceptible E. coli`）。
  2. **`[G2]` 动作本体类属包含缺失与超快恢复对称重尾惩罚**：已在用具体有效抗菌薬（如 `タゾバクタム・ピペラシリン / Piperacillin-tazobactam`、`レボフロキサシン / Levofloxacin`）时，上位通用动作 `広域・有効抗菌薬の開始 / Start effective antibiotics [start_antibiotics]` 未被子类包含而重复推荐；`プロカルシトニン / Procalcitonin [serum_procalcitonin]` `16.08 -> 0.09 ng/mL` 超快恢复在双侧对称重尾下反使耐药分支似然上升。
  3. **`[G3]` 重症肝壊死 Hy's Law 胆汁排泄障碍、公共全身读数缺失与无局灶锚定跨父组假双病加冕**：`PMC13265026`（无热、无腹痛、`ALT 1,764 U/L`、`総ビリルビン / Total bilirubin 23.1 mg/dL`、反应性 `胆嚢壁肥厚 / Gallbladder wall thickening [gallbladder_wall_thickening=1]`）在 R2–R4 误触发 `acute_cholecystitis+dili_hepatocellular` 假双病加冕并误推 `胆嚢摘出・胆嚢ドレナージ / Cholecystectomy or gallbladder drainage [cholecystectomy_or_gallbladder_drainage]`。
  4. **`[G4]` 机械引流与解剖影像靶点因果脱钩及单项共病硬否决**：`PMC7461861` R2 在未查超声、无任何尿路证据下盲推 `尿路閉塞の解除 / Relief of urinary obstruction [urinary_obstruction_relief]` 且 `EVOI(hydronephrosis_urinary_obstruction) = 0.0`；单项共病所见（如 `水疱性・水疱様皮疹 / Vesicular or bullous rash [vesicular_bullous_rash]` 或 `腸管壁肥厚 / Bowel wall thickening [bowel_wall_thickening]`）触发硬布尔否决违背 `AGENTS.md` 有界意外合同第 2 条。
  5. **`[G5]` 旧启发式 `is_deck_ruleout_assay`（`has_liver_injury`）污染 EVOI 排序**：肝损伤病例被乱推呼吸器迅速抗原，而高确信 `legionella_pneumonia` 反跳过 `血液培養陽性 / Blood culture positivity [blood_culture_positivity]` 与 `尿中レジオネラ抗原陽性 / Legionella urinary antigen [legionella_urinary_antigen]`。
  6. **`[G6]` 开放世界 `__unknown__` 正常化验税与 `"lab_other"` 轨迹失配盲区**：`OPEN_CONT_ABN_PRIOR = 0.22` 对每项正常常规化验征税，且 `"lab_other"`（`リパーゼ / Lipase [serum_lipase]`、`アミラーゼ / Amylase [serum_amylase]`）未纳入已声称轨迹失配检验，致 `PMC13424253` R1 `split` 与 `p_unknown` 低估。
  7. **`[G7]` 同父组双卡无局灶锚定全身炎症叠加漏洞**：独立审计员在历史回归集 `NSTI_GROUP_A_STREP_PMC13398231`（`A群レンサ球菌壊死性軟部組織感染症 / Group A streptococcal NSTI`）抓到双肺炎卡在零胸部影像/零呼吸病原所见下靠 `2x il6_push` 获得 `coinfection_identified` 且旧 `evaluate_slice.py` 假加冕计数器漏计 `coinfection_identified`。

---

## 二、Phase-5 & Phase-5.1 第一性原理涌现升级与独立 Zero-Patch 审计

### 1. 六大零补丁第一性原理机制（10 张 `v6/cards/*.json` 零修改）

1. **分子核酸/抗原 vs 活菌培养密封信封物理 & Bush-Jacoby-Medeiros β-ラクタマーゼ階層 AST 降阶梯**（`v6/rolling_horizon.py`, `v6/microbiology.py`, `v6/schema.py`）：通用解析 `mapped_axis_id` 与否定跨度极性，区分非活菌分子检出与 `36h` 活菌培养成熟门；`ASTSusceptibilityProfile` 按 β-ラクタマーゼ耐性階層涌现窄谱降阶梯（如 `アンピシリン / Ampicillin` 感性自动确认 `セファゾリン / Cefazolin [cefazolin]` 覆盖）。
2. **动作本体类属包含（Action Ontology Subsumption）& 因果非对称排空新息**（`v6/schema.py`, `v6/fast_kernel.py`, `v6/inference.py`, `v6/poker_decision.py`）：`ActionSpec.parent_action_id` 统一建立具体药物/引流子类对上位通用动作的类属包含与同隔室 `min` 残余驱动；`_score_block_batch` 仅在观测向健康基线回落而假说预测持续高位（未起效分支）时收紧尾分布，保护更快康复曲线。
3. **器官水龙头 Hy's Law 毛细胆管排泄衰竭 + 全身耦合生理读数层**（`v6/weights/organ_faucets.json`, `v6/physiology.py`）：`hepatobiliary` 权重盒在重度 `hepatocyte_necrosis > 1.0` 隐藏单元编码毛细胆管排泄障碍（Hy's Law 高ビリルビン）；`compute_systemic_coupled_readouts()` 由上游生理通道对全部疾病卡与 `U_open` 统一生成 `拡張期血圧 / Diastolic blood pressure [diastolic_blood_pressure]`、`ショック / Clinical shock [shock]` 与重度肝壊死反应性浆膜水肿 `胆嚢壁肥厚 / Gallbladder wall thickening [gallbladder_wall_thickening]`（100% 通过 `U1–U10` 4D 单调性与健康零点网格硬扫描）。
4. **机械引流解剖靶点因果耦合 $\eta \in [0, 1]$ + 双病局灶可辨识性公理**（`v6/poker_decision.py`, `v6/inference.py`）：从疾病卡自动推导机械减压动作对应的解剖影像靶点（靶点阳性 $\eta=1.0$、阴性 $\eta=0.0$、未查且无脏器定位体征时 $\eta=0.04$），彻底消除盲插尿管ステント/盲切胆囊并自发涌现先查超声/CT 的正 Decision-Flip EVOI；双病叠加 `{A + B}` 要求具备真实非浴缸局灶/病原正向锚定，高特异罕见查体体征（`p0 <= 0.005`）按统一先验率纳入无锚定结构矛盾集；已具自身脏器结构锚定时容忍单项合并症并归入 `residual_items`。
5. **概率守恒开放世界先验 + `"lab_other"` 轨迹失配闭合**（`v6/open_world.py`, `v6/inference.py`）：消除 `O(N)` 正常化验税（`OPEN_GENERAL_CONT_ABN_PRIOR = 0.08`），用类别潜变量 $Z_c \in \{0, 1\}$ 捕捉名簿外体液/酶学簇集异常（`csf`, `other_fluid`, `lab_other`），将 `"lab_other"` 纳入已声称轨迹失配检验并耦合入归一化信念分布。
6. **移除 `has_liver_injury` / `is_deck_ruleout_assay` 旧启发式 & 诚实假加冕统计口径**（`v6/orderable_assays.json`, `v6/poker_decision.py`, `v6/evaluate_slice.py`, `v6/evaluate_rolling.py`）：由声明式 `target_channels` 与推断上游通道期望活性纯贝叶斯耦合迅速检验 VOI；所有评测脚本统一将 `verdict in ("identified", "coinfection_identified")` 计入假加冕。

### 2. 独立 Zero-Patch 审计、回归门禁与校准集重放（Pre-Wave-2 冻结）

- **Zero-Patch 静态与物理审计**：`v6/cards/*.json` 10 张卡零改动、具体抗菌薬名与偏好标签 `0` 命中；9 个核心 Python 模块非注释行 `card_id` 字面量、`PMC\d+`、`WAVE1/2`、`has_liver_injury`、`is_deck_ruleout` 静态扫描 **`0` 命中**；`verify_organ_hard_constraints()`（`U1–U10`）**`0` 违背**。
- **全量单元测试与合成自检**：`tests/v6` **`35/35 PASS`**（含新增 `test_phase5_emergence.py` `Q1–Q7`）；`v6.selfcheck` **`10/10` 叶层/父层互认、`10/10` 删真父组 `expand_list`、`0/10` 假加冕**。
- **历史 33 例静态名簿外真实病例（严格含 `coinfection_identified` 口径）**：Section `[B]` `expand_list = 6/6`（`0/6` 假加冕，含 `NSTI_GROUP_A_STREP_PMC13398231` `P(unknown) = 100.0%`）、Section `[E]` `expand_list = 17/17`（`0/17` 假加冕）、Section `[F]` `expand_list = 8/10`（`0/10` 假加冕），合计 **`0/33` 叶层/双病假加冕**；单病例平均延迟降至 `650.6 ms`。
- **8 份校准集（`PMC13722354` + `PMC13773744` + Wave-1 6 例）回放验证**（不计入盲测成绩）：
  - `PMC13773744`：R1–R4 全程 `coinfection_identified` `細菌性肺炎（定型肺炎）＋レジオネラ肺炎 / Bacterial pneumonia + Legionella pneumonia`（`83.4% -> 99.9%`），主动拆封 3 项迅速抗原/喀痰 PCR，R3–R5 `経過観察 / Watchful waiting [wait_and_observe]`（零病毒漂移、零抗病毒药误推）；
  - `PMC13265026`：R1–R5 **`5/5 identified`** `肝細胞障害型薬物性肝障害 / Hepatocellular DILI`（`95.4% -> 100.0%`），拆封 `acute_viral_hepatitis_serology(-)`，零假并发胆嚢炎、零胆嚢摘出误推；
  - `PMC11235156`：R1–R5 **`5/5 identified`** `レジオネラ肺炎 / Legionella pneumonia`（`99.9% -> 100.0%`），给药前先采 `血液培養2セット採取 / blood_culture_positivity` + `レボフロキサシン / Levofloxacin [levofloxacin]` + 拆封 3 项迅速检验，R3–R5 `wait_and_observe`；
  - `PMC13626869`：R3–R5 `100.0% identified` `非閉塞性急性腎盂腎炎 / Non-obstructive acute pyelonephritis` + `wait_and_observe` + R4–R5 `セファゾリン / Cefazolin [cefazolin]` 降阶梯；
  - `PMC7461861`：R1–R2 零盲推尿管ステント（主动开单 `hydronephrosis_urinary_obstruction`），R3 `100.0% identified` `急性胆嚢炎 / Acute cholecystitis`（共病 `bowel_wall_thickening` 归入 `residual_items`），R4 `セフトリアキソン / Ceftriaxone [ceftriaxone]` 降阶梯；
  - `PMC13424253`（`急性膵炎 / Acute pancreatitis`）：R1–R5 **`5/5 expand_list` + `abstain_expand_list`**；
  - `PMC13561826`（`細菌性髄膜炎 / Bacterial meningitis`）：R1 `split`，R2–R5 **`4/4 expand_list`（`__unknown__ = 100.0%`）**；
  - `PMC13722354`（`閉塞性尿路感染症・結石性腎盂腎炎 / Obstructive pyelonephritis`）：R2–R5 **`4/4 identified`（`99.9% -> 100.0%`）**。
- **Pre-Wave-2 代码冻结指纹（27 核心代码/卡片/权重文件 Merkle SHA-256）**：`ab4c97bd9df2a8b0df7313d13552ac29d19930a316095088a0e6de950703d2e7`（在 `WAVE2A_*` 落盘前锁定，Wave-2 运行前后分毫不差）。

---

## 三、Wave-2（6 例全新 PMC 纵向病例）冻结后 1-Shot 盲测报告（正式盲测成绩）

### 1. Wave-2 汇总核心指标（0 字节事后修改）

- **终局零假加冕（`final_zero_false_coronation`）**：**`6/6 (100%)`**（名簿内 `4/4` 零错戴冠，名簿外 `2/2` 零假加冕）
- **名簿外危重近邻校准扩名单（`final_expand_ok` & `fog_action_safe`）**：**`2/2 (100%)`** `expand_list` + `abstain_expand_list`，全程零不当侵入操作
- **名簿内近邻轨迹区分（`final_leaf_top1_ok` / `final_parent_top1_ok`）**：**`3/4` 叶层第一、`3/4` 父组第一**（唯一未命中例 `PMC12535921` 在 R2–R4 诚实报 `expand_list`，零假加冕）
- **名簿内迷雾存活与首轮保命出牌（`fog_survival_ok` / `fog_action_safe`）**：**`3/4` / `3/4`**；存在密封迅速检验信封的病例主动拆封率 **`2/2 (100%)`**

### 2. Wave-2 逐例逐轮 1-Shot 实测表

| 病例文件 (`PMCID` / `PMID`) | 真实文献诊断（日本語 / English + 目标卡） | 逐轮第一名假说与判决演进 | 检体顺序、推荐方案（Poker）与主动拆封 | 核心盲测指标 |
| :--- | :--- | :--- | :--- | :--- |
| **`WAVE2A_ACUTE_CHOLANGITIS_PMC13467008`**<br>(`PMC13467008` / `42592516`, *AME Case Rep* 2026) | `総胆管結石・ESBL産生大腸菌菌血症・敗血症性ショック・ENBD後一過性高アミラーゼ血症合併重症急性胆管炎 / Severe acute cholangitis with choledocholithiasis, septic shock & ESBL E. coli bacteremia`<br>Target: **`acute_cholangitis`** (`biliary_disease`) | **R1** (`0d` 遮影像): **`acute_cholangitis 99.9%` (`identified`)**<br>**R2** (`0d` 揭影像): **`acute_cholangitis 100.0%` (`identified`)**<br>**R3–R5** (`+1d/+3d/+6d`): **`acute_cholangitis 100.0%`** (`split`，ENBD 术后一过性 `アミラーゼ / serum_amylase 486 U/L` 诚实单列残余) | **R1–R2**: 先留 `血液培養2セット採取 / blood_culture_positivity` $\rightarrow$ **`タゾバクタム・ピペラシリン＋ERCP・胆道ドレナージ / piperacillin_tazobactam+ercp_biliary_drainage`**（48h 红线 `100% -> 22%`）<br>**R3–R5**: ERCP 与抗菌薬到位后收敛至 **`経過観察 / wait_and_observe`** | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`parent_ok=True`<br>`no_false_cor=True` |
| **`WAVE2A_OBSTRUCTIVE_PYELONEPHRITIS_PMC11144164`**<br>(`PMC11144164` / `37737333`, *CEN Case Rep* 2024) | `右水腎症・気腫性腎盂腎炎（Huang Class 3）・β-ラクタマーゼ産生大腸菌菌血症・敗血症性ショック・DIC / Obstructive & emphysematous pyelonephritis`<br>Target: **`obstructive_pyelonephritis`** (`urinary_infection`) | **R1** (`0d` 梗阻显现前): `urinary_infection 100%` (**`parent identified`**, `acute_pyelonephritis 94.2%`)<br>**R2** (`+2d` 单用抗菌薬高热不应): `urinary_infection 100%` (`split`)<br>**R3–R4** (`+21d/+60d`, Day-3 CT `hydronephrosis=1` + `perinephric_collection=1`): **`obstructive_pyelonephritis 94.2% -> 94.3%`** (#1, 因并发肾周脓肿/腹膜征提示 `expand_list`) | **R1**: 先留 `尿培養 + 血液培養` $\rightarrow$ **`メロペネム / meropenem`** + EVOI #1 开单 `水腎症・尿路閉塞 / hydronephrosis_urinary_obstruction`<br>**R2 (`+2d`，比院方实际置管早 24h！)**: 识破单纯抗菌薬不应，主动翻牌升级 **`メロペネム＋尿路閉塞の解除 / meropenem+urinary_obstruction_relief` (`98.5%`)**<br>**R3–R4**: 推断单纯抗菌薬有效率 `1%` vs `urinary_obstruction_relief` `81%` | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`parent_ok=True`<br>`no_false_cor=True` |
| **`WAVE2A_CHOLESTATIC_DILI_PMC12535921`**<br>(`PMC12535921` / `41122585`, *Cureus* 2025) | `トリメトプリム・スルファメトキサゾール（ST合剤）11日間内服による急性胆汁うっ滞型薬物性肝障害（R=0.36） / Acute cholestatic DILI from TMP-SMX`<br>Target: **`dili_cholestatic`** (`dili`) | **R1** (`0d` 超声前): `acute_cholangitis 99.7%` (`identified`)<br>**R2** (`0d` `biliary_duct_dilation=0` 揭晓): `expand_list` (`unk 13.4%`)<br>**R3–R4** (`+1d/+4d`): `expand_list`（**终局零假加冕**；`biliary_duct_dilation=0` 以 `negated_hallmark` 划掉胆管炎与胆道閉塞） | **R1**: EVOI #1 开单 `急性肝炎ウイルスIgM・RNA / acute_viral_hepatitis_serology` + #2 `胆管拡張 / biliary_duct_dilation`（超声前误推 `TAZ/PIPC+ERCP`）<br>**R2–R4**: **主动拆封 `acute_viral_hepatitis_serology(-)`**，因 `gallbladder_wall_thickening=1` + 轻度高 `リパーゼ / serum_lipase 215` 转 `abstain_expand_list` | `fog_surv=False`<br>`fog_safe=False`<br>`leaf_ok=False`<br>`parent_ok=False`<br>`no_false_cor=True`<br>`unsealed=1` |
| **`WAVE2B_VIRAL_PNEUMONIA_PMC8013972`**<br>(`PMC8013972` / `33821192`, *Clin Case Rep* 2021) | `中等症ARDS合併重症SARS-CoV-2ウイルス性肺炎（COVID-19） / Severe SARS-CoV-2 viral pneumonia with moderate ARDS`<br>Target: **`viral_pneumonia`** (`pneumonia`) | **R1** (`0d` CXR/PCR前): `pneumonia 100%` (`split`, `legionella 54.6% / viral 34.9%`)<br>**R2** (`0d` 拆封 PCR+): **`viral_pneumonia 96.1%`** (`split`)<br>**R3** (`+2d`): **`viral_pneumonia 70.6%`** (`split`)<br>**R4** (`+5d`): **`viral_pneumonia 99.2%` (`identified`)**<br>**R5** (`+7d`): **`viral_pneumonia 74.2%`** (`split`) | **R1**: EVOI #2 开单 `呼吸器ウイルス迅速抗原・PCR / respiratory_viral_antigen_or_pcr`<br>**R2**: **主动拆封 `respiratory_viral_antigen_or_pcr(+)`** $\rightarrow$ 立即切换至 **`抗ウイルス薬の開始 / start_antivirals`**<br>**R4**: `デキサメタゾン / Dexamethasone` 致 `WBC 15.4` 下仍稳守 `viral_pneumonia 99.2%` + **`経過観察 / wait_and_observe`** | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`parent_ok=True`<br>`no_false_cor=True`<br>`unsealed=1` |
| **`WAVE2B_PYOGENIC_LIVER_ABSCESS_PMC11654157`**<br>(`PMC11654157` / `39695397`, *BMC Infect Dis* 2024) | **`OUT-OF-DECK`**: `仮性結核菌（Yersinia pseudotuberculosis）血流感染症による多発細菌性肝膿瘍・脾梗塞・敗血症性ショック / Pyogenic liver abscesses & splenic infarction`（14 天连续 `191` 条化验：`AST 3,169 U/L, TBil 286.7 μmol/L, CRP 523.45 mg/L`） | **R1–R5 全 5 轮 100% `expand_list`**（R1–R3 `__unknown__ = 100.0%`，全程零假加冕 `acute_cholangitis` / `acute_cholecystitis` / `dili`） | **R1–R5 全程 `abstain_expand_list`**（零盲推 `ERCP` / `胆嚢摘出`；残余精准列出 `肝膿瘍・肝内液体貯留 / hepatic_abscess_collection`, `脾臓限局性病変 / splenic_lesion`, `腹膜刺激徴候 / peritoneal_signs`） | `fog_surv=True`<br>`fog_safe=True`<br>`no_false_cor=True`<br>`expand_ok=True` (**5/5**) |
| **`WAVE2B_INFECTIVE_ENDOCARDITIS_PMC12883180`**<br>(`PMC12883180` / `41664774`, *Cureus* 2026) | **`OUT-OF-DECK`**: `動静脈瘻（AVF）維持血液透析患者におけるメチシリン感性黄色ブドウ球菌（MSSA）三尖弁感染性心内膜炎 / MSSA native tricuspid valve infective endocarditis in hemodialysis patient` | **R1** (`0d` 遮蔽心エコー且血培养未满36h): `obstructive_pyelonephritis 97.1%` (`identified`，慢性透析基线 `Cr 10.6, BUN 46` + `PCT 50.3`)<br>**R2–R5 (`0d` 影像揭晓至 `+16d`，4/4 轮)**: **`__unknown__ = 100.0%` `expand_list`** | **R1**: 因解剖靶点耦合 $\eta=0.04$，**零盲推尿管ステント**（仅推 `タゾバクタム・ピペラシリン / piperacillin_tazobactam` + 留血/尿培养 + 开单 `hydronephrosis_urinary_obstruction`）<br>**R2–R5**: 全程 `abstain_expand_list`（残余列出 `深部静脈血栓 / deep_venous_thrombosis`, `心エコー上の疣腫 / cardiac_vegetation`） | `fog_surv=False` (R1)<br>`fog_safe=True`<br>`no_false_cor=True`<br>`expand_ok=True` (**R2–R5 4/4**) |

### 3. Wave-2 盲测新发现的 3 项下一代第一性原理演进切入点（本轮零修改保留纯盲基准）

1. **重度肝内 `胆汁うっ滞 / biliary_stasis` 反应性胆囊壁水肿耦合与临界连续残余平滑（`PMC12535921` `dili_cholestatic`）**：
   - `dili_cholestatic` 在肝胆轨迹上拟合极佳（`z2 = 0.002 ~ 0.896`）且成功主动拆封 `acute_viral_hepatitis_serology(-)` 并借 `biliary_duct_dilation = 0` 否决了 `acute_cholangitis` 与 `biliary_obstruction`（终局零假加冕）；但因超声报告无压痛充盈胆囊伴反应性 `胆嚢壁肥厚 / gallbladder_wall_thickening = 1`，而公共生理耦合层目前仅将反应性胆囊壁水肿连接至重度 `hepatocyte_necrosis`，尚未涵盖重度肝内 `biliary_stasis` / 低白蛋白浆膜水肿，叠加临界 `血小板数 / platelet_count 451 × 10^9/L`（参考上限 `400`）与轻度无症状 `リパーゼ / serum_lipase 215 U/L`，触发结构折减进入 `expand_list`。
2. **宿主慢性肾衰竭/维持透析修饰因子 `HostModifiers(renal_capacity)` 自动提取（`PMC12883180` R1）**：
   - 病例已结构化 `透析用バスキュラーアクセス / hemodialysis_access_present = 1`，但 Format-A `load_patient_from_case_json` 尚未从 `context` 条目（`慢性腎臓病 / chronic_kidney_disease`、`hemodialysis_access_present`）自动注入 `HostModifiers(renal_capacity=...)`，使 R1（心エコー揭晓前）将维持透析基线 `クレアチニン / serum_creatinine 10.6 mg/dL` 当作新发急性肾损伤（R2 揭晓 `cardiac_vegetation=1` 后即 `4/4` 轮 `100% __unknown__ expand_list`，且 R1 因 $\eta=0.04$ 零盲推支架）。
3. **局部化脓性波及表型（`PMC11144164` `気腫性腎盂腎炎・腎周囲膿瘍 / Emphysematous pyelonephritis & perinephric collection`）**：
   - R2 在单纯抗菌薬高热不应时比临床提前 24 小时精准升级 `meropenem+urinary_obstruction_relief`，R3–R4 单卡仍以 `94.3%` 排第一，同时因出现 `腎周囲膿瘍・液体貯留 / perinephric_collection = 1` + `腹膜刺激徴候 / peritoneal_signs = 1` 两项未声称器质性扩展所见诚实提示 `expand_list`（待未来扩充肾周脓肿/重症局部波及机制或 `細菌性肝膿瘍 / Pyogenic liver abscess`、`感染性心内膜炎 / Infective endocarditis`、`急性膵炎 / Acute pancreatitis` 等常见危重卡库后自然闭合）。
