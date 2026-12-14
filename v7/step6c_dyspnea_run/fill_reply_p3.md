照 [拆法方案.md](file:///C:/Users/wangw/.yakuai/scratch/vesmed_step6b_20261214/fill_ws/拆法方案.md) 整张表已铺完并交叉核对完毕：

- **身体状态与治疗表**（[state_manual.json](file:///C:/Users/wangw/.yakuai/scratch/vesmed_step6b_20261214/fill_ws/blocks/state_manual.json)）：保留旧编号 `0..28`，将并装的 20 个旧格纯化拆分至 `29..53`，并新增呼吸困难核心单机制格 `54..78`（共 79 格）；同步扩充治疗表（43 条、`etio 0..38` / `phys 0..16` / `readout 0..3`）。
- **词表追加与拆分**（[vocab_additions.json](file:///C:/Users/wangw/.yakuai/scratch/vesmed_step6b_20261214/fill_ws/blocks/vocab_additions.json)）：写入 24 组旧词 `splits` 与 126 项新单实体所见（听诊、症状、心电图、影像、肺功能、胸水、实验室、微生物与背景既往史）。
- **机制块与读数块**（[mechanism_block.json](file:///C:/Users/wangw/.yakuai/scratch/vesmed_step6b_20261214/fill_ws/blocks/mechanism_block.json)、[readout_block.json](file:///C:/Users/wangw/.yakuai/scratch/vesmed_step6b_20261214/fill_ws/blocks/readout_block.json)）：重建 28 个机制子块（覆盖全部 `0..78` 格的推力读入与状态写出，含 2 条有界反馈，每子块输入 ≤ 8）；重接并扩充读数头至呼吸困难全套所见，回头调校了完全房室ブロック的心率抵消权重与急性胆管炎／胸膜炎／心タンポナーデ的接线。
- **病卡与病名单**（[病名单.md](file:///C:/Users/wangw/.yakuai/scratch/vesmed_step6b_20261214/fill_ws/病名单.md)）：`interstitial_pneumonia` 与 `acute_heart_failure` 标为 `retired: true`；9 张保留旧卡全部按新格与新词重接；新建 57 张独立病卡（合计 66 张现役病卡 + 2 张退役卡）。

**还没铺或拿不准的地方**：
1. **背景既往史未进打分**：[vocab_additions.json](file:///C:/Users/wangw/.yakuai/scratch/vesmed_step6b_20261214/fill_ws/blocks/vocab_additions.json) 里 `category: "context"` 的喫煙歴・気管支喘息既往・COPD既往・慢性心不全既往等按规矩仅作背景读入，[patient_block.json](file:///C:/Users/wangw/.yakuai/scratch/vesmed_step6b_20261214/fill_ws/blocks/patient_block.json) 仍只接原有 7 路宿主特征，后续若要让既往史调制先验或严重度需再扩宿主通道。
2. **少数旧词连续量的对数/线性尺度**：`词表.md` 未标原有非读数头连续项（如 `serum_haptoglobin`、`serum_ammonia`、`csf_protein`、`serum_bilirubin_indirect`）是否 `log_scale`，已按常规量级填写焦点头权重，实跑后若与引擎内部标度不一致需微调。
3. **未跑脚本校验与数值拟合**：本趟未执行任何命令，也未对着病例试跑；66 张卡并排后，临近鉴别对（如 細菌性胸膜炎 vs 膿胸 vs 結核性胸膜炎、各種間質性肺疾患之间、各心原性肺水腫原因疾患之间）的相对权重细节待上机看曲线再收口。
