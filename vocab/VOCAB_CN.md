# 封闭词表（core vocabulary）规范

日期：2026-10-18。这是新主线的第一块基石。

## 为什么要有它

旧系统让每个病自己发明轴名，184 个病发明了 6341 个可观察轴，545 个词干同时存在 `_presence / _activity / _severity` 几种写法。
病例里出现一个病没列的词，就按"这个病预言它正常"扣 74 个对数单位。于是排名变成"谁列的词和结构化 agent 用的词重合得多"。
旧病例和地形一起修出来，方言一致，94.5%；独立结构化的新病例，方言不同，2/10。

新规则：**词表先于任何故事定下来，定了就冻结。每个故事必须对词表上每一项表态。表外的发现保留原文，交给前台 LLM 用，不进打分。**

## 收录规则

1. 只收"就诊时能观察到的中性事实"：化验、生命体征、症状、体征、影像所见、常规体液检查、少数就诊阶段就有的微生物/血清学结果、少数病人背景。
2. 不收：事件风险（`*_hazard`）、死亡风险、治疗上下文（`treatment_modifier`，如药敏、肾剂量调整）、source control 需要、病名本身、确诊性检查（活检、病理、培养定种、确诊抗体）。这些另有去处（治疗层 / 确诊层），不属于就诊观察。
3. 一项 = 一个可测的东西。不拼接两个独立化验（`serum_amylase_lipase` 禁止），不做模糊打包（`flu_like_symptoms` 禁止）。
4. 同一临床概念只有一个 id。旧 axis_id 的所有写法进 `aliases`。
5. 定性版本不单独收录，而是作为数值项的派生标志：`thrombocytopenia_presence` = `platelet_count` 低于 150；`tachycardia_presence` = `heart_rate` 高于 100。派生标志写在 `derived_flags`，加载病例时若只有定性记录，按阈值一侧的截断区间处理，不伪造数值。
6. 症状/体征收到"临床区域级"：`abdominal_pain` 为主项，`right_upper_quadrant_pain` 等为它的子项（`parent`）。不收"大腿内侧"这种碎片。
7. 影像收"器官 + 所见类型"级，例如 `pulmonary_consolidation`、`pleural_effusion`、`biliary_duct_dilation`、`brain_mri_abnormality`。更细的描述留原文。
8. 目标规模 200–300 项。超出的候选先不收；真实病例反复证明有稳定诊断价值再加，加一项要记录是哪些病例逼出来的。

## 条目 schema

```json
{
  "id": "serum_alt",
  "name_en": "Alanine aminotransferase",
  "name_ja": "ALT",
  "category": "lab_liver",
  "kind": "continuous",
  "unit": "U/L",
  "log_scale": true,
  "healthy_range": [7, 56],
  "uln": 56,
  "lln": null,
  "aliases": ["alanine_aminotransferase", "alt", "serum_alt"],
  "parent": null,
  "source": "health_reference/v1_core_axes.json#serum_alt"
}
```

- `kind`：`continuous`（有单位的数值）、`binary`（有/无）、`ordinal`（有序分级，如 GCS、尿蛋白 +~++++）。
- `binary` 项用 `healthy_prevalence`（健康人出现这个发现的概率，通常 0.01–0.05）代替 `healthy_range`。
- `continuous` 项必须有 `healthy_range` 与 `uln`（上限）或 `lln`（下限，如血红蛋白、血小板），单位固定；病例若用别的单位，加载时换算，换算表写在 `unit_conversions`。
- `log_scale`：跨数量级变化的化验为 true（转氨酶、CRP、铁蛋白、胆红素、D-dimer、降钙素原、LDH 等）。
- `parent`：子项只在父项存在时有意义。
- 每项都要有 `source`：健康参考文件、教科书范围或 `assumed`。

## 派生标志

```json
{"flag": "thrombocytopenia_presence", "from": "platelet_count", "rule": "below", "threshold": 150}
```

加载病例时，只有定性记录的，按"低于阈值"的截断区间计分；有数值的，用数值，忽略定性记录，避免双算。

## 冻结与修订

- `core_vocab.json` 顶部写 `version` 与 `frozen_on`。
- 修订只能追加条目或追加 alias，不能改已有 id 的含义。每次修订记录触发的病例编号。
- 任何故事文件都要记录它是对哪个 `version` 作答的。
