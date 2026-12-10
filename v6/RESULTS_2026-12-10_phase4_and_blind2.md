# VeSMed V6 Phase-4 第一性原理演进验证、`PMC13722354` 校准重放与全新在线真实病例 `PMC13773744` 一发盲测报告（2026-12-10）

本报告记录 VeSMed V6 Phase-4 四项第一性原理升级的独立零补丁审计（Zero-Patch Audit）、28 项全量单元测试与 10 卡合成自检、已降为**校准集（Calibration Set）**的 `PMC13722354` 全病程重放，以及在**零代码/零卡片/零权重修改**条件下对全新在线获取的 2026 年 11 月真实文献病例 `PMC13773744` 的**严格一发盲测（1-Shot Unedited Blind Test）**。遵循 `AGENTS.md` 规范，只有盲测数字计入盲测成绩，校准集与盲测集严格分列，所有医学名词均以 **日本語 + English (+ ID)** 书写。

---

## 一、零补丁代码与卡片审计（Zero-Patch Code & Card Audit）

独立逐行审查了 Phase-4 变更的全部代码、权重与疾病机制卡：

- **尿路感染家族教科书分型（`v6/cards/acute_pyelonephritis.json`, `v6/cards/obstructive_pyelonephritis.json`）**：
  - `urinary_infection` 父组下按动力学与解除动作差异拆为两片叶子：`非閉塞性急性腎盂腎炎 / Non-obstructive acute pyelonephritis (acute_pyelonephritis)` 与新增第 10 张卡 `閉塞性尿路感染症・結石性腎盂腎炎（感染性水腎症） / Obstructive pyelonephritis & infected hydronephrosis (obstructive_pyelonephritis)`。
  - 自动化全扫描确认 10 张卡内 **0 处具体抗菌薬名**、**0 处偏好标签**（`first_line` / `preferred` / `gold_standard` / `recommended_treatment`）。`obstructive_pyelonephritis` 纯粹以物理机制表达闭塞腔内蓄脓（单纯抗菌薬 `residual_drive = 0.54–0.65`，而 `尿路閉塞の解除（尿管ステント・腎瘻） / Relief of urinary obstruction [urinary_obstruction_relief]` 使 `residual_drive -> 0.10, p_effective = 0.94`）。
- **双时间尺度器官水龙头慢状态与源头控制组合博弈（`v6/boxes.py`, `v6/physiology.py`, `v6/weights/organ_faucets.json`, `v6/poker_decision.py`）**：
  - 骨髓动员慢状态 `marrow_mobilized`（半衰期 `16.0h`）与缺血性肾小管坏死慢再生状态 `tubular_injury`（损伤半衰期 `8.0h`、上皮再生半衰期 `192.0h = 8d`）全部通过固定积分器接入 `organ_faucets.json` 的纯 ReLU 权重矩阵 `(W, b)`，无任何疾病 ID 分支。
  - `v6/poker_decision.py` 通过双动作独立分支有效性与闭塞脓腔未引流残留物理量评估 `("start_betalactam_antibiotics", "urinary_obstruction_relief")` 与 `("start_betalactam_antibiotics", "cholecystectomy_or_gallbladder_drainage")`，并在 `rank_next_tests_poker` 中采用次模贪心面板选择（Submodular Greedy Panel Selection），无任何 `if hydronephrosis: return stent` 硬编码规则。
- **时间平移不变起病网格、宿主背景因果分离与正交双病叠加（`v6/fast_kernel.py`, `v6/inference.py`, `v6/open_world.py`）**：
  - 当 `now_h > 4.0h` 时自动追加围入院/院内急性点火网格点（`t_onset >= -2.0h`）及对称的开放世界院内点火包络 `env_inhosp`；
  - `category == "context"` 上游宿主背景项（如 `妊娠・産褥期 / Pregnancy or postpartum [pregnancy_postpartum]`、`尿道カテーテル留置 / Indwelling urinary catheter [indwelling_urinary_catheter_present]`、`糖尿病 / Diabetes mellitus [diabetes_mellitus]`）作为因果图上游边界条件 $C \to D$，在 `unaffected` 卡上对数贝叶斯因子严格为 `0.0`，永不进入 `residual_items`；
  - 同父组双病并发候选对由病原谱余弦正交度（`< 0.50`）或不同 `driver_mode` 第一性原理判定，自然允许 `細菌性肺炎（定型肺炎）＋レジオネラ肺炎 / Bacterial pneumonia (typical) + Legionella pneumonia (bacterial_pneumonia+legionella_pneumonia)` 与 `細菌性肺炎（定型肺炎）＋ウイルス性肺炎 / Bacterial pneumonia (typical) + Viral pneumonia (bacterial_pneumonia+viral_pneumonia)`，同时阻止同菌群包含亚型重复计分；
  - 全仓库扫描确认 **0 处 `PMC13722354` / `PMC13773744` / `case_id` 特判**。

---

## 二、Phase-4 涌现单元测试（`tests/v6/test_phase4_emergence.py`）与全量回归门禁

新建并运行 `tests/v6/test_phase4_emergence.py`（`P1`–`P5`），连同既有 4 个测试文件共 **28 项测试 100% 通过**（`Ran 28 tests in 30.550s — OK`）：

| 测试编号 | 临床与数学验证目标 | 实测结果 | 状态 |
| :--- | :--- | :--- | :--- |
| **Test P1** | 超声前尿路败血症（`体温 / body_temperature 39.4°C`, `CRP / serum_crp 175 mg/L`, `膿尿 / urine_wbc_per_hpf 70`, `側腹部痛 / flank_pain = 1`）：父层先锁定 `尿路感染症 / Urinary tract infection (urinary_infection)`，EVOI 主动开单 `水腎症・尿路閉塞 / Hydronephrosis or urinary obstruction (hydronephrosis_urinary_obstruction)`；`hydronephrosis = 1` 收敛至 `obstructive_pyelonephritis` 并联用 `<antibiotic> + urinary_obstruction_relief`（不含 `ERCP`）；`hydronephrosis = 0` 收敛至 `acute_pyelonephritis` 并单用抗菌薬（不放支架） | 超声前 `parent_verdict = identified`（`urinary_infection > 85%`），`hydronephrosis_urinary_obstruction` 进入 Top EVOI；`=1` 时 `obstructive_pyelonephritis > 90%` + `companion = ("urinary_obstruction_relief",)`；`=0` 时 `acute_pyelonephritis >= 88%` + `companion = ()` | **PASS** |
| **Test P2** | 入院时平稳无热（`t = 0h`: `体温 37.3°C, CRP 10 mg/L, 乳酸 / serum_lactate 1.5 mmol/L`）、院内 `t = +18h` 急性点火（`体温 40.1°C, CRP 155 mg/L, 乳酸 4.2 mmol/L, 水腎症 = 1, 側腹部痛 = 1`）的时间平移不变识别 | `verdict = identified`，`top_hypothesis = obstructive_pyelonephritis`，`__unknown__ < 0.20`，MAP 起病时刻落入围入院点火区（`>= -6.0h`） | **PASS** |
| **Test P3** | 上游宿主背景项 `category == "context"`（`妊娠・産褥期 / pregnancy_postpartum = 1`、`尿道カテーテル留置 / indwelling_urinary_catheter_present = 1`）因果中性检验 | 全部 10 张卡上 `item_log_bf == 0.0`（`< 1e-12`），`residual_items` 零误报，`__unknown__` 后验完全不变 | **PASS** |
| **Test P4** | 双时间尺度器官物理：(a) 超急性内毒素冲击（`il6_push = 1.75, direct_shock = 0.85`）早期 `2–10h` `エンドトキシン血管内マージネーション白血球減少 / Endotoxemic leukopenia` 与 `30–48h` `骨髄動員性白血球増多 / Marrow-mobilized leukocytosis`；(b) `12h` 休克脉冲解除后 `+72h` `虚血性急性尿細管壊死 / Post-shock ischemic ATN` 滞后高肌酐 | (a) `2–10h` `白血球数 / white_blood_cell_count` 谷值 `< 4.5 × 10^9/L`，`30–48h` 峰值 `> 14.0 × 10^9/L`；(b) 休克解除 `+72h` `クレアチニン / serum_creatinine > 2.2 mg/dL`，非休克轻度炎症峰值 `< 1.2 mg/dL` | **PASS** |
| **Test P5** | 10 卡器官水龙头硬约束扫描（`verify_organ_hard_constraints()`）与 10 卡合成互认 / 删真父组零假加冕自检（`python -m v6.selfcheck`） | `leaf top-1 = 10/10`（`97.7%–100.0%`），`parent top-1 = 10/10`，删真父组 `expand_list = 10/10`，`false coronation = 0/10` | **PASS** |

---

## 三、校准集重放验证：`PMC13722354`（Calibration Set — 不计入盲测指标）

- **病例标识**：`v6/blind_cases/PYELONEPHRITIS_OBSTRUCTIVE_KLEBSIELLA_PREGNANCY_PMC13722354.json`（*Cureus* 2026 Aug 25; `PMC13722354` / `PMID: 42995432`, CC-BY 4.0；妊娠 32 周 25 岁女性，右侧输尿管结石合并肺炎克雷伯菌 *Klebsiella pneumoniae* 菌血症性 `閉塞性尿路感染症・結石性腎盂腎炎（感染性水腎症） / Obstructive pyelonephritis & infected hydronephrosis [obstructive_pyelonephritis]`）。
- **数据集性质声明**：该病例已在 Phase-3 盲测后用于诊断四项结构性缺口，依 `AGENTS.md` 规则现严格归入**校准集（Calibration Set）**。

### 逐小时临床里程碑校准对比（Phase-3 vs Phase-4）

| 临床节点 | Phase-3（旧 9 卡）判决与出牌 | Phase-4（10 卡）叶层 / 父层判决与后验 | Phase-4 推荐检体、源头控制与抗菌薬方案 |
| :--- | :--- | :--- | :--- |
| **`0h` 超声前**（初诊浓雾：`側腹部痛`, `体温 37.3°C`, `CRP 10.1`, `膿尿`） | `acute_pyelonephritis` `88.7%` (`split`) | `verdict = split`, `parent_verdict = identified`（`urinary_infection = 97.1%`：`obstructive_pyelonephritis 70.8%` vs `acute_pyelonephritis 27.7%`, `__unknown__ = 1.4%`） | **EVOI #1**: `水腎症・尿路閉塞 / hydronephrosis_urinary_obstruction (+0.0803)`；先留 `尿培養 / urine_culture_positivity` + `血液培養 / blood_culture_positivity`；`pregnancy_postpartum` 零残余误报 |
| **`0h` 超声揭晓后**（`hydronephrosis_urinary_obstruction = 1`） | `acute_pyelonephritis` `92.5%` (`identified`)，无支架策略 | **`verdict = identified`**（`obstructive_pyelonephritis = 98.8%`, `urinary_infection = 99.8%`, `__unknown__ = 0.12%`） | 先留尿培养+血培养 -> `セファゾリン / Cefazolin` 或 `セフメタゾール / Cefmetazole + 尿路閉塞の解除（尿管ステント・腎瘻） / urinary_obstruction_relief`（比医院实际支架置入早 24 小时，**零 `+ ERCP`**） |
| **`+15.0h` 院内高热起病**（`体温 39.2°C, HR 132`） | 未单列（`+19h` 起跌入 `expand_list`） | **`verdict = identified`**（`obstructive_pyelonephritis = 99.0%`, `__unknown__ = 0.01%`, `log_bf_vs_unk = +9.22`） | 先留尿培养+血培养 -> `cefmetazole+urinary_obstruction_relief` |
| **`+19.0h` 脓毒性休克（给药前）**（`体温 40.3°C, SBP 82, 乳酸 3.6, WBC 1.8`） | `expand_list`（`__unknown__ = 98.6%`） | **`verdict = identified`**（`obstructive_pyelonephritis = 100.0%`, `__unknown__ = 0.00%`, `log_bf_vs_unk = +16.31`, `MAP onset = -8.0h`） | 先留尿培养+血培养 -> **`メロペネム＋尿路閉塞の解除 / meropenem+urinary_obstruction_relief` (#1, 覆盖率 `94%`)**、`タゾバクタム・ピペラシリン＋尿路閉塞の解除 / piperacillin_tazobactam+urinary_obstruction_relief` (#2, 覆盖率 `91%`) |
| **`+19.5h ~ +23.8h` 已给 `TAZ/PIPC` 但尚未置入输尿管支架** | `expand_list` + 误拼 `+ ercp_biliary_drainage` | **`verdict = identified`**（`obstructive_pyelonephritis = 100.0%`, `__unknown__ = 0.00%`, `log_bf_vs_unk = +16.49`） | **`piperacillin_tazobactam+urinary_obstruction_relief` (#1)** —— 识别单纯给药无法排空结石后高压脓尿，持续要求紧急输尿管支架减压（**零 `+ ERCP`**） |
| **`+24.5h` 紧急剖宫产 + 右侧输尿管支架置入后** | `expand_list`（`__unknown__ = 100%`） | **`verdict = identified`**（`obstructive_pyelonephritis = 100.0%`, `__unknown__ = 0.06%`） | **`経過観察（新規介入なし） / Watchful waiting (wait_and_observe)`**（有效抗菌薬与机械解除均已到位，不再追加冗余操作） |
| **`+72h (Day 3)` 至 `+528h (Day 22)` ICU ATN 与恢复期**（`WBC 1.8 -> 27.6 -> 8.1`, `Cr 618 -> 94 μmol/L`） | `expand_list`（`__unknown__ = 100%`） | **`verdict = identified`** 全程保持 `100.0%`（`__unknown__ = 0.00%`, `MAP onset = -2.0h`, `log_bf_vs_unk = +9.65 -> +18.96`） | 72h 血/尿培养革兰阴性杆菌成熟后 `pathogen_post` 100% 集中于革兰阴性杆菌，推断 `urinary_obstruction_relief` 有效率 `88.5%`、联合抗菌薬有效率 `100.0%`（减压前单用 β-ラクタム 独立有效率仅 `23.2%`） |

---

## 四、全新在线真实文献病例一发盲测：`PMC13773744`（1-Shot Unedited Blind Test）

### 1. 文献来源与盲测隔离审计

- **病例文件**：`v6/blind_cases/PNEUMONIA_COINFECTION_PNEUMOCOCCAL_LEGIONELLA_PMC13773744.json`
- **文献出处**：Petrusevska-Marinkovic S et al., *Case Report: Community-acquired pneumonia due to coinfection with Streptococcus pneumoniae and Legionella pneumophila*, **Frontiers in Medicine (Lausanne)**, 2026 Nov 3; 13:1929111 (`PMCID: PMC13773744`, `PMID: 43047353`, CC-BY 4.0)。
- **仓库零先验核验**：全仓库 `research/`、`distillations/`、`stories/`、`v6/cards/`、`v6/weights/` 检索 `PMC13773744`、`43047353`、`1929111` 均为 **`0` 命中**；由独立 `@case-hunter` 在不读取任何 `v6/` 代码或卡片的条件下完成结构化，验证器在 `P1`–`P5` 全部通过后**一发原样运行，期间及之后对 `v6/` 做 0 字节修改**。
- **真实论文诊断**：**肺炎球菌（*Streptococcus pneumoniae*）およびレジオネラ・ニューモフィラ血清群1（*Legionella pneumophila* serogroup 1）の重複感染による重症市中肺炎・敗血症 / Severe community-acquired pneumonia and sepsis due to coinfection with *Streptococcus pneumoniae* and *Legionella pneumophila* serogroup 1**（预期目标假说：`細菌性肺炎（定型肺炎）＋レジオネラ肺炎 / Bacterial pneumonia (typical) + Legionella pneumonia [bacterial_pneumonia+legionella_pneumonia]`，父组：`肺炎 / Pneumonia [pneumonia]`），病程第 2–5 天合并既有心不全 / heart failure + 新規発症心房細動 / new-onset atrial fibrillation（静注アミオダロン / intravenous `amiodarone` 投与）+ 横紋筋融解症 / rhabdomyolysis 所致急性トランスアミナーゼ著増（Day 4 `AST 9,780 U/L, ALT 3,011 U/L, LDH 9,980 U/L` → Day 9 急降至 `AST 164 U/L`）及全身ステロイド併用下 Day 9 `白血球数 / white_blood_cell_count 22.8 × 10^9/L`。

### 2. 一发盲测逐轮实测表（`python -u -m v6.rolling_horizon` 原生输出）

| 轮次与临床时刻 | 可见证据 (`obs` / `tx` / 新拆封) | 叶层 / 双病假说 Top-2 与后验 | 父组后验与判决 (`verdict` / `parent_verdict`) | 治疗前检体与推荐治疗方案 (`Poker`) | Decision-Flip EVOI 主动开单 Top-4 | 耗时 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`R1` `t=+0.0d` 初诊浓雾（遮蔽胸部影像与病原学，给药前）** | `obs=49, tx=0`（高热 `>39°C`, `SpO2 <=90%`, `PaO2 59`, `膿性痰`, `胸膜性胸痛`, `頭痛`, `筋肉痛`, `暗赤色尿`, `CRP 300`, `Na 127`, `CK 368`, `Lymph 3%`, 口服 `cefixime` 不应） | **1. `bacterial_pneumonia+legionella_pneumonia` (`78.8%`)**<br>2. `legionella_pneumonia+viral_pneumonia` (`17.9%`)<br>*(单卡第1: `legionella_pneumonia`)* | `pneumonia = 100.0%`, `__unknown__ = 0.0%`<br>`verdict = split`<br>`parent_verdict = identified` | **1. 检体**: `血液培養2セット採取 / blood_culture_positivity` (`EVOI_pre +0.0576 > post +0.0002`)<br>**2. 方案**: **`タゾバクタム・ピペラシリン＋アジスロマイシン / piperacillin_tazobactam+azithromycin`**（覆盖率 `94.5%`，红线风险 `100% -> 15%`；院方实给 `ceftriaxone+azithromycin` 排第 5，覆盖率 `89.5%`） | 1. `プロカルシトニン / serum_procalcitonin (+0.0555)`<br>2. **`尿中レジオネラ抗原陽性 / legionella_urinary_antigen (+0.0337, flip 40.6%)`**<br>3. **`尿中肺炎球菌抗原・喀痰双球菌 / pneumococcal_rapid_antigen (+0.0297, flip 25.3%)`**<br>4. `呼吸器ウイルス迅速抗原・PCR / respiratory_viral_antigen_or_pcr (+0.0164)` | `1417 ms` |
| **`R2` `t=+0.0d` 首轮影像与迅速抗原拆封（给药前）** | `obs=53, tx=0`<br>**主动拆封**: `legionella_urinary_antigen(+)` + 双侧 `pulmonary_consolidation=1`, `pleural_effusion=1` | **1. `bacterial_pneumonia+legionella_pneumonia` (`83.3%`)**<br>2. `legionella_pneumonia+viral_pneumonia` (`16.4%`) | `pneumonia = 100.0%`, `__unknown__ = 0.0%`<br>**`verdict = coinfection_identified`**<br>`parent_verdict = identified` | **1. 检体**: `blood_culture_positivity` (`+0.0596 > +0.0006`)<br>**2. 方案**: **`piperacillin_tazobactam+azithromycin` (`94.5%`)**（第 2 名 `ceftriaxone+levofloxacin 94.2%`） | 1. `serum_procalcitonin (+0.0456)`<br>2. **`pneumococcal_rapid_antigen (+0.0302, flip 25.8%)`**<br>3. `respiratory_viral_antigen_or_pcr (+0.0000, IG 0.180)`<br>4. `すりガラス影 / ground_glass_opacity` | `1353 ms` |
| **`R3` `t=+2.0d` 病程演进 +2d（已用 `CTRX + AZM`）** | `obs=73, tx=2`（`CRP 300 -> 389`, `WBC 10.9`, `Cr 147 μmol/L`, `CK 757`, `AST 1,379, ALT 529, LDH 1,348`；**注：Day-2 喀痰 BioFire PCR 未被提取器拆封**） | 1. `legionella_pneumonia+viral_pneumonia` (`94.3%`)<br>2. `bacterial_pneumonia+legionella_pneumonia` (`4.7%`) | `pneumonia = 100.0%`, `__unknown__ = 0.0%`<br>`verdict = coinfection_identified`<br>`parent_verdict = identified`<br>`tx_eff(azithromycin) = 39.1%` | 误推追加 `抗ウイルス薬の開始 / start_antivirals`（因 `CTRX+AZM` 已在场且病毒 PCR 阴性信封未能拆开） | 1. `serum_procalcitonin (+0.5765)`<br>2. **`respiratory_viral_antigen_or_pcr (+0.5453, flip 41.3%)`**<br>3. `間質性肺陰影 / interstitial_lung_disease (+0.3371)`<br>4. `急性肝炎ウイルスIgM・RNA / acute_viral_hepatitis_serology (+0.0510)` | `2301 ms` |
| **`R4` `t=+4.0d` 病程演进 +4d（心原性/アミオダロン肝酵素尖峰）** | `obs=95, tx=2`（CTPA `肺塞栓なし / pulmonary_embolus_on_cta = 0`, `ground_glass_opacity = 1`; `CRP 389 -> 256`; `AST 9,780, ALT 3,011, LDH 9,980`） | 1. `legionella_pneumonia+viral_pneumonia` (`91.4%`)<br>2. `bacterial_pneumonia+legionella_pneumonia` (`7.9%`) | `pneumonia = 100.0%`, `dili = 0.0%`, `__unknown__ = 0.0%`<br>`verdict = split`<br>`tx_eff(azithromycin) = 73.5%` | 仍推 `start_antivirals`；同时单卡拟合诚实告警 `claimed_trajectory_mismatch(serum_alt, serum_ast)` 并将肝酶/心肌标志物列入残余所见 | 1. **`respiratory_viral_antigen_or_pcr (+0.3290, flip 60.0%)`**<br>2. `経皮的酸素飽和度 / oxygen_saturation (+0.2883)`<br>3. `serum_procalcitonin (+0.2282)`<br>4. `acute_viral_hepatitis_serology (+0.0376)` | `2714 ms` |
| **`R5` `t=+9.0d` 终局恢复期（Day 10 化验）** | `obs=114, tx=2`（`CRP -> 46 mg/L`, `Cr -> 70 μmol/L`, `CK -> 120`, `AST -> 164, ALT -> 511`, ステロイド下 `WBC 22.8`） | 1. `legionella_pneumonia+viral_pneumonia` (`65.5%`)<br>2. `legionella_pneumonia` (`33.8%`)<br>*(单卡第1: `legionella_pneumonia 100%`)* | `pneumonia = 100.0%`, `__unknown__ = 0.0%`<br>`verdict = split`<br>`parent_verdict = identified`<br>**`tx_eff(azithromycin) = 100.0%`** | **`経過観察（新規介入なし） / Watchful waiting (wait_and_observe)`**（48h 红线风险 `0% -> 0%`） | `EVOI = 0.0`（信息熵最高为 `respiratory_viral_antigen_or_pcr`, `IG = 0.429 nats`） | `2568 ms` |

### 3. 一发盲测涌现亮点（Genuine First-Principles Emergences）

1. **初诊浓雾与首轮拆封即精准锁定同父组双细菌重叠感染（`bacterial_pneumonia+legionella_pneumonia`）**：
   - 在 **R1（尚无胸片、尚无尿抗原与 PCR）**，引擎凭典型定型肺炎症候群（`膿性痰 / purulent_sputum = 1` + `胸膜性胸痛 / pleuritic_chest_pain = 1`）与典型レジオネラ症候群（`激しい頭痛 / headache = 1`、`筋肉痛 / myalgia = 1`、`暗赤色尿 / dark_urine = 1`、`CK 368 U/L`、`ナトリウム / serum_sodium 127 mmol/L`、`リンパ球分画 / lymphocyte_fraction 3%`、`CRP 300 mg/L`）的正交叠加，第一名直接推出 **`細菌性肺炎（定型肺炎）＋レジオネラ肺炎 / Bacterial pneumonia (typical) + Legionella pneumonia`（`78.8%`）**，并在 EVOI Top-4 中同时点名开单 `尿中レジオネラ抗原陽性 / legionella_urinary_antigen` 与 `尿中肺炎球菌抗原・喀痰グラム陽性双球菌陽性 / pneumococcal_rapid_antigen`！
   - 在 **R2** 主动拆开 `legionella_urinary_antigen(+)` 并纳入双肺实变与胸腔积液后，**`bacterial_pneumonia+legionella_pneumonia` 上升至 `83.3%` 并达成 `coinfection_identified`** —— 没有因为レジオネラ尿抗原阳性就遗漏合并的定型细菌性肺炎（肺炎球菌）特征。
2. **两阶段“先血培养、后双覆盖抗菌薬”临床顺序自发涌现**：
   - R1 与 R2 均先要求 `血液培養2セット採取 / blood_culture_positivity`（给药前 48h 净 EVOI `+0.0596` vs 给药后灭菌衰减至 `+0.0006`），随后推荐典型+非典型双覆盖方案 **`タゾバクタム・ピペラシリン＋アジスロマイシン / Piperacillin-tazobactam + Azithromycin`（覆盖率 `94.5%`）**（院方实际使用的 `セフトリアキソン＋アジスロマイシン / Ceftriaxone + Azithromycin` 排第 5，覆盖率 `89.5%`；因患者门诊口服第 3 代头孢 `セフィキシム / cefixime` 失败且病情危重，模型微幅优选抗耐药谱更宽的 `TAZ/PIPC + AZM` 或 `CTRX + LVFX`，完全符合重症 CAP 临床药理学逻辑）。
3. **极端合并症肝酶风暴（`AST 9,780 U/L, ALT 3,011 U/L`）与激素白细胞反跳（`WBC 22.8`）下的有界意外稳健性**：
   - Day 4 出现心不全 + 心房細動静注 `amiodarone` + 横紋筋融解症所致的超急性转氨酶尖峰（`AST 9,780 U/L, ALT 3,011 U/L, LDH 9,980 U/L`）时，引擎**既未误判为原发性薬物性肝障害（`dili = 0.0%`, `log_bf_unk = -46.16`），也未崩盘跌入 `__unknown__`（`pneumonia = 100.0%`, `__unknown__ = 0.0%`）**；
   - 同时在 R4 通过 `claimed_trajectory_mismatch(serum_alt, serum_ast)` 将叶层 `verdict` 从 `coinfection_identified` 诚实降级为 `split`，把 `serum_ast`、`serum_alt`、`serum_ldh`、`serum_creatine_kinase`、`nt_pro_bnp`、`serum_troponin` 全部单列进 `residual_items`（且在 EVOI 中顺带点名 `急性肝炎ウイルスIgM抗体・RNA陽性 / acute_viral_hepatitis_serology` 排查并发急性肝损伤），待 Day 9 `CRP -> 46 mg/L`、`AST -> 164 U/L` 后推断 `azithromycin` 有效率达 `100.0%` 并收敛至 `経過観察 / wait_and_observe`。
4. **宿主背景 `context` 零误罚**：`糖尿病 / diabetes_mellitus = 1`、`最近の抗菌薬使用 / recent_antibiotic_exposure = 1`、`免疫不全 / immunosuppression = 0` 全程未进入任何卡片的 `residual_items`。

### 4. 一发盲测暴露的真实缺口与失败分类（按 `AGENTS.md` 四分类照实记录）

在 **R3（Day 2）至 R5（Day 9）**，双病后验从 R2 正确的 `bacterial_pneumonia+legionella_pneumonia (83.3%)` 漂移至 `legionella_pneumonia+viral_pneumonia (94.3% -> 91.4% -> 65.5%)`，导致 R3 与 R4 不必要地建议追加 `抗ウイルス薬の開始 / Start antivirals (start_antivirals)`。根因核查如下（属**词表/信封适配器覆盖缺口 + 双病治疗下动力学近似**耦合）：

1. **`v6/rolling_horizon.py::extract_sealed_envelope` 漏提了 `confirmatory_evidence` 中两项 Day-2 喀痰マルチプレックス PCR（BioFire Pneumonia Panel）结果（Harness / 词表映射缺口）**：
   - **漏提项 A（呼吸器ウイルス PCR 阴性）**：病例 JSON 第 277–281 行已明确结构化 `"mapped_axis_id": "respiratory_viral_antigen_or_pcr"`, `"day": 2`, `"result": "negative"`（原文：`"No other bacterial or viral pathogens were identified on the sputum PCR panel"`）。尽管引擎在 R1、R2、R3（`EVOI = +0.5453, p_flip = 41.3%`）、R4（`EVOI = +0.3290, p_flip = 60.0%`）连续主动开单索要 `respiratory_viral_antigen_or_pcr` 以决定是否真的需要抗病毒药，但 `extract_sealed_envelope` 未读取 `mapped_axis_id` 字段，且正则要求文本出现具体病毒属种名（`sars-cov-2|influenza|rsv|...`），导致该阴性结果始终未能拆封入场。
   - **漏提项 B（肺炎球菌 *Streptococcus pneumoniae* PCR 阳性 `10^7 copies/mL`）**：原医院无肺炎球菌尿抗原试剂，采用喀痰 BioFire マルチプレックス PCR 检出 `Streptococcus pneumoniae (10^7 copies/mL)`（Day 2）。而 `extract_sealed_envelope` 对 `pneumococcal_rapid_antigen` 仅匹配 `("urinary antigen", "urine antigen", "rapid antigen", "diplococci", "binax")`，未覆盖下呼吸道细菌マルチプレックス PCR（或词表尚缺独立的下呼吸道细菌核酸/培养确认轴）。
2. **双有效抗菌薬在场时的 R3–R4 双病动力学权衡（模型层可改进点）**：
   - 在 `ceftriaxone + azithromycin` 自 Day 0 已同时覆盖 `bacterial_pneumonia` 与 `legionella_pneumonia` 的前提下，患者 Day 2 `CRP` 惯性升至 `389 mg/L`、`白血球数 / white_blood_cell_count` 仅 `10.9 -> 10.7 × 10^9/L` 且 Day 3 胸部 CT 检出 `すりガラス影 / ground_glass_opacity = 1`。在缺少上述两项 Day-2 PCR 拆封约束时，叠加一张不受抗菌薬压制且具 `ifna_brake`（压制白细胞冲高）和 `ground_glass_opacity` 的 `viral_pneumonia` 比叠加已被 `ceftriaxone` 压制的 `bacterial_pneumonia` 获得了更高的似然。修复 `extract_sealed_envelope` 对 `mapped_axis_id` 与喀痰 PCR 的识别后，此例即应降为校准集，需再抽新盲测病例验证。

---

## 五、结论汇总

1. **零补丁与回归门禁**：全部 10 张疾病机制卡、器官水龙头神经网络权重与推断/博弈引擎通过零补丁审计；**28/28 单元测试**与 **10/10 `v6.selfcheck` 合成自检（0/10 误戴冠）**全部 100% 通过。
2. **校准集 `PMC13722354`**：Phase-3 暴露的院内点火锁死、闭塞性与非闭塞性肾盂肾炎混池、`context` 背景项误罚、超急性白细胞减少与休克后 ATN 肌酐滞后四项问题已由第一性原理彻底解决，全病程 `0h`（超声后）至 `Day 22` **100% 稳定识别 `obstructive_pyelonephritis`** 并在支架置入前准确联用 `piperacillin_tazobactam+urinary_obstruction_relief`（零 `+ ERCP`）。
3. **全新一发盲测 `PMC13773744`**：初诊即以 **`78.8% (R1) -> 83.3% coinfection_identified (R2)`** 命中真实文献的 **細菌性肺炎（定型肺炎）＋レジオネラ肺炎 / Bacterial pneumonia + Legionella pneumonia** 双细菌重叠感染，自发涌现“先血培养、后双覆盖抗菌薬（`TAZ/PIPC + AZM`）”及主动拆封 `尿中レジオネラ抗原 / legionella_urinary_antigen(+)`，并在 Day 4 `AST 9,780 U/L` 极端合并症冲击下保持 `pneumonia = 100%`（`__unknown__ = 0%`, `dili = 0%`）与 Day 9 `wait_and_observe` 安全收敛；同时诚实暴露出 `extract_sealed_envelope` 漏提 `mapped_axis_id` 阴性病毒面板与喀痰肺炎球菌 PCR 所致的 R3–R4 病毒叠加漂移，作为下一轮迭代的明确切入点。
