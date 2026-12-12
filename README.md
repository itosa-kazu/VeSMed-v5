# VeSMed：显式临床机制生成器与开放世界诊断/决策研究（2026-12 更新）

> 历史文档说明：仓库首页原 2026-07《动态临床状态架构研究（`K0`）》已完整归档至 [`docs/README_2026-07_k0_study.md`](docs/README_2026-07_k0_study.md)（该线于 2026-07-14 自判未过 bridge 门禁并封存，当前主线不再使用）。项目级协作与医学术语规范以 [`AGENTS.md`](AGENTS.md) 为准。

## 1. 这个项目在做什么

把 LLM 里隐式的医学知识，在**只给病名（English + 日本語）、不喂病例**的前提下，蒸馏成显式的、可按小时运行、可反问、可被观测数据划掉的生理机制模型：

- **倒着问（诊断与校准拒答）**：哪个候选疾病、起病时间与严重度怎么填，才能解释病人的纵向化验与体征轨迹？如果名单里的病都解释不了，必须诚实输出 **`expand_list`（都不像，需扩大鉴别名单）**——只划掉，不强行加冕。
- **顺着问（72h 治疗沙盘）**：从当前后验信念（含未排除的竞争假设）出发，往后推演 72 小时生理负荷，比较「现在出手 vs 先等一项快速检查 vs 暂不盲打侵入性操作」的期望损失。
- **选下一步（主动問診与检查 EVOI）**：按周转时间（`TAT`）、创伤/获取成本与决策翻转收益（2-Step Bellman EVOI），挑出下一句最值得追问的病史或下一项最能翻盘的床旁检查。

**为什么不跟 LLM 抢「常见单病排第一」？**  
在 2026-09-29 的预注册盲测（[`research/blind_vs_llm/RESULTS.md`](research/blind_vs_llm/RESULTS.md)）中，当真答案在名单内时，直接问 LLM 排第一已达 `8/10`；但**把真答案从名单里拿掉后，直接问 LLM 有 `5/10`（一半）仍硬挑了一个错病**。生成器的目标只聚焦在直接问 LLM 做不稳的四件事：**校准的扩名单（`expand_list`）、近邻疾病的纵向轨迹区分、72h 顺推模拟、选下一句问诊/下一项检查**。

---

## 2. 仓库现状与四代演进地图

| 目录 / 模块 | 时间 | 当前定位 | 一句话说明 |
| :--- | :--- | :--- | :--- |
| **[`v6/`](v6/README.md)**、`tests/v6/` | 2026-12 | **当前活跃主线** | 10 张盲蒸疾病权重卡 + 4 个共用器官生理网络 + 27 个文献锁死半衰期浴缸 + 开放世界 `U_open` + `R_CC → R0 → R1..R5` 双钟动态问诊/检查博弈 |
| **[`experiments/crp_greybox/`](experiments/crp_greybox/README.md)** | 2026-11 | **待开封关键实验** | 单指标 `CRP / C-reactive protein` 三臂对照（`Arm A` AI 手写可读控制点 vs `Arm B` 梯度拟合 UDE vs `Arm C` 旧 V5 折线）；练习集与代码已冻结，**25 例外部保留集待一次性开封裁决** |
| **[`vocab/core_vocab.json`](vocab/core_vocab.json)** | 2026-10 | **冻结词表基础设施** | 封闭词表 `v0.1`（277 项核心词条 + 单位换算 + 别名；V6 另挂 [`v6/orderable_assays.json`](v6/orderable_assays.json) 4 项迅速抗原/血清学）与「答全卷 + 有界意外」报名表合同 |
| **[`stories/`](stories/STORY_CN.md)**、`engine/` | 2026-10 | **封存曲线基线** | 19 个感染与肝胆故事的显式参数曲线生成器与校准常数扫描（[`stories/RESULTS_2026-10-18.md`](stories/RESULTS_2026-10-18.md)、[`stories/RESULTS_2026-10-19_infection.md`](stories/RESULTS_2026-10-19_infection.md)） |
| **[`v6/blind_cases/`](v6/blind_cases/)**、`research/*/cases/`、`distillations/cases/` | 2026-08 ~ 12 | **真实文献病例资产** | 来自 PMC / Europe PMC 开放获取文献的按天结构化真实临床病例（含原文 `source_text_value` 与 CC 许可记录；其中 `v6/blind_cases/` 38 例带分步揭晓信封：30 例商用友好许可、8 例 `NC` 非商用许可） |
| `prototype/`、`ARCHITECTURE.md`、`FORMAL_SPEC.md` 等 | 2026-07 | **历史封存（已证伪重开）** | `K0` 动态临床状态控制面研究；2026-07-14 双实现 bridge holdout 裁决为 `HYPOTHESIS_FAIL + HARNESS_INCOMPLETE`，主线未采用（见 [`docs/README_2026-07_k0_study.md`](docs/README_2026-07_k0_study.md)） |
| `v5_joint_sde_case_test.py`、`distillations/v5_*.json` | 2026-05 ~ 07 | **旧版封存遗产** | 旧 184 病图谱；2026-09 盲测证明其 94.5% 来自轴名方言共演化，新病例覆盖率仅 38%，已废止「未列项 = 正常扣 74 对数单位」几何 |

---

## 3. 当前主线（`v6/`）怎么工作

当前冻结版本（`commit 093deb9`，覆盖肝胆道与感染两大家族 **10 张疾病卡**：`急性胆管炎 / Acute cholangitis [acute_cholangitis]`、`急性胆嚢炎 / Acute cholecystitis [acute_cholecystitis]`、`肝外胆道閉塞 / Extrahepatic biliary obstruction [biliary_obstruction]`、`肝細胞障害型薬物性肝障害 / Hepatocellular DILI [dili_hepatocellular]`、`胆汁うっ滞型薬物性肝障害 / Cholestatic DILI [dili_cholestatic]`、`細菌性肺炎 / Bacterial pneumonia [bacterial_pneumonia]`、`レジオネラ肺炎 / Legionella pneumonia [legionella_pneumonia]`、`ウイルス性肺炎 / Viral pneumonia [viral_pneumonia]`、`急性腎盂腎炎 / Acute pyelonephritis [acute_pyelonephritis]`、`閉塞性腎盂腎炎 / Obstructive pyelonephritis [obstructive_pyelonephritis]`）由三层组成：

1. **上游疾病卡（[`v6/cards/*.json`](v6/cards/)）**：
   - 每张卡仅凭英日病名盲蒸：包含 `context_priors`（14 项宿主背景相对先验乘子，只在卡组内部重分配先验、不虚增开放世界 `log BF`）、`mechanism_box`（3 层 ReLU MLP，5 维病程输入 $\to$ 6 条共用生理驱动通道，10 卡共 `2,283` 个权重参数）、`action_effects`（治疗压制病灶的残余比例与延迟）、`pathogen_distribution`（8 菌群解剖先验）以及对全部非浴缸词表项的 `focal_readouts` / `unaffected` 答全卷声明。
2. **中游共用人体生理层（[`v6/weights/organ_faucets.json`](v6/weights/organ_faucets.json) + [`v6/physiology.py`](v6/physiology.py)）**：
   - 所有在库病、双病并发（通道相加）与名单外未知病 `__unknown__`（`U_open`）共用同一套器官层：4 个器官 ReLU 网络（`shock_domino` 67 参数、`inflammation_marrow` 1,705 参数、`hepatobiliary` 485 参数、`cardiorespiratory_renal` 861 参数，合计 `3,118` 个参数，经 `U1–U10` 网格边界校验）把 6 条上游通道（`il6_push`、`ifna_brake`、`hepatocyte_necrosis`、`biliary_stasis`、`alveolar_shunt`、`direct_shock`）与宿主修饰（年龄退热钝化、`肝硬変 / Cirrhosis`、`慢性腎臓病 / CKD`、`トシリズマブ / Tocilizumab`、`解熱鎮痛薬 / Antipyretics`）映射为 **27 项连续化验与生命体征的目标流速**，再经锁死文献半衰期浴缸（如 `体温 / Body temperature` 4h、`白血球数 / WBC` 8h、`AST / Aspartate aminotransferase` 17h、`CRP / C-reactive protein` 19h+6h 延迟、`ALT / Alanine aminotransferase` 47h、`ALP / Alkaline phosphatase` 120h）做精确指数积分。
3. **下游开放世界推断与双钟打牌层（[`v6/inference.py`](v6/inference.py) + [`v6/open_world.py`](v6/open_world.py) + [`v6/poker_decision.py`](v6/poker_decision.py)）**：
   - 有界意外似然（二值项夹在 `[0.05, 0.95]`，连续项带宽尾混合），输出 `identified / split / expand_list`；
   - 按 `抗菌薬 / Antimicrobials` 对 8 大菌群客观活性谱（[`v6/microbiology.py`](v6/microbiology.py)，无 `first_line` 标签）与侵入性操作创伤代价顺推 72h 期望损失，并以二阶贝尔曼 EVOI 驱动 `R_CC`（单主诉主动 `問診 / Medical history taking`）$\to$ `R0`（初诊分诊）$\to$ `R1..R5` 逐步开单决策。

---

## 4. 常用命令入口

```powershell
# 1. V6 全量单元测试（59 项：U1-U10 生理约束、药理谱、分诊、主动問診与感知滤波）
python -m unittest discover -s tests/v6 -v

# 2. V6 10 张疾病卡合成互认与删真父组零假加冕自检
python -m v6.selfcheck

# 3. V6 63 例历史真实文献病例静态评测（含 33 例名单外拒答检验）
python -m v6.evaluate_slice

# 4. V6 动态双钟迷雾打牌回放（单病例 / 批量）
python -m v6.rolling_horizon v6/blind_cases/WAVE6A_BILIARY_PAIN_JAUNDICE_PMC13696259.json --true-leaf acute_cholangitis --true-parent biliary_disease
python -u -m v6.evaluate_rolling

# 5. 封闭词表校验与病例覆盖率报告
python vocab/vocab.py --coverage
```

---

## 5. 当前诚实边界与待决门禁（2026-12-12 审校定调）

**本项目目前是研究原型，尚未证明在真实临床分布上优于直接询问前沿 LLM，更不可用于临床诊疗决策。** 当前已知硬边界与下一步优先门禁如下：

1. **缺正面基线同台盲测（头号待补证据）**：
   Wave 1–6（共 38 例，每波仅 6 例）虽严格执行了「先冻结代码哈希并 push、再采新 PMC 病例做 1-Shot 测试、看过失败即降为校准集」，但**尚未在同一套 `R_CC → R0` 未拆确诊信封的逐步揭晓条件下，与「直接问前沿 LLM（显式允许回答 `expand_list`）」做配对盲测**；且既往采例综合征方向由同家族 AI 协调器设定、病例标签未经人类医生独立盲审。在完成用户选定/随机分布的 20～30+ 新病例同台对比前，停止继续扩充新病种。
2. **AI 手写 MLP 权重 vs 具名可拟合生理方程尚未裁决**：
   V6 目前含 `5,401` 个由 AI 直接手写的 ReLU MLP 权重参数；虽通过 `U1–U10` 边界扫描，但人类医生无法逐元素审查矩阵内部形状，也未用数据拟合。2026-11 设计的 [`experiments/crp_greybox/`](experiments/crp_greybox/README.md) 三臂保留集（25 例外部封存考题）**尚未开封运行**——开封评测后将直接决定中间层是否放弃手写神经网络权重、改用具名且可数据拟合的显式生理方程。
3. **当前 6 通道中间生理层无法直接扩展到数百病种**：
   - 上游通道写死为 6 条（偏感染与肝胆），缺肾小球滤过、凝血、`血糖 / Glucose`、脑灌注/颅内压等核心生理节点；
   - 治疗主要压制上游病因（加少量 `トシリズマブ / Tocilizumab`、`解熱鎮痛薬 / Antipyretics` 受体阻断），尚缺 `昇圧薬 / Vasopressors`、`輸液 / Fluid resuscitation`、`酸素投与 / Supplemental O2` 等对生命体征的掩盖动力学及休克恶化正反馈；
   - `__unknown__` 槽在内部已推断出激活的生理通道，但对外仅输出 `expand_list`，尚未把「未知疾病但哪些病理生理轴正在失代偿」报给用户；
   - 词表每新增条目需同步所有旧卡 `unaffected`，双病并发按 $O(N^2)$ 遍历，扩至数百病前须重构中间层与默认稀疏契约。
