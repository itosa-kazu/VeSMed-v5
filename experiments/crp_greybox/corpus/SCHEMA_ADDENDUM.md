# fixture 格式补充（第二轮 r2，2026-11-09 19:27 JST 起草；2026-11-10 封存 r2 时按工头裁定定稿进仓库）

基础：仓库 `experiments/crp_greybox/corpus/SCHEMA.md`（格式本体一个字不改）。本文件只**追加**字段与约定；`SCHEMA.md` 开头指到这里。起草人是 r2 收病例代理；第 2、3 节原是"要工头定"，工头 2026-11-09 深夜已裁（原文见 `CORPUS_LOG.md`「封存 r2」），本文件按裁定定稿。读取器 `greybox/fixture.py` 按本文件读。

## 1. 入院时严重度（两个顶层字段，可选但成对出现）

| 字段 | 取值 | 说明 |
| --- | --- | --- |
| `severity_at_admission` | 0 到 1 的数 | 用与 `severity.score` **同一张尺子（v1.1）、同一套"锚点 + 每多一个新臓器障害 +0.05"的步骤**打分，只是时间窗不同：只用下面第 1 条那个时间点能知道的信息。 |
| `severity_at_admission_evidence` | 字符串 | 写法同 `severity.evidence`：`"<级别代号>: <一句理由>; quote: \"<原文照抄一句>\""`。级别代号同尺子（I0…I6、S0…S5、A0…A5）。不许引用 CRP、任何炎症指标、体温（尺子第 0.1 条）。 |

两个字段要么都在、要么都不在；读取器两个都读，进加载结果的 `severity_at_admission` / `severity_at_admission_evidence`。**模型的严重度输入仍是 `severity.score`（全病程最重）**，A1 写手是按它写的，不换；入院时分只记录、旁报用。r1 的 51 例在封存 r2 时把 `r2\severity_admission_r1.json` 里的这两个字段原值写进各自文件（别的键不加）；r2 的新病例收的时候就带着。

怎么打（工头 2026-11-09 深夜裁定 (b)：时间点 = 第一次测 CRP 的那次就诊）：

1. **时间点 = 测 `crp_series` 里第一个发病后 CRP 值的那次就诊**（通常就是入院当天 / 急诊当天；实验从 CRP 序列开始那一刻往后预测）。用那一天（到当天结束为止）原文记下的状态：到院时的生命体征与器官功能、当天定下的去处（一般病棟 还是 ICU）、当天上的 酸素投与 档次、当天开始的 昇圧薬 / 機械換気 / 透析。
   - **现存字段只有这一种读法**（工头 2026-11-10 01:4x 裁定：约定按数据写，不补打分、不改分）：`severity_at_admission` = 第一次测 CRP 的那次就诊的分。r1 的 51 例里，50 例（50 / 51）这个时间点就是 `crp_series` 第一点当天（r1 补打分代理的报告，暂存 `r2\reports\adm.md`）；1 例（保留例，匿名 id `fcfd9f5f2211`）的入院日早于序列第一点所在那天（文章把入院当天的化验画在图的下一日），按入院时刻打，级别与按序列第一点那天打相同。**"入院当日"这一读法未存**：其余 50 例的入院日是否也是序列第一点那天，没有逐例核过；要不要补打（需重新打分）是 CEO 待定（`CORPUS_LOG.md` 第 13 节）。r1 补打分的初版读法（"原文第一次有临床评估的就诊"，19:27）已被 19:55 修订取代，初版的 15 个旧分没有留存。
2. **不用后来的事**：那一天之后才出现的恶化、转 ICU、插管、死亡，都不进入院时分（它们只进 `severity.score`）。
3. **CRP 序列之前的就诊**（例如前几天门诊看过、在别的医院住过）不作为时间点；它们的状态若到 CRP 序列开始那天仍在（例如外院已插管转来），照算。第一个 CRP 值本身就是门诊测的、病人当天回家，才按门诊级（I0 / S0 / A0 = 0.15）。
4. **院内发病**（例如住院中出现的感染、术后感染）：时间点 = 发病后第一个 CRP 值那天，按当天的状态打分。
5. 原文没写那一天的状态时：取能确证的最高一级，不往上猜，在证据末尾加 `; uncertain: <缺什么>`；连去处都没写就按 I1 / S1 / A1 打并写 uncertain。
6. 证据句里写明这是第几小时（相对 `onset.hour_zero_definition`），例：`"I2: on arrival (hour 72) SpO2 91% on room air, nasal cannula started; quote: \"...\""`。
7. `severity.score`（全病程最重）照旧，定义不变；两者都在。不放进 `quality_warnings`。
8. SLE＋細菌感染：入院时分也用感染表（I 级）；可以但不必在末尾加 `SLE component: S? (0.xx)`。

## 2. 非 PMC 来源（J-STAGE 日文病例）的文件名与来源字段（工头已裁 (a)：放行）

- 文件名 `CRP_<KEY>_JSTAGE<数字>.json`，数字 = J-STAGE 文章 DOI 去掉非数字字符后的串（例 `10.2169/naika.105.1234` → `JSTAGE21691051234`）；`case_id` 同文件名。读取器核对：数字 = `source_doi` 去掉非数字字符。
- `source_pmcid`: `null`；`source_pmid`: PMID 或 `null`；`source_url`: J-STAGE 文章页；另加顶层 `source_doi`（JSTAGE 例必填；PMC 例可有可无）。
- 分法里的"PMCID 字符串"对 JSTAGE 例取 `case_id` 字符串（写在 `sealed_manifest.json` 的 r2 `split_rule` 里）；匿名 id 同理。
- `license`: 原文许可声明照抄；**不是 CC 许可的**，`diagnosis.source_text`、`onset.source_text`、`modifiers.*.source_text` 只写一句以内的引用加位置（"p.2 症例：…"），`notes` 留空串，不抄正文段落；`quality_warnings` 加 `license_not_cc: facts and short citations only`。

## 3. トシリズマブ 修饰条件下的诊断键（工头已裁 (a)：放行）

- 诊断落在原六个键之内的（細菌性肺炎、急性腎盂腎炎、インフルエンザ・COVID-19、SLE 两类、成人スチル病）照用原键，优先收这类。
- 落在六个键之外的细菌感染，用新键 `other_bacterial_infection`（name_ja `その他の細菌感染症（＋具体病名）`, name_en `other bacterial infection (+ specific diagnosis)`），严重度用感染表（I 级）。读取器放行；但 `greybox/boxes.py` 没有这个键的疾病盒、`greybox/combine.py` 也没有组合，所以这类病例封存时另放 `holdout_nobox\`，不进任何评估集（只计数）。

## 4. 边缘病例的写法（工头 r2 裁定）

- COVID-19 中用过 トシリズマブ、28 天内又得细菌性肺炎：`modifiers.tocilizumab.on = true`，`last_dose_hours_before_onset` 按日期算；`quality_warnings` 写 `tocilizumab_given_for_covid19: last dose <N> days before pneumonia onset (IL-6 receptor blockade lasts about 4 weeks)`。
- サトラリズマブ / satralizumab（另一种抗 IL-6 受体抗体）不算 トシリズマブ（工头裁定 (d)）：不加修饰，相关病例不进集。
- 用参考范围才能证明的单位更正（正文 / 表把 mg/L 印成 mg/dL）：先不放宽（工头裁定 (c)），这类病例照旧不进任何集，CEO 待定。

## 5. "≥ 4 点"的数法（封存 r2 时改读取器）

`crp_series` 至少要有 **4 个发病后的不同时刻**：`hours_since_onset ≥ 0` 的不同取值个数 ≥ 4（发病前的负小时点照收、不计数；同一时刻的两个值算一个时刻）。与收病例的入选规则一致（r1 交回第 2、8③ 条）。

### 修订记录（第 1 节）

- 19:27 初版：时间点 = "原文第一次有临床评估的那次就诊"。
- 19:55 修订：时间点 = "测第一个发病后 CRP 值的那次就诊"。为什么改：r1 补打分的代理按初版打完 51 例，有 8 例落在门诊级、37 例只能标 uncertain，因为"第一次评估"常是文章一笔带过的门诊或外院；而实验是从 CRP 序列开始那一刻往后预测。
- 2026-11-09 深夜 工头裁定 (b)：采用 19:55 的读法，作为约定写进本节与尺子 v1.1。
- 2026-11-10 01:4x 工头裁定：(b) 里"两种读法都存"与数据不符（51 条证据里 0 条带另一种读法的分），改写成与数据一致——现存字段只有"第一次测 CRP 的那次就诊"一种读法，"入院当日"读法未存；不补打分、不改任何分。
