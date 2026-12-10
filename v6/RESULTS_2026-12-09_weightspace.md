# VeSMed V6 真灰箱（Weight-Space Neural Grey-Box）盲测与对比报告（2026-12-09）

## 1. 架构升级：从手写死公式 / 单峰折线 $\rightarrow$ 全神经网络权重盒（4,446 个纯手写机理权重参数）

本版彻底移除 `v6/physiology.py` 与 `v6/rust_core/src/lib.rs` 中所有写死的 Hill / 饱和公式，并将全部 7 张疾病卡从“3 参数单峰折线包络”升级为**真正的 Weight-Space Programming 多层 `ReLU` 神经网络权重盒（`MLP: W, b`，全程零优化器、零梯度拟合、零病例接触）**：

### 1.1 公共器官水龙头神经网络组（`v6/weights/organ_faucets.json`，共 **2,825** 个权重参数）
| 具名器官权重盒 | 拓扑 (`activation="relu"`) | 参数量 | 权重内部编码的核心生理电路 |
|---|---|---:|---|
| `shock_domino` | `4 -> 11 -> 1` | 67 | 轻中症严格输出 `0.0`；越过红线后由高 `IL-6 / interleukin-6`、重度 `肺胞シャント / alveolar shunt`、`直接ショック / direct shock` 或劇症 `肝細胞壊死 / hepatocyte necrosis` 触发低灌流ショック多米诺 |
| `inflammation_marrow` | `7 -> 21 -> 48 -> 7` | 1,567 | 8 组错位阈值平行亚室神经元并联实现 `CRP / C-reactive protein` 全局 4D 单调性与静息零点（`1.0 mg/L`）、`トシリズマブ / tocilizumab` 阻断比 `6.12% <= 10%`（U8a）、`I型インターフェロン（IFN-α） / type I interferon` 抑制 `CRP ~55%` 与 `プロカルシトニン / procalcitonin ~85%`、双致热原发热与 `解熱薬 / antipyretics` 70% 阻尼 |
| `hepatobiliary` | `6 -> 9 -> 22 -> 8` | 485 | 胆道瞬时背压差神经元 `relu(biliary_stasis - 0.85 * biliary_adapted)` 自动生成早期 `血清ALT / serum ALT`・`血清AST / serum AST` 尖峰后回落，以及ショック继发 `虚血性肝炎 / ischemic hepatitis` |
| `cardiorespiratory_renal` | `7 -> 8 -> 29 -> 12` | 706 | 折线逼近 S 型酸素解離曲線（`経皮的酸素飽和度［SpO2］ / oxygen saturation`、`動脈血酸素分圧［PaO2］ / arterial PaO2`、`P/F比 / PaO2/FiO2 ratio`）、ショック性血圧低下与 `乳酸 / serum lactate` 攀升、`慢性腎臓病 / chronic kidney disease` 基线偏移及 `血小板数 / platelet count` 消耗 |

### 1.2 7 张独立隔离盲蒸的疾病神经网络卡（`v6/cards/*.json`，共 **1,621** 个权重参数）
每个子代理仅凭**英日病名**独立编写 `5 维输入 -> 2 层隐藏层 -> 6 维生理通道` 的多层 `ReLU` 权重矩阵：

| disease_id | 日本語病名 | English name | parent_group | MLP 拓扑 | 参数量 | 权重内部实现的非线性机制亮点 |
|---|---|---|---|---|---:|---|
| `bacterial_pneumonia` | 細菌性肺炎（定型肺炎） | Bacterial pneumonia (typical) | `pneumonia` | `5 -> 12 -> 8 -> 6` | 230 | 肝変期实变低氧滞后于急性高热、突破低酸素性肺血管攣縮阈值门、重症迁延菌血症ショック双门控 |
| `legionella_pneumonia` | レジオネラ肺炎 | Legionella pneumonia | `pneumonia` | `5 -> 12 -> 8 -> 6` | 230 | 细胞内增殖多叶浸润爬升、非胆汁淤积性肝逸脱酵素漏出、`β-ラクタム系抗菌薬 / beta-lactams` 完全无效 vs `非定型カバー抗菌薬 / atypical coverage` 解除 |
| `viral_pneumonia` | ウイルス性肺炎 | Viral pneumonia (influenza, COVID-19, RSV) | `pneumonia` | `5 -> 14 -> 8 -> 6` | 258 | **严重度依赖双相错峰**：轻中症高 `IFN-α` 压低 `WBC`/`PCT` 并错时自限消退；重症第 5～10 病日开启二次高 `IL-6` 风暴与 `急性呼吸窮迫症候群（ARDS） / ARDS` |
| `acute_cholangitis` | 急性胆管炎 | Acute cholangitis | `biliary_disease` | `5 -> 10 -> 7 -> 6` | 185 | 胆管静脈逆流阈值门、**单用 `抗菌薬 / antibiotics` 部分压低菌血症但隐藏神经元继续托住机械性 `胆汁うっ滞 / biliary stasis` 直至 `ERCP・胆道ドレナージ / ERCP or biliary drainage`**、重症レイノルズ五徴ショック门 |
| `acute_cholecystitis` | 急性胆嚢炎 | Acute cholecystitis | `biliary_disease` | `5 -> 12 -> 8 -> 6` | 230 | 轻症 >72h 大網被覆阻尼、反应性 `胆汁うっ滞 / biliary stasis <= 0.26` 与胆嚢床肝刺激 `<= 0.10` 硬封顶、TG18 Grade III 壊疽穿孔ショック门 |
| `biliary_obstruction` | 肝外胆管閉塞（非感染性） | Extrahepatic biliary obstruction (non-infectious) | `biliary_disease` | `5 -> 12 -> 8 -> 6` | 230 | 纯 `biliary_stasis` 跨周/跨月蓄积与毛细胆管分泌压软饱和，屏蔽全身炎症通道（`CRP = 1.0 mg/L`） |
| `dili_acute` | 薬物性肝障害 | Drug-induced liver injury | `dili` | `5 -> 14 -> 8 -> 6` | 258 | 急性過敏型与跨月代謝蓄積型双时钟耦合、重症 Hy's Law 高ビリルビン耦合、被疑薬中止（dechallenge）快速消炎阻尼 |

---

## 2. 碰真实病例前的硬考题与合成自检（`v000` 零病例接触）

- **12 项生理硬考题与打牌决策单元测试（`tests/v6/`）**：**`12/12 PASS`**（耗时 `0.23 s`，多维单调性网格扫描 `Violations = []`）。
- **合成轨迹互认与删真父组自检（`python -m v6.selfcheck`）**：
  - 叶层排第一：**`7/7`**（7 张卡全部 `identified`）；
  - 父组排第一：**`7/7`**；
  - **删掉真父组后：假加冕 = `0/7`（0.0%）**，`expand_list = 6/7`，`split = 1/7`。

---

## 3. 真实 PMC 文献病例盲测结果（同集对比简配版 + 全新 Virgin Blind Cohort 3）

> **严格盲法说明**：本次全部 8 个权重编写子代理均**零病例接触**（属于 Weight-Space Programming 的 **第 0 版 `v000` 纯机理盲写**，尚未进行任何基于练习病例的权重迭代），且未改动 `v6/inference.py` 的任何判决阈值。除了在原 Cohort 1（21 例）与 Cohort 2（26 例）上与简配公式版做同集对照外，额外抽取了此前从未运行、从未打开过的 **Virgin Blind Cohort 3（6 例新名单内 + 10 例高相似临床近邻名单外疾病）** 做首次纯盲测。

### 3.1 同集对照（Cohort 1 & Cohort 2）+ 全新盲测（Virgin Cohort 3）汇总表

| 数据集与核心指标 | 简配版 V6（手写死公式 + 3 参数单峰卡） | **真灰箱 V6 `v000`（4,446 参数纯手写神经网络权重盒）** |
|---|---|---|
| **Cohort 1 名单内（14 例）：父组 Top-1** | **11/14 (78.6%)** | **11/14 (78.6%)** |
| Cohort 1 名单内：叶层 Top-1 | 9/14 (64.3%) | 8/14 (57.1%) |
| Cohort 1 名单内：**正确加冕（Identified Correct）** | 4/14 | **5/14**（旧引擎三大顽疾：合并未控 `糖尿病 / DM`、PTGBD 前 `抗菌薬` 未效、3 日短期 `アジスロマイシン / azithromycin DILI` 全部正确 `identified`） |
| Cohort 1 名单外（7 例危重病）：**`expand_list` / 假加冕** | **7/7 (100%) / 0/7** | **7/7 (100%) / 0/7** |
| **Cohort 2 名单内（9 例）：父组 Top-1** | **8/9 (88.9%)** | **8/9 (88.9%)** |
| Cohort 2 名单内：叶层 Top-1 / 正确加冕 | 6/9 / 4/9 | 5/9 / 3/9 |
| Cohort 2 名单内：**跨父组假加冕** | 1/9（慢起 `リラグルチド DILI` 假加冕给 `レジオネラ肺炎`） | **0/9**（慢起 `リラグルチド DILI` 诚实拒答报 `expand_list`，消除了跨父组假加冕！） |
| Cohort 2 名单外（17 例罕见病）：**`expand_list` / 叶假加冕** | 16/17 (94.1%) / 0/17 | **15/17 (88.2%) / 1/17** |
| **Virgin Blind Cohort 3（全新 6 例名单内）：父组 Top-1** | 未测 | **6/6 (100.0%)** |
| Virgin Blind Cohort 3（全新 6 例名单内）：叶层 Top-1 | 未测 | **3/6 (50.0%)**（其余 3 例均在同一 `pneumonia` 父组内） |
| **Virgin Blind Cohort 3（全新 10 例高相似近邻名单外）：`expand_list`** | 未测 | **8/10 (80.0%)**（叶假加冕 `1/10`） |
| **端到端单病例平均耗时（诊断 + 72h 顺推 + 全词表 EVOI）** | ~380 ms | **364.4 ms**（大量病例仅 **52 ～ 140 ms**，纯矩阵乘与旧版一样快！） |

### 3.2 全新 Virgin Blind Cohort 3（16 例首次开封真实 PMC 病例）逐例表现亮点
1. **3 例高迷惑度 `肺血栓塞栓症 / Pulmonary embolism`（呼吸困难、低氧、胸膜痛、胸水、ショック——极易伪装 `肺炎 / pneumonia`）**：
   - `PULMONARY_EMBOLISM_MASSIVE_ULTRASOUND_DVT_PMC5128386`（広範型肺血栓塞栓症 / Massive pulmonary embolism）$\rightarrow$ **`expand_list`（`P(unknown) = 99.8%`，51.9 ms）**；
   - `PULMONARY_EMBOLISM_SYNCOPE_SHOCK_PMC9912511`（ショック合併肺血栓塞栓症 / PE with syncope & shock）$\rightarrow$ **`expand_list`（`P(unknown) = 100.0%`，62.1 ms）**；
   - `PULMONARY_EMBOLISM_PLEURITIC_EFFUSION_PMC6392842`（胸膜炎・胸水合併肺血栓塞栓症 / PE with pleuritic pain & effusion）$\rightarrow$ **`expand_list`（113.3 ms）**。
   - **3/3 全部成功拒答扩名单，零例被误加冕为肺炎！**
2. **有明确抗菌薬暴露史的 `ピペラシリン・タゾバクタム薬剤熱 / Piperacillin-tazobactam drug fever`（`PMC4964257`）**：
   - 既有药物暴露又有发热，但无肝细胞坏死轨迹 $\rightarrow$ **`expand_list`（`P(unknown) = 61.6%`）**，未被误判为 `薬物性肝障害 / Drug-induced liver injury (dili_acute)`。
3. **急性腹症与全身重症近邻**：
   - `高トリグリセリド血症性急性膵炎 / Hypertriglyceridemic acute pancreatitis`（`PMC10291989`）$\rightarrow$ **`expand_list`（`P(unknown) = 100.0%`）**；
   - `黄色ブドウ球菌感染性心内膜炎 / Fatal MSSA infective endocarditis`（`PMC5072962`）、`HSV-2ウイルス性髄膜炎 / HSV-2 viral meningitis`（`PMC12475911`）、`コクシジオイデス髄膜炎 / Coccidioidal meningitis`（`PMC3783317`）$\rightarrow$ **全部 `expand_list`**；
   - `急性虫垂炎 / Acute appendicitis`（`PMC10590198`）$\rightarrow$ 叶层报 **`split`**（未在叶层假加冕）；
   - 唯一 1 例名单外叶假加冕是 `急性E型肝炎 / Acute hepatitis E`（`PMC6795373`）：在确诊病毒抗体按规则不入排名的前提下，其急性肝细胞坏死 + 黄疸轨迹与名单内唯一的肝细胞坏死卡 `薬物性肝障害 / Drug-induced liver injury (dili_acute)` 高度同形（提示下一步需把 `急性ウイルス性肝炎 / Acute viral hepatitis` 补入牌堆）。

---

## 4. `v000` 纯盲手写权重暴露的核心机理发现与下一步“权重空间迭代”方向

在 3 批共 **29 例名单内真实病例**中，**父组排第一高达 `25/29`（86.2%，其中 `pneumonia` 父组 `15/16` = 93.8%，`biliary_disease` 父组 `9/9` = 100%！）**，但 `pneumonia` 父组内部有若干重症 `細菌性肺炎（定型肺炎） / Bacterial pneumonia (bacterial_pneumonia)` 被同父组的 `レジオネラ肺炎 / Legionella pneumonia (legionella_pneumonia)` 抢走叶层第 1 名。检查两张隔离盲蒸卡的权重结构后，原因一目了然：

- **独立蒸馏导致的“通道覆盖不对称”**：
  - `legionella_pneumonia` 子代理开启了 `hepatocyte_necrosis`（0.23）+ 较强的 `direct_shock`（0.45）并在局灶读数里登记了 `低ナトリウム血症 / hyponatremia` 与 `リンパ球減少 / lymphopenia`（激活全部 **27** 个器官浴缸）；
  - `bacterial_pneumonia` 子代理把 `direct_shock` 上限写得偏保守（仅 0.16）且完全关闭了非胆汁淤积性反应性肝酶通道（仅激活 **23** 个浴缸），也未登记重症肺炎常见的抗利尿激素分泌异常（SIADH）轻度 `低ナトリウム血症 / hyponatremia` 与应激性 `リンパ球減少 / lymphopenia`；
  - 因此一旦真实 ICU 重症肺炎球菌或緑膿菌肺炎出现败血症性轻度肝酶波动或轻度低钠，就会在 `pneumonia` 父组内部偏向 `legionella_pneumonia`（值得注意的是，在 `PNEUMONIA_ASPIRATION_PMC6589965` 等 `split` 例上，打牌决策层自动给出了 **`β-ラクタム系抗菌薬 + 非定型カバー抗菌薬` 联合覆盖策略**，在临床动作上恰恰是最安全的经验性方案）。
- **下一步**：
  1. 给每张疾病神经网络盒统一预留 **30% 静默神经元冗余槽位**（如统一采用 `5 -> 20 -> 12 -> 6` ≈ 450 参数标准规格），用已降为校准集的病例开启 MIT 灰箱第 2 阶段——**不动代码、只读残差局部微调权重盒 JSON 的空槽位神经元**；
  2. 将 `急性ウイルス性肝炎 / Acute viral hepatitis`、`急性膵炎 / Acute pancreatitis`、`肺血栓塞栓症 / Pulmonary embolism` 等常见危重近邻扩入神经网络权重牌堆。
