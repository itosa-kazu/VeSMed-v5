# VeSMed V6：6 通道生理水龙头 + 锁死半衰期器官浴缸 + 双钟动态打牌原型（2026-12-12 更新）

本目录是 VeSMed 2026-12 的可运行垂直原型（当前冻结基线 `commit 093deb9`，覆盖感染与肝胆道两大家族 **10 张疾病卡**）。它验证「只凭英日病名蒸馏疾病驱动 $\to$ 推共用人体生理浴缸 $\to$ 开放世界 `expand_list` 推断 + 双钟动态 `問診 / Medical history taking` 与检查博弈」这条主干能否跑通，同时暴露了迈向数百病种前必须重做中间层的真实边界。

---

## 1. 当前代码与权重结构（按 `commit 093deb9` 核实）

1. **上游：10 张盲蒸疾病卡（[`v6/cards/*.json`](cards/) + [`v6/schema.py`](schema.py)）**
   - 卡组名单：`急性胆管炎 / Acute cholangitis [acute_cholangitis]`、`急性胆嚢炎 / Acute cholecystitis [acute_cholecystitis]`、`肝外胆道閉塞 / Extrahepatic biliary obstruction [biliary_obstruction]`、`肝細胞障害型薬物性肝障害 / Hepatocellular DILI [dili_hepatocellular]`、`胆汁うっ滞型薬物性肝障害 / Cholestatic DILI [dili_cholestatic]`、`細菌性肺炎 / Bacterial pneumonia [bacterial_pneumonia]`、`レジオネラ肺炎 / Legionella pneumonia [legionella_pneumonia]`、`ウイルス性肺炎 / Viral pneumonia [viral_pneumonia]`、`急性腎盂腎炎 / Acute pyelonephritis [acute_pyelonephritis]`、`閉塞性腎盂腎炎 / Obstructive pyelonephritis [obstructive_pyelonephritis]`。
   - 每张卡包含：
     - `context_priors`：14 项封闭宿主背景先验乘子（共 `140` 个乘子，严格遵守因果箭头 $C \to D$：只在牌堆内重分配 `0.80` 的总先验质量，保持 `P_0(__unknown__) = 0.20` 与 `log_bf_open` 零虚增）；
     - `mechanism_box`：3 层 `ReLU` MLP（输入 `[tau_week, tau_log_month, severity, lesion_drive, untreated_integral]` 5 维 $\to$ 输出 6 条共用生理通道，每卡 `129 ~ 258` 参数，10 卡合计 **`2,283` 个 MLP 参数**）；
     - `action_effects` 与 `pathogen_distribution`（8 大菌群解剖先验，禁写任何 `first_line` / `preferred` 标签）；
     - `focal_readouts` + `unaffected`：对 [`vocab/core_vocab.json`](../vocab/core_vocab.json) 全部 250 项非浴缸词条履行答全卷合同。

2. **中游：共用器官水龙头网络 + 27 个锁死半衰期浴缸（[`v6/weights/organ_faucets.json`](weights/organ_faucets.json) + [`v6/physiology.py`](physiology.py)）**
   - 6 条上游通道：`il6_push`、`ifna_brake`、`hepatocyte_necrosis`、`biliary_stasis`、`alveolar_shunt`、`direct_shock`（两病并存时在进入器官网络前相加）。
   - 4 个器官 `ReLU` 网络：`shock_domino`（`4→11→1`，67 参数）、`inflammation_marrow`（`8→22→50→7`，1,705 参数）、`hepatobiliary`（`6→9→23→8`，485 参数）、`cardiorespiratory_renal`（`8→10→33→12`，861 参数），合计 **`3,118` 个 MLP 参数**（全系统 MLP 权重共 `2,283 + 3,118 = 5,401` 个），外加 4 个跨时间尺度派生生理状态（低灌注休克、16h 骨髓动员、60h 胆道压力适应、8h/192h 肾小管损伤与再生）与宿主修饰（年龄退热钝化、`肝硬変 / Cirrhosis`、`慢性腎臓病 / CKD`、`トシリズマブ / Tocilizumab`、`解熱鎮痛薬 / Antipyretics`）及高龄/意识障碍感知滤波器 $r_{\text{sens}}(\text{age}, \text{GCS})$。
   - 27 项连续化验与生命体征按文献清除半衰期做精确零阶保持指数积分（`CRP / C-reactive protein` 19h+6h 延迟、`プロカルシトニン / Procalcitonin` 24h、`白血球数 / WBC` 8h、`AST / Aspartate aminotransferase` 17h、`ALT / Alanine aminotransferase` 47h、`ALP / Alkaline phosphatase` 120h 等），自检时执行 `U1–U10` 网格边界校验。

3. **下游：开放世界 `U_open` 推断 + 双钟动态打牌（[`v6/inference.py`](inference.py) + [`v6/open_world.py`](open_world.py) + [`v6/poker_decision.py`](poker_decision.py) + [`v6/rolling_horizon.py`](rolling_horizon.py)）**
   - 诊断中立人体先验 `U_open` 与在库卡走同一套器官浴缸与有界似然，输出 `identified / split / expand_list`；
   - 基于 [`v6/microbiology.py`](microbiology.py) 客观 8 菌群抗菌活性谱与 72h 器官损伤积分评估治疗动作，并用二阶 Workup-Routing Bellman EVOI 驱动 `R_CC`（单主诉主动 `問診 / Medical history taking`，零阴性捏造）$\to$ `R0`（门口生命体征与初筛分诊）$\to$ `R1..R5` 拆信封流程。

---

## 2. 已知架构局限与下一步验证门禁（2026-12-12 审校总结）

1. **必须先补 `V6 vs 直接问 LLM` 同台盲测**：
   [`v6/blind_cases/`](blind_cases/) 中的 38 例（Wave 1–6，每波 6 例）现已全部归入校准/历史集（其中触发过机制迭代的波次不再作盲测成绩）。此前各波尚未在同一套 `R_CC → R0`（**未拆封 `use_in_ranking: false` 迅速抗原/确诊项**）条件下与直接询问前沿 LLM 做配对比较，且小样本（6 例/波）不足以支撑「可扩展性已证实」一类强表述。下一步须在用户给定/随机抽取的新病例与医生核定标签上完成正面对比。
2. **必须先开封 11 月 `CRP / C-reactive protein` 三臂实验（[`experiments/crp_greybox/`](../experiments/crp_greybox/README.md)）**：
   `5,401` 个手写 MLP 浮点数虽过 `U1–U10` 边界检查，但医生不可逐条审查，也未与数据拟合版本在保留集上决出高下。
3. **重做中间层前的暂停令**：
   在完成上述两项对照前，**暂停扩充第 11 张以后的新疾病卡**。现有 6 条写死通道缺肾、凝血、`血糖 / Glucose`、脑灌注与对症干预掩盖（`昇圧薬 / Vasopressors`、`輸液 / Fluid resuscitation` 等），`expand_list` 时也尚未把 `U_open` 内部已识别的激活生理通道报出、且 `expand_list` 下牌堆专属检查 EVOI 尚待乘 `1 - P(__unknown__)` 折减；未来向百病规模演进时须重构为模块化、具名可审且可拟合的生理方程中间层。

---

## 3. 实验记录索引

- [`RESULTS_2026-12-09.md`](RESULTS_2026-12-09.md) / [`RESULTS_2026-12-09_weightspace.md`](RESULTS_2026-12-09_weightspace.md)：初版公式基线与 7 卡 Weight-Space 静态评估
- [`RESULTS_2026-12-10_rolling_poker.md`](RESULTS_2026-12-10_rolling_poker.md) / [`RESULTS_2026-12-10_phase4_and_blind2.md`](RESULTS_2026-12-10_phase4_and_blind2.md)：双钟打牌原型与 10 卡扩充
- [`RESULTS_2026-12-11_phase5_and_blind_waves.md`](RESULTS_2026-12-11_phase5_and_blind_waves.md)：Wave 1–2（12 例）与开放世界 `U_open` 修复
- [`RESULTS_2026-12-11_phase6_phase7_blind_loop.md`](RESULTS_2026-12-11_phase6_phase7_blind_loop.md)：Wave 3–4（12 例）与慢性肾病/透析宿主容量修饰
- [`RESULTS_2026-12-12_phase8_triage_and_wave5.md`](RESULTS_2026-12-12_phase8_triage_and_wave5.md)：Phase-8 `R0` 初诊分诊・高龄退热钝化与 Wave 5（6 例）记录
- [`RESULTS_2026-12-12_phase9_history_and_wave6.md`](RESULTS_2026-12-12_phase9_history_and_wave6.md)：Phase-9 `R_CC` 主动 `問診 / Medical history taking`・感知滤波・`context_priors` 与 Wave 6（6 例）记录（注：报告中的结论强度应以本页第 2 节的样本量与无基线对照说明为准）

---

## 4. 命令行入口

```powershell
# 1. 全量单元测试（59 项）
python -m unittest discover -s tests/v6 -v

# 2. 10 张疾病卡合成互认与删父组零假加冕自检（10/10）
python -m v6.selfcheck

# 3. 单病例双钟动态回放（含 R_CC 主动問診 -> R0 -> R1..R5）
python -m v6.rolling_horizon v6/blind_cases/WAVE6A_BILIARY_PAIN_JAUNDICE_PMC13696259.json --true-leaf acute_cholangitis --true-parent biliary_disease

# 4. 批量动态回放与静态 63 例基准
python -u -m v6.evaluate_rolling
python -m v6.evaluate_slice

# 5. 生成盲蒸提示词 / 校验卡片并打印前向生理轨迹探针
python -m v6.make_card_prompt <disease_id> "<English name>" "<日本語病名>" --parent <group_id>
python -m v6.make_card_prompt --validate v6/cards/<disease_id>.json
```
