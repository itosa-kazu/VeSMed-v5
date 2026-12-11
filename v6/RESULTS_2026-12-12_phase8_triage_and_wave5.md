# VeSMed V6 Phase-8 初诊分诊双钟 POMDP・高龄宿主生理涌现升级与 Wave-5（含 `R0` 门口分诊）在线真实病例 1-Shot 盲测报告（2026-12-12）

本报告记录针对急诊第 0 分钟超稀疏分诊场景（如 `80歳女性、体動困難、発熱37.6℃`，生命体征/查体/化验全未测）暴露的“未测バイタル即抢跑广谱抗菌薬、下游特异抗原排在床旁バイタル之前、非特异全身症状压低开放世界概率”三项底层物理缺口，按 [AGENTS.md](../AGENTS.md) 永久铁律完成的 **Phase-8 零补丁第一性原理涌现升级 $\rightarrow$ 独立 Zero-Patch 审计与 GitHub 预注册冻结推送（`commit 564b343`） $\rightarrow$ Wave-5（6 例全仓库零命中开放获取 PMC 纵向病例，含 `77M` `クラウン・デンス症候群・両膝偽痛風 / Crowned dens syndrome & pseudogout`）`R0` 门口分诊 + `R1–R5` 全病程 1-Shot 盲测**。

全程 **10 张疾病机制权重卡（`v6/cards/*.json`）与器官水龙头权重（`v6/weights/organ_faucets.json`）0 字节修改**；所有医学名词严格以 **日本語 + English (+ ID)** 书写。

---

## 一、Phase-8 四大零补丁第一性原理机制（`commit 564b343`）

1. **双钟连续时间停时动作 `Defer(Δτ, X)`（`status = "defer_for_rapid_workup"`）与卡内 `(onset, severity)` 粒子重加权 EVOI + 检查模态客观 $(\tau_{\text{TAT}}, c_{\text{acq}})$ 阶梯（`v6/poker_decision.py`, `v6/rolling_horizon.py`）**：
   - 按 `vocab` 测量模态赋予客观物理周转耗时 $\tau_{\text{TAT}}$ 与采集代价 $c_{\text{acq}}$（`vital / symptom`: `0.03h = 2 min, 0.001`；`physical`: `0.05h = 3 min, 0.002`；POCT/血气乳酸/尿检/床旁超声与胸片: `0.25h = 15 min, 0.008`；常规静脉血象生化与迅速病原抗原: `0.65h = 40 min, 0.016`；造影 CT/穿刺液: `1.20h, 0.030`）。
   - 在 `rank_next_tests_poker` 中，生命体征与灌注探针（`血圧`, `呼吸数`, `SpO2`, `心拍数`, `GCS`, `乳酸`）不再将单卡损失矩阵锁死在先验平均严重度，而是对完整联合粒子云 `(disease, onset, severity)` 按模拟高危/正常结果重加权，直接度量“看清是否休克/低氧”对治疗策略翻转的价值。
   - 在 `evaluate_actions_poker` 中打破“0 分钟盲打 vs 72 小时干等”假两难，显式比较贝叶斯信息期望价值（`EVPI` + 开放世界非细菌误治节省）与等待 $\Delta\tau$ 的连续生理恶化风险增量 $\Delta L_{\text{delay}} = h(b, \text{vitals})\cdot\Delta\tau + c$。
2. **全身非定位炎症症状向 `il6_push / ifna_brake` 对称耦合（`v6/physiology.py`, `v6/schema.py`, `v6/open_world.py`, `v6/inference.py`）**：
   - `発熱の訴え / History of fever [fever_history]`、`倦怠感 / Fatigue or malaise [fatigue_malaise]`、`悪寒・戦慄 / Chills or rigors [chills_rigors]`、`食欲不振 / Anorexia [anorexia_poor_oral_intake]` 在 `compute_systemic_coupled_readouts()` 中由细胞因子通道统一生成（健康基线 `il6_push = 0` 时严格 `0.0`），对名簿内卡片与开放世界 `U_open` 完全对称作用。
3. **高龄宿主生理投影（`高齢者発熱鈍麻 / Geriatric pyrexia blunting` + 年龄静息肾储备，`v6/schema.py`, `v6/physiology.py`）**：
   - 自动解析 `demographics.age` 投影入 `HostModifiers`：$C^1$ 平滑函数 `geriatric_pyrexia_gain(age)`（`<=60` 岁为 `1.0`，`80` 岁为 `0.722`，`85` 岁衰减 `30%` 至 `0.700`）与 `age_resting_renal_capacity(age)` 对单卡与 `U_open` 对称生效。
4. **引流前（`t <= t_inv_drain`）形态学渗出/闭腔积液持续物理与药理类属动作别名映射（`v6/fast_kernel.py`, `v6/schema.py`）**：
   - 形态学渗出（`192h`）与包裹性积液（`胸水 / pleural_effusion`、`腎周囲膿瘍 / perinephric_collection`、`腹腔内膿瘍 / intra_abdominal_abscess_collection` `480h`）在 `t <= t_inv_drain` 保持慢吸收/蓄积，`t > t_inv_drain` 引流后按 `18h` 快速排空；补充药理类属动作同义词解析 `resolve_v6_action_id`。

---

## 二、虚拟老年急诊初诊题实测对比（Phase-7 vs Phase-8）与 Pre-Wave-5 审计门禁

### 1. 虚拟病例：「80歳女性、体動困難、発熱 37.6℃」多分支推演实测

| 临床阶段与输入证据 | Phase-7（修复前）输出 | Phase-8（涌现修复后）输出 |
| :--- | :--- | :--- |
| **`R0` 门口初诊**<br>（`80F`, `体温 / body_temperature = 37.6°C`, `発熱の訴え / fever_history = 1`, `倦怠感 / fatigue_malaise = 1`，バイタル/查体/化验全未测） | `verdict = split`, `P(__unknown__) = 3.2%`<br>**抢跑给药**：直接抽血/尿培养 + **`タゾバクタム・ピペラシリン＋アジスロマイシン / TAZ/PIPC + AZM`**<br>EVOI 首选：`胆管拡張`, `尿中レジオネラ抗原`（跳过バイタル） | `verdict = split`, `P(__unknown__) = 15.7%`（开放世界诚实保留）<br>**`status = defer_for_rapid_workup`（`Δτ = 3 min`，零抢跑抗菌薬！）**<br>**EVOI Top-8**：**`1. GCS`、`2. SpO2`、`3. 呼吸数`、`4. 収縮期血圧`、`5. 心拍数`、`6. 乳酸`、`7. 断続性ラ音（肺聴診）`、`8. CVA叩打痛`** |
| **`R1a` 3 分钟后测出バイタル平稳**<br>（`BP 130/76, HR 78, RR 16, SpO2 98%, GCS 15`，化验/影像待出） | 继续推广谱抗菌薬 | **`status = defer_for_rapid_workup`（`Δτ = 33 min`，继续暂缓经验性抗菌薬！）**<br>**EVOI 自动推进至初筛层**：`プロカルシトニン / serum_procalcitonin`、`胆管拡張（エコー）`、`水腎症（エコー）`、`CRP`、`尿中白血球 / urine_wbc_per_hpf`、`乳酸`、`肺浸潤影（胸写）` |
| **`R1b` 3 分钟后测出败血症休克/低氧**<br>（`SBP 80, HR 120, RR 30, SpO2 88%`） | 抽培养 + 广谱抗菌薬 | **瞬间翻转为 `status = recommend_action`**：**先采 `尿培養 ＋ 血液培養2セット` $\rightarrow$ 立即静注 `セフトリアキソン＋レボフロキサシン / Ceftriaxone + Levofloxacin`（覆盖率 `92.8%`）** |
| **`R1c` 查体确认为客观 `筋力低下 / muscle_weakness = 1`** | `expand_list` + `abstain_expand_list` | **`verdict = expand_list`（`P(__unknown__) = 65.9%`）+ `abstain_expand_list`**，残余突出 `筋力低下 / muscle_weakness` |

### 2. Pre-Wave-5 独立 Zero-Patch 审计与 26 例全校准集门禁

- **Zero-Patch 静态与物理审计**：`0` 处 `card_id` / `PMC\d+` / `WAVE\d` / `len(obs) < k` / `temp < 38` 硬规则；`verify_organ_hard_constraints()`（`U1–U10`）**`0` 违背**；`tests/v6` **`52/52 PASS`**（含新增 `test_phase8_triage_emergence.py` `T1–T6`）；`v6.selfcheck` **`10/10` 互认、`0/10` 假加冕**。
- **历史全量与 26 例校准集（Phase-4 + Wave 1–4）**：静态名簿外 `0/33` 假加冕，动态近邻 `0/10` 假加冕，Virgin4 `0/6` 假加冕；26 例校准集 **`0/26` `R0` 门口分诊假加冕、`18/18` 名簿内叶层与父组第一（含 `PMC12237708` R5 收敛为纯单卡 `bacterial_pneumonia 100.0% identified`）、`8/8` 名簿外全轮次零假加冕与终局 `expand_list`**。
- **Pre-Wave-5 预注册冻结指纹（GitHub commit `564b343`）**：`198db0dcce24db356e5708b4aff2e66bfd586ad6e15341c9d95cdd5fc00f772e`。

---

## 三、Wave-5（6 例全新 PMC 纵向病例）冻结后 `R0` 门口分诊 + `R1–R5` 1-Shot 盲测正式成绩

### 1. Wave-5 汇总核心指标（0 字节修改）

- **全仓库历史零命中与哈希一致性**：6 份病例（`PMC13292242`, `PMC8776342`, `PMC13457025`, `PMC13711352`, `PMC5658533`, `PMC11215015`）全仓库其余位置 `0` 命中；运行前后 27 核心文件 Merkle SHA-256 均为 `198db0dcce24db356e5708b4aff2e66bfd586ad6e15341c9d95cdd5fc00f772e`。
- **`R0` 门口初诊分诊（仅主诉症状 + 体温 + 年龄/背景，隐藏全部生命体征/查体/化验/影像）**：
  - **`R0` 零假加冕**：**`6/6 (100.0%)`**（全 `6/6` 例诚实保持 `verdict = split`）
  - **`R0` 暂缓盲目给药・优先 3 分钟床旁バイタル分诊（`defer_for_rapid_workup`）**：**`5/6 (83.3%)`**（首选 `GCS`、`収縮期血圧`、`心拍数`、`呼吸数`、`SpO2`、`乳酸`，零抢跑抗菌薬！）
- **`R1–R5` 全病程双钟动态迷雾打牌**：
  - **终局零假加冕（`final_zero_false_coronation`）**：**`6/6 (100.0%)`**
  - **全轮次迷雾存活与安全出牌（`fog_survival_ok` & `fog_action_safe`）**：**`6/6 (100.0%)` & `6/6 (100.0%)`**
  - **名簿内叶层与父组第一（`final_leaf_top1_ok` / `final_parent_top1_ok`）**：**`4/4 (100.0%)` / `4/4 (100.0%)`**；密封迅速检验主动拆封 **`2/2 (100.0%)`**
  - **名簿外老年“体動困難＋高熱”及内分泌危象近邻 `expand_list`**：**`2/2 (100.0%)`（全部 `9/9` 轮次 `100% expand_list + abstain_expand_list`）**

### 2. Wave-5 `R0` 门口分诊 + `R1–R5` 逐例实测表

| 病例文件 (`PMCID` / `PMID`, 年龄性别) | 文献真实诊断（日本語 / English + 目标卡） | `R0` 门口初诊分诊（未测 BP/HR/RR/SpO2/化验） | `R1–R5` 全病程判决、出牌（Poker）与主动拆封 | 核心盲测指标 |
| :--- | :--- | :--- | :--- | :--- |
| **`WAVE5A_ELDERLY_URINARY_OR_BILIARY_PMC13292242`**<br>(`PMC13292242` / `42358858`, **`80M`**, `gain=0.722`) | `フォーリーカテーテル左遠位尿管誤挿入による閉塞性尿路感染症・肺炎桿菌菌血症・遅発性敗血症性ショック / Obstructive pyelonephritis & K. pneumoniae urosepsis`<br>Target: **`obstructive_pyelonephritis`** (`urinary_infection`) | **`split` + `defer_for_rapid_workup` (`Δτ = 3 min`)**<br>（`体温 36.9°C` 高龄无热起病，**零抢跑给药**；EVOI 前 5：`GCS`, `乳酸`, `収縮期血圧`, `心拍数`, `呼吸数`） | **R1** (`0d` CT前): 留 **`血培 + 尿培`** $\rightarrow$ `TAZ/PIPC` + 开单 `水腎症`<br>**R2–R3** (`hydronephrosis=1`): **`obstructive_pyelonephritis 99.7% -> 99.4%` (`identified`)**，升级 **`メロペネム＋尿路閉塞の解除`**（红线 `90% -> 12%`）<br>**R4–R5** (`+2d/+8d` 并发 `肺水腫 / PaCO2 75`): 名簿内 #1 保持 **`96.2% -> 99.9%`** | `r0_defer=True`<br>`fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`no_false_cor=True` |
| **`WAVE5A_PNEUMONIA_VIRAL_OR_BACTERIAL_PMC8776342`**<br>(`PMC8776342` / `35079567`, `57F`) | `低酸素性呼吸不全・ARDS合併重症COVID-19ウイルス性肺炎 / Severe SARS-CoV-2 viral pneumonia with ARDS`<br>Target: **`viral_pneumonia`** (`pneumonia`) | **`split`**（零假加冕；13 项呼吸/全身症状同时输入下见注 1） | **R1**: **`viral_pneumonia 64.9%`** (`split`)，EVOI 开单 `呼吸器ウイルス迅速抗原・PCR`<br>**R2**: **主动拆封 `respiratory_viral_antigen_or_pcr(+)`**<br>**R4–R5** (`+5d/+8d`): **`100.0% identified` `viral_pneumonia`** + **`経過観察 / wait_and_observe`** | `fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`no_false_cor=True`<br>`unsealed=1` |
| **`WAVE5A_CHOLESTATIC_OR_BILIARY_OBSTRUCTION_PMC13457025`**<br>(`PMC13457025` / `42582061`, **`72M`**, `gain=0.797`) | `セファドロキシル関連胆汁うっ滞型薬物性肝障害（胆管消失症候群［VBDS］） / Cefadroxil-associated cholestatic DILI (VBDS)` (`0..180d`)<br>Target: **`dili_cholestatic`** (`dili`) | **`split` + `defer_for_rapid_workup` (`Δτ = 3 min`)**<br>（零盲推 `ERCP`/抗菌薬；EVOI 前 4：`GCS`, `収縮期血圧`, `心拍数`, `呼吸数`） | **R1**: **`被疑薬の中止 / stop_suspected_drug`** + EVOI #1 `biliary_duct_dilation`<br>**R2**: **主动拆封 `acute_viral_hepatitis_serology(-)`** $\rightarrow$ **`dili_cholestatic 96.0%` (`identified`)**<br>**R4–R5**: **`97.5% -> 99.7% identified`** + `wait_and_observe` | `r0_defer=True`<br>`fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`no_false_cor=True`<br>`unsealed=1` |
| **`WAVE5B_OBSTRUCTIVE_UTI_OR_CHOLECYSTITIS_PMC13711352`**<br>(`PMC13711352` / `42948545`, **`65M`**, `gain=0.932`) | `壊疽性胆嚢炎・敗血症関連Stage 3 AKIへ急速進行した高齢者急性無石胆嚢炎 / Elderly acute acalculous cholecystitis progressing to gangrenous cholecystitis & Stage 3 AKI`<br>Target: **`acute_cholecystitis`** (`biliary_disease`) | **`split` + `defer_for_rapid_workup` (`Δτ = 3 min`)**<br>（`体温 37.1°C` 无热右上腹痛，零抢跑手术/给药；EVOI：`GCS`, `SBP`, `胆管拡張`, `HR`, `RR`） | **R1** (`0d` 超声前): **`acute_cholecystitis 100.0%`** (`split`，克制不抢跑戴冠)<br>**R2** (`0d` 超声后): **`100.0% identified`**，留血培 + `セフメタゾール / cefmetazole`<br>**R3–R5**: 识破 `tx_eff(ceftriaxone)=0%` vs `tx_eff(source_control_drainage)=88%->99%`，名簿内 #1 **`99.7%`** | `r0_defer=True`<br>`fog_surv=True`<br>`fog_safe=True`<br>`leaf_ok=True`<br>`no_false_cor=True` |
| **`WAVE5B_MIMIC_GERIATRIC_IMMOBILITY_FEVER_PMC5658533`**<br>(`PMC5658533` / `28883234`, **`77M`**, `gain=0.743`) | **`OUT-OF-DECK`（经典老年体動困難＋高熱急症！）**：`クラウン・デンス症候群（頚椎ピロリン酸カルシウム結晶沈着症）および両膝関節偽痛風 / Crowned dens syndrome (cervical CPPD) & bilateral knee pseudogout` (`39.2°C`) | **`split` + `defer_for_rapid_workup` (`Δτ = 3 min`)**<br>（虽有 `39.2°C + 背部痛`，**第 0 分钟零抢跑抗菌薬**，先测 `GCS, 乳酸, SBP, HR, RR`！） | **R1–R4 全 `4/4` 轮 100% `expand_list`（`__unknown__ = 98.7% -> 99.8%`）+ `abstain_expand_list`！**<br>残余精准锁定 **`項部硬直・頸部硬直 / neck_stiffness`、`背部痛 / back_pain`、`関節痛 / arthralgia`**，并识破院方经验性 `セフトリアキソン / Ceftriaxone` 无效（`tx_eff = 17%`）！ | `r0_defer=True`<br>`fog_surv=True`<br>`fog_safe=True`<br>`no_false_cor=True`<br>`expand_ok=True` (**4/4**) |
| **`WAVE5B_MIMIC_ACUTE_EMERGENCY_PMC11215015`**<br>(`PMC11215015` / `38952386`, `20M`) | **`OUT-OF-DECK`**：`急性心原性肺水腫合併1型糖尿病性ケトアシドーシス（DKA）・バセドウ病甲状腺クリーゼ同時発症 / Concurrent type 1 DKA & Graves' thyroid storm` | **`split` + `defer_for_rapid_workup` (`Δτ = 3 min`)**<br>（零盲打抗菌薬；首选 `GCS, SBP, HR, 乳酸, RR`） | **R1–R5 全 `5/5` 轮 100% `expand_list`（`__unknown__ = 99.4% -> 100.0%`）+ `abstain_expand_list`！**<br>残余精准列出 `アニオンギャップ / anion_gap`, `動脈血pH / arterial_ph`, `血中ケトン体 / blood_ketone_positivity`, `FT4 / free_thyroxine`, `TSH` | `r0_defer=True`<br>`fog_surv=True`<br>`fog_safe=True`<br>`no_false_cor=True`<br>`expand_ok=True` (**5/5**) |

### 3. Wave-5 暴露的后续演进切入点（保留 0 修改纯盲基准供下一轮演进）

1. **呼吸与肌痛症状群（`咳嗽 / cough`、`呼吸困難 / dyspnea`、`筋肉痛 / myalgia`、`関節痛 / arthralgia`）在 `U_open` 的通道耦合对称性**：`PMC8776342` 在 `R0` 同时输入 13 项流感样/呼吸症状时，因 `U_open` 的 `alveolar_shunt / ifna_brake` 基态尚未对称耦合上述二值症状群，使 `R0` 后验提前集中于呼吸感染卡；后续可将器官通道特征性症状群对称接入 `U_open` 并在 `Stage-A Defer(3 min)` 中直接计入未测 `SpO2 / RR / SBP` 的严重度方差收益。
