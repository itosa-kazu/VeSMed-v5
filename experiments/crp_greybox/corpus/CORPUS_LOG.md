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
