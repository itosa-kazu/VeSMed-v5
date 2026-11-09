# VeSMed CRP 灰箱原型实验 第一批 A：读仓库一页说明 + 四条待查证 + 考题冻结 + 骨架 2026-11-09

你在 C:\Users\wangw\Documents\vesmed 仓库里干活。第一步整份读 C:\Users\wangw\Documents\vesmed\AGENTS.md（它的规矩优先于别处），再读 C:\Users\wangw\.claude\projects\C--Users-wangw-Documents-vesmed\memory\MEMORY.md 索引，然后整份读记忆 project-review-2026-10-18-failure-layers 与 infection-round2-2026-10-19。然后整份读 CEO 写的实验任务书 C:\Users\wangw\.yakuai\weixin_bot\inbox\20261109\153615_VeSMed CRP灰箱原型实验任务书.md，它是这次实验的规格，本文只是派给你的那一段加工头的几处修正。大文件 Grep 定点读，不整份读（v5_joint_sde_case_test.py 有 1.2 万行，只 grep serum_crp / crp）。

## 工头的修正（优先于 CEO 任务书里对应的句子）

1. 库里 distillations/cases/ 的 458 份 v5_case_*.json 全是单时点快照：带 3 个以上不同日 CRP 值的只有 1 份（工头 15:38 扫过）。"先扫 666 例复用"这步不用做，语料全部新收，由另一个代理（B，收病例）同时在做；你不收病例。
2. 病例入选改成至少 4 个 CRP 时点（前 1 到 2 个推病人旋钮 z，剩下的才能评分；3 个点只剩 1 个可评，太薄）。
3. 严重度（0 到 1）是疾病盒的输入，真实病例的严重度由代理 B 按它事先写好的尺子打分、写进 fixture；严重度不许从 CRP 本身推出来（否则是泄漏）。你的 loader 只读这个字段，不自己算。
4. weightspace 那个 PyPI 包不用。盒子就是纯数值 JSON，写手直接改数字。
5. 写手 AI 是 Opus（订阅），不是 GPT-6。第一批不写盒子、不跑 A/B 臂；只搭到"骨架能加载 fixture、跑前向、跑单元测试、算指标"。
6. 基线 C 除了 v5 的 serum_crp，再记一条候选 C'：新主线 stories/*.json 里 c_reactive_protein 这一项的 readout 曲线（engine/generator.py 怎么生成）。第一批只在一页说明里写清两者各是什么、能不能抽出来当基线，不实现 C'。

## CEO 15:49 同意的盒子设计（骨架的盒子接口照此搭；CEO 任务书里"由写手 AI 选形式"那句被这节取代）

- 疾病盒 h 的默认形 = 控制点：推信号在固定时刻网格 0、6、12、24、36、48、72、96、120、168、240 小时各一个 0 到 1 的值，中间用保形单调插值连起来（两点之间不许来回摆；numpy 自写，不装新包）；刹信号同一套网格另一组值。再加两个有名字的严重度旋钮：峰高随严重度怎么抬（乘子）、峰时随严重度提前多少小时。JSON 里每个数都带名字（如 push_h36、brake_h12、severity_peak_gain、severity_peak_shift_h），附一段说明。
- 肝脏盒 g = 固定的乘法接线：产量 = 基础产量 + f(推) × 刹的压低 × 阻断的压低 × 肝能力的比例；可调的只有 f（推 → 产量，单调不减的控制点曲线，≤ 20 个点）和刹 / 阻断 / 肝能力三条效应各 1 到 2 个有名字的数（例如 刹到满时最多压掉几成、阻断到 1 时残余比例（要 ≤ U8 阈值）、肝能力 0 时产量剩几成）。病人旋钮 z（1 到 2 个）作用在 f 的幅度和基础产量上，写明。硬约束照旧用网格扫描查。
- 神经网络（隐藏层 ≤ 2、每层 ≤ 32）保留为第二种可加载的形，同一个接口、同一份说明要求、同一套扫描检查；它只给 A 臂的第二支用。
- A 臂分两支：A1 控制点、A2 神经网络，同一个写手、同一套考题与练习循环；骨架的 arm_a/ 要让两支共用循环代码、各放各的 weights/ 与 edit_log（记录里有 form 字段：control_points | nn）。第一批只搭接口不跑。
- 升级规则（写进 arm_a/README）：先用能读的形；考不过、且失败确实是"这个形画不出那条曲线"时才换神经网络，换的那一步要在 edit_log 里留一条记录写明为什么。

## 接手说明（15:5x 重新派出）

上一位只做到第 1 步就被工头停了（commit b693520 已把 CEO 任务书与本文的旧版复制进仓库）。本文比旧版多了上面「CEO 15:49 同意的盒子设计」一节：第 1 步改成用本文现在这版覆盖 experiments/crp_greybox/TASK_FOREMAN_A_20261109.md（单独一个 commit，信息写明"补 CEO 同意的盒子设计"），CEO 任务书那份不动；其余步骤照旧从第 2 步做起。

## 要做的事（按序）

1. 复制 CEO 任务书进仓库：experiments/crp_greybox/TASK_CEO_20261109.md（原样），本文复制成 experiments/crp_greybox/TASK_FOREMAN_A_20261109.md。第一个 commit。
2. 一页说明 experiments/crp_greybox/README.md：v5 现在怎么参数化 serum_crp（master_axes.json 的轴定义、distillations/v5_*.json 里各病的 CRP 条目长什么样、v5_sde_forward_v2.py 与 v5_joint_sde_case_test.py 里 CRP 怎么进前向和打分，各给文件与行号）；新主线 stories 里 c_reactive_protein 的 readout 结构与 engine/generator.py 的曲线生成；基线 C（v5）能不能直接抽出"给定病 + 时间 → CRP"的曲线，抽不出就按 CEO 任务书用"每病一条文献参数的简单曲线"，写明选哪条。中文平实，不写公式；所有医学名词 日本語 + English。
3. 四条待查证（CEO 任务书末尾）：
   - CRP 半衰期 19 还是 24 小时：找原始出处（Vigushin 1993 J Clin Invest 这一类一手文献，给 PMID / DOI），定一个数写进骨架常量与 U1。
   - トシリズマブ / tocilizumab 压低 CRP 的幅度：アクテムラ 添付文書（PMDA 网站 PDF，免费）+ 文献；定 U8 的阈值（"阻断 = 1 时 CRP 被压到多少以下"），给出处。
   - 肝硬変 / cirrhosis、肝不全 / liver failure 对 CRP 产量的影响：有一手文献就定 U9 的等级（硬 / 软 / 删），没有就 U9 标"软、方向待观察"并写明没找到。
   - ステロイド / corticosteroids 是否压低 CRP：查清后写进 FACTS.md，并给工头一句"要不要加一个药物输入"的建议（不自己加）。
   全部写进 experiments/crp_greybox/FACTS.md：每条一句结论 + 出处（PMID / DOI / StatPearls 章节 / 添付文書 名与版本）。凭记忆的数字不许进单元测试。查文献用 PubMed / Europe PMC / NCBI Bookshelf（StatPearls 免费全文）/ PMDA；Mnemed Library 可以用（C:\Users\wangw\Documents\mnemed 仓库的文档写了怎么连，只读，不改那边任何东西、不动服务器上任何容器的状态），连不上就不用。
4. 单元测试写成代码并冻结：experiments/crp_greybox/tests/test_units.py，U1 到 U10 一条一个用例，硬 / 软在用例名或 marker 里区分（软测试只报偏差不 fail），每个用例 docstring 写期望值与出处。写完算 sha256 写进 experiments/crp_greybox/tests/FROZEN_MANIFEST.json，单独一个 commit，commit 信息里写"考题冻结"。冻结后不改；要改另开一轮。
5. 骨架 experiments/crp_greybox/greybox/（一个文件一个职责）：
   - 浴缸与下水口：常微分方程前向（数值积分，numpy 够用），k = ln2 / 半衰期 为模块常量，另有一个测试核它没被改（读源码哈希或直接断言值）。基础产量让健康稳态 < 5 mg/L。
   - 盒子接口：从 JSON 加载"小神经网络（隐藏层 ≤ 2、每层 ≤ 32）"或"单调样条（控制点 ≤ 20）"，参数全是数字，附一段说明文字；疾病盒 h(时间小时, 严重度) → (push, brake) 都在 0 到 1；肝脏盒 g(push, brake, block, liver, z) → P。
   - 硬约束检查：P ≥ 0；g 对 push 单调不减、对 brake 单调不增、对 liver 单调不减（网格扫描）；block = 1 时对 push 的响应 ≤ U8 阈值；违反直接抛错。
   - 多病并存：push 相加、brake 相加再进 g，固定代码。
   - 病人旋钮 z（1 到 2 个数，先验标准正态）：用该病人前 1 到 2 个 CRP 值做网格搜索或最大后验推断，写成独立模块。
   - fixture 加载：严格按下面「fixture 格式」读，缺字段报错不补默认值。
   - 评价：主指标 = 从第 3 个点起每点 |log(预测) − log(实测)| 的平均，按病例 bootstrap 给 95% 区间；次要的两组二选一后验（SLE 活动 vs SLE + 感染；病毒 vs 细菌）先留接口与说明，不实现。
   - 三个臂的目录与接口（arm_a 写手循环的"跑练习病例 → 失败报告 → 读改"的骨架、arm_b 梯度拟合、arm_c 基线）只搭接口与 README，第一批不跑。arm_b 要用的优化器选 numpy / scipy 能做的（默认 python 只有 numpy；pytest / scipy 在 scratchpad 的 pylib 里 pip --target 装过，PYTHONPATH 带上；装新包只装到仓库外的 --target 目录，别进系统 python）。
   - 用例：experiments/crp_greybox/tests/test_skeleton.py 盖 k 锁死、硬约束检查能抓违规、多病相加、z 推断、fixture 加载拒绝缺字段、主指标按例 bootstrap。
6. 把「fixture 格式」原样写进 experiments/crp_greybox/corpus/SCHEMA.md（代理 B 按同一份收病例）。corpus/ 下别的文件（SEVERITY_RUBRIC.md、CORPUS_LOG.md）是 B 的，你不碰。

## fixture 格式（和代理 B 共用，一个字都别改；要改写进 HANDBACK 让工头定）

一例一个 JSON，文件名 CRP_<diagnosis.key 大写>_PMC<数字>.json：
- case_id：同文件名去掉 .json
- source_pmcid / source_pmid / source_url / license（CC 许可原文）
- diagnosis：{ key: bacterial_pneumonia | acute_pyelonephritis | influenza_covid19 | sle_active_no_infection | sle_with_bacterial_infection | adult_onset_still, name_ja, name_en, source_text }
- modifiers：{ tocilizumab: { on: true|false|"not_mentioned", last_dose_hours_before_onset: 数或 null, source_text }, liver: { grade: none | cirrhosis_compensated | cirrhosis_decompensated | acute_liver_failure | "not_mentioned", source_text } }
- onset：{ hour_zero_definition（原文里把哪一刻当 0 点）, precision_hours（24 = 只精确到天）, source_text }
- severity：{ score: 0 到 1, rubric_version, evidence（原文依据，不许引用 CRP 值） }
- crp_series：[ { hours_since_onset, hours_precision, raw_value, raw_unit: "mg/dL" | "mg/L", mg_per_L, location（表 / 图 / 段落 + 编号）, figure_read: true|false } ]，至少 4 条，按时间排
- treatments：[ { name_ja, name_en, kind: antibiotic | antiviral | steroid | tocilizumab | other, start_hours_since_onset, stop_hours_since_onset 或 null } ]
- quality_warnings：[ 字符串 ]
- notes：原文里与 CRP 走向有关、但上面装不下的话（原文语言照抄）

## 规矩

- 不改 v5 主线、不改 stories/ engine/ vocab/ 任何文件；所有东西只在 experiments/crp_greybox/ 下。
- 不花真钱：Vertex / Gemini / 别家付费 API 一概不碰；不用 synthetic case。
- 所有医学名词 日本語 + English，不写中文译名（代码、文档、commit 信息都算）。
- 每个 except 不许吞错。
- 一条一个 commit；git remote -v 有 origin 且之前的提交是推上去的才 push，没有就只本地提交、不建远端。
- 不碰 C:\Users\wangw\Desktop\YakuAI 下任何东西。
- 预计 3 小时。交回 C:\Users\wangw\.yakuai\briefs\vesmed_crp_greybox_skeleton_20261109_HANDBACK.md，15 行以内：一页说明的结论（v5 的 CRP 能不能抽成基线、C' 怎么样）、四条待查证各一句结论与出处、U1 到 U10 冻结后的等级表（哪几条硬）、骨架有哪些模块、测试数、commit 列表、留给工头 / CEO 定的点、未验路径、你最没把握的地方。白话，CEO 不是程序员，他要知道的是"考题定了没、骨架能跑了没、四条待查查清了没"。
