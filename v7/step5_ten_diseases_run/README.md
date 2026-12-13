# 第五步：一次铺十个互相难鉴别的病（2026-12-13）

业主 12-13 21:56–22:04 的意思：病先铺够一组（发热、呼吸困难、胸部影像有阴影，互相难分的十个），
Gemini 在一场对话里俯看整张鉴别表、凭直觉来回改（可以回头动已有的卡和共享块），不写理由、中间不被检查打断；
程序检查只管格式和算不算得动，带医学含义的判断不当关卡。之后业主自己丢真实病例进来看它的思路像不像临床医生。

## 名单（十一张卡）
細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical)、レジオネラ肺炎 / Legionella pneumonia、
インフルエンザ肺炎 / Influenza pneumonia、COVID-19肺炎 / COVID-19 pneumonia、誤嚥性肺炎 / Aspiration pneumonia、
ニューモシスチス肺炎 / Pneumocystis pneumonia、間質性肺炎（薬剤性を含む） / Interstitial pneumonia (including drug-induced)、
肺結核 / Pulmonary tuberculosis、急性心不全（心原性肺水腫） / Acute heart failure (cardiogenic pulmonary edema)、
肺塞栓症 / Pulmonary embolism，加上已有的急性胆管炎 / Acute cholangitis。

## 这里放的
- `prompts/before/`：第四步改后那套提示（本步之前最后一版）；`prompts/after/`：本步开场提示 `f1_prompt.md`、`填数规矩.md`、`卡的格式.md`（只讲格式和接线）、`病名单.md`、`词表.md`。
- `fill_replies/`：填数那场每一趟的交回原话和元数据。
- `numdiff_vs_step4.txt`：场外对比（对第四步冻结的块，逐文件数值叶子改 / 加 / 删，新格、新读数头、新子块、新治疗）。不回灌给 Gemini。
- `mechanical_gate_*.txt`：机械关卡（`python -m v7.mechanical_check`）的输出。
- `medical_expectations.md`：带医学含义的旧期望照跑的结果（只记录，不当关卡，不给 Gemini）。
- `FROZEN_step5.md`：冻结指纹。
- 冻结后（不动块、卡、提示、引擎参数）：
  - `medical_expectations.md/.json`：在冻结的十一张卡上重出（63 条，对不上 7 条）。
  - `practice6_internal_ste.json`、`practice6_internal.txt`：往后化验误差（因果截止，只当内部参考，不当成败、不回灌）。`v7.evaluate_step3_pilot` 写死了「V7 三张卡对 V6 同三张卡」，十一张卡跑不了；`internal_ste.py` 调它同一个逐例函数 `_run_v7_on_case`，只算 V7 这一路。跑法：`PYTHONPATH=. python v7/step5_ten_diseases_run/internal_ste.py <out.json> <bundle_sha256>`。
  - 业主看的「真实病例它怎么想的」那份只放草稿夹，不进仓库。

## 本步加的代码（引擎外为主）
- `v7/ask.py`：丢病例进来看思路的入口。
- `v7/mechanical_check.py`：机械关卡。
- `v7/medical_expectations.py`：旧期望只报告。
- 引擎三处（不碰任何数）：手册治疗表新写法（`action_ids` + `channels`）；病卡可选 `onset_grid_h`，每张卡用自己的起病网格和时间轴；`infer_v7(patient_feature_overrides=)`。没用到这三样时结果与第四步逐项相同（第四步冻结的块上 6 个练习病例核过）。
