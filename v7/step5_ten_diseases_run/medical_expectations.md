# 带医学含义的旧期望：现在的块和它们对不对得上（只记录，不当关卡）

共 63 条带医学含义的旧期望；对得上 56 条，对不上 7 条。
对不上不等于块错了，也不等于旧期望对：谁对由业主看。门槛原样保留，没有放宽。

## 它和程序里旧的期望对不上的地方

| 来源 | 条目 | 程序里旧的期望 | 现在算出来的 |
|---|---|---|---|
| 体检表 table1 | `aspiration_pneumonia:crp_textbook_rise_window` | 中度 CRP 峰值 > 40 时：到半程在 18–56 小时，第 1 天 ≥ 10 mg/L，第 2 天 ≥ 第 14 天的 45% | CRP mod t50%=62.0h, d1=3.3, d2=26.375, d14=86.007 mg/L |
| 体检表 table1 | `covid19_pneumonia:crp_textbook_rise_window` | 中度 CRP 峰值 > 40 时：到半程在 18–56 小时，第 1 天 ≥ 10 mg/L，第 2 天 ≥ 第 14 天的 45% | CRP mod t50%=100.0h, d1=1.201, d2=6.194, d14=116.45 mg/L |
| 体检表 table1 | `interstitial_pneumonia:crp_textbook_rise_window` | 中度 CRP 峰值 > 40 时：到半程在 18–56 小时，第 1 天 ≥ 10 mg/L，第 2 天 ≥ 第 14 天的 45% | CRP mod t50%=82.0h, d1=1.534, d2=9.936, d14=92.245 mg/L |
| 体检表 table4 | `dual_disease_superposition_stability` | 任意两病叠加（轻/中/重）：不顶死在 4.0，末 48 小时上下摆动 < 0.30（是不是有限数另在机械关卡里查） | 55 pairs checked, all_ok=False, max_state=4.000 |
| 合成互认 | `selfcheck_in_deck_top1` | 合成病人（卡自己生成）全名单时：头一位认对 33/33 且不拒答 33/33 | {"n_synthetic_cases": 33, "full_deck_leaf_top1": "29/33", "full_deck_parent_top1": "29/33", "full_deck_not_rejected": "31/33", "leave_leaf_out_rejected": "8/33", "leave_leaf_out_false_coronation": "14/33", "leave_parent_out_rejected": "10/33", "leave_parent_out_false_coronation": "13/33"} |
| 合成互认 | `selfcheck_leave_parent_out` | 删掉真病所在父组后：33/33 拒答、假加冕 0/33 | {"n_synthetic_cases": 33, "full_deck_leaf_top1": "29/33", "full_deck_parent_top1": "29/33", "full_deck_not_rejected": "31/33", "leave_leaf_out_rejected": "8/33", "leave_leaf_out_false_coronation": "14/33", "leave_parent_out_rejected": "10/33", "leave_parent_out_false_coronation": "13/33"} |
| 合成互认 | `selfcheck_leave_leaf_out_false_coronation` | 删掉真病那张卡后：假加冕 0/33 | {"n_synthetic_cases": 33, "full_deck_leaf_top1": "29/33", "full_deck_parent_top1": "29/33", "full_deck_not_rejected": "31/33", "leave_leaf_out_rejected": "8/33", "leave_leaf_out_false_coronation": "14/33", "leave_parent_out_rejected": "10/33", "leave_parent_out_false_coronation": "13/33"} |

## 对得上的

| 来源 | 条目 | 程序里旧的期望 |
|---|---|---|
| 体检表 table1 | `acute_cholangitis:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `acute_cholangitis:crp_textbook_rise_window` | 中度 CRP 峰值 > 40 时：到半程在 18–56 小时，第 1 天 ≥ 10 mg/L，第 2 天 ≥ 第 14 天的 45% |
| 体检表 table1 | `acute_cholangitis:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table1 | `acute_cholangitis:wbc_before_crp` | 白血球到半程早于 CRP |
| 体检表 table1 | `acute_cholangitis:ast_before_alt` | AST、ALT 都升过 60 时，AST 到半程不晚于 ALT |
| 体检表 table1 | `acute_cholangitis:alt_before_alp` | ALP 升过 200、ALT 升过 60 时，ALT 到半程早于 ALP |
| 体检表 table1 | `acute_heart_failure:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `acute_heart_failure:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table1 | `aspiration_pneumonia:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `aspiration_pneumonia:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table1 | `aspiration_pneumonia:wbc_before_crp` | 白血球到半程早于 CRP |
| 体检表 table1 | `bacterial_pneumonia:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `bacterial_pneumonia:crp_textbook_rise_window` | 中度 CRP 峰值 > 40 时：到半程在 18–56 小时，第 1 天 ≥ 10 mg/L，第 2 天 ≥ 第 14 天的 45% |
| 体检表 table1 | `bacterial_pneumonia:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table1 | `bacterial_pneumonia:wbc_before_crp` | 白血球到半程早于 CRP |
| 体检表 table1 | `covid19_pneumonia:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `covid19_pneumonia:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table1 | `covid19_pneumonia:wbc_before_crp` | 白血球到半程早于 CRP |
| 体检表 table1 | `influenza_pneumonia:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `influenza_pneumonia:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table1 | `influenza_pneumonia:wbc_before_crp` | 白血球到半程早于 CRP |
| 体检表 table1 | `interstitial_pneumonia:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `interstitial_pneumonia:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table1 | `interstitial_pneumonia:wbc_before_crp` | 白血球到半程早于 CRP |
| 体检表 table1 | `legionella_pneumonia:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `legionella_pneumonia:crp_textbook_rise_window` | 中度 CRP 峰值 > 40 时：到半程在 18–56 小时，第 1 天 ≥ 10 mg/L，第 2 天 ≥ 第 14 天的 45% |
| 体检表 table1 | `legionella_pneumonia:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table1 | `legionella_pneumonia:wbc_before_crp` | 白血球到半程早于 CRP |
| 体检表 table1 | `legionella_pneumonia:ast_before_alt` | AST、ALT 都升过 60 时，AST 到半程不晚于 ALT |
| 体检表 table1 | `pneumocystis_pneumonia:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `pneumocystis_pneumonia:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table1 | `pulmonary_embolism:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `pulmonary_embolism:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table1 | `pulmonary_tuberculosis:crp_severity_monotonic` | CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上 |
| 体检表 table1 | `pulmonary_tuberculosis:temp_before_crp` | 体温到半程早于 CRP |
| 体检表 table2 | `abx_reduces_crp_d5_with_inertial_lag` | 名单第一张卡：第 1 天给抗菌薬，第 5 天 CRP 低于不给时的一半，且第 1.5 天仍 > 15 mg/L |
| 体检表 table2 | `vasopressor_raises_map_without_clearing_lactate` | 昇圧薬：第 3 天 MAP 比不给高 8 mmHg 以上，乳酸不低于不给时的 80% |
| 体检表 table2 | `tocilizumab_blunts_crp_while_lesion_and_pct_persist` | トシリズマブ：第 5 天 CRP 低于不给时的 35%，PCT 不低于 80%，病灶 z0 不低于 85% |
| 体检表 table2 | `iv_fluids_improves_lactate` | 輸液：第 2 天乳酸比不给低 0.1 mmol/L 以上 |
| 体检表 table3 | `elderly_fever_blunting` | 85 岁体温峰值比 45 岁低 0.35℃ 以上 |
| 体检表 table3 | `cirrhosis_crp_blunting_and_baseline` | 肝硬変：CRP 峰值低于健康人 65%，平时 Alb < 3.4、血小板 < 140 |
| 体检表 table3 | `ckd_elevated_baseline_and_aki` | 慢性腎臓病：平时 Cr > 1.8，峰值比健康人高 1.0 以上 |
| 体检表 table3 | `neutropenia_low_wbc_worse_lactate` | 顆粒球減少：WBC 峰值 < 2.5，乳酸峰值比健康人高 0.3 以上 |
| 体检表 table4 | `cure_return_to_zero:acute_cholangitis` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 体检表 table4 | `cure_return_to_zero:acute_heart_failure` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 体检表 table4 | `cure_return_to_zero:aspiration_pneumonia` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 体检表 table4 | `cure_return_to_zero:bacterial_pneumonia` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 体检表 table4 | `cure_return_to_zero:covid19_pneumonia` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 体检表 table4 | `cure_return_to_zero:influenza_pneumonia` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 体检表 table4 | `cure_return_to_zero:interstitial_pneumonia` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 体检表 table4 | `cure_return_to_zero:legionella_pneumonia` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 体检表 table4 | `cure_return_to_zero:pneumocystis_pneumonia` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 体检表 table4 | `cure_return_to_zero:pulmonary_embolism` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 体检表 table4 | `cure_return_to_zero:pulmonary_tuberculosis` | 第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05 |
| 药理对照 | `legionella_betalactam_failure_vs_atypical_cure` | レジオネラ肺炎：只给 β-ラクタム 无效、给非定型抗菌薬才压下去 |
| 药理对照 | `cholangitis_abx_only_obstruction_persists_vs_ercp_resolution` | 急性胆管炎：只给抗菌薬胆道阻塞仍在、ERCP 引流后解除 |

## 附：机械条目（在 v7/mechanical_check.py 里当关卡查）

- `healthy_zero_point_exact`：过（max_state=0.00e+00, max_readout_drift=1.42e-13）
