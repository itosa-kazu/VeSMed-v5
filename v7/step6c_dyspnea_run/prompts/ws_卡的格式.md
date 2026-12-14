# 卡和各块的格式（文件怎么写引擎才读得动）

这份只讲格式和接线，不讲数该多大。各格指什么、刻度怎么读，以 `blocks/state_manual.json`（手册）为准；手册里 `*_interface`、`*_layout` 几段是各块输入输出的正式定义。

## 文件
- `blocks/state_manual.json`：手册。状态线各格（`slots`）、病人特征、宿主向量 h、治疗表（`treatments`）、各块接口。
- `blocks/patient_block.json`：病人块。
- `blocks/mechanism_block.json`：机制块（`subblocks` 一串子块）。
- `blocks/readout_block.json`：读数块（`heads`，每个所见一个读数头）。
- `blocks/diseases/<disease_id>.json`：病卡，一病一个文件，文件名 = `disease_id`。现成的样子看 `blocks/diseases/bacterial_pneumonia.json`。
- `词表.md`：引擎认得的所见。读数头、焦点头的 `item_id` 只能用这里的 id，或你在 `blocks/vocab_additions.json` 里追加的 id（见下）；两处都没有的所见引擎读不进来。
- `blocks/vocab_additions.json`：词表追加（可选，现在还没有这个文件；要用就新建）。

## 通用的小网络（四种块都用它）
```
{"activation": "relu" | "softplus" | "tanh",
 "weights": [W0, W1(, W2)],    # 每层 W 形状 = [输出个数][输入个数]；1 到 3 层
 "biases":  [b0, b1(, b2)],    # 每层 b 长度 = 该层输出个数
 "film_h_indices": [...],      # 读宿主向量 h 的哪几维（0..7），可空
 "film_w_gamma": [[...]...],   # 形状 [第一隐藏层个数][len(film_h_indices)]；film_h_indices 空时写 null
 "film_w_beta":  [[...]...]}   # 同上
```
第一层输入个数最多 8。只有一层时没有激活（纯线性）。

## 病卡
```
{"schema_version": "v7_disease_block_v1",
 "disease_id": "...", "parent_group": "...", "name_ja": "...", "name_en": "...",
 "differentials": ["别的病的 id", ...],        # 只给人看，不进计算
 "read_global_slots": [..],                     # 0 到 2 个格，病灶从状态线读回
 "write_drive_slots": [..],                     # 至少 1 个格，病往这些格施力
 "tau_z_h": [z0 的时间常数(小时), z1 的时间常数(小时)],   # 都 > 0
 "etio_treatment_channels": [c0, c1],           # 这病听哪两路病因治疗（见手册 treatments 的 etio 路）
 "onset_grid_h": [h1, h2, h3, h4],              # 可选，见下
 "core_net": {小网络},
 "focal_heads": {"<词表 id>": {"item_id": "<同左>", "kind": "binary" | "continuous", "lag_h": .., "half_life_h": .., "net": {小网络}}},
 "unit_notes": {...},                           # 可选，文字，说各隐藏单元 / 输出什么意思
 "notes": {...}}
```
- `core_net` 输入（按次序）：z0, z1, severity（病情轻重，引擎在 0.6 / 1.0 / 1.6 几档里试）, tau_log = log1p(起病后小时数/24), 第 c0 路病因治疗, 第 c1 路病因治疗, 再接 `read_global_slots` 各格现值。输入个数 = 6 + len(read_global_slots)。
- `core_net` 输出（按次序）：z0 目标, z1 目标（都截在 0..4，按 `tau_z_h` 往目标松弛）, 再接 `write_drive_slots` 每格一个推力。输出个数 = 2 + len(write_drive_slots)。
- 焦点头输入 4 个：z0, z1, severity, tau_log。binary 输出 1 个（p 的 logit）；continuous 输出 2 个（delta_z, p 的 logit）。
- 起病之前病卡输出一律是 0。
- `onset_grid_h`（新加，可选）：这个病从起病到第一次就诊大约隔多久，写 4 个负数（小时，相对第一个所见；越负 = 起病越早），引擎倒推时只在这 4 个起病时刻里试。不写时用 [-96, -48, -24, -6]。范围 -2160（90 天）到 0。

## 一格要动，得有机制子块接
病卡往某格的推力（`write_drive_slots`）不直接改那格：它进入「推力和」，只有被某个机制子块列进 `drive_slots` 才被读到；状态线上每一格都往「各机制子块对它的输出之和」松弛（速度看该格 `default_tau_h`），没有任何子块在 `write_slots` 里写的格会一直回到 0。所以加新格时，要同时有子块读它的推力、写它。

## 机制子块（`mechanism_block.json` 的 `subblocks`）
```
{"subblock_id": "...", "is_feedback": false,
 "read_slots": [..], "read_lags_h": [..],      # 读状态线哪几格、各延迟几小时（≤ 手册 max_lag_h）
 "drive_slots": [..],                           # 读哪几格的病卡推力和
 "phys_treatment_channels": [..],               # 读哪几路生理治疗
 "write_slots": [..],                           # 输出写到哪几格
 "net": {小网络}}
```
输入个数 = len(read_slots) + len(drive_slots) + len(phys_treatment_channels) ≤ 8；输出个数 = len(write_slots)。

## 读数头（`readout_block.json` 的 `heads`，键 = 词表 id）
```
{"item_id": "...", "kind": "continuous" | "binary",
 "read_slots": [..], "read_lags_h": [..], "readout_treatment_channels": [..],
 "half_life_h": .., "lag_h": .., "net": {小网络}}
```
输入个数 = len(read_slots) + len(readout_treatment_channels) ≤ 8；continuous 输出 2 个（delta_z, p 的 logit），binary 输出 1 个。

## 加新格
在手册 `slots` 末尾追加，`slot_id` 接着往下编，写 `hint`（0 / 1 / 2 各指什么）、`added_on`、`default_tau_h`（> 0）。格的编号不删、不重排（各块按编号接线）。
- 拆一个旧格：旧编号留给拆出来的其中一样（改它的 `hint`），其余的接在末尾往下编；读写这一格的病卡、子块、读数头各接到哪一格，跟着改。
- 一格不再用：`"deprecated": true`，编号留着。

## 治疗表（手册 `treatments`）
病例里医生的动作（如 `start_betalactam_antibiotics`）靠这张表变成各路治疗信号。新写法（加新治疗、或者改旧治疗走哪几路时用）：
```
{"id": "...", "action_ids": ["病例动作名", ...],
 "channels": [{"target": "etio" | "phys" | "readout", "channel_idx": 整数, "waveform": "step" | "pulse", "pulse_duration_h": 小时(pulse 才要)}],
 "effect": "日本語 / English 说明"}
```
- `etio` 路给病卡（病卡用 `etio_treatment_channels` 挑两路听），`phys` 路给机制子块，`readout` 路给读数头。
- 表里现有几条没有 `action_ids` 的是旧写法，按它们 `effect` 里写的那样已经接好；同一个动作名写进新写法的条目后，以新条目为准。
- 现成的动作名：手册 `treatments` 里各条的 `action_ids`，加上旧写法那几条用的 start_antibiotics, start_betalactam_antibiotics, start_atypical_coverage, ercp_biliary_drainage, cholecystectomy_or_gallbladder_drainage, source_control_drainage, urinary_obstruction_relief, valve_surgery, iv_fluid_resuscitation, start_vasopressors, start_tocilizumab。要别的动作就自己起名（小写英文加下划线），写进新条目的 `action_ids`。

## 词表追加（`blocks/vocab_additions.json`，可选）
要用的所见 `词表.md` 里没有，就在这个文件里追加一项；之后读数头、焦点头就能用它的 id，看病例时也按它认所见。只许追加：`词表.md` 里已有的 id 不能在这里重写。
- `category` 可以用 `词表.md` 里没有的新分类名（小写英文加下划线）。
- `category` 写 `context` 的项：引擎读到了只当背景，不进打分；现在能进引擎的宿主背景只有手册 `patient_feature_channels` 那几路。
- 拆一个旧词：旧 id 不删（以前的病例还用它）。拆出来的各项照下面的格式追加，再在顶层 `splits` 里写 `{"旧 id": ["新 id", ...]}`；之后看新病例时按新的几项认，不再认旧 id。旧 id 的读数头留不留，你定。
```
{"splits": {"旧 id": ["新 id", "新 id"]},   # 可省
 "items": [
  {"id": "小写英文加下划线，不和词表已有的 id 或别名重名",
   "name_ja": "...", "name_en": "...",
   "category": "照词表的分类写（symptom / physical / imaging / vital / blood_gas / lab_cbc / lab_chem / lab_other / ...）",
   "kind": "binary" | "continuous",
   "unit": "continuous 写单位；binary 写 null",
   "log_scale": false,              # continuous 才用：true = 按对数看（这时健康范围两端都要 > 0）
   "healthy_range": [下限, 上限],    # continuous 必填（下限 < 上限）；binary 写 null
   "healthy_prevalence": 0.05,      # binary 必填，健康人身上见到它的机会（大于 0、小于 1）；continuous 写 null
   "aliases": []}                   # 可空；这项在病例里可能出现的别的 id 写法
]}
```

## 撤掉一张病卡
文件删不了：把那张卡的文件内容整份换成 `{"retired": true, "disease_id": "<原 id>"}`。这样的文件引擎不当病卡读。别的卡 `differentials` 里引用它的，跟着改。

## 其他
- 数都写成普通的有限数字（不要 NaN、Infinity、字符串）。
- `n_params` 这类计数字段可以不管，程序会重算。
