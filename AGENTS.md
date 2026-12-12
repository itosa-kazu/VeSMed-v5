# VeSMed Agent Instructions（2026-10-18 重写）

本文件是任何 agent 进入本仓库时的项目级说明。旧版（2026-05 至 2026-07 的 V5 atlas 时代）已整体归档到 `docs/AGENTS_v5_legacy.md`，只作历史参考；其中的规则凡与本文件冲突的，以本文件为准。

## 语言与产物

- 与用户交流用中文，但**所有医学名词（病名、亚型名、药名、检查名、所见名）一律写日本語 + English，不写中文译名**。用户读医学主要靠日文，中文医学译名看不懂。
- 向用户展示故事 / 疾病候选时，必须同时给 **日本語病名 + English name + story_id**。结果表、失败分类、提交信息里的病名、药名同样如此。
- 蒸馏 prompt 的病名用英文 + 日文（`make_prompt.py <id> "<English>" "<日本語>"`），词表每项同时显示英日名；故事 JSON 的 `name_ja` 与 `name_en` 都必填；蒸馏 / 结构化 agent 的汇报里医学名词用英日双语。
- 医学病例必须来自真实文献，优先 PMC / Europe PMC 开放获取病例报告，记录 PMCID / PMID / URL / 许可。不用 synthetic case。
- 派 subagent 时默认 `model: opus`（省 token）；做医学蒸馏、病例结构化、审查的 agent 用 `effort: xhigh`。

## 项目一句话

把 LLM 里隐式的医学世界模型，蒸成一个显式的、可运行、可反问、可被数据划掉的生成器。诊断 = 倒着问它（哪个故事、空格怎么填才对得上轨迹），治疗 = 顺着问它（从当前后验出发做与不做哪条路好），检查选择 = 问它查什么收紧最多。只划掉不加冕：答案不在名单上时必须说"扩名单"。

直接问 LLM 排第一已经 8/10（2026-09-29 盲测）。生成器不跟它抢这个活。生成器的价值在 LLM 做不稳的四件事：校准的扩名单、近邻对子的轨迹区分、顺着模拟、选下一项检查。只量这四个数。

## 当前主线（2026-10-18 起）

```text
v6/                     2026-12 当前活跃主线：Weight-Space 神经网络权重盒 + 锁死半衰期器官浴缸 + 双钟动态迷雾打牌 (Rolling-Horizon Poker)
tests/v6/               V6 生理水龙头网格硬约束 (U1-U10) 与第一性原理涌现单元测试
vocab/core_vocab.json   封闭词表 v0.1（277+ 项），先于任何故事/卡片冻结；修订只能追加
stories/<id>.json       故事（叶）：一个病怎么让词表每一项随时间动；只凭病名蒸馏；必须答全卷
stories/tree.json       父病名（组）：叶子用 parent 指到这里；父层后验 = 组内叶子之和
stories/subtypes/       每个家族的分型记录：哪些分成叶、哪些是叶内模式、哪些没分及为什么
stories/ROSTER.md       常见危重病名单：先做 common critical，按家族推进
engine/                 2026-10 曲线生成器基线（封存对照）
research/liver_slice/   2026-08 的原型（已封存）与肝病真实病例
distillations/          旧 184 叶 atlas：参数矿，不再是产品；v5_joint_sde_case_test.py 封存为对照组，不再修改
```

**优先级（用户 2026-10-19）：先把常见且危重的病做掉、做好，再做少见病。** 病例报告天然偏向罕见病，收常见病病例时必须要求典型表现（见 `stories/ROSTER.md`）。

**亚型怎么分（树）**：故事是叶，大病名是组。只有轨迹走法不同、且词表看得见差别的表型才分成叶；不按病原体分；驱动力和解除动作相同、只是哪几项动不同的变体是叶内模式，不是叶；合并症不是叶；宿主背景改先验不改叶。判决按层报：叶层 split 而父层 identified = "病定了、亚型没定"，治疗若两叶动作相同就在父层下决定。分型由只拿父病名的 agent 提议，记录在 `stories/subtypes/`。

**医生动作**：`engine/schema.py` 的 `KNOWN_ACTIONS` 是封闭列表（停药、ERCP 引流、抗菌薬开始、ソースコントロール引流、胆嚢摘出/引流、尿路閉塞解除、抗ウイルス薬、弁手術）。故事的 `relieving_actions` 和病例的 `actions` 都只能用这些 id；加新动作先加这里。

五个对象的说法保留：病人 = 球，病 = 山坡低洼，治疗 = 推球的手，risk factor = 球的属性，噪声 = 风。落地方式变了：

- **球**：一个故事的隐藏状态只有驱动力开关、幅度、起病时间、恢复速度三个空格。化验是它们经读数表投出来的影子。球和影子分开。
- **山坡**：故事 = 驱动力 + 每个词表项的反应（`stories/STORY_CN.md`）。
- **手**：治疗写成"把哪个驱动力/机制压下去、多快"，从诊断后验出发配对模拟。
- **风**：先用确定曲线加空格不确定性；顺着模拟需要散开时才加随机项。不让它挡路。

## 报名表合同（最高优先级）

1. 词表先于故事。每个故事必须对词表每一项表态：在 `readouts` 里说它怎么动，或在 `unaffected` 里说它通常不动。缺一项加载即报错。
2. 一条意外发现最多扣有限的分（混合宽尾、二值概率夹在 [0.05, 0.95]）。禁止任何"没列 = 预言正常、扣 74 个对数单位"式的几何。
3. 没观察到的项不计分。定性记录按阈值一侧的截断区间计分，不伪造数值。
4. 表外的发现保留原文，交给前台 LLM 用，不进打分。不要为了让某份病例过而往词表里塞碎片。
5. 词表修订只能追加条目或别名，不能改已有 id 的含义；每次修订记录触发它的病例编号。

旧规则"disease 没蒸某个 axis 时按 base measure 算"已废止：它的落地方式就是死因。

## 故事蒸馏规则

- 给 LLM 的医学输入只有病名（`stories/make_prompt.py <story_id> "<English>" "<日本語>" [--parent <group>]`）。不给病例、不给 mimic、不给它该考虑什么。
- 一个故事一个 agent，写入范围只有 `stories/<id>.json`。蒸馏 agent 不得读任何病例、其他故事、旧 distillation。
- 第一层按病名分故事；教科书上稳定的临床表型可以分开蒸（如免疫过敏型 DILI 与迟发特异质型 DILI），但不能把病例里看到的限定词塞进病名。
- 不写 `first_line` / `preferred` / 任何治疗偏好标签。
- 新故事进入名单前，必须先用一份它没见过的真实病例盲测。

## 病例规则

- 结构化 agent 与蒸馏 agent 分离。结构化 agent 可以看病名和词表，不得看故事文件。
- 就诊时的症状、体征、影像、化验、生命体征尽量按天结构化；原文 `source_text_value` 必须保留。
- 活检、病理、培养定种、确诊抗体、治疗反应、随访放在不参与排名的段落（`use_in_ranking: false`）。
- 暴露（药物开始/停止日）和医生动作（停药、引流等）必须结构化，它们是驱动力的输入。
- 保留原文值；单位不同写明换算。不为了排名改证据。

## 判决与噪声（引擎内，故事不碰）

- 似然按项分块：每项一个病人级持久偏移（尺度 = 峰值范围宽度 / 4）+ 相关的形状偏离（偏移的一半，相关 5 天）+ 逐日抖动（对数 0.12）。"动了 / 没动"按病人混合（`fraction_affected`）。宽尾成分只进排名，不进拟合检验的假数据。
- 判决：`identified` = 第一名后验 ≥ 0.9 且比"未知"零模型好（log BF ≥ 2.3）且声称项的拟合检验 p ≥ 0.02；没有故事满足后两条 = `expand_list`；其余 `split`。故事没声称的异常项单独列为"故事外的残余发现"。
- 这组常数是 2026-10-19 在 8 份肝病病例 + 合成自检上定的（`stories/RESULTS_2026-10-18.md`），所以那 8 份病例已是校准集。改常数之前先想清楚是不是在迎合某份病例。
- 幅度空格上限 1.5 → 3.0、`RANGE_DIV` 保持 4：2026-10-19 用 `engine/sweep.py` 在合成自检 + 感染 10 份 + 肝病 9 份校准病例上扫出来的（`stories/sweep_2026-10-19.md`）。再要改常数，先跑这个扫描，把表贴进 RESULTS。

## 验证循环与涌现式修复铁律（永久默认指令）

- **默认且唯一的修复方式 = 零补丁第一性原理涌现式修复（Zero-Patch First-Principles Emergent Fix）**：无需用户再次强调，任何实验暴露的问题**一律**从底层生理耦合（水龙头权重盒 / 浴缸动力学 / 宿主容量修饰）、开放世界概率守恒、因果图边界条件、动作与解剖靶点本体耦合、或纯凭病名盲蒸机制盒等第一性原理涌现解决。严禁任何按 `card_id` / `case_id` / `PMCID` 的分支特判、runtime `if / bonus / hard gate`、治疗偏好标签（`first_line` / `preferred`），严禁把病例细节回灌进蒸馏 prompt。
- **修复 → 独立审计与哈希冻结 → 全新在线盲例 1-Shot 测试 → 循环**：
  1. 每份新病例先做 0 字节修改的 1-Shot 盲测，结果照实记录。盲测失败分四类：机制/故事写得太粗（或底层公共生理耦合缺失） / 词表或适配器缺项 / 病例结构化错 / 答案确实不在名单上。
  2. 看过失败再修引擎、卡片或词表，触发修复的这批病例**立即降为校准集（Calibration Set）**，永不再作为盲测数字汇报。
  3. 修复完成后，必须通过全量单元测试、`v6.selfcheck`、历史全量回归门禁及**独立 Zero-Patch 静态与物理审计**，计算代码/卡片/权重冻结指纹，并先完成 Git 提交与 `git push`。
  4. 代码冻结并 push 后，由与引擎代码完全隔离的采例/结构化 agent 从 PMC / Europe PMC 开放获取文献抽取**全仓库历史零命中**的全新真实纵向病例进行 **1-Shot 盲测**；若暴露出新问题，则自动将该波降为校准集并进入下一轮“涌现式修复 → 冻结 push → 新盲例测试”闭环。
- **GitHub 版本管理**：每个关键节点（基线归档、每一轮涌现升级冻结 Pre-Blind、每一波新盲测病例与报告落盘 Post-Blind）均须保持干净原子提交并 `git push origin main` 同步至 GitHub。提交信息中的医学名词（病名、药名、检查名）同样必须写 **日本語 + English**。
- 历史与当前实验报告见 `stories/RESULTS_2026-10-18.md`、`stories/RESULTS_2026-10-19_infection.md` 以及 `v6/RESULTS_2026-12-*.md`。
- 禁止：为了通过而删证据、窄化竞争故事、加 runtime 的 if / bonus / hard gate、把病例细节回灌进蒸馏 prompt、引用旧 atlas 的 94.5%。

## 工程入口

```powershell
# 当前主线 V6（生理水龙头 + 锁死半衰期浴缸 + 双钟主动問診/检查博弈）
python -m unittest discover -s tests/v6 -v       # 59 项生理硬约束与第一性原理单元测试
python -m v6.selfcheck                           # 疾病卡合成互认与删父组零假加冕自检
python -m v6.evaluate_slice                      # 63 例真实文献病例静态评测（含 33 例名单外拒答）
python -m v6.rolling_horizon <case.json> [--true-leaf <id> --true-parent <group>]
python -u -m v6.evaluate_rolling                 # 批量多阶段动态迷雾打牌回放
python -m v6.make_card_prompt <id> "<English name>" "<日本語病名>" --parent <group>
python -m v6.make_card_prompt --validate v6/cards/<id>.json

# 词表与 2026-10 封存对照曲线基线（engine/）
python vocab/vocab.py --coverage                 # 校验词表，报告病例覆盖率
python stories/make_prompt.py <id> "<English name>" "<日本語病名>"   # 生成只给病名的旧版故事蒸馏 prompt
python -m engine.run_case <case.json> [--residuals] [--action start_antibiotics --outcome-item c_reactive_protein]
python -m engine.run_batch "research/liver_slice/cases/*.json"   # 每份一行：叶层判决、父层判决、前三名
```

## 旧资产定位

- `distillations/v5_*.json`：范围、机制名、治疗条目可以挖来参考，不能作为故事直接加载。
- `distillations/cases/`、`research/blind_vs_llm/cases/`：真实病例，带按天轨迹，最值钱的资产；通过 `engine/adapter.py` 经词表别名加载。
- `v5_joint_sde_case_test.py`、`master_axes.json`、`v5_layer3_prompt_ui.html`、`start_ui.py`：封存，不修改，不作为新代码的依赖。
- `research/blind_vs_llm/RESULTS.md`：2026-09-29 盲测的事实记录；`research_notes/09_legacy_v5_audit.md`：旧 runtime 审计。
