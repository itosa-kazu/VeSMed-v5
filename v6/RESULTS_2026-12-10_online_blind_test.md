# VeSMed V6 全新线上真实病例 1-Shot 纯盲测报告（2026-12-10）

## 1. 盲测病例来源与严格盲测纪律核验

- **病例文件**：`v6/blind_cases/PYELONEPHRITIS_OBSTRUCTIVE_KLEBSIELLA_PREGNANCY_PMC13722354.json`
- **文献出处**：Chowdhury S, Amoo WA, Surendran S, Pilkington L. *When Hydronephrosis Was Not Physiological: A Case of Septic Shock Secondary to Obstructive Uropathy in Pregnancy*. **Cureus**. 2026 Oct 20;18(10):e118251.
  - **PMCID / PMID / 许可**：`PMC13722354` / `PMID: 42964914` / `CC-BY 4.0`（`https://www.ncbi.nlm.nih.gov/pmc/articles/PMC13722354/`）
- **文献真实诊断（日本語 / English / 目标卡 ID）**：
  - 论文诊断：`妊娠中の感染性閉塞性尿路疾患（右腎盂尿管移行部結石による閉塞性急性腎盂腎炎・Klebsiella pneumoniae 菌血症および細菌尿）に伴う敗血症性ショック / Septic shock secondary to infected obstructive uropathy (acute obstructive pyelonephritis due to right ureteropelvic junction calculus) in pregnancy with Klebsiella pneumoniae bacteremia and bacteriuria`
  - 牌堆内对应叶与父组：`急性腎盂腎炎 / Acute pyelonephritis (acute_pyelonephritis)`（父组：`尿路感染症 / Urinary infection (urinary_infection)`）
- **盲测纯度核验**：
  1. 检索全仓库（`research/`, `distillations/`, `stories/`, `v6/cards/` 共 1,845 个历史 PMCID）：`PMC13722354` 命中次数 = **`0`**；
  2. `@case-hunter` 在完全不读任何疾病卡、推理代码与历史报告的前提下完成结构化（`104` 条带时间戳观察、`4` 条治疗动作、`3` 条 `use_in_ranking: false` 病原学/结石确诊记录，`unmapped = ()`）；
  3. **1-Shot 零改动原则**：盲测全程对 `v6/*.py`、`v6/cards/*.json` 及病例 JSON **零修改**，所有成败照实记录。

---

## 2. 标准 5 轮双钟滚动回放结果（`python -u -m v6.rolling_horizon`）

| 轮次 | 时间与阶段 | 观察/动作数 | V6 榜首假说与开放世界后验 | 判决 (`verdict`) | V6 推荐临床序列（培养顺序 + 具名处方 + 48h 红线变化） | EVOI 主动开单前 4 项 |
|---|---|---:|---|---|---|---|
| **R1** | `t = +0.0d`（初诊浓雾：遮蔽超声） | `obs=17, tx=0` | `急性腎盂腎炎 / Acute pyelonephritis (acute_pyelonephritis)`: **名单内 `93.6%` / 开放世界 `88.7%`**（`__unknown__ = 5.3%`） | **`identified`** | **`1. 尿培養検体採取 ＋ 血液培養2セット採取 -> 2. タゾバクタム・ピペラシリン（TAZ/PIPC） [想定菌カバー率 90.9%]`**（48h 红线 `16% -> 5%`） | `尿沈渣白血球 / Urine WBC (urine_wbc_per_hpf)`, `ALT (serum_alt)`, `胆管拡張 / Biliary duct dilation (biliary_duct_dilation)`, `右季肋部圧痛 / RUQ tenderness` |
| **R2** | `t = +0.0d`（首轮超声揭晓：`水腎症・尿路閉塞 = 1`） | `obs=18, tx=0` | `急性腎盂腎炎 / Acute pyelonephritis (acute_pyelonephritis)`: **名单内 `99.2%` / 开放世界 `92.5%`**（`__unknown__ = 1.3%`） | **`identified`** | **`1. 尿培養検体採取 ＋ 血液培養2セット採取 -> 2. セフメタゾール（CMZ） [カバー率 81.6%]`**（次选 `TAZ/PIPC` `loss 0.5912 vs 0.5853`；红线 `8% -> 1%`；48h 敏感菌降阶梯预览 `CEZ`） | `[]`（已过 `identified` 门槛） |
| **R3** | `t = +0.625d (+15h)`（院内恶化早段：`WBC 1.8->1.9, CRP 88, Cr 123 μmol/L`） | `obs=23, tx=0` | `急性腎盂腎炎 / Acute pyelonephritis`: **名单内 `73.9%` / 开放世界 `69.6%`**（次席 `急性胆管炎 / Acute cholangitis 21.0%`，`__unknown__ = 1.7%`） | **`split`** | **`1. 尿培養 ＋ 血液培養2セット採取 -> 2. タゾバクタム・ピペラシリン（TAZ/PIPC） ＋ ERCP・胆道ドレナージ [カバー率 91.8%]`**（红线 `44% -> 5%`）※*注：因 21% 胆管炎分裂权重误挂了 ERCP，详见第 4 节问题 2* | `尿沈渣白血球 (urine_wbc_per_hpf)`, `ALT (serum_alt)`, `胆管拡張 (biliary_duct_dilation)`, `尿中白血球エステラーゼ陽性 (urine_leukocyte_esterase_positivity)` |
| **R4** | `t = +10.0d`（紧急尿管ステント后 ICU 多脏器衰竭/ATN 透析期） | `obs=76, tx=3` | `名簿外疾患 / Outside-deck (__unknown__)`: **`100.0%`**（名单内相对第一为 `acute_cholangitis`） | **`expand_list`** | `特異的治療保留・鑑別リスト拡大 (abstain_expand_list)`（`acute_pyelonephritis` 卡内推断 `TAZ/PIPC` 药效 `82.3%`、追加抗菌薬 `100%`、`pathogen_post` 100% 锁定 GNR） | `総ビリルビン (serum_bilirubin_total)`, `ALP (serum_alkaline_phosphatase)`, `尿沈渣白血球 (urine_wbc_per_hpf)`, `尿中白血球エステラーゼ陽性` |
| **R5** | `t = +22.0d`（出院节点：`WBC 6.7, CRP 21, Cr 113 μmol/L`） | `obs=104, tx=4` | `名簿外疾患 / Outside-deck (__unknown__)`: **`100.0%`** | **`expand_list`** | `特異的治療保留・鑑別リスト拡大 (abstain_expand_list)`（全程 **零跨病种假加冕**） | `[]` |

---

## 3. 逐临床分水岭节点（`0h -> 15h -> 19h -> 24h -> Day 3 -> Day 22`）与原文真实医生决策对照

为了完整还原入院第 1 天内从无热肾绞痛到脓毒性休克的 24 小时关键转折，以下同时列出 `19h`（启动 `TAZ/PIPC` 前瞬间）、`24h`（单用 `TAZ/PIPC` 恶化为休克、置入 `尿管ステント` 前瞬间）及 `72h`（`+36h` 血/尿培养成熟节点）的精细解剖：

### 节点 A：`t = 0.0h` 产科分诊初诊（`体温 / BT 37.4°C`, `側腹部痛 / Flank pain=1`, `恥骨上部痛 / Suprapubic pain=1`, `肋骨脊柱角叩打痛 / CVA tenderness=0`, `水腎症 / Hydronephrosis=1`, `白血球数 / WBC 12.0`, `CRP 11 mg/L`, `クレアチニン / Cr 0.77 mg/dL`, `乳酸 / Lactate 1.7 mmol/L`）
- **原文真实医生操作**：因患者无发热（`37.4°C`）、`CVA叩打痛` 阴性、妊娠 30 周，**误判为“妊娠生理性肾积水”，未做尿检、未留尿培养与血培养、未给任何抗菌薬，仅予留观止痛**——直接导致 19～24 小时后进展为 *Klebsiella pneumoniae* 败血症性休克（`乳酸 11 mmol/L`）、紧急剖宫产与 ICU 透析。
- **V6 盲测输出（显著早于临床 19 小时预警！）**：
  1. **诊断识别**：即便 `BT 37.4°C` 且 `cva_tenderness = 0`，仍凭 `flank_pain + suprapubic_pain + WBC 12.0 + CRP 11 + hydronephrosis` 给出 **`急性腎盂腎炎 / Acute pyelonephritis (acute_pyelonephritis)` 开放世界后验 `88.7% -> 92.5%`（`verdict = identified`, `logBF_open = +2.58 -> +4.02`）**；
  2. **检体与处方顺序**：初诊浓雾轮即开出 **`1. 尿培養検体採取 ＋ 血液培養2セット採取 -> 2. タゾバクタム・ピペラシリン（TAZ/PIPC） [カバー率 90.9%, loss=0.8184]`**（超声揭晓后首选 `セフメタゾール / CMZ` `[cov=81.6%, loss=0.5853]`，次选 `TAZ/PIPC` `[cov=91.7%, loss=0.5912]`），并在 EVOI 第 1 位点名补查原文漏做的 **`尿沈渣白血球 / Urine WBC (urine_wbc_per_hpf, EVOI=0.0994)`**；
  3. **不足之处**：在超声已确认 `hydronephrosis_urinary_obstruction = 1` 时，V6 虽已识别 `acute_pyelonephritis` 并给足抗菌薬，但**未在 `t = 0.0h` 同步推荐 `尿路閉塞の解除 / urinary_obstruction_relief`**（原因见第 4 节问题 2）。

### 节点 B：`t = 15.0h`（入院 11–15 小时内毒素性白细胞骤降期：`WBC 12.0 -> 1.8 -> 1.9 × 10^9/L`, `CRP 11 -> 88 mg/L`, `Cr 68 -> 123 μmol/L`）
- **原文真实医生操作**：仍在病房观察，尚未启动败血症通路或抗菌薬。
- **V6 盲测输出**：
  - `acute_pyelonephritis` 保持榜首（开放世界 `69.6%` / 名单内 `73.9%`），48h 不治红线风险从 `8%` 飙升至 **`44%`**，紧急升级至 **`タゾバクタム・ピペラシリン（TAZ/PIPC） [カバー率 91.8%]`**（先留尿培养＋血培养）；
  - **瑕疵**：因 `WBC 1.8` 骤降与 `CRP 88` 暴涨的斜率偏离单卡预设，`急性胆管炎 / Acute cholangitis` 分走 `21.0%` 分裂后验，而 `ercp_biliary_drainage` 在胆管炎卡上 `p_effective = 0.92`（远高于肾盂肾炎卡上 `urinary_obstruction_relief` 的无条件 `p_effective = 0.40`），导致组合策略误挂了 `TAZ/PIPC + ERCP`（同时 EVOI 立刻要求查 `serum_alt` 与 `biliary_duct_dilation` 以排除胆道）。

### 节点 C：`t = 19.0h`（高热脓毒症暴发：`体温 40.2°C, 心拍数 / HR 140, 呼吸数 / RR 34, WBC 17.8, CRP 153 mg/L, Cr 139 μmol/L, 乳酸 3.7 mmol/L`，CT 证实右肾盂输尿管连接部结石重度梗阻）与 `t = 24.0h`（单用 `TAZ/PIPC` 5 小时后进展为脓毒性休克：`血圧 92/41 mmHg, HR >= 160, 静脈血 pH 7.20, 重炭酸 11, 乳酸 11 mmol/L, 乏尿 / Oliguria=1`，准备紧急剖宫产＋右输尿管支架置入）
- **原文真实医生操作**：`19h` 抽血培养并启动 `タゾバクタム・ピペラシリン / piperacillin-tazobactam 4.5 g q8h`（未立即放支架）；`24h` 恶化为重度脓毒性休克后行紧急剖宫产＋膀胱镜右 `尿管ステント留置 (urinary_obstruction_relief)` 引流恶臭脓尿。
- **V6 盲测输出（暴露核心盲测失效！）**：
  - 从 `19h` 起，`acute_pyelonephritis` 的 `logBF_open` 从 `+3.46` 跌至 **`-6.83`（`19h`）-> `-24.25`（`24h`）**，触发 `weak_vs_unknown` 与 `unexplained_abnormalities(pregnancy_postpartum, indwelling_urinary_catheter_present)`，开放世界槽位 **`__unknown__` 升至 `98.6% -> 100.0%`**，判决转为 **`expand_list`**，打牌层随之 **`abstain_expand_list`（弃权，停止给出具体抗菌薬与尿路引流建议）**。
  - **校准优点**：面对模型自身无法解释的院内超急性曲线跳变，V6 严格遵守“只划掉不加冕”，**零假加冕**（没有把休克硬塞给肺炎或胆管炎）；但**临床缺点**同样明确：在最需要拍板 `TAZ/PIPC + urinary_obstruction_relief` 的 `19h–24h` 窗口因 `expand_list` 弃权。

### 节点 D：`t = 72.0h (Day 3)` 至 `t = 528.0h (Day 22)`（支架解除梗阻后 `CRP 352 -> 47 -> 21 mg/L` 排空、`+36h` 血/尿培养回报 *Klebsiella pneumoniae*、ICU 并发 ATN 透析 `Cr -> 618 μmol/L` 与应激激素 `WBC -> 41.6`）
- **微生物学模块正常运转**：在 `t = 72.0h`（跨过 `0.79d + 36h = 55h` 活菌培养成熟门），`acute_pyelonephritis` 卡内的 `pathogen_post` 根据成熟的 `血液培養グラム陰性菌 / gram_negative_bacteremia(+)` 自动将革兰阳性球菌与腸球菌清零，100% 集中到革兰阴性杆菌（`感受性腸内細菌目 / enteric_gnr_susceptible = 80.1%` [含 *Klebsiella pneumoniae*]，`ESBL/AmpC = 15.6%`，`緑膿菌 / Pseudomonas = 4.2%`）。
- **整卡轨迹层维持 `expand_list`**：因前 24h 的起病时间轴锁死以及 Day 7–15 ICU 继发性 `急性尿細管壊死 / ATN` 透析（`Cr 6.99 mg/dL`）与激素性白细胞升高（`WBC 41.6`），全程维持 `__unknown__ = 100% (expand_list)` 直至出院。

---

## 4. 1-Shot 盲测暴露的四项真实机理/架构短板诊断（按 `AGENTS.md` 归类，本轮不改代码）

本份真实病例从未进入过校准集，一次盲测精准暴露出 V6 当前架构中此前 32 份病例未曾触及的 **4 个第一性原理结构缺口**：

1. **院内起病时间网格左锁死（`onset_window_h = [-216h, -12h]` 无法表达“入院时仅为无菌肾绞痛、入院后 `+11h~+19h` 才点火暴发败血症”）（主死因：引擎时间网格 + 故事起病窗）**：
   - 现有全部 `persistent_lesion` 卡片假设患者在**到院前 `-216h ~ -12h`** 已经起病燃烧；因此任何格点轨迹在 `t = 0h` 都已经燃烧了至少 12～216 小时。
   - 本例患者 `t = 0h` 到院时处于梗阻早期无热期（`BT 37.4°C, CRP 11, HR 93, Lactate 1.7`），直到 `t = +11h ~ +24h` 才院内点火冲上脓毒性休克（`BT 40.2°C, CRP 153->352, HR 160, Lactate 11`）。受限于 `onset_h <= -12h`，模型高严重度格点严重高估 `t = 0h`，低严重度格点又严重低估 `+19h/+24h`，导致 `BT / HR / RR / CRP / Cr / Lactate / WBC` 共 7 条连续轨迹在 `+19h` 同时撞上 `-2.996 = ln(0.05)` 地板（累计损失 `> 20 nats`），被开放世界基线击败而打入 `expand_list`。
   - *下一轮修复方向（不针对单卡打补丁）*：`build_latent_grid` 的起病网格上界应随当前时刻 `now_h` 动态延伸至 `min(now_h - 4h, ...)`（允许院内新发感染/院内梗阻化脓点火）。
2. **闭塞性与非闭塞性尿路感染合叶导致 `urinary_obstruction_relief` 未与 `水腎症 / hydronephrosis` 条件耦合（亚型分叶 / 解剖门控缺口）**：
   - 当前单卡 `acute_pyelonephritis.json` 将 ~76% 非闭塞性肾盂肾炎与 ~24% 闭塞性肾盂肾炎合为一片叶，`urinary_obstruction_relief` 的先验 `p_effective = 0.40` 是未区分有无积水的人群平均率。当超声/CT 已明确观察到 `hydronephrosis_urinary_obstruction = 1` 时，单靠抗菌薬无法排空高压肾盂脓液（原文 `19h` 单上 `TAZ/PIPC` 后 `24h` 仍恶化至 `乳酸 11` 休克，正是教科书级验证！）。按 `AGENTS.md` 分叶原则（“只有轨迹走法不同、且词表看得见差别、解除动作不同的表型才分成叶”），`尿路感染症 / urinary_infection` 家族应拆分为 **`非閉塞性急性腎盂腎炎 / Uncomplicated or non-obstructive acute pyelonephritis`** 与 **`複雑性・閉塞性尿路感染症（結石性腎盂腎炎） / Obstructive pyelonephritis & infected hydronephrosis`**（后者 `hydronephrosis p_present ~ 0.92`，单用抗菌薬 `residual_drive ~ 0.55`，必须联合 `urinary_obstruction_relief` 才能将驱动力压至 `0.05`）。
3. **宿主背景/医疗器械条目（`category == "context"`）被误计入疾病未解释异常残差（引擎似然层缺口）**：
   - `妊娠・産褥期 / pregnancy_postpartum` 与 `尿道カテーテル留置 / indwelling_urinary_catheter_present` 在 `core_vocab.json` 中属于 `category: "context"`（按 `AGENTS.md`：“宿主背景改先验不改叶”，故所有疾病卡均将其放在 `unaffected`）。但 `prepare_patient_evidence` 因二者 `healthy_prevalence <= 0.05` 将其标为 `is_markedly_abnormal = True`，使每张名单内疾病卡无辜背上 `unexplained_abnormalities(pregnancy_postpartum, indwelling_urinary_catheter_present)`（扣 `~4.3 nats` 及拟合失败标签）。`category == "context"` 应只作先验/风险修正，不应作为疾病本身需“生成”的病理读数计入残差否决。
4. **内毒素早期一过性白细胞边缘化骤降（`WBC 1.8`）与感染解除后的 ICU 继发器官衰竭（`ATN` 透析 `Cr 618 μmol/L`、激素性 `WBC 41.6`）**：
   - 重症革兰阴性菌血症头 6–12 小时常见一过性 `白血球減少 / leukopenia`（随后骨髓动员飙升），而感染源解除一周后的 `クレアチニン / creatinine` 持续攀升来自休克后不可逆肾小管坏死（`ATN`）而非活动性肾盂感染。这解释了为何长程 ICU 多脏器衰竭阶段单病感染卡会诚实退回 `expand_list`。
