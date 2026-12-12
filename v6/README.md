# VeSMed V6 真灰箱样板（Weight-Space 神经网络权重盒 + 锁死半衰期浴缸 + 打牌式信念决策）

日期：2026-12-09。本目录实现了完整的 **Weight-Space Programming + UDE 生理灰箱** + **有界意外推理** + **打牌式 72h 顺推与 Decision-Flip EVOI 检查选择**（共 **4,446 个纯 AI 手写机理神经网络权重参数**，零优化器训练、零写死代数公式）。不修改任何封存的 `v5_*`、`stories/`、`engine/` 或 `experiments/crp_greybox/` 文件。

## 三层架构（有名字的白箱接线 + 自由表达的神经网络权重芯）

1. **底层：具名生理接线 + 器官水龙头多层 ReLU 权重盒 + 锁死半衰期浴缸（`v6/boxes.py` + `v6/physiology.py` + `v6/weights/organ_faucets.json`）**
   - 外部接线写死名字：6 条无量纲上游生理通道 `il6_push`、`ifna_brake`、`hepatocyte_necrosis`、`biliary_stasis`、`alveolar_shunt`、`direct_shock`，外加宿主与药物修饰（`肝硬変・肝不全 / cirrhosis & liver failure`、`慢性腎臓病 / chronic kidney disease`、`トシリズマブ / tocilizumab`、`解熱薬 / antipyretics`）。
   - 水龙头内部**不写死任何 Python 公式**，完全由 `v6/weights/organ_faucets.json` 中的 4 个多层 `ReLU` 神经网络（`shock_domino`、`inflammation_marrow`、`hepatobiliary`、`cardiorespiratory_renal`，共 **2,825 个权重参数**）通过 BLAS 矩阵乘法前向计算。
   - 27 项公共化验与生命体征走**锁死生理半衰期**的一阶浴缸（如 `CRP / C-reactive protein` 19h、`プロカルシトニン / procalcitonin` 24h、`白血球数 / white blood cell count` 8h、`血清AST / serum AST` 17h、`血清ALT / serum ALT` 47h、`血清ALP / serum alkaline phosphatase` 120h），加载与自检时强制执行多维网格单调性与零点硬约束全扫（`U1`–`U10`）。

2. **中层：内嵌多层 ReLU 权重盒的薄疾病卡（`v6/cards/*.json` + `v6/schema.py`）**
   - 每张卡由独立隔离的子代理**仅凭英日病名**盲蒸，内嵌 `"mechanism_box"`（`form="nn"`，输入 `[tau_week, tau_log_month, severity, lesion_drive, untreated_integral]` 5 维 $\rightarrow$ 2 层 `ReLU` 隐藏层 $\rightarrow$ 6 维上游通道，每张卡 185～258 个权重参数，7 张卡共 **1,621 个权重参数**）。
   - 隐藏层权重可自由编码**严重度依赖双相错峰**（如重症 `ウイルス性肺炎 / Viral pneumonia` 第 2 周二次炎症风暴）、**治标不治本的条件滞留**（如 `急性胆管炎 / Acute cholangitis` 单用 `抗菌薬 / antibiotics` 时机械性 `胆汁うっ滞 / biliary stasis` 持续滞留）、**通道独立饱和封顶**等任意复杂生理逻辑，同时受外层因果门控（起病前恒为 0、根治解除后归 0）与单卡网格扫描约束保护。
   - 强制履行 `vocab/core_vocab.json`（277 项）答全卷合同，禁写任何 `first_line` / `preferred` 标签，每个治疗动作带 `p_effective`（生效 vs 未生效分支概率）。

3. **顶层：有界意外推理 + 打牌式 72h 顺推与 EVOI 选检查（`v6/inference.py` + `v6/poker_decision.py`）**
   - **轨迹级有界意外定理**：单一项合并症异常轨迹相对未知模型最多扣 `|ln(0.05)| ≈ 3.0` nats 并自动列入 `residual_items`。
   - **拿着整手底牌范围顺推 72 小时**：直接调用各存活候选疾病的神经网络盒与 `shock_domino` 器官网络盒推演未来 72 小时生理负荷与 48 小时危重红线。
   - **Decision-Flip EVOI 选检查**：只有能翻转下一步最优治疗策略的检查才获高 EVOI。

## 实验报告
- 简配基线报告（手写公式 + 单峰折线版）：`v6/RESULTS_2026-12-09.md`
- 真灰箱静态盲测报告（4,446 参数纯手写多层 ReLU 权重盒版）：`v6/RESULTS_2026-12-09_weightspace.md`
- **双钟动态迷雾打牌 + 主动拆信封收敛报告（8 张神经卡 4,648 参数 + 逐轮回放）**：`v6/RESULTS_2026-12-10_rolling_poker.md`
- **Phase-4 演进与 `PMC13773744` 一发盲测报告（10 张神经卡）**：`v6/RESULTS_2026-12-10_phase4_and_blind2.md`
- **Wave-1/Wave-2（12 例全新在线 PMC 纵向病例）双盲测与 Phase-5 第一性原理涌现演进报告（2026-12-11）**：`v6/RESULTS_2026-12-11_phase5_and_blind_waves.md`
- **Phase-6/Phase-7 第一性原理涌现演进与 Wave-3/Wave-4（12 例全新在线 PMC 纵向病例）双闭环盲测报告（2026-12-11，46/46 单元测试，Wave-4 6/6 零假加冕 & 4/4 叶层第一 & 10/10 轮近邻扩名单）**：`v6/RESULTS_2026-12-11_phase6_phase7_blind_loop.md`
- **Phase-8 初诊分诊双钟 POMDP・高龄宿主生理涌现升级与 Wave-5（6 例含 `R0` 门口分诊与 `77M` クラウン・デンス症候群・偽痛風）1-Shot 盲测报告（2026-12-12，52/52 单元测试，6/6 零假加冕 & 4/4 叶层第一 & 9/9 轮近邻扩名单）**：`v6/RESULTS_2026-12-12_phase8_triage_and_wave5.md`
- **Phase-9 主动問診双钟 POMDP・感知传感器・盲蒸背景先验涌现升级与 Wave-6（6 例含 `R_CC` 单一主诉主动問診与重症 `ワイル病 / Weil's disease`・`急性膵炎 / Acute pancreatitis`）1-Shot 盲测报告（2026-12-12，59/59 单元测试，6/6 `R_CC` 主动拆封关键病史 & 6/6 零假加冕 & 4/4 叶层第一 & 10/10 轮近邻扩名单）**：`v6/RESULTS_2026-12-12_phase9_history_and_wave6.md`

## 命令行入口

```powershell
# 1. 运行 13 项生理水龙头多维网格硬考题（U1-U10）+ 双相神经表达力 + 动态拆信封 + 打牌 EVOI 单元测试
python -m unittest discover -s tests/v6 -v

# 2. 运行 8 张盲蒸神经网络卡的合成互认与删父组零假加冕自检（8/8 互认，0/8 假加冕）
python -m v6.selfcheck

# 3. 单病例双钟动态迷雾打牌与主动拆信封逐轮回放
python -m v6.rolling_horizon research/infection_family/cases/PNEUMONIA_ATYPICAL_LEGIONELLA_PMC12022464.json --true-leaf legionella_pneumonia --true-parent pneumonia

# 4. 跑完整 32 例多阶段双钟动态迷雾打牌与全新 Virgin Sequential Cohort 4 评测
python -u -m v6.evaluate_rolling

# 5. 单病例指定截断日端到端推演
python -m v6.run_case research/infection_family/cases/CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482.json --cutoff-day 3

# 4. 跑完整 63 例真实 PMC 文献病例评估（Cohort 1 + Cohort 2 + Virgin Blind Cohort 3）与耗时基准
python -m v6.evaluate_slice

# 5. 生成新病种只给病名的 Weight-Space 盲蒸提示词 / 校验卡片并打印前向生理轨迹探针表
python -m v6.make_card_prompt <disease_id> "<English name>" "<日本語病名>" --parent <group_id>
python -m v6.make_card_prompt --validate v6/cards/<disease_id>.json
```
