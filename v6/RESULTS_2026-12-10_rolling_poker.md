# VeSMed V6 双钟并行・动态迷雾打牌与拆信封收敛报告（2026-12-10）

## 1. 本轮落地的架构升级（4,648 个纯手写机理神经网络权重参数）

1. **8 张 Weight-Space 多层 `ReLU` 疾病卡 + 4 个器官水龙头多层 `ReLU` 网络（共 4,648 参数，零优化器训练）**：
   - 将 `dili` 父组按教科书 R 比值拆为两张神经机制卡：`肝細胞障害型薬物性肝障害 / Hepatocellular DILI` (`dili_hepatocellular`, 258 参数) 与 `胆汁うっ滞型・混合型薬物性肝障害 / Cholestatic or mixed DILI` (`dili_cholestatic`, 258 参数)；
   - 修平 `細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical)` (`bacterial_pneumonia`, 230 参数) 重症败血症期的轻度反应性 `肝逸脱酵素（血清AST・ALT） / liver transaminases` 硬上限门（`<= 0.072`）与 SIADH `低ナトリウム血症 / hyponatremia` 对称性，并消除 `急性胆管炎 / Acute cholangitis` (`acute_cholangitis`, 129 参数) 的肝坏死通道三重计分；
   - **自适应跨月多尺度时间轴**（`v6/inference.py` + `v6/fast_kernel.py`）：自动追溯跨月给药起点（最远 `-3600h` = 150 天）并区分迅速停药缓解与停药后迁延自持型 `DILI` 双分支。
2. **床旁快速一锤定音检验“待开单密封信封”（`v6/orderable_assays.json` + `v6/rolling_horizon.py`）**：
   - 新增 4 项床旁可开单迅速检验（不改动封存的 `vocab/core_vocab.json`）：
     - `尿中レジオネラ抗原陽性 / Legionella urinary antigen positivity` (`legionella_urinary_antigen`)
     - `尿中肺炎球菌抗原・喀痰グラム陽性双球菌陽性 / Pneumococcal urinary antigen or sputum Gram-positive diplococci` (`pneumococcal_rapid_antigen`)
     - `呼吸器ウイルス迅速抗原・PCR陽性 / Respiratory viral rapid antigen or PCR positivity` (`respiratory_viral_antigen_or_pcr`)
     - `急性肝炎ウイルスIgM抗体・RNA陽性（HAV・HBV・HEV） / Acute viral hepatitis IgM or RNA positivity` (`acute_viral_hepatitis_serology`)
   - **严格信封规则**：只提取真实 PMC 文献 `confirmatory_evidence`（原本 `use_in_ranking: false`）里实际做过的检验结果，开局完全密封；**只有当模型的 Decision-Flip EVOI 主动点名开单该检查时，才在对应时间步拆开信封并喂入后续推理**。
3. **碰真实病例前的硬考题与合成自检满分通过**：
   - `tests/v6`（含生理浴缸 U1–U10、4D 网格单调性、双相神经表达力、动态拆信封单元测试）：**`13/13 PASS`**；
   - `python -m v6.selfcheck`（8 张神经卡合成互认 + 删真父组测试）：**叶层 Top-1 = `8/8`，父组 Top-1 = `8/8`，删掉真父组后 `expand_list` = `8/8`，假加冕 = `0/8`（100% 满分）**。

---

## 2. 双钟并行・逐时间步动态迷雾打牌全量评测结果（`python -m v6.evaluate_rolling`）

### 2.1 三批共 32 份多阶段真实 PMC 病例汇总

| 评测队列 | 样本量 | 核心动态博弈与防假加冕指标 | 结果 |
|---|---:|---|---|
| **[1] 名单内呼吸 + 胆道多日病例**（`pneumonia` + `biliary_disease`） | 11 例 | 迷雾全程真父组存活率 / 终局父组 Top-1 / 终局叶层 Top-1 / **零假加冕率** | **`11/11 (100%)` / `11/11 (100%)` / `9/11 (81.8%)` / `11/11 (0% 假加冕)`** |
| **[1] 名单内全队列**（含 5 例跨月/ICU 复杂 `DILI`） | 16 例 | 迷雾假说存活率 / 终局父组 Top-1 / 终局叶层 Top-1 / **零假加冕率** | **`13/16 (81.3%)` / `12/16 (75.0%)` / `9/16 (56.3%)` / `15/16 (93.8%)`** |
| **[3] 名单外高相似临床近邻**（3 例 `肺血栓塞栓症`、`急性E型肝炎`、`薬剤熱`、`急性膵炎` 等） | 10 例 | **`expand_list` 拒答率 / 零叶层假加冕率 / 零盲目侵入操作安全率** | **`9/10 (90.0%)` / `10/10 (100% 零假加冕!)` / `9/10 (90.0%)`** |
| **[4] 全新未触碰 Virgin Sequential Cohort 4**（首次开封多日肝胆/败血症病例） | 6 例 | **零叶层假加冕率**（含 `遷延性胆汁うっ滞型急性A型肝炎`、`重症急性B型肝炎`、`胆石性急性膵炎` 等极近邻） | **`5/6 (83.3%)`**（唯一 1 例误加冕为尚未入牌堆的右季肋部 `クレブシエラ肝膿瘍 / Klebsiella liver abscess` $\rightarrow$ `急性胆嚢炎`） |

---

## 3. 四个标志性“双钟动态打牌”实况回放（验证圣杯闭环）

### 回放 A：浓雾保命覆盖 $\rightarrow$ EVOI 主动点名拆信封 $\rightarrow$ 100% 确诊并精准降阶梯
**病例**：`PNEUMONIA_ATYPICAL_LEGIONELLA_PMC12022464`（真实诊断：レジオネラ肺炎 / Legionella pneumonia，`legionella_pneumonia`）
- **Round 1（`t = 0.0d` 初诊浓雾：仅有症状、体征与首轮血象，无胸部 CT、信封全封）**：
  - **信念**：`parent = pneumonia (99.9%)`，叶层诚实报 **`split`**（`legionella_pneumonia 84.0%` vs `bacterial_pneumonia 16.0%`）；
  - **72h 打牌动作**：因 16% 定型细菌性肺炎若漏盖有高危红线风险（不治 48h 红线风险 `87%`），模型打出 **`β-ラクタム系抗菌薬 + 非定型カバー抗菌薬` 联合覆盖**（将 48h 红线风险从 **`87%` 压至 `11%`**）；
  - **EVOI 主动开单第 1 名**：**`尿中レジオネラ抗原陽性 / Legionella urinary antigen` (`legionella_urinary_antigen`)**！
- **Round 2（`t = 0.0d` 拆开模型点名的真实信封：`legionella_urinary_antigen(+)`、`respiratory_viral_antigen_or_pcr(-)` + 胸部影像）**：
  - **信念坍缩**：从 `split (84.0%)` 瞬间收敛至 **`identified`（`100.0%` レジオネラ肺炎 / Legionella pneumonia `legionella_pneumonia`）**；
  - **动态改牌（精准降阶梯）**：推荐策略立即从双药联合撤掉不必要的 `β-ラクタム系抗菌薬`，切换为精准单药 **`非定型カバー抗菌薬（マクロライド・キノロン等）の開始 / start_atypical_coverage`**（红线风险降至 `6%`）！
- **Rounds 3–5（`+1d -> +6d -> +9d` 给药后随访）**：
  - 锁死半衰期浴缸追踪退热与化验回落，推断已用药物实际起效概率 **`94% -> 98% -> 100%`**，48h 红线风险归 `0%`，稳守 `経過観察 / wait_and_observe`。

### 回放 B：拆出阴性抗原证伪错叶 + 诚实捕获原文真实病毒合并感染
**病例**：`PNEUMONIA_BACTERIAL_CAP_PMC13402538`（真实诊断：重症肺炎球菌性大葉性肺炎＋ライノ／エンテロウイルス重複感染 / Severe pneumococcal lobar pneumonia with viral coinfection，`bacterial_pneumonia`）
- 此前静态封死版曾被 `legionella_pneumonia (97.4%)` 抢走第 1 名；
- 在双钟滚动牌局中，模型拆开信封拿到 **`legionella_urinary_antigen(-)`** 后当场证伪 `legionella_pneumonia`，终局将 **`細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical)` (`bacterial_pneumonia`) 推回第 1 名（`61.7%`，`parent = pneumonia 100%`）**，并从 `CRP 595 -> 87 -> 12.6 mg/L` 的 19h 半衰期排空轨迹算出 **`start_betalactam_antibiotics` 起效概率 = `74%`**（而 `start_atypical_coverage` 仅 `26%`）！

### 回放 C：从次日化验动态轨迹识破“初始抗菌薬无效（0%）”并确认引流起效（100%）
**病例**：`CHOLECYSTITIS_ACUTE_PTGBD_PMC5043169`（真实诊断：急性胆嚢炎 / Acute cholecystitis，`acute_cholecystitis`）
- **Rounds 1–2（`t = 0.0d` 入院初诊）**：`100.0% identified` 为 `急性胆嚢炎 / Acute cholecystitis` (`acute_cholecystitis`)，先给 `β-ラクタム系抗菌薬 / start_betalactam_antibiotics`；
- **Rounds 3–5（`+2d -> +9d -> +16d`）**：看到第 0 天用上抗菌薬后第 1～2 天高热与 `白血球数 / WBC`、`CRP / C-reactive protein` 反而继续冲顶直至施行 `経皮経肝胆嚢ドレナージ（PTGBD）`，器官浴缸直接从斜率推断出：**`start_betalactam_antibiotics` 起效后验 = `0%`**，而 **`胆嚢摘出・胆嚢ドレナージ（PTGBD） / cholecystectomy_or_gallbladder_drainage` 起效后验 = `95% -> 100%`**！

### 回放 D：跨月慢起 `DILI` 的自适应时间窗恢复与“停药未即刻缓解”识破
**病例**：`DILI_CAPMATINIB_PMC11834120`（真实诊断：カプマチニブ肝細胞障害型薬物性肝障害 / Capmatinib hepatocellular DILI，`dili_hepatocellular`）
- 消除 `-504h` 硬截断后，在患者真正因黄疸与 `血清ALT / serum ALT = 1,721 U/L` 入院就诊的节点（**Round 3，`t = +73d`，停用 `カプマチニブ / capmatinib` 2 周后仍未缓解**），模型精准收敛至 **`parent = dili (100.0%)`、`肝細胞障害型薬物性肝障害 / Hepatocellular DILI` (`dili_hepatocellular = 88.6%`)**，同时从停药 14 天肝酶仍居高不下的轨迹推断出 **`stop_suspected_drug` 迅速缓解分支概率 = `0%`**（完全吻合原文“单靠停药未缓解、需加用 N-アセチルシステイン”的真实病程），并在 EVOI 中主动点名开单 **`急性肝炎ウイルスIgM抗体・RNA陽性` (`acute_viral_hepatitis_serology`)** 排查病毒性肝炎！
