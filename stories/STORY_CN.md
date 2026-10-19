# 故事（story）规范

日期：2026-10-18。一个故事 = 一个候选机制怎么让词表上的指标随时间动。诊断倒着问它，治疗顺着问它，检查选择问它"查什么收紧最多"。

## 和旧 distillation 的根本区别

| 旧 | 新 |
|---|---|
| 每个病自己发明轴名，列多少算多少 | 词表固定（`vocab/core_vocab.json`），**每一项都必须表态** |
| 没列 = 系统替它断言"正常"，一条扣 74 个对数单位 | "正常"是故事自己明确说的；任何一条意外发现最多扣有限的分 |
| 状态向量 = 所有观察轴本身 | 隐藏状态只有：驱动力开关、幅度、起病时间、恢复速度 |
| 一次快照打分 | 整条轨迹拟合 |
| 治疗读病例预设答案 | 治疗从诊断后验出发 |

## 文件格式

一个故事一个 JSON，放 `stories/<story_id>.json`。

```json
{
  "story_id": "dili_acute",
  "name_en": "Drug-induced liver injury, acute hypersensitivity phenotype",
  "name_ja": "薬物性肝障害（急性・過敏型）",
  "vocab_version": "0.1",
  "distilled_from": "disease name only; vocab/core_vocab.json 0.1",
  "driver": "exposure",
  "timing": {
    "onset_lag_days": [0.25, 7],
    "rise_days": [0.25, 1],
    "recovery_half_life_days": [1, 8],
    "carryover_after_stop_days": [0.25, 2]
  },
  "relieving_actions": ["stop_suspected_drug"],
  "readouts": {
    "serum_alt": {"effect": "up", "peak_value_range": [280, 2800], "fraction_affected": 1.0, "lag_days": [0, 0], "decay_scale": 1.0, "mechanism": "hepatocellular_injury"},
    "serum_alkaline_phosphatase": {"effect": "up", "peak_value_range": [120, 300], "lag_days": [0, 0.5], "decay_scale": 2.0},
    "fever_history": {"effect": "present", "p_present": 0.3},
    "eosinophil_count": {"effect": "up", "peak_value_range": [0.5, 2.0], "fraction_affected": 0.3}
  },
  "unaffected": ["serum_sodium", "serum_potassium", "..."]
}
```

### driver（驱动力）

- `exposure`：由暴露驱动（药、毒物）。从暴露开始 + `onset_lag_days` 起作用，暴露停止 + `carryover_after_stop_days` 后开始恢复。
- `persistent_lesion`：由持续病灶驱动（梗阻、脓肿、持续感染）。从 `onset_window_days` 内的某天起一直在，直到 `relieving_actions` 里的动作发生。
- `self_limited`：自限。起病后持续 `plateau_days`，然后自行恢复。

### 动作（推球的手）

- `relieving_actions`：把驱动力完全关掉的动作 id 列表（`engine/schema.py` 的 `KNOWN_ACTIONS`）。
- `partial_actions`：只压一部分的动作，`{"start_antibiotics": 0.5}` 表示动作之后驱动力只剩一半（0 = 完全解除，1 = 没用）。例：急性胆管炎 / acute cholangitis 的抗菌薬在 ERCP 之前只压一部分；非定型肺炎 / atypical pneumonia 的マクロライド让自限期提前结束。同一个动作不能同时出现在两处。
- 故事和病例用同一套动作 id；病例里记录的动作日期是驱动力的输入。

### timing（人群范围，全是 `[low, high]`）

- `onset_lag_days`（exposure）或 `onset_window_days`（其余；相对就诊日，负数 = 就诊前）
- `rise_days`：驱动力开了之后指标追上去要几天
- `recovery_half_life_days`：驱动力消失后每过几天减半
- `carryover_after_stop_days`（exposure）、`plateau_days`（self_limited）

### 空格（每个病人自己填的，引擎决定，故事不写）

三个：`severity`（幅度，所有指标一起缩放）、起病时间（`onset_lag_days` 或 `onset_day`）、`recovery_half_life_days`；自限型故事再加第四个 `plateau_days`（自限持续期，2026-10-19 起）。网格由引擎从上面的范围生成。`rise_days`、`lag_days`、`carryover` 取范围中点，不参与拟合。**不允许按指标各开空格**。

### readouts（每个词表项的反应）

- `effect`：`up` / `down`（continuous 项）、`present`（binary 项）、`none`。
- `peak_value_range`：驱动力全开时这项指标的典型值范围，**用词表项的单位写绝对值**（不是倍数）。
- `p_present`：驱动力全开时这个发现出现的概率。
- `fraction_affected`：有多大比例的病人这项指标会动（默认 1.0）。不动的那部分按健康分布算。
- `lag_days`：相对驱动力的延迟（默认 `[0, 0]`）。
- `rise_scale` / `decay_scale`：这项指标相对故事默认上升/回落速度的倍数（默认 1.0）。
- `adapt_half_life_days`：驱动力持续时这项指标仍会自行消退（如梗阻时 ALT 的一过性尖峰）。
- `mechanism`：可选，解释用的机制名；不参与计算。

### unaffected

词表上故事认为"这个病通常不动它"的项，列 id。`readouts` 与 `unaffected` 的并集必须等于词表全集，否则加载报错。这就是"答全卷"。

## 打分规则（引擎内，故事不碰）

- 连续项：观察值与曲线的偏差按噪声标准化。噪声 = 测量噪声 ⊕ 模型噪声，模型噪声 = `peak_value_range` 宽度的 1/4，不低于下限。`fraction_affected < 1` 时按"动 / 不动"两成分混合。每条观察另加 2% 的宽尾成分，所以**一条再离谱的观察最多扣几个对数单位**。
- 二值项：`p = 健康患病率 + (p_present − 健康患病率) × 当时驱动力响应`，夹到 `[0.05, 0.95]`。有、无都计分。
- 只有定性记录的派生标志（如"血小板减少"）：按阈值一侧的截断区间算概率，不伪造数值；同一天有数值就用数值、忽略定性。
- 没观察到的项不计分。

## 蒸馏规则

- 给 LLM 的医学输入只有病名，英文 + 日文两个都给（`make_prompt.py <id> "<English>" "<日本語>"`）。不给病例、不给 mimic、不给它该考虑什么。
- `name_en` 与 `name_ja` 都必填。所有产物里的病名、药名、所见名写英日双语，不写中文译名。
- 必须对词表每一项表态；不确定就给宽范围和低 `fraction_affected`，不要跳过。
- 不写 `first_line` / `preferred` / 任何治疗偏好标签。
- 数字来源：LLM 自己的临床知识；故事文件顶部 `distilled_from` 记录词表版本与日期。
- 每个新故事进入名单前，必须先用一份它没见过的真实病例盲测。
