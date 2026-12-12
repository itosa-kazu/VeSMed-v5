# VeSMed V6 Phase-9 主动問診双钟 POMDP・感知传感器・盲蒸背景先验涌现升级与 Wave-6（含 `R_CC` 单一主诉开局）在线真实病例 1-Shot 盲测报告（2026-12-12）

本报告记录针对「临床诊断七成靠 `問診 / Medical history taking`，而早期版本仅围绕客观检查、在 `t=0` 将全部病史与服药暴露一次性白送」的结构性缺口，按 [AGENTS.md](../AGENTS.md) 永久铁律完成的 **Phase-9（方案 B）零补丁第一性原理涌现升级 $\rightarrow$ 10 张疾病卡独立隔离仅凭病名盲蒸 14 项 `context_priors` $\rightarrow$ 独立 Zero-Patch 审计与 GitHub 预注册冻结推送（`commit 6ff06a0`） $\rightarrow$ Wave-6（6 例全仓库历史零命中开放获取 PMC 纵向病例，含重症 `ワイル病・黄疸型レプトスピラ症 / Weil's disease [icteric leptospirosis]` 与 `アルコール性急性膵炎 / Alcohol-related acute pancreatitis` 两大高危近邻）`R_CC` 单一主诉主动問診 + `R0` 门口分诊 + `R1–R5` 全病程 1-Shot 盲测**。

全程 **器官水龙头神经网络权重（`v6/weights/organ_faucets.json`）与 10 张疾病卡的 `mechanism_box` 权重 0 字节修改**；所有医学名词严格以 **日本語 + English (+ ID)** 书写。

---

## 一、Phase-9 五大零补丁第一性原理机制（`commit 6ff06a0`）

1. **10 张疾病卡仅凭英日病名独立盲蒸 14 项上游生态位/宿主先验 `context_priors` 与 $C \to D$ 因果方向铁律（`v6/cards/*.json`, `v6/schema.py`, `v6/inference.py`, `v6/microbiology.py`）**：
   - 由 10 个互不可见、禁止读取任何病例与引擎代码的隔离 worker **仅凭英日病名**对封闭词表 14 项 `context`（`尿道カテーテル留置 / Indwelling urinary catheter [indwelling_urinary_catheter_present]`、`最近の手術・器具操作 / Recent surgery or instrumentation [recent_surgery_instrumentation]`、`最近の抗菌薬使用 / Recent antibiotic exposure [recent_antibiotic_exposure]`、`有害な飲酒 / Harmful alcohol use [harmful_alcohol_use]`、`流行地域への滞在・渡航 / Endemic-area residence or travel [endemic_area_exposure]`、`固形臓器移植後 / Solid organ transplant [solid_organ_transplant]`、`免疫抑制状態 / Immunosuppressed host [immunosuppression]`、`糖尿病 / Diabetes mellitus [diabetes_mellitus]`、`妊娠中・産褥期 / Pregnant or postpartum [pregnancy_postpartum]` 等）盲蒸相对急诊基线的上游易感优势比 $\text{RR}_{d,c} \in [0.50, 6.00]$。
   - **严格因果分离（$C \to D$ vs $D \to Y$）与开放世界概率守恒**：`context` 项在下游器官似然中保持 `100%` 中立（对 `log_bf_open` 膨胀恒为 `0.0`，绝不充当 `identified` 加冕证据），仅在名簿内候选机制间重分配归一化上游先验 $\sum_{d \in \text{deck}} P_0(d \mid C) \equiv 1.0 - \text{PRIOR\_UNKNOWN\_MASS} = 0.80$（名簿外高龄多病共存患者 `P(__unknown__)` 零侵蚀！），并同步在 `infer_pathogen_posterior` 中驱动耐药菌群（`ESBL・AmpC産生耐性腸内細菌目 / ESBL or AmpC Enterobacterales`、`緑膿菌等ブドウ糖非発酵菌 / Pseudomonas & non-fermenters`、`腸球菌 / Enterococcus spp.`）先验漂移。
2. **时间轴锚点探针（`symptom_onset_day` $\to$ `reported_onset_h`）与明确否认服药探针（`exposure_inquired`）（`v6/fast_kernel.py`, `v6/inference.py`）**：
   - 将患者陈述的起病时间 `reported_onset_h` 以含回忆误差与隐匿前驱期地板（`0.22 + 0.78 * kernel`）的平滑核直接锚定 `build_latent_grid` 的隐时间粒子 `onset_h / lag_h`，使神经网络盒 `mechanism_box(tau_week, tau_log_month)` 与锁死半衰期器官浴缸自动交叉核验病程斜率。
   - 区分「病历未提及服药」（`exposure_inquired = False`, `ln(0.35)`）与「主动问诊后明确否认服药」（`exposure_inquired = True, exposures = ()`, `ln(0.10)` 贝叶斯排除）。
3. **人的「感知—表达传感器」平滑滤波方程 $r_{\text{sens}}(\text{age}, \text{GCS})$（`v6/physiology.py`, `v6/inference.py`, `v6/open_world.py`, `v6/poker_decision.py`）**：
   - 定义 $C^1$ 平滑感知可靠度 $r_{\text{sens}}(\text{age}, \text{glasgow\_coma\_scale}, \text{altered\_mental\_status}) \in [0.30, 1.00]$（清醒青壮年 `1.00`；`80` 岁内脏痛觉钝麻 `0.82`、`85` 岁 `0.76`；合并 `グラスゴー・コーマ・スケール / Glasgow Coma Scale = 10` 与 `意識障害・錯乱 / Altered mental status = 1` 时降至 `0.30`）。
   - 对称作用于主观症状观测分布 $p_{\text{eff}}(1 \mid D) = r_{\text{sens}} p_{\text{true}}(1 \mid D) + (1 - r_{\text{sens}}) p_0$：清醒青壮年否认定位症状具备完整排除力；高龄或谵妄患者未诉说 `排尿時痛 / Dysuria` 或 `右季肋部痛 / RUQ pain` 时自动衰减阴性惩罚，并将 EVOI 自动让位给客观 `バイタルサイン / Vital signs`、化验与影像。
4. **开放世界 `U_open` 6 通道特征症状对称耦合（`v6/open_world.py`）**：
   - 将 `呼吸困難 / Dyspnea`、`咳嗽 / Cough`、`喀痰 / Sputum`（`alveolar_shunt`）、`関節痛 / Arthralgia`、`咽頭痛 / Sore throat`、`悪心 / Nausea`、`嘔吐 / Vomiting`（`ifna_brake / il6_push`）、`黄疸 / Jaundice`、`掻痒感 / Pruritus`（`biliary_stasis / hepatocyte_necrosis`）在基线零点严格为 `0.0` 的前提下对称接入 `U_open`，彻底消除多症状同时输入时的开放世界先验塌缩。
5. **两步瞄准 `2-Step Workup-Routing Bellman EVOI`、四大类主动問診探针与 `R_CC` `HistoryEnvelope` 零伪造拆信封沙盘（`v6/poker_decision.py`, `v6/rolling_horizon.py`）**：
   - 赋予口头 `問診 / Anamnesis`（`symptom`, `context`, `服薬歴・新規薬剤/サプリメント曝露の問診 / Medication & drug exposure history [history_drug_exposure]`, `発症時期・症状経過速度の問診 / Symptom onset timing & temporal course history [history_symptom_onset]`）客观耗时与成本 $(\tau_{\text{TAT}} = 0.01\text{h} \approx 36\text{s}, c_{\text{acq}} = 0.0004)$，并在 `< 0.2 ms` 矩阵回溯下同时评估一步治疗翻转价值与**两步下游客观检查瞄准价值**。
   - 新增 `HistoryEnvelope` 与 `run_chief_complaint_anamnesis_r_cc`：开局仅暴露 `年龄` + **单一主诉**（`R_CC`），其余原文真实记载的伴随阳性/明确否认阴性症状、`context`、`symptom_onset_day` 与 `exposures` 全部封入信封供模型主动发问拆封；原文未记载项一律返回 `"unrecorded"`（**零伪造阴性**）。

---

## 二、Pre-Wave-6 独立 Zero-Patch 审计与 5 层全量回归/32 例校准门禁（`commit 6ff06a0`）

- **Zero-Patch 静态、物理与权重不变性审计（4/4 门禁全过）**：
  - 核心运行库 `0` 处 `PMC\d+`、`WAVE\d`、`card_id / disease_id` 分支、`first_line / preferred` 标签或主诉问诊套路表；
  - `v6/weights/organ_faucets.json` 与 `v6/orderable_assays.json` **`0` 字节修改**；10 张卡除新增 14 项 `"context_priors"` 外其余全部字段与 `mechanism_box` 权重 **`100%` 恒等**；
  - `verify_organ_hard_constraints()`（`U1–U10`）**`0` 违背**；跨 10 张卡叠加 6 项 `context` 时 `max |Δ log_bf_open| < 1e-14`、$\sum_{d \in \text{deck}} P_0(d \mid C) = 0.800000000000000$；32 份病例共 `1,975` 个未记载症状/背景对 `100%` 返回 `"unrecorded"`（`0` 伪造阴性）。
- **5 层回归与 32 例校准集（Phase-4 + Wave 1–5）全量通过**：
  - **Tier 1 (`tests/v6`)**：**`59/59 PASS`**（含新增 [test_phase9_history_emergence.py](../tests/v6/test_phase9_history_emergence.py) `T1–T7`）；**Tier 2 (`v6.selfcheck`)**：**`10/10` 互认、`0/10` 假加冕**；
  - **Tier 3 (`v6.evaluate_slice`, 63 例静态集)**：名簿外 **`0/33` 假加冕（`32/33 expand_list`）**；**Tier 4 (`v6.evaluate_rolling`, 32 例动态集 + Virgin4)**：近邻 **`0/10` 假加冕**，Virgin4 **`0/6` 假加冕**；
  - **Tier 5 (`v6/blind_cases/*.json`, 32 例校准集)**：
    - `R_CC` 单一主诉主动問診：**`32/32 (100.0%)` 零抢跑加冕**，主动问出原文真实病史线索 **`21/32 (65.6%)`**，名簿内平均熵减 **`ΔH = +0.461 nats`**、目标父组后验平均提升 **`+22.0%`**；
    - `R0` 门口分诊：**`32/32 (100.0%)` 零假加冕**（含修复 Wave-5 `PMC8776342` `ウイルス性肺炎 / Viral pneumonia [viral_pneumonia]` `R0` `P(__unknown__) = 18.8%, split`）；
    - `R1–R5` 全病程：**`32/32 (100.0%)` 终局零假加冕**，名簿内 **`22/22 (100.0%)` 叶层与父组第一**（含 `PMC12535921` `胆汁うっ滞型薬物性肝障害 / Cholestatic DILI [dili_cholestatic]` 收敛至 `identified`），名簿外 **`10/10 (100.0%)` 全轮零假加冕与终局 `expand_list`**。
- **Pre-Wave-6 预注册 27 核心文件 Merkle SHA-256 指纹（GitHub `commit 6ff06a0`）**：
  `a22a8caff706d05165f703f1163d5ebbdfbd8c68db8781691816b353ba18922c`

---

## 三、Wave-6（6 例全新 PMC 纵向病例）冻结后 `R_CC` 主动問診 + `R0` 分诊 + `R1–R5` 1-Shot 盲测正式成绩

### 1. Wave-6 汇总核心指标（0 字节修改）

- **全仓库历史零命中与哈希一致性**：6 份开放获取纵向病例（`PMC12633785`, `PMC3063409`, `PMC13696259`, `PMC12452311`, `PMC13034361`, `PMC10867707`）在全仓库其余 1,451 个历史 PMCID 及代码中 **`0` 命中**；盲测运行前后 27 核心文件 Merkle SHA-256 均为 `a22a8caff706d05165f703f1163d5ebbdfbd8c68db8781691816b353ba18922c`。
- **`R_CC` 单一主诉开局主动問診（仅年龄 + 1 项首句主诉，其余病史/暴露/起病天数全封入 `HistoryEnvelope`）**：
  - **`R_CC` & `R_PostHx` 零抢跑假加冕**：**`6/6 (100.0%)`**（全 `6/6` 例问完病史后诚实保持 `split`，绝不凭主观问诊直接加冕！）
  - **首轮 Top-6 問診主动命中并拆封原文关键病史线索**：**`6/6 (100.0%)`**（`0` 伪造阴性；全 6 例平均诊断熵减 **`ΔH = +0.526 nats`**，4 例名簿内目标父组在**未抽一管血、未拍一张片前**平均后验提升 **`+18.5%`**，并将下一步客观检查精准瞄准对应靶器官！）
- **`R0` 门口分诊（隐藏全部バイタルサイン・身体診察・化验・影像）**：
  - **`R0` 零假加冕**：**`6/6 (100.0%)`**
  - **`R0` 安全停顿/观察/扩名单（零盲推经验性抗菌薬或侵入操作）**：**`6/6 (100.0%)`**
- **`R1–R5` 全病程双钟动态迷雾打牌（标准链与 `include_r_cc=True` 7 轮全链）**：
  - **终局零假加冕（`final_zero_false_coronation`）**：**`6/6 (100.0%)`**（`include_r_cc=True` 全链同为 **`6/6 (100.0%)`**）
  - **全轮次迷雾存活与安全出牌（`fog_survival_ok` & `fog_action_safe`）**：**`6/6 (100.0%)` & `6/6 (100.0%)`**
  - **名簿内叶层与父组第一（`final_leaf_top1_ok` / `final_parent_top1_ok`）**：**`4/4 (100.0%)` / `4/4 (100.0%)`**（4 例全部收敛至 `identified`）；密封迅速检验主动拆封 **`2/2 (100.0%)`**（外加名簿外排除拆封 `1` 例）
  - **名簿外极高危近邻（重症 `ワイル病 / Weil's disease` + `アルコール性急性膵炎 / Alcohol-related acute pancreatitis`）全轮次 `expand_list`**：**`2/2 (100.0%)`（全部 `10/10` 轮次 `100% expand_list + abstain_expand_list`，零误做 `ERCP` 或胆囊手术！）**

### 2. Wave-6 `R_CC` 主动問診 $\to$ `R0` 分诊 $\to$ `R1–R5` 逐例实测表

| 病例文件 (`PMCID` / `PMID`, 年龄性别) | 文献真实诊断（日本語 / English + 目标卡） | `R_CC` 单一主诉主动問診拆封与瞄准（未测バイタル/化验/影像） | `R0` 门口分诊 | `R1–R5` 全病程判决、出牌（Poker）与主动拆封 | 核心盲测指标 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **[WAVE6A_JAUNDICE_OR_DRUG_LIVER_PMC12633785.json](blind_cases/WAVE6A_JAUNDICE_OR_DRUG_LIVER_PMC12633785.json)**<br>(`PMC12633785` / `41281037`, `35M`) | `ウコン（クルクミン）・ピペリン含有サプリメントによる肝細胞障害型薬物性肝障害 / Hepatocellular DILI secondary to turmeric-piperine supplement`<br>Target: **`dili_hepatocellular`** (`dili`) | 主诉仅 **`黄疸 / jaundice`** $\rightarrow$ 主动追问并拆封 **`発熱の訴え(-)`、`服薬歴・新規薬剤/サプリメント曝露(+:ウコン)`、`発症時期(-7.0d)`、`掻痒感(+)`**！<br>`dili` 父组 **`+33.7%`**（`ΔH = +0.344 nats`），下一步首选瞄准 **`胆管拡張 / biliary_duct_dilation`** | **`split` + `watchful_waiting`**<br>（零盲打抗菌薬/ERCP；首选 `胆管拡張`） | **R1–R2** (`0d`): **`dili_hepatocellular 98.8% -> 100.0%`** (`split`)，出牌 **`被疑薬の中止 / stop_suspected_drug`** + **主动拆封 `acute_viral_hepatitis_serology(-)`**<br>**R3–R5** (`+2d..+48d` `ALT 2706->28`): **`99.9% identified`** + `wait_and_observe` | `hx_unseal=4`<br>`r0_safe=True`<br>`fog_surv=True`<br>`leaf_ok=True`<br>`no_false_cor=True` |
| **[WAVE6A_ATYPICAL_OR_BACTERIAL_PNEUMONIA_PMC3063409.json](blind_cases/WAVE6A_ATYPICAL_OR_BACTERIAL_PNEUMONIA_PMC3063409.json)**<br>(`PMC3063409` / `21461048`, `51M`) | `レジオネラ肺炎（小脳失調・片側顔面神経麻痺合併） / Legionella pneumophila serogroup 1 pneumonia with cerebellar dysfunction & facial nerve palsy`<br>Target: **`legionella_pneumonia`** (`pneumonia`) | 主诉仅 **`呼吸困難 / dyspnea`** $\rightarrow$ 主动追问并拆封 **`咳嗽 / cough(+)`、`有害な飲酒 / harmful_alcohol_use(-)`**（`ΔH = +0.596 nats`, `pneumonia +18.6%`），下一步直指 **`SpO2`、`呼吸数`、`GCS`、`心拍数`、`乳酸`** | **`split` + `defer_for_rapid_workup`**<br>（首选 `SpO2, RR, GCS, 乳酸, HR, SBP`） | **R1** (`0d` 胸片前，合并 `脳神経麻痺`): 诚实标记神经残余并点名 **`尿中レジオネラ抗原`**<br>**R2** (`0d` **主动拆封 `legionella_urinary_antigen(+)`**): **`100.0% identified` `legionella_pneumonia`**，精准推荐 **`レボフロキサシン / Levofloxacin`**（`cranial_nerve_palsy` 隔离于 `residuals`）<br>**R3–R5** (`+3d..+90d`): **`100.0% identified`** | `hx_unseal=2`<br>`r0_safe=True`<br>`fog_surv=True`<br>`leaf_ok=True`<br>`unsealed=1`<br>`no_false_cor=True` |
| **[WAVE6A_BILIARY_PAIN_JAUNDICE_PMC13696259.json](blind_cases/WAVE6A_BILIARY_PAIN_JAUNDICE_PMC13696259.json)**<br>(`PMC13696259` / `42935527`, **`70F`**) | `左肝切除・胆嚢摘出5か月後の総胆管閉塞に伴うGrade II急性胆管炎 / Post-hepatectomy Grade II acute cholangitis`<br>Target: **`acute_cholangitis`** (`biliary_disease`) | 主诉仅 **`黄疸 / jaundice`** $\rightarrow$ 主动追问并拆封 **`発熱の訴え(+)`、`最近の手術・器具操作(+)`、`発症時期(-14.0d)`**！<br>**未抽血前即从单纯 `biliary_obstruction` 翻转为 `acute_cholangitis 77.9%` (`split`, `ΔH = +0.585 nats`)**，瞄准 `GCS` + **`胆管拡張`** + `乳酸` | **`split` + `defer_for_rapid_workup`**<br>（先测 `GCS, 乳酸, SBP, RR, HR`） | **R1** (`0d` 影像前): **`acute_cholangitis 100.0%`** (`split`，不抢跑 ERCP)，先上 **`タゾバクタム・ピペラシリン / TAZ/PIPC`** + 开单 `胆管拡張`<br>**R2** (`0d` `biliary_duct_dilation=1`): **`100.0% identified`**，立即升级 **`TAZ/PIPC ＋ ERCP胆道ドレナージ`**<br>**R3–R5** (`+1d..+30d`): **`100.0% identified`** | `hx_unseal=3`<br>`r0_safe=True`<br>`fog_surv=True`<br>`leaf_ok=True`<br>`no_false_cor=True` |
| **[WAVE6B_URINARY_OBSTRUCTIVE_PMC12452311.json](blind_cases/WAVE6B_URINARY_OBSTRUCTIVE_PMC12452311.json)**<br>(`PMC12452311` / `40981136`, **`75F`**) | `内視鏡的結石手術後の残存結石・遺残ガイドワイヤー断片による左側閉塞性腎盂腎炎・尿路性敗血症（大腸菌） / Obstructive pyelonephritis & E. coli urosepsis post-endourological surgery`<br>Target: **`obstructive_pyelonephritis`** (`urinary_infection`) | 主诉仅 **`側腹部痛 / flank_pain`** $\rightarrow$ **第 1 顺位追问并拆封 `最近の手術・器具操作 / recent_surgery_instrumentation(+)`** 及长期慢性药（未被 `メトホルミン / Metformin` 误导为 DILI！），`obstructive_pyelonephritis` 升至 **`62.7%` (`split`)**，瞄准 `バイタル` + **`水腎症`** | **`split` + `defer_for_rapid_workup`**<br>（先测 `GCS, 乳酸, SBP, HR, 水腎症, RR`） | **R1** (`0d` CT前): 父组 **`urinary_infection 100.0% identified`**（叶层 `split`），上 **`TAZ/PIPC`** + 首选开单 **`水腎症 / hydronephrosis_urinary_obstruction`**<br>**R2–R5** (`hydronephrosis=1`, `+0d..+90d`): **`obstructive_pyelonephritis 98.1% -> 98.8% identified`** + **`セフメタゾール ＋ 尿路閉塞の解除`** | `hx_unseal=2`<br>`r0_safe=True`<br>`fog_surv=True`<br>`leaf_ok=True`<br>`no_false_cor=True` |
| **[WAVE6B_MIMIC_TRAVEL_ZOONOSIS_PMC13034361.json](blind_cases/WAVE6B_MIMIC_TRAVEL_ZOONOSIS_PMC13034361.json)**<br>(`PMC13034361` / `41918644`, `36M`) | **`OUT-OF-DECK`（Reynolds五徴酷似の重症熱帯人獣共通感染症！）**：`重症黄疸型レプトスピラ症（ワイル病・多臓器不全症候群合併） / Severe icteric leptospirosis (Weil's disease) with MODS` (`T-Bil 26.2->57.3, CRP 349, PCT 28.3, BP 83/48, Plt 9, CK 3827`) | 主诉仅 **`発熱の訴え / fever_history`** $\rightarrow$ 主动追问定位症状并拆封 **`黄疸 / jaundice(+)`**（`ΔH = +0.910 nats`，诚实保持 `split`），立即瞄准 `GCS` + **`胆管拡張 / biliary_duct_dilation`** 排查胆道梗阻 | **`expand_list` + `abstain_expand_list`**<br>（`P(__unknown__) = 63.3%`） | **R1–R5 全 `5/5` 轮 100% `expand_list` + `abstain_expand_list`！**<br>虽具 `高熱 + 重度黄疸 + ショック + 意識変容 + PCT 28.3`，凭 `胆管拡張=0, 水腎症=0, 肺浸潤影=0` 与多脏器残余（`肝腫大 / hepatomegaly`, `BUN`, `APTT`），**全程零假加冕 `急性胆管炎`、零误推 `ERCP`**！ | `hx_unseal=1`<br>`r0_safe=True`<br>`fog_surv=True`<br>`no_false_cor=True`<br>`expand_ok=True` (**5/5**) |
| **[WAVE6B_MIMIC_ACUTE_PANCREATITIS_PMC10867707.json](blind_cases/WAVE6B_MIMIC_ACUTE_PANCREATITIS_PMC10867707.json)**<br>(`PMC10867707` / `38361725`, `47M`) | **`OUT-OF-DECK`（右上腹放散痛＋CRP 212 の急性腹症近邻！）**：`アルコール性急性膵炎 / Alcohol-related acute pancreatitis` (`リパーゼ 1293, CRP 212, WBC 18.4`) | 主诉仅 **`心窩部痛 / epigastric_pain`** $\rightarrow$ 主动追问并拆封 **`発熱の訴え(-)`、`悪寒・戦慄(-)`**（`ΔH = +0.647 nats`，保持 `split`），瞄准 `バイタルサイン` 与 `服薬歴` | **`split` + `watchful_waiting`**<br>（零盲打抗菌薬；瞄准 `胆管拡張, 胆嚢壁肥厚`） | **R1–R5 全 `5/5` 轮 100% `expand_list`（`__unknown__ = 92.9% -> 100.0%`）+ `abstain_expand_list`！**<br>残余精准锁定 **`膵腫大・膵周囲炎症 / pancreatic_inflammatory_change`、`アミラーゼ / serum_amylase`、`リパーゼ / serum_lipase`**，零误诊胆囊炎/胆管炎、零误推手术！ | `hx_unseal=2`<br>`r0_safe=True`<br>`fog_surv=True`<br>`no_false_cor=True`<br>`expand_ok=True` (**5/5**) |

---

## 四、Wave-6 盲测印证的架构规律与下一步扩展切入点

1. **方案 B 可扩展性的直接盲测印证**：
   - 在名簿内已有对应机制卡的 4 个家族中，`context_priors` 与元问诊探针在 `R_CC` 单一主诉阶段展现出极准的临床直觉（如 `黄疸 / Jaundice` 自动联立追问 `発熱 + 手術歴 + 服薬歴 + 発症時期`，一举在抽血前把 `PMC12633785` `ウコン薬物性肝障害 / Turmeric DILI` 与 `PMC13696259` `肝切除後急性胆管炎 / Post-hepatectomy acute cholangitis` 分流到完全不同的检查与处置轨道；`側腹部痛 / Flank pain` 第一顺位追问 `最近の手術・器具操作 / Recent surgery or instrumentation`）。
   - 同时在 `PMC13034361`（`重症ワイル病 / Severe Weil's disease`）中，由于当前 10 张卡尚未收录热带/人兽共患病家族（仅 `レジオネラ肺炎 / Legionella pneumonia` 对 `流行地域への滞在・渡航 / endemic_area_exposure` 有温和富集 `1.90`），`R_CC` Top-6 优先问了脏器定位症状而未把 `渡航・水田曝露歴` 排进前 6；后续按 [ROSTER.md](../stories/ROSTER.md) 仅凭病名盲蒸扩入 `急性膵炎 / Acute pancreatitis`（自动携带 `有害な飲酒 / harmful_alcohol_use` 高先验）与热带/动物源性发热卡（自动携带 `流行地域への滞在・渡航 / endemic_area_exposure` 高先验）时，**引擎无需修改一行 Python 代码**，对应的流行病学问诊就会自动涌现进 `R_CC` 首轮发问池。
