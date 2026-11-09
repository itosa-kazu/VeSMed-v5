# CRP 灰箱实验：一页说明（2026-11-09，代理 A）

任务规格见同目录 `TASK_CEO_20261109.md`（CEO 原文）和 `TASK_FOREMAN_A_20261109.md`（工头修正，优先）。本页只回答一个问题：**基线 C 拿什么当"老办法的 CRP 预测"**。结论先写：

- **基线 C 用 v5 现成的 CRP 条目，能抽出来，选它。** 六个病里五个在 v5 有直接对应的条目；"SLE＋細菌感染"没有单独条目，按 v5 自己的"两病同时在"的规则把两条叠起来。不需要退回"每病一条文献参数的简单曲线"。
- **候选 C'（新主线 stories 的 CRP 读数）只覆盖三个病**，而且它的曲线要先填"幅度、起病时间、恢复速度"三个空格才画得出来；第一批不实现，只记在这里。

---

## 1. v5 里 CRP 是怎么表示的

**轴的定义。** `master_axes.json:121495` 的 `serum_crp`：单位 mg/L，按对数尺度打分，183 个病的蒸馏文件里出现过。健康范围写在 `v5_joint_sde_case_test.py:815`：0.2 到 5.0 mg/L、对数尺度。病例里叫 `c_reactive_protein` 的值经 `v5_joint_sde_case_test.py:2876-2877` 的别名表并到这根轴上。

**每个病的 CRP 条目长什么样。** 每个病一个 `distillations/v5_<病>.json`，`axes` 里有一条 `serum_crp`，只有五个区间加一句话：起病前的基线、第几天到峰、峰值多高、峰顶平台持续几天、之后按几天的半衰期往下掉。没有"推""刹"、没有药、没有肝脏。和本实验六个病的对应（数字是 v5 原样）：

| 本实验的病 | v5 文件与行号 | 到峰（天） | 峰值（mg/L） | 平台（天） | 回落半衰期（天） |
| --- | --- | --- | --- | --- | --- |
| 細菌性肺炎 / bacterial pneumonia | `v5_D-PNEUMOCOCCAL-PNEUMONIA.json:1693`（v5 没有不分菌的"細菌性肺炎"，肺炎球菌肺炎 / pneumococcal pneumonia 最近；另有 誤嚥性肺炎 / aspiration pneumonia、レジオネラ肺炎 / Legionella pneumonia 可选） | 1–3 | 80–400 | 1–3 | 1.5–3 |
| 急性腎盂腎炎 / acute pyelonephritis | `v5_D-PYELONEPHRITIS.json:2347` | 1–4 | 80–350 | 1–4 | 3–7 |
| インフルエンザ / influenza | `v5_D-INFLUENZA.json:1284` | 2–4 | 20–150 | 1–4 | 2–5 |
| COVID-19 | `v5_D-COVID19-ACUTE.json:2048` | 7–14 | 50–300 | 3–10 | 3–10 |
| SLE 活動期 / active SLE | `v5_D-SLE-FLARE.json:1684` | 1–14 | 5–30 | 3–21 | 3–14 |
| 成人Still病 / adult-onset Still's disease | `v5_D137.json:1567`（文件名没有病名，内容是 AOSD） | 3–21 | 80–300 | 7–60 | 3–14 |
| SLE＋細菌感染 / SLE with bacterial infection | 无单独条目 | — | — | — | — |

此外两处和修饰条件有关、但 v5 运行时**不用**：`v5_D-COVID19-ACUTE.json:3894` 和 `v5_D137.json` 的 トシリズマブ / tocilizumab 条目写了"峰值乘 0.1–0.4"（COVID-19）和"乘 0.05–0.2"（AOSD）；`v5_D-PNEUMOCOCCAL-PNEUMONIA.json` 的抗菌薬条目也写了峰值、平台的乘数。整个 `v5_joint_sde_case_test.py` 里没有一处读 `trajectory_modifications`（grep 计数 0），所以 v5 的 CRP 预测里药是不起作用的。肝病对 CRP 的影响 v5 里没有。

**CRP 怎么进前向。** `v5_joint_sde_case_test.py:4575-4601` 的 `sample_mu_and_baseline`：在上面五个区间里各随机抽一个数，画一条折线——起病当天在基线，直线涨到峰，平台，再按抽到的半衰期向基线指数回落。`v5_sde_forward_v2.py:144-163` 是更早的同一条折线（那份脚本读的是桌面上的旧原型文件，轴名还叫 `c_reactive_protein`，不读仓库里的 distillations）。

**CRP 怎么打分。** v5 一份病例只看一个时刻（`snapshot_day`）：同一根轴取快照日之前最新的一个值（`v5_joint_sde_case_test.py:3687-3770`）。两个以上的病同时在时，各病相对健康的偏移在对数空间里相加；方向相反时只取最强的那个、其余打 5% 的折扣（`:10486-10495`）。最后和别的轴一起进多元正态打分（`:10721`、`:11136`），宽度取峰值区间宽度的四分之一（`:4604`）。

**这对本实验意味着什么。**

1. 能抽：给定病和"起病后第几小时"，用每个区间的中点画那条折线，就是 v5 的"典型 CRP 曲线"；用 v5 自己的区间当先验、按病人前两个 CRP 值给随机抽出来的折线加权，就是 v5 用同样信息能做到的个体化预测。两种都不用改 v5 一行代码，只照抄那条折线的画法（`arm_c/`）。
2. 第一批定的做法：**基线 C = v5 折线，区间当先验，用前两个点加权，取加权中位数当预测**；区间中点那条不加权的折线作为附带读数一并报告。这样 C 和 A、B 用的信息一样多（都是诊断＋前两个点），比的是表示本身。
3. v5 的"回落半衰期"写的是 1.5 到 14 天，这不是 CRP 本身的清除速度（约一天，见 `FACTS.md` U1），而是"病好得多快"和"清除"混在一起的一个形状数。v5 没有"清除锁死、只改产量"这层结构，这正是本实验要比的东西。
4. 要工头定的两处：インフルエンザ / influenza 和 COVID-19 在 v5 是两条，本实验并成一个键 `influenza_covid19`，基线按 fixture 里 `diagnosis.name_en` 选哪一条；細菌性肺炎 / bacterial pneumonia 默认用肺炎球菌肺炎 / pneumococcal pneumonia 那条。

## 2. 新主线 stories 里的 CRP（候选 C'）

**名字。** 工头说明里写的 `c_reactive_protein` 在新主线里不是条目名：词表 `vocab/core_vocab.json:523` 的条目叫 `serum_crp`（日本語 CRP、English C-reactive protein，健康 0.2–5.0 mg/L，对数尺度），`c_reactive_protein` 只是它的别名（`:537`）。故事里的读数都写在 `readouts.serum_crp` 下。

**读数长什么样。** 一个故事对 CRP 只写四件事：往上走、峰值范围、多少病人会动、比驱动力晚几天。例：`stories/bacterial_pneumonia.json:38` 峰值 40–450、95% 的病人会动、晚 0.5–2 天；`stories/pyelonephritis_nonobstructive.json` 峰值 40–380、晚 1–2 天、回落比故事默认慢 1.5 倍；`stories/viral_pneumonia.json` 峰值 10–220、晚 1–2 天。故事层面另写起病窗口、上升需要几天（細菌性肺炎 0.5–3 天）、恢复半衰期（1–5 天）、哪些医生动作会把病关掉（抗菌薬开始）。

**曲线怎么生成。** `engine/generator.py:73-105` 先按故事和病人时间线画驱动力开关（病灶在 = 开，抗菌薬开始那天 = 关）；`:108-126` 把开关变成 0 到 1 的响应（按"上升几天"跟上去、按"恢复半衰期"掉下来）；`:196-204` 把响应乘幅度空格，在对数空间里从健康中点往峰值中点拉。也就是说 CRP 的高度、到峰时间、回落速度全部来自故事的共用时间参数和三个空格，没有 CRP 自己的清除。

**能不能当基线。** 本实验六个病里，新主线只有細菌性肺炎 / bacterial pneumonia、急性腎盂腎炎 / acute pyelonephritis（非閉塞性 / non-obstructive）、ウイルス性肺炎 / viral pneumonia 三个故事（`stories/` 下共 18 个故事，没有 SLE、成人Still病、COVID-19 单独的故事，也没有 トシリズマブ / tocilizumab 和肝病输入）。三个病上可以抽：把幅度、起病时间、恢复速度当成病人旋钮，用前两个点去填，然后往后预测。它和 v5 的差别是：有"抗菌薬开始就关掉"的治疗输入，而且已经有了真实病例上调过的常数（`stories/sweep_2026-10-19.md`）。**第一批不实现**；若工头要，第二批在 `arm_c/` 里加一个只评三病的 C'，结果单列，不和 C 混。

## 3. 本目录

`TASK_*.md` 任务书；`FACTS.md` 四条待查证的结论与出处；`tests/` 考题（`test_units.py` 冻结，哈希在 `FROZEN_MANIFEST.json`）与骨架自检；`greybox/` 骨架；`arm_a/` `arm_b/` `arm_c/` 三个臂的接口；`corpus/` 病例（`SCHEMA.md` 是格式，其余归代理 B）。

**封存 r1 核对（任何人都能跑）。** `python experiments/crp_greybox/corpus/split_check.py --sealed-root <封存目录 r1> [--staging-cases <暂存 r1\cases>]`：用 `greybox/fixture.py` 真加载全部病例、按 `sealed_manifest.json` 里的 `split_rule` 重分，核对 `corpus/practice/`、两份 manifest、`holdout/`；退出码 0 = 全对，1 = 分配对不上，2 = 分配对但仓库里出现了保留集的 PMCID（只报计数）。

## 4. 评法（2026-11-09 深夜写定，在任何保留集结果出来之前；评完不许改）

保留集只评一次，三臂同时评（CEO 任务书第 121 行），比较与判定由 `greybox/compare.py` 做，代码头部的说明与这里一致。

- **配对**：A、B、C 三份 evaluate 输出必须是同一个 split、同一组 case_id（不同就报错，不取交集），按 case_id 对齐。
  C 用 `weighted_median` 读数（第 1 节第 2 条）；`midpoint` 只旁报。
- **区间**：每臂主指标与成对差 A−B、A−C、B−C 都用按病例 bootstrap，95%（CEO 任务书第 132 行），重抽 2000 次、种子
  20261109——与第一批骨架 `greybox/metrics.py` 里 `N_BOOT`、`BOOT_SEED` 是同一对数（种子取实验开工日期），compare 显式传入。
- **判定**（每条判定在输出里带触发它的 CEO 任务书原文与行号，运行时逐字核对文件）：
  1. A 终版冻结考题（`tests/test_units.py`，用 `arm_a/loop.py` 的 `run_unit_tests` 跑）pytest 退出码 ≠ 0 → FAIL（第 138 行）。
  2. A−C 区间整段 > 0 → FAIL（第 138 行"保留集不如C"，"不如"按第 132 行要求区间不跨 0）。
  3. A−C 区间整段 < 0，且 A−B 区间不是整段 > 0 → PASS（第 136 行）。
  4. A−C 区间跨 0（含碰 0）→ HONEST_UNSUPPORTED（第 137 行）。
  5. A 确定地优于 C、却确定地劣于 B：三条规则都没直接写，记 HONEST_UNSUPPORTED 并标 `rule_gap`，交工头 / CEO 定。
  "病例不够"没有写定的例数门槛，不发明；例少就体现在区间宽上。
- **敏感性分析（旁报）**：保留集 25 例里 6 例在仓库别处能查到（`corpus/CORPUS_LOG.md` 第 9 节"已知泄漏"）。
  `compare --exclude-overlap --cases-dir <保留集目录>` 用 `corpus/split_check.py` 的 `repo_leaks`（与 split_check
  退出码 2 同一份判定）找出这些例，从三臂一起剔掉，按同一套评法另报一组；本次评估自己写在 `results/` 下的输出与三份输入
  JSON 里的命中不算。只报剔掉几例，不报例名或 PMCID。**主结论用全部 25 例，剔后那组只旁报。**
