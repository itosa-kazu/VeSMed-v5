# CRP 灰箱语料 r1：检索与筛选记录（2026-11-09）

本文件只记"怎么找、怎么筛、为什么排除"。不含任何病例内容，不列 PMCID；病例本身在仓库外的暂存区，由封存代理处理，写手代理不应看到。严重度尺子见同目录 `SEVERITY_RUBRIC.md`（v1，先于任何病例提交）。

## 1. 规格来源

- CEO 任务书「范围」「病例语料」两节，加工头 2026-11-09 的修正：
  - 老库 `distillations/cases/` 不复用：全是单时点快照，带 3 个以上不同日 CRP 值的只有 1 份，所以全部新收。
  - 入选改成发病后至少 4 个不同时刻的 CRP。正好 3 个点的另放，不计入目标。
  - 严重度按事先提交的尺子打分，不用 CRP 或任何炎症指标。
  - 只收、只放仓库外暂存区，不分练习 / 保留，不封存。
- "典型优先、不收奇病"沿用 `research/infection_family/CASE_SPEC.md` §2 的精神。

## 2. 来源与取数

- 只用开放获取全文，且必须带 Creative Commons 许可（CC BY、BY-NC、BY-NC-ND、BY-NC-SA、CC0）。每例都原文照抄许可句。
- 检索：Europe PMC REST `search`（resultType=core）。
- 全文：Europe PMC `fullTextXML`。当天该接口对 30–60% 的请求返回 HTTP 500，回退到 NCBI（efetch / OAI-PMH）取同一篇 JATS XML。每个入选病例都回查过 Europe PMC 收录与 CC 许可。
- 图片：PMC Article Datasets（AWS 开放桶，免费、无密钥）。CRP 只画在图上时，下载原图读值，并标 `figure_read`。
- 没有用任何付费 API。

## 3. 入选与排除（实际执行版）

入选要同时满足以下 8 条：

1. CC 许可的开放获取全文。
2. 单个病人、有个体病程。一篇文章只出一份 fixture。
3. 年龄 ≥ 16 岁。
4. 最终诊断明确：
   - 感染：培养、抗原、PCR 或影像，加上作者诊断。
   - SLE：SLICC 2012 或 EULAR/ACR 2019 分类标准。
   - 成人スチル病 / adult-onset Still disease：Yamaguchi 标准，且作者排除了感染与 悪性腫瘍 / malignancy。
   - SLE活動期・感染なし：作者明确排除了感染。
   - SLE＋細菌感染：SLE 在本次发病前已确诊，且 細菌感染 / bacterial infection 已证实。
5. 发病后至少 4 个不同时刻的 CRP，每个都能定到某一天。
   - 发病前的基线值可以保留，但不计数。
   - 没有日期的值（如"CRP 后来正常"）不算点，原文照抄进 notes。
6. 发病日至少能定到天。"3 天前""2 周前"可以；"几天前""几周前"不行，除非另有带日期的事件能把它钉住。
7. 典型优先。下列情况排除：
   - 罕见病原体（zebra）、"unusual presentation"、"first reported"、"mimicking"、诊断陷阱类文章。
   - 只能收非典型病例时，必须写 `atypical:` warning。
8. 混杂可以收，但两个条件都要满足：属于本次病程的点 ≥ 4；受影响的点和事件写进 warnings。

排除码（日志里用）：

| 码 | 含义 |
| --- | --- |
| `not_cc_license` | 无 CC 许可 |
| `not_single_patient` | 综述、队列，或系列病例没有个体数据 |
| `diagnosis_unclear` / `wrong_diagnosis` | 诊断不明确，或不是目标诊断（含移植腎、新发 SLE 等） |
| `atypical_or_rare` | 奇病、罕见宿主、罕见并发症是主题 |
| `pediatric` | 小児 / pediatric，年龄 < 16 岁 |
| `crp_lt3_times` | 可定日的 CRP 少于 3 个 |
| `crp_times_undatable` | 有值但定不了日 |
| `onset_undetermined` | 发病日定不到天 |
| `figure_unreadable` | 图读不出 |
| `confounded` | 另一炎症过程主导 CRP，本次病程剩不到 4 个点 |
| `other` | 其他 |

## 4. 检索式

一共 193 条检索式。每条都逐条记录了时间、命中数、返回数和原文，存在暂存区各代理的 `screen_log/<agent>_queries.tsv`，不进仓库。下面是各组有代表性的式子族。所有式子都另加了 `OPEN_ACCESS:y` 和 CC 许可过滤，大多还加了 `PUB_TYPE:"Case Reports"`。

**細菌性肺炎 / bacterial pneumonia**
- `TITLE:(pneumonia OR pneumococcal OR Legionella ...) AND TABLE:("CRP" OR "C-reactive protein")`：主力。
- `FIG:"CRP" AND "clinical course"`：找到只把 CRP 画在病程图里的日本报告。
- `"hospital day" AND "C-reactive protein" AND pneumonia`：命中多，但收获少。

**急性腎盂腎炎 / acute pyelonephritis**（上一轮几乎没找到，这次换了打法）
- 全文短语：`(pyelonephritis OR "focal bacterial nephritis" OR "lobar nephronia") AND "C-reactive protein" AND ("hospital day" OR "day 3" OR "on day" OR "day 5")`，约 900 条。
- 题目：`TITLE:(pyelonephritis OR urosepsis ...) AND (CRP OR "C-reactive protein")`。
- 分型和场景：
  - `"acute focal bacterial nephritis" / "acute lobar nephronia"`
  - `"obstructive pyelonephritis" AND (stent OR nephrostomy)`
  - 妊娠
  - 大腸菌菌血症 / E. coli bacteremia
  - 尿路来源菌血症
  - 気腫性腎盂腎炎 / emphysematous pyelonephritis
- 期刊限定：Intern Med、IJU Case Rep、Urol Case Rep、IDCases、Clin Case Rep、J Med Case Rep、BMC Urol 等。
- 不加 case-report 类型过滤再搜一遍。
- 并发症角度：DIC、敗血症性心筋症 / septic cardiomyopathy 等。
- 筛法：所有命中都用脚本数全文里带数字的 CRP 个数，再人工读。

**インフルエンザ・COVID-19 / influenza, COVID-19**
- `TITLE:"influenza" AND "C-reactive protein"`
- 抗ウイルス薬 / antiviral 药名，加 `ABSTRACT:"influenza"`
- `"hospital day" / "illness day"` 短语
- 期刊限定：Intern Med、J Korean Med Sci、Respirol Case Rep 等。
- COVID-19 加 肝硬変 / cirrhosis 或 肝不全 / liver failure。
- COVID-19 加 トシリズマブ / tocilizumab 加 関節リウマチ / rheumatoid arthritis。

**SLE 两组**
- `"systemic lupus erythematosus" AND "C-reactive protein" AND (flare OR "lupus nephritis")`
- `lupus AND (sepsis OR bacteremia OR pneumonia OR "septic arthritis" OR pyelonephritis OR cellulitis OR meningitis) AND "C-reactive protein"`
- `CASE:` 段落检索（血液培養 / blood culture、菌血症 / bacteremia 等）
- `TABLE:CRP` / `FIG:CRP` 加 `TITLE:lupus`
- 期刊限定：Intern Med、Mod Rheumatol Case Rep、Lupus、BMC Rheumatol 等。
- 西、法、葡语的 SLE + CRP 检索。

**成人スチル病 / adult-onset Still disease**
- `TITLE:("adult-onset Still" OR "Still's disease" OR AOSD) AND "C-reactive protein"`：主力，约 220 条。
- 同一式子去掉 case-report 过滤。
- 期刊限定摘要检索：Intern Med、Mod Rheumatol Case Rep、Clin Case Rep、Medicine、Front Immunol 等。

**修饰条件（跨诊断）**
- トシリズマブ使用中 / on tocilizumab：
  - `tocilizumab AND "C-reactive protein" AND (pneumonia OR pyelonephritis OR "urinary tract infection" OR influenza OR COVID-19)`
  - `"masked" / "normal CRP" / "last dose of tocilizumab"` 短语
  - `TITLE:("IL-6 receptor" OR anti-IL-6)`
  - 风湿科期刊限定
  - `CASE:` 段落检索
- 肝硬変・肝不全 / cirrhosis, liver failure：
  - `cirrhosis AND (pneumococcal OR Klebsiella OR pyelonephritis OR urosepsis) AND "C-reactive protein"`
  - `"acute liver failure" AND ("adult-onset Still" OR COVID-19 OR influenza)`

## 5. 筛选过程

1. **检索。**
2. **题目层排除**：综述 / review、コホート / cohort、小児 / pediatric、别的病、一看就是奇病。
3. **脚本自动初筛**：解析全文 XML，数正文和表格里带数字的 CRP，看图注里有没有 CRP。
   - 全文能取到且数字少于 3 个、又没有 CRP 图的，记为排除。
4. **人工读**：读全文的病例段、表格，必要时读图。决定收、thin 或排除，每篇一行日志。
5. **写 fixture**：按共用格式写。脚本校验格式、单位换算、点数，并确认严重度依据里没有 CRP、炎症指标或体温。
6. **一致性检查**：
   - 严重度分数是否符合尺子的锚点加减规则。
   - 有没有重复 PMCID。
   - 有没有同一时刻出现两个值。
7. **自查**：随机抽 5 例回原文，逐值核对。结果写在暂存区 INDEX 末尾：33 个值全部一致，或在自报误差内。

分工：7 个收集代理并行，每个诊断一个；SLE 后来拆成两个；另有一个专找修饰条件的代理。每个代理把自己的检索式、逐篇决定和报告写进暂存区。工头做汇总、一致性检查和抽查。

## 6. 计数

**文章**
- 被记录的文章（按 PMCID 去重）：3,590 篇。
  - 题目层或脚本自动初筛排除：2,518 篇。
  - 看了筛选卡或全文：1,072 篇。
- 另有一部分命中只被脚本数过 CRP、没逐篇记日志（肺炎组约 150 篇，修饰组约 360 篇，SLE＋感染组约 4,500 篇全文被自动分诊），不在上面的数里。

**筛选卡或全文层面的排除原因**

| 原因 | 篇数 |
| --- | --- |
| `crp_lt3_times` | 776（其中 SLE 组约 629 篇是脚本自动计数排除的） |
| `atypical_or_rare` | 88 |
| `other` | 62（主要是全文接口 HTTP 500 且题目不够典型而未追、"不是在用 トシリズマブ" 等） |
| `wrong_diagnosis` | 25 |
| `confounded` | 19 |
| `crp_times_undatable` | 12 |
| `onset_undetermined` | 12 |
| `pediatric` | 10 |
| `diagnosis_unclear` | 6 |
| `not_single_patient` | 5 |
| `figure_unreadable` | 2 |
| `not_cc_license` | 1 |

**结果**：收 51 例（发病后 ≥ 4 个 CRP 时刻），另有 thin 2 例。

| 诊断 / 修饰 | 收到 | 目标 | 够不够 |
| --- | --- | --- | --- |
| 細菌性肺炎 / bacterial pneumonia | 13 | ≥ 8，封顶 15 | 够 |
| 急性腎盂腎炎 / acute pyelonephritis | 7 | ≥ 8 | 差 1，且全部是非典型 |
| インフルエンザ・COVID-19 | 12（インフルエンザ 1） | ≥ 8，封顶 15 | 够，但几乎全是 COVID-19 |
| SLE活動期・感染なし / active SLE without infection | 3 | ≥ 8 | 不够 |
| SLE＋細菌感染 / SLE with bacterial infection | 2 | ≥ 8 | 不够 |
| 成人スチル病 / adult-onset Still disease | 14 | ≥ 8，封顶 15 | 够 |
| トシリズマブ使用中 / on tocilizumab（发病时在用） | 1 | ≥ 5 | 不够 |
| 肝硬変・肝不全 / cirrhosis, liver failure | 4 | ≥ 5 | 差 1 |

另有 10 例是发病后把 トシリズマブ 当作治疗给的。它们不算修饰条件，但给药时刻都已结构化。

## 7. 为什么有几组收不够（每层都有日志或报告作证据）

**急性腎盂腎炎**
- 典型、无并发症的病例不会单独写成病例报告。能发表的，都是因为别的地方不寻常：気腫性 / emphysematous、妊娠 / pregnancy、罕见宿主、敗血症性心筋症 / septic cardiomyopathy。这一条有 24 篇因 `atypical_or_rare` 排除作证。
- 西方报告通常只印入院化验（20 篇因 `crp_lt3_times` 排除）。连续 CRP 主要出现在日本、中国报告的病程图里。
- 停在"发表习惯"这一层：这是来源类型的事实，再多搜病例报告也只会得到非典型病例。

**SLE 两组**
- 约 900 篇提到 CRP 的 SLE 病例报告，约 750 篇最多只给 2 个值。作者不在 flare 时追踪 CRP，这正是实验本身的前提。
- 有连续 CRP 的少数几篇，多是 劇症型 / fulminant、被 抗菌薬 / antibiotics 混杂、新发 SLE，或罕见病原体。

**インフルエンザ**
- 有连续 CRP 的开放获取报告，大多被 細菌・真菌の重複感染 / bacterial or fungal co-infection 主导，或者主题是罕见并发症（脳症 / encephalopathy、心筋炎 / myocarditis 等），或者是 小児 / pediatric 病例。

**トシリズマブ使用中**
- 几乎所有"トシリズマブ＋感染"的报告，都是发病后才把它当治疗用。
- 少数发病时已在用的，只印 1 个 CRP 值，用来说明"被掩盖了"。

**肝硬変**
- 肝硬変 病人感染的报告，主题多是 特発性細菌性腹膜炎 / spontaneous bacterial peritonitis、膿瘍 / abscess、蜂窩織炎 / cellulitis，或 まれな菌血症 / rare bacteremia，不在六个诊断之内。
- 少数在六个诊断之内的，CRP 不超过 2 个。

## 8. 已知缺陷

- **本机 `python` 是一个 .cmd 包装，会吞掉参数里的双引号。** 几个代理的第一条检索因此被放宽了，日志里照实记的是实际执行的式子；之后改为直接调用解释器。放宽只会多出命中，不会漏掉。
- **自动初筛脚本漏认 Unicode 连字符写的 "C‐reactive"（U+2010，Wiley 系期刊）。** "CRP" 缩写仍能认出。腎盂腎炎 组用规范化后的脚本重筛了一遍，没有新增。
- **SLE 组的自动计数脚本，对单位只写在表头的表格计数为 0。** SLE＋感染 代理用按表格识别的脚本重查了 3,070 篇，加上已排除的 141 篇，没有新增。
- **约 33 篇成人スチル病 文章因全文接口持续 HTTP 500、且题目不够典型而未追。**
- **病程图的图注里不提 CRP 时，自动初筛不会打开那张图，** 只画在这类图里的 CRP 曲线可能漏掉。
- **语料里约一半的 CRP 点是从图上读的。** 每个点标 `figure_read`，误差写在该例的 warnings 里。

## 9. 封存 r1（2026-11-09 19:28 JST，封存代理）

- **加载**：51 例全部用 `greybox/fixture.py`（commit 7e762e7，放行开始时刻为 null 的治疗）真加载一遍，51/51 通过，格式修正 0 处，没有改任何文件。19 例里 41 条治疗原文没给开始日期（抗菌薬 24、ステロイド 8、other 9），加载时各加一条 warning，不进模型的治疗输入。thin 2 例不封存、不进任何集。
- **分法**（原文写在 `sealed_manifest.json` 的 `split_rule`，实现在 `split_check.py` 的 `assign()`）：按诊断分层；每例取 `source_pmcid` 字符串的 sha256，在同一诊断内按十六进制字符串升序排，前 floor(0.6 × n) 例练习、其余保留。SLE活動期・感染なし / active SLE without infection 与 SLE＋細菌感染 / SLE with bacterial infection 全放保留集。トシリズマブ / tocilizumab 与 肝 修饰不单独分层。
- **计数**：

| 诊断 | 练习 | 保留 |
| --- | --- | --- |
| 細菌性肺炎 / bacterial pneumonia | 7 | 6 |
| 急性腎盂腎炎 / acute pyelonephritis | 4 | 3 |
| インフルエンザ・COVID-19 / influenza, COVID-19 | 7 | 5 |
| 成人スチル病 / adult-onset Still disease | 8 | 6 |
| SLE活動期・感染なし / active SLE without infection | 0 | 3 |
| SLE＋細菌感染 / SLE with bacterial infection | 0 | 2 |
| 合计 | 26 | 25 |

- **修饰落在哪边**：肝硬変・肝不全 / cirrhosis, liver failure 4 例全落在保留集（练习集 0 例）；トシリズマブ使用中 / on tocilizumab 的 1 例落在练习集（保留集 0 例）；发病后用了 トシリズマブ 的 10 例，练习 7、保留 3。这是"修饰不分层"的直接结果，没有调整。
- **放在哪**：练习集在 `corpus/practice/`；保留集与它的 manifest、盐、51 例全量副本、格式修正日志都在仓库外的封存目录。仓库里只有 `corpus/sealed_manifest.json`（分法、练习集 id 与哈希、保留集按诊断与修饰的计数、加盐匿名 id 与文件哈希、保留集 manifest 的哈希、封存时刻），不含保留集的 PMCID。
- **已知泄漏（待工头定）**：保留集 25 例里有 6 例在封存之前就已经能从仓库里找到（都在 `experiments/crp_greybox/` 之外）：5 例的 PMCID 在主线 発熱・感染症 家族 2026-10 的病例与来源记录里，其中 2 例连带按天的 CRP 值；另 1 例的 PMID 作为文献依据出现在旧 v5 atlas 的一个文件里。`split_check.py` 每次扫整个仓库的路径与内容（PMCID 与整段数字的 PMID），找到就以退出码 2 报告，只报计数。

## 10. 收病例 r2（2026-11-09 19:23–21:15 JST，r2 收病例代理）

全文在 `CORPUS_LOG_r2.md`（r2 代理写、封存 r2 时原样并进仓库；不含 PMCID / DOI）。一句话：新收 15 例（J-STAGE 9、PMC 6）+ thin 1；SLE活動期・感染なし / active SLE without infection 3 → 6，SLE＋細菌感染 / SLE with bacterial infection 仍 2，トシリズマブ使用中 / on tocilizumab 1 → 13（其中 9 例诊断落在六个键之外），肝硬変・肝不全 / cirrhosis, liver failure 仍 4。尺子 v1.1 与格式补充见 `SEVERITY_RUBRIC.md` 文首与 `SCHEMA_ADDENDUM.md`。

## 11. 封存 r2（2026-11-10 00:10 JST，封存 r2 代理，分支 seal-r2）

**工头裁定原文（2026-11-09 深夜，对 r2 交回第 10 条；照做）：**
- (a) 新诊断键 other_bacterial_infection 与 CRP_<KEY>_JSTAGE<n> 编号：读取器放行；SCHEMA_ADDENDUM 进仓库 corpus/（并进 SCHEMA.md 或作为 SCHEMA_ADDENDUM.md 并在 SCHEMA.md 开头指过去，二选一，写明）。→ 取后者：`SCHEMA_ADDENDUM.md` 单独成文，`SCHEMA.md` 开头一行指过去。
- (b) 入院时严重度的时间点 = 第一次测 CRP 的那次就诊：写成约定进尺子 v1.1 / SCHEMA，注明"入院当日"与"第一次测 CRP 的就诊"两种读法都存（字段名你按 SCHEMA_ADDENDUM 已有的定，一处定义）。→ 约定只写在 `SCHEMA_ADDENDUM.md` 第 1 节，尺子文首指过去。字段 `severity_at_admission` / `severity_at_admission_evidence`。实际数据只有一种读法的分：r1 补打分代理报告 50 / 51 例的时间点就是序列第一点那天，另 1 例按入院时刻打、两种读法级别相同（其余 50 例"入院当日"是否同一天没有逐例核过）；r1 补打分的初版读法（"第一次有临床评估的就诊"）的 15 个旧分在暂存里已被覆盖、没有留存（r2 交回第 7 条说"每条证据里都写了另一种读法的分"，与 json 不符：51 条证据里 0 条有另一种读法的分）。
- (c) 用参考范围证明的单位更正：先不放宽，那几例照旧不进任何集；CORPUS_LOG 记为"CEO 待定"，写清是哪几例（匿名 id）、放宽能多几例。→ 见下"CEO 待定"。
- (d) サトラリズマブ 不认：不加修饰、相关例照第二轮代理的处理不进集。→ 1 例（匿名 id `f1221f944e3f`，NMOSD + 憩室穿孔 / diverticular perforation）不进任何集。
- 读取器的"≥4 点"改成"发病后 ≥4 个时点"（r1 交回第 2、8③ 条）。→ `fixture.n_post_onset_times`：`hours_since_onset ≥ 0` 的不同时刻 ≥ 4。

**加载**：改后的读取器把 r1 51 例 + r2 15 例全部真加载，66 / 66 通过；"发病后 ≥ 4 个时刻"没让任何一例变不合格。格式修正 0 处（`sealed\r2\format_fixes.log` 只有说明）。thin：r1 的 2 例与 r2 的 1 例都只有 3 个发病后时刻，新读取器全拒收（r1 thin 里原先能加载的那例，现在也被拒，与收病例规则一致）；不封存、不进任何集。

**r1 并入入院时严重度**：`merge_admission_r1.py` 把暂存 `r2\severity_admission_r1.json` 的两个字段原值插进 r1 每例文件（仓库练习 26 例、封存 r1 的 holdout 25 例与 all 51 例），其余键（`full_course_v1_1`、`admission_hour_since_onset` 等）不写进病例，`severity.score` 不改。文件哈希变了：`sealed_manifest.json` 与 `r1\holdout_manifest.json` 升为 manifest_version 2，各例保留 v1 哈希一栏（v1 哈希 = 去掉这两行后的文件，`split_check` 每次复算）；旧 `holdout_manifest.json` 原样留作 `holdout_manifest_v1.json`。按改后文件复算的分配与 v1 逐例一致（51 / 51，对照表在封存目录 `r1\v2_assignment_check.log`）。暂存 `r1\cases\` 没动，与 `all\` 去掉这两行后逐字节相同。

**分法**（r2 原文在 `sealed_manifest.json` 的 `r2.split_rule`）：同 r1，r2 自己一组单独分，r1 分配一例不动。J-STAGE 例没有 PMCID，分法与匿名 id 用 `case_id` 字符串。SLE 两类全放保留集。读取器认、但 `greybox/combine.py` 没有组合（没有疾病盒）的诊断 `other_bacterial_infection` 另放 `holdout_nobox\`，不进任何评估集。盐复用 r1 的 `salt.txt`（原样复制进 r2）。

**计数（练习 / 保留 / 无盒保留）：**

| 诊断 | r1 | r2 | r1 + r2 |
| --- | --- | --- | --- |
| 細菌性肺炎 / bacterial pneumonia | 7 / 6 / 0 | 1 / 2 / 0 | 8 / 8 / 0 |
| 急性腎盂腎炎 / acute pyelonephritis | 4 / 3 / 0 | 0 / 0 / 0 | 4 / 3 / 0 |
| インフルエンザ・COVID-19 / influenza, COVID-19 | 7 / 5 / 0 | 0 / 0 / 0 | 7 / 5 / 0 |
| 成人スチル病 / adult-onset Still disease | 8 / 6 / 0 | 0 / 0 / 0 | 8 / 6 / 0 |
| SLE活動期・感染なし / active SLE without infection | 0 / 3 / 0 | 0 / 3 / 0 | 0 / 6 / 0 |
| SLE＋細菌感染 / SLE with bacterial infection | 0 / 2 / 0 | 0 / 0 / 0 | 0 / 2 / 0 |
| その他の細菌感染症 / other bacterial infection | — | 0 / 0 / 9 | 0 / 0 / 9 |
| 合计 | 26 / 25 / 0 | 1 / 5 / 9 | 27 / 30 / 9 |

修饰：トシリズマブ使用中 / on tocilizumab 练习 2（r1 1、r2 1）、保留 2（r2 的 2 例肺炎）、无盒 9；肝 修饰 r2 没有新例。

**放在哪**：r2 练习 1 例（細菌性肺炎 / bacterial pneumonia，トシリズマブ使用中 / on tocilizumab）在 `corpus/practice_r2/`：00:10 封存时写进了 `corpus/practice/`，工头 2026-11-10 01:4x 裁"A1 写手与 B 臂都是对 26 例练习的，三臂评估前练习集冻结为 r1 26 例，r2 练习例从下一轮写手起用"，随即 `git mv` 到 `corpus/practice_r2/`（文件内容不变；`seal_r2.py` 的目标目录同步改成 practice_r2、脚本不重跑；`sealed_manifest.json` 的 r2 段加 `practice_location` 与 `practice_note`；`split_check` 复算 r2 分配时从 `practice_r2/` 读，r1 仍从 `practice/` 读）。`corpus/practice/` 恰 26 个文件，文件名与 main 上的 26 个逐一相同；仓库外 `vesmed_crp_sealed\r2\`（`all\` 15、`holdout\` 5、`holdout_nobox\` 9、`holdout_manifest.json`、`salt.txt`、`format_fixes.log`）；并集 `vesmed_crp_sealed\r1r2\`（`holdout\` 30 例复制件、`holdout_manifest.json` 带 r1 / r2 两份来源 manifest 的哈希）。仓库里 `sealed_manifest.json` 只多 `r2`、`r1r2`、`known_overlap_r1` 三段（计数、匿名 id、文件哈希、manifest 哈希），不含保留集的 PMCID、DOI、文件名或原文。

**仓库里能查到的保留集例（重叠）：**
- r1 的 6 例：工头 2026-11-09 20:4x 裁 (a)+(c)，原文："写手读取范围已限定在 experiments/crp_greybox/（任务书里写死、事后 grep 会话记录），结果里这 6 例单列（C 臂那位正在给 compare 加 --exclude-overlap）。split_check.py 把这项从'LEAK、退出码 2、待裁'改成'已裁 (a)+(c)、已知重叠 N 例、退出码 0'，仍只打计数不打例名。" 匿名 id 登记在 `sealed_manifest.json` 的 `known_overlap_r1`；`split_check` 只对这 6 例给退出码 0。
- **r2 新发现 1 例**：r2 保留集的 1 例細菌性肺炎 / bacterial pneumonia（匿名 id `fdb5d3afdb0c`）的 PMCID 出现在主线 発熱・感染症 家族的一份来源记录里（`experiments/crp_greybox/` 之外，1 个文件，只是候选列表一行，没有 CRP 值）。工头 2026-11-10 01:4x 裁：照 20:4x 对 r1 6 例的同一裁定 (a)+(c)，写手读取范围已限定，结果里单列。登记在 `sealed_manifest.json` 的 `known_overlap_r2`（形同 `known_overlap_r1`），封存目录 `r2\holdout_manifest.json` 与 `r1r2\holdout_manifest.json` 加同一字段（病例文件一个字节没动，135 个病例文件改前改后哈希逐一相同；两份 manifest 的旧版留在 `vesmed_crp_sealed\manifests_before_known_overlap_r2_20261110\`；受影响的 manifest 哈希随之更新）。`split_check` 带 `--sealed-root-r2` 退出码 0，打"已裁 (a)+(c)，已知重叠 r1 6 例 + r2 1 例"。

## 12. 保留集评法（事先登记于 2026-11-10 封存 r2 时，之后不许改）

- **主结论** = r1 保留集 25 例（`vesmed_crp_sealed\r1\holdout\`）。三臂写手的预测都是对它写的。
- **旁报一** = r1 ∪ r2 保留集 30 例（`vesmed_crp_sealed\r1r2\holdout\`；SLE活動期・感染なし 6 例、SLE＋細菌感染 2 例）。
- **旁报二** = r1 保留集剔掉 6 例已知重叠后的 19 例（`known_overlap_r1` 的匿名 id）。
- **旁报三** = r1r2 30 例去 7 例重叠 23 例（`known_overlap_r1` 6 例 + `known_overlap_r2` 1 例的匿名 id）。11-10 01:4x 工头在任何保留集评估之前登记。
- `holdout_nobox\` 的 9 例不进任何评估集。

## 13. CEO 待定（封存 r2 时）

- **(c) 用参考范围证明的单位更正**（正文 / 表把 mg/L 印成 mg/dL）：现在不放宽，这些例不进任何集。筛选日志里带 `unit_misprint` 的 5 篇（匿名 id，盐 = r1 salt）：`81f4e597e0e8`（r1，SLE + マクロファージ活性化症候群 / macrophage activation syndrome，13 个住院日的 CRP，只因单位不收；另有第 10 日起的混杂感染）；`f6e032519f6e`（SLE，另有发病时刻定不到天）；`bc77fecb2e86`（SLE，另有时刻定不了、疫苗后新发 SLE）；`5f16413db2a1`（SLE，另有时刻定不了）；`c3342f4ef18f`（トシリズマブ 例，另有诊断不明）。**只放宽单位这一条能多 1 例**（`81f4e597e0e8`，SLE活動期・感染なし）；r2 交回说"可救回 3 例 SLE"，按筛选日志另 2 例还卡在别的硬规则上。
- **r1 全程分要不要按 v1.1 重算**：v1.1（只有透析一项器官支持 = I4b 0.88）让 r1 两例的全程分 `severity.score` 按新条文会变；r1 补打分代理把新值记在暂存 `r2\severity_admission_r1.json` 的 `full_course_v1_1`，工头 2026-11-10 01:4x 裁定不写进病例文件，r1 文件仍是 v1 的分（分法与 A1 写手都按原值）。两例：练习例 `CRP_ACUTE_PYELONEPHRITIS_PMC10602843`（急性腎盂腎炎 / acute pyelonephritis）v1.0 0.70 → v1.1 0.90（I4b 0.88 + 血小板減少 / thrombocytopenia，封顶）；保留例 `2f196090880c`（急性腎盂腎炎 / acute pyelonephritis）v1.0 0.55 → v1.1 0.90（I4b 0.88 + 凝固障害 / coagulation dysfunction；补打分代理另指出 r1 漏计入院时血小板，按 v1 也应是 0.70；只算 v1.1 这一条、器官数照 r1 则是 0.88）。
- **入院当日读法要不要补打（需重新打分）**：工头 2026-11-10 01:4x 裁定 (b) 的"两种读法都存"与数据不符，约定已改写成与数据一致（`SCHEMA_ADDENDUM.md` 第 1 节、尺子 v1.1 文首）：现存 `severity_at_admission` = 第一次测 CRP 的那次就诊的分；r1 51 例里 50 例该时间点就是序列第一点当天，1 例（保留例，匿名 id `fcfd9f5f2211`）按入院时刻打、级别相同；"入院当日"这一读法未存，没补打、没改任何分。
