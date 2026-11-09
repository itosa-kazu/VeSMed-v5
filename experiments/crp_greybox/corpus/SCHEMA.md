# CRP 灰箱实验 病例 fixture 格式

> **第二轮补充见 `SCHEMA_ADDENDUM.md`**（工头 2026-11-09 深夜裁定 (a)(b)，封存 r2 时进仓库）：入院时严重度两个字段与时间点约定、J-STAGE 例的 `JSTAGE<数字>` 编号与 `source_doi`、新诊断键 `other_bacterial_infection`、"发病后 ≥ 4 个时刻"的数法。下面的格式本体不改；两处冲突（文件名只认 `PMC`、诊断键只有六个）以补充为准。

来源：工头派给代理 A 的说明 `experiments/crp_greybox/TASK_FOREMAN_A_20261109.md`「fixture 格式」一节，原样照抄，一个字没改。代理 A（骨架）与代理 B（收病例）共用这一份；骨架的加载器 `greybox/fixture.py` 严格按这一份读，缺字段直接报错，不补默认值。要改格式，写进 HANDBACK 由工头定，不在这里改。

---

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

---

## 加载器怎么读这份格式（代理 A 的理解，供代理 B 对照；不是格式的一部分）

上面的格式有几处没写死，加载器的读法如下；B 若有不同理解，写进 HANDBACK，由工头定，A 再改加载器（格式本身不动）。

- 文件名里 `PMC<数字>` 与 `source_pmcid` 必须一致；`case_id` 必须等于文件名去掉 `.json`。
- `source_pmid` 允许 `null`（有的 PMC 文章没有 PMID），但字段必须在。
- `raw_value` 可以是数或原文字符串（如 `"<0.3"`）；`mg_per_L` 必须是 ≥ 0 的数。`raw_value` 是数时，加载器核对换算：mg/dL 乘 10、mg/L 乘 1，差超过 1% 报错。
- `hours_since_onset` 可以是负数（起病前的值）；序列必须按时间不减排好。
- `severity.score` 必须是 0 到 1 的数；加载器只读不算。
- `last_dose_hours_before_onset`：`on` 不是 `true` 时应为 `null`。
- `treatments` 可以是空列表，`quality_warnings` 可以是空列表，`notes` 可以是空字符串；但三个字段都必须在。
- 多出来的未知字段不报错，原样保留在加载结果的 `extra` 里（格式没说禁止）。
- `treatments[].start_hours_since_onset` 为 `null`（原文没给开始日期）：工头 2026-11-09 定为放行。这条治疗留在加载结果的 `undated_treatments` 与 `raw` 里给人看，不进 `treatments`（模型的治疗输入只读 `treatments`），并在加载结果的 `quality_warnings` 末尾为每条加一句（哪条治疗、原文没给日期）。文件不改，不编时间。开始时刻是数以外的非 null 值（字符串、true、NaN）照旧报错。
