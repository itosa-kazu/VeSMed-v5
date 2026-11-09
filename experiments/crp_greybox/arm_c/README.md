# C 臂：基线

**C（主基线）= v5 现行的 serum_crp 表示**，实现在 `baseline_v5.py`（只读 `distillations/v5_*.json` 的数据，
不导入、不改 v5 代码）。为什么选它、它从哪来、和 A/B 差在哪，见上一级 `README.md` 第 1 节。

- 预测：v5 区间当先验抽 4000 条折线，用病人前两个 CRP 点加权（宽度与 A/B 推 z 的相同），取加权中位数。
- 附带读数：区间全取中点、不加权的那一条。
- 不加药物、不加肝病：v5 运行时不读这些（`trajectory_modifications` 在 v5 打分代码里引用数为 0）。
- 两处待工头定：インフルエンザ / influenza 与 COVID-19 按 `diagnosis.name_en` 选 v5 条目；
  細菌性肺炎 / bacterial pneumonia 用 肺炎球菌肺炎 / pneumococcal pneumonia 条目。

**C'（候选，第一批不实现）= 新主线 stories 的 serum_crp 读数**，只覆盖 細菌性肺炎 / bacterial pneumonia、
急性腎盂腎炎 / acute pyelonephritis、ウイルス性肺炎 / viral pneumonia 三个病；见上一级 `README.md` 第 2 节。

第二批（2026-11-09 深夜）：`evaluate.py` 是 C 臂的命令行（`python -m arm_c.evaluate --variant weighted_median|midpoint
--practice-dir <dir> | --holdout-dir <dir>`，输出与 `greybox/evaluate.py` 同形，另加 `variant` 与 `v5_files`）；
练习集两种读数的结果在 `REPORT_practice.md`，原始 JSON 在 `practice_runs/`。三臂比较与判定在 `greybox/compare.py`，
评法见上一级 `README.md` 第 4 节。
