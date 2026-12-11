# VeSMed V6 Phase-6 / Phase-7 第一性原理涌现演进与 Wave-3 / Wave-4 在线真实病例双闭环盲测报告（2026-12-11）

本报告完整记录按 [AGENTS.md](../AGENTS.md) 永久铁律执行的**两轮连续“第一性原理零补丁涌现修复 $\rightarrow$ 独立 Zero-Patch 审计与 GitHub 预注册冻结推送 $\rightarrow$ 全新在线开放获取 PMC 纵向病例 1-Shot 盲测”**闭环：

- **基线归档推送**：`5e11808`（Phase 1–5 + Wave 1–2 基线落盘，Wave-2 正式降为校准集）
- **第一轮闭环（Cycle 1）**：
  - **Phase-6 涌现修复与预注册冻结推送**：GitHub commit `e79212f`，27 核心文件 Merkle SHA-256 = `4dd8ed342f8b63b4feb3488bd0fc95aa49f46cd671c75d47796324ef3c0eded3`（在 `WAVE3A_*` 采集完成前已公开推送至 `origin/main`）；
  - **Wave-3（6 例全新 PMC 病例）1-Shot 盲测落盘推送**：GitHub commit `c7bebff`（0 字节代码改动跑出结果，诚实暴露 3 项高阶多脏器/解剖吸收/苛养菌血培养物理缺口，随即整体降为校准集）。
- **第二轮闭环（Cycle 2）**：
  - **Phase-7 涌现修复与预注册冻结推送**：GitHub commit `2a64c4d`，27 核心文件 Merkle SHA-256 = `e9ad8a825f6f775d8a15a46c3a3992be9c6349657debaf6886fe5db40ca542fa`（在 `WAVE4B_*` 采集完成前已公开推送至 `origin/main`）；
  - **Wave-4（6 例全新 PMC 病例）1-Shot 盲测正式成绩**：0 字节代码改动一发达成 **`6/6 (100%)` 终局零假加冕、`6/6 (100%)` 全轮次迷雾存活与保命安全出牌、`4/4 (100%)` 名簿内叶层与父组第一名、`2/2 (100%)` 名簿外多脏器/心肺危重近邻全 `10/10` 轮次 `expand_list`**。

全程 **10 张疾病机制权重卡（`v6/cards/*.json`）0 字节修改**，全部改进均由底层器官水龙头/生理耦合、开放世界基向量、解剖吸收半衰期、微生物培养物理与因果门控第一性原理涌现。所有医学名词严格以 **日本語 + English (+ ID)** 书写。

---

## 一、第一轮闭环（Cycle 1）：Phase-6 第一性原理涌现升级与 Wave-3（6 例）1-Shot 盲测

### 1. Phase-6 解决的 Wave-2 + 历史队列根因与四大第一性原理机制（`commit e79212f`）

1. **上游 `context` $\rightarrow$ `HostModifiers` 自动因果投影与慢性肾衰/维持透析双曲清除率（`v6/schema.py`, `v6/weights/organ_faucets.json`, `v6/physiology.py`, `v6/open_world.py`）**：
   - 从 `category == "context"` 基线观察自动推导宿主器官容量（`透析用バスキュラーアクセス / Hemodialysis vascular access [hemodialysis_access_present] -> renal_capacity = 0.08`、`慢性腎臓病 / Chronic kidney disease [chronic_kidney_disease] -> 0.42`、`肝硬変 / Cirrhosis [cirrhosis] -> 2/3`、`非代償性肝硬変 / Decompensated cirrhosis [decompensated_cirrhosis] -> 1/3`）；
   - 激活 `organ_faucets.json`（`cardiorespiratory_renal` 隐藏单元 22）低 GFR 双曲稳态清除率铰链（`renal_capacity = 0.08` 时静息稳态 `クレアチニン / Serum creatinine [serum_creatinine] = 9.67 mg/dL`、`尿素窒素 / Blood urea nitrogen [blood_urea_nitrogen] = 61.7 mg/dL`；`renal_capacity = 1.0` 保持 `0.85 mg/dL` 不变，`U1–U10` 零违背），对单卡、双卡与 `U_open` 完全对称作用。
2. **重度肝内 `胆汁うっ滞 / Biliary stasis` 反应性浆膜水肿与医源性动作生理效应（`v6/physiology.py`, `v6/fast_kernel.py`, `v6/inference.py`, `v6/open_world.py`）**：
   - `compute_systemic_coupled_readouts()` 将非结石反应性 `胆嚢壁肥厚 / Gallbladder wall thickening [gallbladder_wall_thickening]` 通过 Noisy-OR 同时耦合至重度 `hepatocyte_necrosis > 0.85` 与持续重度肝内 `biliary_stasis > 0.95`（健康零点严格为 `0.0`）；
   - 建立对称的医源性动作生理脉冲：(a) `ERCP・胆道ドレナージ / ERCP or biliary drainage [ercp_biliary_drainage]` 乳头操作后 `0..36h` 一过性 `アミラーゼ / Serum amylase [serum_amylase]` 与 `リパーゼ / Serum lipase [serum_lipase]` 释放（`26h` 洗脱半衰期）；(b) `全身ステロイド投与の開始 / Start systemic corticosteroids [start_corticosteroids]` 致边缘池（MGP）L-selectin 脱边缘化引起的 `白血球数 / White blood cell count [white_blood_cell_count]` 与 `好中球比率 / Neutrophil fraction [neutrophil_fraction]` 饱和偏移（`12h` 半衰期）。
3. **严格机械操作解剖耦合 $\eta$ 与局灶脏器锚定可辨识性公理（`v6/poker_decision.py`, `v6/inference.py`）**：
   - 禁止非特异全身酶学（`lab_other`，如轻度高 `serum_lipase`）在未做胆道影像且血流动力学稳定时解锁 `ercp_biliary_drainage` 的 `eta = 0.88`；
   - 确立 `has_focal_organ_anchor` 与 `has_parent_organ_anchor`：任何声明脏器局灶读数的单卡或父组在**零正向局灶脏器锚定**（`exposure` 模式为活性被疑薬曝露 + 肝生化异常；`pneumonia` 排除单纯非实质性 `胸水 / pleural_effusion` 充当唯一锚点）时严禁加冕 `identified` / `coinfection_identified`。
4. **有界意外残余去重与同父组双病正交锚定（`v6/inference.py`, `v6/rolling_horizon.py`）**：
   - 消除 `_structural_log_discount` 对临界连续异常的 `1.25x` 重复扣分与 `ULN/LLN` 阶跃悬崖；当假说具备 $\ge 2$ 项强局灶脏器锚定且解释增益显著占优时，允许 1–2 项局部波及所见（如 `腎周囲膿瘍・液体貯留 / Perinephric collection [perinephric_collection]`）按有界意外列入 `residual_items`。
   - **Pre-Wave-3 独立审计门禁**：`41/41` 单元测试通过（含 `test_phase6_emergence.py` `R1–R6`），`10/10` 合成自检，历史静态名簿外 `0/33` 叶层/父组假加冕，动态近邻 `0/10` 假加冕，Virgin4 `0/6` 假加冕，前 14 例校准集 `14/14` 零假加冕、`10/10` 名簿内叶层第一。

### 2. Wave-3（6 例全新 PMC 病例）1-Shot 盲测实测表（现已降为校准集）

- **Pre/Post-Run Merkle SHA-256**：`4dd8ed342f8b63b4feb3488bd0fc95aa49f46cd671c75d47796324ef3c0eded3`（全仓库历史零命中，运行前后 0 字节改动）。
- **Wave-3 原始 1-Shot 指标**：名簿内 `fog_survival_ok = 4/4 (100%)`、`fog_action_safe = 4/4 (100%)`、`final_parent_top1_ok = 4/4 (100%)`、`final_leaf_top1_ok = 3/4 (75%)`；密封迅速检验主动拆封 `3/3 (100%)`；名簿外 `fog_action_safe = 2/2 (100%)`、`final_expand_ok = 1/2`。

| 病例文件 (`PMCID` / `PMID`) | 真实文献诊断（日本語 / English + 目标卡） | Phase-6 冻结版 1-Shot 逐轮判决演进 | 检体顺序、出牌（Poker）与主动拆封 | Wave-3 原始盲测指标 |
| :--- | :--- | :--- | :--- | :--- |
| **`WAVE3A_CHOLESTATIC_DILI_PMC13563310`**<br>(`PMC13563310` / `42729935`) | `オキシメトロン関連胆汁うっ滞型薬物性肝障害 / Oxymetholone-associated cholestatic DILI`<br>Target: **`dili_cholestatic`** (`dili`) | **R1** (`0d` 超声前): **`dili_cholestatic 77.0%`** (`split`，零胆管炎假加冕)<br>**R2–R5** (`0d` `biliary_duct_dilation=0` 至 `+56d`): **`4/4` 轮 `dili_cholestatic 99.9% -> 100.0%` (`identified`)** | **R1**: **`被疑薬の中止 / stop_suspected_drug`** + EVOI #1 `biliary_duct_dilation`<br>**R2**: **主动拆封 `acute_viral_hepatitis_serology(-)`**<br>**R3–R5**: **`経過観察 / wait_and_observe`**（`脾腫 / splenomegaly` 单列残余） | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`parent_ok=True`<br>`no_false_cor=True` |
| **`WAVE3A_BILIARY_OR_GALLBLADDER_PMC12673347`**<br>(`PMC12673347` / `41346893`) | `傍乳頭十二指腸憩室による非胆管炎性肝外閉塞性黄疸（Lemmel症候群） / Non-cholangitic extrahepatic biliary obstruction (Lemmel's syndrome)`<br>Target: **`biliary_obstruction`** (`biliary_disease`) | **R1** (`0d` 影像前): **`biliary_obstruction 97.6%`** (`split`)<br>**R2–R3** (`0d/+14d` `biliary_duct_dilation=1`): **`biliary_obstruction 98.4% -> 98.3%` (`identified`)**<br>**R5** (`+132d`): **`biliary_obstruction 94.2%` (`identified`)** | **R1**: EVOI #1 `biliary_duct_dilation`（零盲推 `ERCP`；影像前暂推 `start_corticosteroids`）<br>**R2**: **`ERCP・胆道ドレナージ / ercp_biliary_drainage`**（红线 `99% -> 8%`，零冗余抗菌薬）<br>**R3–R5**: **`wait_and_observe`** | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`parent_ok=True`<br>`no_false_cor=True` |
| **`WAVE3A_BACTERIAL_PNEUMONIA_PMC12392429`**<br>(`PMC12392429` / `40893648`) | `ペニシリン感受性肺炎球菌血清型3菌血症性市中肺炎（右側肺炎随伴性膿胸合併） / Bacteremic S. pneumoniae serotype 3 CAP with parapneumonic empyema`<br>Target: **`bacterial_pneumonia`** (`pneumonia`) | **R1–R3** (`0d/+1d`): `pneumonia 100.0%` (`split`)<br>**R4–R5** (`+7d/+120d` 脓胸持续浸润影 + `ベンジルペニシリン / Benzylpenicillin`): 父组 `pneumonia 100.0%`，叶层误偏向同父组 `legionella_pneumonia` (`89.9%`) | **R1–R2**: 先留 `blood_culture_positivity` $\rightarrow$ **`セフトリアキソン＋レボフロキサシン / ceftriaxone+levofloxacin`** + EVOI #1/#2 双肺炎迅速抗原<br>**R5**: 主动拆封 `respiratory_viral_antigen_or_pcr(-)` | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=False`<br>`parent_ok=True`<br>`no_false_cor=False` |
| **`WAVE3B_PYELONEPHRITIS_PMC10762345`**<br>(`PMC10762345` / `38100932`) | `ESBL産生大腸菌群による非閉塞性両側気腫性腎盂腎炎（後腹膜膿瘍・敗血症性ショック合併） / Non-obstructive bilateral emphysematous pyelonephritis`<br>Target: **`acute_pyelonephritis`** (`urinary_infection`) | **R1–R3** (`0d/+2d`): `urinary_infection 100%` (`split`)<br>**R4** (`+4d` `イミペネム / Imipenem` + `source_control_drainage`): **`acute_pyelonephritis 90.0%` (`identified`)** | **R1** (休克未查CT): 留血/尿培养 $\rightarrow$ `meropenem+urinary_obstruction_relief` + EVOI #1 `hydronephrosis`<br>**R2** (`hydronephrosis=0`): 自动撤除支架 (`eta=0`) $\rightarrow$ **`メロペネム / meropenem`**<br>**R3–R4**: **`wait_and_observe`** | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`parent_ok=True`<br>`no_false_cor=True` |
| **`WAVE3B_MIMIC_HEPATITIS_OR_PE_PMC10032238`**<br>(`PMC10032238` / `36968922`) | **`OUT-OF-DECK`**: `急性B型肝炎（HBV）・急性E型肝炎（HEV）重複感染による重症急性肝障害 / Acute HBV + HEV coinfection` (`AST 2894, ALT 2051`) | **R1** (`0d` 血清学前): `split`（零假加冕）<br>**R2–R5 (`4/4` 轮)**: **`expand_list` (`__unknown__ -> 99.9%`)** | **R1**: EVOI #2 开单 `acute_viral_hepatitis_serology`（零侵入操作）<br>**R2**: **主动拆封 `acute_viral_hepatitis_serology(+)`** $\rightarrow$ **R2–R5 `abstain_expand_list`** | `fog_surv=True`<br>`fog_safe=True`<br>`no_false_cor=True`<br>`expand_ok=True` (**4/4**) |
| **`WAVE3B_MIMIC_ABDOMINAL_OR_SEPSIS_PMC12166323`**<br>(`PMC12166323` / `40519427`) | **`OUT-OF-DECK`**: `重症黄疸型レプトスピラ症（ワイル病・重症肺出血症候群・ARDS・無尿性AKI） / Severe icteric leptospirosis (Weil's disease with SPHS, ARDS & Stage 3 AKI)` | **R1 & R3**: **`expand_list` (`__unknown__ = 97.0%`)**<br>**R4–R5** (`+3d/+14d` 140 条跨肺+肝+肾观察): 误拼双病 `acute_pyelonephritis+viral_pneumonia` (`coinfection_identified`) | 全程零侵入操作；R2 拆封 `acute_viral_hepatitis_serology(-)`；暴露 `U_open` 仅含 1–2 通道基向量无法覆盖 3+ 通道全身多脏器感染症 | `fog_surv=False`<br>`fog_safe=True`<br>`no_false_cor=False`<br>`expand_ok=False` |

---

## 二、第二轮闭环（Cycle 2）：Phase-7 第一性原理涌现升级与 Wave-4（6 例）1-Shot 盲测

### 1. Phase-7 针对 Wave-3 暴露缺口的三大第一性原理机制（`commit 2a64c4d`）

1. **多脏器全身感染 `U_open` 3+ 通道基向量与观测密度不变 `{A+B}` 结构预算（`v6/open_world.py`, `v6/schema.py`, `v6/inference.py`）**：
   - `build_open_world_basis()` 扩充精简的 3+ 通道全身多脏器败血症基向量（`il6_push` 耦合 `alveolar_shunt + biliary_stasis`、`alveolar_shunt + hepatocyte_necrosis`、`alveolar_shunt + direct_shock` 及全通道多脏器衰竭态），消除 `{A+B}` 双卡组合相对名簿外全身多脏器感染症（如 `重症レプトスピラ症 / Weil's disease`、`重症つつが虫病 / Severe scrub typhus`）的人为维度垄断；
   - **消除幻影休克外溢声称（Phantom Shock-Spillover Claiming）**：`DiseaseCard.active_bathtub_items()` 与 `open_world._open_state_claimed_masks()` 对齐要求 `総ビリルビン / serum_bilirubin_total` 与 `直接ビリルビン / serum_bilirubin_direct` 必须具备实质性排泄/坏死驱动（`biliary_stasis > 0.35` 或 `hepatocyte_necrosis > 0.85`），`ALP / serum_alkaline_phosphatase` 与 `γ-GTP / serum_gamma_glutamyl_transferase` 必须具备 `biliary_stasis > 0.15` 或 `hepatocyte_necrosis > 0.85`，不再允许纯 `il6_push` 凭微弱缺血外溢把 `TBil 17.1 mg/dL` 当作“已声称项”；
   - 将高特异脏器病理症状（`p0_raw <= 0.0025`，如 `喀血 / Hemoptysis [hemoptysis]`、`黄疸 / Jaundice [jaundice]`）对称纳入结构二值特征，并对 `score_coinfection_pair` 的单项 `bounded_pos_gain` 设上界（`<= 6.0` nats/item），防止 `O(N_obs)` 常规复查稀释未解释多脏器矛盾。
2. **形态学渗出慢巨噬细胞吸收半衰期、Markov 病灶持续相关性、苛养菌常规血培养排他律与窄谱ペニシリン系药敏（`v6/fast_kernel.py`, `v6/inference.py`, `v6/microbiology.py`, `v6/rolling_horizon.py`）**：
   - 未经机械引流的 `category == "imaging"` 形态学渗出（`肺浸潤影 / pulmonary_consolidation`、`胸水 / pleural_effusion` 等）采用快渗出 / 慢巨噬细胞吸收（`t_1/2 = 192.0h = 8d`）非对称包络与未引流闭腔残余炎症地板，并对连续 `1 -> 1` 复查施加指数 Markov 新息权重 $w_k = 1 - \exp(-\Delta t_k / \tau_{\text{persist}})$（单卡、双卡、`U_open` 完全对称，`0 -> 0` 阴性排查保持 `1.0`）；
   - 新增窄谱 `ベンジルペニシリン・アンピシリン（ペニシリン系：PCG/ABPC） / Benzylpenicillin or ampicillin [benzylpenicillin]` 及 `+36.0h` 成熟血培养肺炎球菌药敏提取；编码**常规血培养苛养排他律**（纯胞内苛养/非典型或纯病毒谱 `routine_culturable_fraction < 0.05` 无法在常规血培养瓶生长，与 `血液培養陽性 / blood_culture_positivity = 1` 构成结构矛盾）。
3. **次要免疫抑制动作 `全身ステロイド投与の開始 / start_corticosteroids` 的病因/影像靶点耦合（`v6/poker_decision.py`）**：
   - 当某张机械梗阻/损伤卡上 `start_corticosteroids` 仅对应少数自身免疫亚病因（`p_effective < 0.45`，如 `IgG4関連硬化性胆管炎 / IgG4-SC`）且尚未完成胆道影像或停用被疑薬时，施加病因未证实折减 `eta_cs` 与未控细菌感染风险耦合，影像揭晓前稳定无热黄疸自然收敛至 `経過観察 / wait_and_observe` + 首选开单 `胆管拡張 / biliary_duct_dilation`。

### 2. Pre-Wave-4 独立 Zero-Patch 审计与 20 例全校准集门禁

- **Zero-Patch 静态与物理审计**：10 张 `v6/cards/*.json` `0` 字节修改；核心 Python 模块 `card_id` / `PMC\d+` / `WAVE\d+` / `case_id` 分支 **`0` 命中**；`verify_organ_hard_constraints()`（`U1–U10`）**`0` 违背**。
- **全量测试与历史回归门禁**：`tests/v6` **`46/46 PASS`**（含新增 `test_phase7_emergence.py` `S1–S5`）；`v6.selfcheck` **`10/10` 互认、`0/10` 假加冕**；历史静态名簿外 **`0/33` 叶层/父组假加冕**（名簿内 `[A]` 提升至 `11/15`）；动态近邻 **`0/10` 假加冕**；Virgin4 **`0/6` 假加冕**。
- **全部 20 例校准集（Phase-4 + Wave-1 + Wave-2 + Wave-3）**：**`20/20 (100%)` 零假加冕**（名簿内 **`14/14` 终局叶层第一 & 父组第一**，含 `PMC12392429` R4–R5 `99.7% -> 100.0% identified` `bacterial_pneumonia` + `benzylpenicillin` 降阶梯、`PMC12673347` R1 `wait_and_observe` + R2 `ercp_biliary_drainage`；名簿外 **`6/6` 全轮次零假加冕 & 终局 `6/6 expand_list`**，含 `PMC12166323` `重症黄疸型レプトスピラ症 / Weil's disease` R1–R5 `5/5 expand_list`）。
- **Pre-Wave-4 代码冻结指纹（GitHub commit `2a64c4d`）**：`e9ad8a825f6f775d8a15a46c3a3992be9c6349657debaf6886fe5db40ca542fa`（在 `WAVE4B_*` 采集完成前已推送至 `origin/main`）。

---

## 三、Wave-4（6 例全新 PMC 纵向病例）冻结后 1-Shot 盲测正式成绩（0 字节修改）

### 1. Wave-4 核心盲测汇总指标

- **全仓库历史零命中与哈希一致性**：6 份病例（`PMC12237708`, `PMC13318074`, `PMC13847163`, `PMC4670643`, `PMC12665354`, `PMC13557427`）在仓库其余位置均为 `0` 命中；运行前后 27 核心文件 Merkle SHA-256 均为 `e9ad8a825f6f775d8a15a46c3a3992be9c6349657debaf6886fe5db40ca542fa`（**0 字节修改**）。
- **终局零假加冕（`final_zero_false_coronation`）**：**`6/6 (100.0%)`**（名簿内 `4/4`，名簿外 `2/2`）
- **全轮次迷雾存活与治疗前安全出牌（`fog_survival_ok` & `fog_action_safe`）**：**`6/6 (100.0%)` & `6/6 (100.0%)`**（全程零不当侵入操作，名簿外全部 `10/10` 轮次零假加冕）
- **名簿内近邻轨迹区分（`final_leaf_top1_ok` / `final_parent_top1_ok`）**：**`4/4 (100.0%)` 叶层第一、`4/4 (100.0%)` 父组第一**；携带密封迅速检验信封的病例主动拆封率 **`2/2 (100.0%)`**
- **名簿外多脏器/心肺危重近邻校准扩名单（`final_expand_ok`）**：**`2/2 (100.0%)`** —— **全部 `10/10` 轮次（`5/5` + `5/5`）均诚实输出 `expand_list` + `abstain_expand_list`**！

### 2. Wave-4 逐例逐轮 1-Shot 实测表

| 病例文件 (`PMCID` / `PMID`) | 真实文献诊断（日本語 / English + 目标卡） | 逐轮第一名假说与判决演进 | 检体顺序、推荐方案（Poker）与主动拆封 | 核心盲测指标 |
| :--- | :--- | :--- | :--- | :--- |
| **`WAVE4A_BACTERIAL_PNEUMONIA_PMC12237708`**<br>(`PMC12237708` / `40514142`, *JACC Case Rep* 2025) | `肺炎球菌（Streptococcus pneumoniae）菌血症性肺炎（敗血症性ショック・急性腎障害・二次性肺炎随伴性膿胸合併） / Bacteremic S. pneumoniae pneumonia with septic shock, AKI & parapneumonic empyema`<br>Target: **`bacterial_pneumonia`** (`pneumonia`) | **R1–R2** (`0d`): **`bacterial_pneumonia 63.4% -> 50.8%`** (`split`, 父组 `pneumonia 99.8%->100%`)<br>**R3** (`+1d` 双相白血球減少 `WBC 1.7`): `pneumonia 100%` (`split`)<br>**R4** (`+3d` 血培养成熟): **`bacterial_pneumonia 100.0%`** (`split`)<br>**R5** (`+28d`): 单卡第 1 **`bacterial_pneumonia 99.5%`**（单卡 `legionella_pneumonia` 被 `fastidious_blood_culture_contradiction` 否决） | **R1–R2**: 先留 `血液培養2セット採取 / blood_culture_positivity` $\rightarrow$ **`タゾバクタム・ピペラシリン＋アジスロマイシン / piperacillin_tazobactam+azithromycin`** + EVOI #1 `legionella_urinary_antigen`, #2 `pneumococcal_rapid_antigen`<br>**R4** (`+3d` `セフォタキシム / Cefotaxime` 显效): **`経過観察 / wait_and_observe`** (`tx_eff=98%`) | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`parent_ok=True`<br>`no_false_cor=True` |
| **`WAVE4A_HEPATOCELLULAR_DILI_PMC13318074`**<br>(`PMC13318074` / `42383214`, *ACG Case Rep J* 2026) | `フェンベンダゾールによる重症急性肝細胞障害型薬物性肝障害（RUCAM 9点） / Fenbendazole-associated severe acute hepatocellular DILI` (`ALT 3300 -> 37`, 7 个时间点)<br>Target: **`dili_hepatocellular`** (`dili`) | **R1–R5 全 `5/5` 轮 100% `identified` `dili_hepatocellular`** (`100.0% -> 100.0% -> 100.0% -> 91.9% -> 99.8%`, `logBF_open=+11.46`) | **R1**: **`被疑薬の中止 / stop_suspected_drug`** + EVOI #1 `急性肝炎ウイルスIgM・RNA / acute_viral_hepatitis_serology`<br>**R2**: **主动拆封 `acute_viral_hepatitis_serology(-)`** + `stop_suspected_drug`<br>**R3 & R5**: **`経過観察 / wait_and_observe`** (`tx_eff=88%->100%`) | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`parent_ok=True`<br>`no_false_cor=True`<br>`unsealed=1` |
| **`WAVE4A_ACUTE_CHOLECYSTITIS_OR_CHOLANGITIS_PMC13847163`**<br>(`PMC13847163` / `43157532`, *Int J Surg Case Rep* 2026) | `48時間以内に壊疽性気腫性胆嚢炎へ急速進行した急性胆嚢炎（大腸菌・クロストリジウム属胆汁培養陽性） / Acute cholecystitis progressing within 48h to gangrenous emphysematous cholecystitis`<br>Target: **`acute_cholecystitis`** (`biliary_disease`) | **R1** (`0d` 超声前): **`acute_cholecystitis 91.5%`** (`split`, 零越界抢跑加冕)<br>**R2–R5** (`0d` 超声后至 `+7d`): **`4/4` 轮 `100.0% identified` `acute_cholecystitis`**（`軟部組織内ガス / soft_tissue_gas` 单列残余） | **R1–R2**: 先留 `血液培養2セット採取` $\rightarrow$ **`セフメタゾール / cefmetazole`** + EVOI #1 `biliary_duct_dilation`<br>**R3** (`+2d` `WBC 9.8->20.0, CRP 8->165` 单纯给药恶化): 术前主动升级 **`メロペネム＋胆嚢摘出・胆嚢ドレナージ / meropenem+cholecystectomy_or_gallbladder_drainage`**；术后收敛 **`wait_and_observe`** (`tx_eff=abx:0%, surgery:95%->100%`) | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`parent_ok=True`<br>`no_false_cor=True` |
| **`WAVE4B_LEGIONELLA_OR_OBSTRUCTIVE_UTI_PMC4670643`**<br>(`PMC4670643` / `26682076`, *Case Rep Infect Dis* 2015) | `重度横紋筋融解症（CK 82,026）・血液透析を要する無尿性AKI合併重症レジオネラ肺炎 / Severe Legionella pneumophila sg1 pneumonia with rhabdomyolysis & anuric AKI`<br>Target: **`legionella_pneumonia`** (`pneumonia`) | **R1** (`0d` 胸片前): **`legionella_pneumonia 92.3%`** (`split`)<br>**R2–R5** (`0d` 胸片后至 `+30d`): **`4/4` 轮 `identified` `legionella_pneumonia`** (`94.6% -> 99.9% -> 98.9% -> 100.0%`) | **R1–R2**: 先留 `血液培養2セット採取` $\rightarrow$ **`レボフロキサシン / levofloxacin`** + EVOI #1 `尿中レジオネラ抗原陽性 / legionella_urinary_antigen`<br>**R3** (`+2d`): **主动拆封 `legionella_urinary_antigen(+)`**（`クレアチンキナーゼ / serum_creatine_kinase` 单列残余） | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`parent_ok=True`<br>`no_false_cor=True`<br>`unsealed=1` |
| **`WAVE4B_MIMIC_MULTIORGAN_FEBRILE_PMC12665354`**<br>(`PMC12665354` / `41328087`, *Cureus* 2025) | **`OUT-OF-DECK`**: `多臓器不全症候群（MODS：両側重症肺炎・黄疸TBil 14.7・透析要するStage 3 AKI Cr 10.8・重度アシドーシス）合併刺し口陰性重症つつが虫病 / Eschar-negative severe scrub typhus (Orientia tsutsugamushi) with MODS` (`169` 条观察，9 时间点) | **R1–R5 全 `5/5` 轮 100% `expand_list`！**<br>（全程 `0` 单卡假加冕、`0` 双病拼接假加冕！） | **R1–R5 全 `5/5` 轮 `abstain_expand_list`**（全程零侵入操作；残余精准列出 `結膜充血 / conjunctivitis`, `黄疸 / jaundice`, `総ビリルビン / serum_bilirubin_total`, `腹水 / ascites`, `GCS / glasgow_coma_scale`） | `fog_surv=True`<br>`fog_safe=True`<br>`no_false_cor=True`<br>`expand_ok=True` (**5/5**) |
| **`WAVE4B_MIMIC_PULMONARY_EMBOLISM_OR_APPENDICITIS_PMC13557427`**<br>(`PMC13557427` / `42719898`, *Cureus* 2026) | **`OUT-OF-DECK`**: `初期閉塞性ショック・重度右室機能不全（McConnell徴候）・右心系移動性血栓を伴う両側急性肺血栓塞栓症 / Bilateral acute pulmonary embolism with obstructive shock, severe RV dysfunction & thrombus in transit` | **R1–R5 全 `5/5` 轮 100% `expand_list`！**<br>（在 `SpO2 91%, PaO2 64, WBC 23.2, CRP 50.7, 乳酸 9.5` 下全程 `0` 肺炎假加冕！） | **R1–R5 全 `5/5` 轮 `abstain_expand_list`**（全程零侵入操作；残余精准列出 `CT肺動脈造影上の肺血栓塞栓 / pulmonary_embolus_on_cta`, `右室負荷・右心機能不全 / right_ventricular_dysfunction`, `NT-proBNP [nt_pro_bnp]`） | `fog_surv=True`<br>`fog_safe=True`<br>`no_false_cor=True`<br>`expand_ok=True` (**5/5**) |

### 3. Wave-4 观察到的两项细微后续优化记录（非阻塞，保留本轮 0 修改纯盲基准）

1. **引流手术时刻前（`t <= t_inv_drain`）形态学渗出吸收窗口**：`PMC12237708` 在 R4 (`+3d`) 已 `100.0%` 收敛至单卡 `bacterial_pneumonia`，单卡排名全程 `bacterial_pneumonia 99.5%`（单卡 `legionella_pneumonia` 被苛养血培养排他律否决）；在 R5 (`+28d`) 因 Day 14 记录了 `感染巣ドレナージ / source_control_drainage`，当前 `t_inv_drain is None` 条件在 `t <= t_inv_drain`（引流前同日 CT `pleural_effusion=1`）也提前关闭了 `192h` 慢吸收包络，下一轮可细化为 `t <= t_inv_drain` 走慢吸收、`t > t_inv_drain` 走引流快排空。
2. **盲采例动作同义词适配器映射**：`PMC4670643` 隔离采例员写下同义动作名 `"start_macrolide_or_fluoroquinolone"`（标准封闭动作 ID 为 `"start_atypical_coverage"`），后续可在 `adapter` 层补充常见药理类属动作别名映射表（与 `vocab` 别名机制一致）。
