# C 臂（v5 基线）练习集报告（2026-11-09 深夜，工具手）

只跑了练习集 26 例（`corpus/practice/`）；保留集没有打开。命令与原始输出：

```powershell
python -m arm_c.evaluate --variant weighted_median --practice-dir corpus/practice > arm_c/practice_runs/C_weighted_median.json
python -m arm_c.evaluate --variant midpoint        --practice-dir corpus/practice > arm_c/practice_runs/C_midpoint.json
```

解释器 `C:\Users\wangw\Desktop\YakuAI\.venv\Scripts\python.exe`（3.12），`PYTHONPATH = C:\Users\wangw\.yakuai\vesmed_crp_staging\pylib`。
预测代码 `baseline_v5.py` 没改一行（N = 4000 条折线、种子 20261109、加权宽度 0.3）。

## 1. 主指标（每例从第 3 个点起 |ln 预测 − ln 实测| 的平均，再在病例间平均；区间 = 按病例 bootstrap 2000 次、种子 20261109）

| 读数 | 主指标 | 95% 区间 |
| --- | --- | --- |
| C 主读数：weighted_median（v5 区间当先验、前两个点加权、加权中位数） | **1.530** | 1.199–1.858 |
| C 附带读数：midpoint（区间中点、不加权） | 1.857 | 1.420–2.316 |
| 参照：A1 终版 v013（`arm_a/A1_control_points/FINAL.json`） | 1.220 | 0.950–1.517 |

成对差（同一批 26 例、同一次重抽；负 = 前者误差小；`metrics.paired_bootstrap_diff`，2000 次、种子 20261109）：

| 成对差 | 平均 | 95% 区间 | 跨 0 |
| --- | --- | --- | --- |
| A − C(weighted_median) | −0.310 | −0.652 – +0.010 | 是（刚好跨） |
| A − C(midpoint) | −0.637 | −1.049 – −0.275 | 否 |
| C(weighted_median) − C(midpoint) | −0.328 | −0.638 – −0.067 | 否 |

白话：在练习集上，写手的 A 比 v5 老办法平均少错 0.31 个对数单位（约 1.4 倍），但 26 例的区间刚好碰到 0，
按 CEO 第 132 行的规矩还算"分不出"。用前两个点加权确实帮了 v5（比不加权的中点曲线好 0.33）。
**这是练习集，A 是在这 26 例上改过 18 轮的，C 一次没改过；不能拿来预告保留集。**

## 2. 按诊断分（每例误差的平均）

| 诊断 | 例数 | A1 v013 | C weighted_median | C midpoint | 实际走的 v5 条目 |
| --- | --- | --- | --- | --- | --- |
| 急性腎盂腎炎 / acute pyelonephritis | 4 | 0.581 | 0.765 | 0.709 | v5_D-PYELONEPHRITIS 4 例 |
| 成人スチル病 / adult-onset Still disease | 8 | 1.749 | **1.441** | 2.262 | v5_D137 8 例 |
| 細菌性肺炎 / bacterial pneumonia | 7 | 0.946 | 1.157 | 1.271 | v5_D-PNEUMOCOCCAL-PNEUMONIA 7 例 |
| インフルエンザ・COVID-19 / influenza, COVID-19 | 7 | 1.255 | 2.440 | 2.637 | v5_D-COVID19-ACUTE 6 例、v5_D-INFLUENZA 1 例 |

成人スチル病 / adult-onset Still disease 是 C 比 A 好的唯一一组；A 的差距主要来自 インフルエンザ・COVID-19 组。

## 3. 两处工头定的选择（照 README.md 第 1 节第 4 条，代码注释在 `arm_c/evaluate.py` 头部）

1. インフルエンザ / influenza 与 COVID-19 在本实验是一个键 `influenza_covid19`，v5 是两条：按 fixture 的
   `diagnosis.name_en` 选，含 "covid" 或 "sars-cov-2"（不分大小写）走 `v5_D-COVID19-ACUTE.json`，否则走
   `v5_D-INFLUENZA.json`。练习集 7 例里 name_en 是 "COVID-19" 的 6 例、"influenza" 的 1 例。
2. 細菌性肺炎 / bacterial pneumonia：v5 没有不分菌的条目，用 肺炎球菌肺炎 / pneumococcal pneumonia
   （`v5_D-PNEUMOCOCCAL-PNEUMONIA.json`）。

## 4. v5 缺条目时走了哪条（fallback）

- 练习集 26 例没有一例因为"v5 没有这个病"而报错；`baseline_v5.v5_key` 遇到没有映射的诊断会直接报 KeyError，不静默替代。
- 用了替代条目的：細菌性肺炎 / bacterial pneumonia 7 例全走 肺炎球菌肺炎 / pneumococcal pneumonia（上面第 2 条）。
- 只在保留集出现、练习集没跑到的两条：SLE活動期 / active SLE → `v5_D-SLE-FLARE.json`；
  SLE＋細菌感染 / SLE with bacterial infection → v5 没有单独条目，按 v5 两病叠加规则把 `v5_D-SLE-FLARE.json` 与
  `v5_D-PNEUMOCOCCAL-PNEUMONIA.json` 两条折线在对数空间相加（`baseline_v5._combine`）。**这条叠加路径在病例上从没跑过**。
- 药物（トシリズマブ / tocilizumab、抗菌薬 / antibiotics）与肝病：v5 运行时不读，C 也不读（README.md 第 1 节）。

## 5. 最差 5 例（C weighted_median；表里四列：起病后小时、实测、C 加权中位数、C 中点曲线，单位 mg/L；前两行是加权用的点）

### CRP_INFLUENZA_COVID19_PMC7308141（COVID-19，C 3.262，A 0.492）

| 小时 | 实测 | C 加权 | C 中点 |
| --- | --- | --- | --- |
| 72 | 1.8 | 12.9 | 51.8 |
| 120 | 2.1 | 20.9 | 84.6 |
| 168 | 2.1 | 28.4 | 117.5 |
| 240 | 0.8 | 40.2 | 166.8 |

CRP 一直不到 3 的轻症；v5 的 COVID-19 峰值区间下限是 50 mg/L、到峰 7–14 天，任何一条抽出的折线都在往上走，加权压不下来。

### CRP_INFLUENZA_COVID19_PMC7675634（COVID-19，C 3.145，A 0.879）

| 小时 | 实测 | C 加权 | C 中点 |
| --- | --- | --- | --- |
| 24 | 89.6 | 29.9 | 18.9 |
| 144 | 74.3 | 162.2 | 101.1 |
| 168 | 145.4 | 188.6 | 117.5 |
| 192 | 120.8 | 213.3 | 133.9 |
| 240 | 5.4 | 238.4 | 166.8 |
| 288 | 1.3 | 248.3 | 175.0 |
| 408 | 0.6 | 210.1 | 175.0 |

第 10 天之后实测掉到个位数，v5 折线还在平台上（平台 3–10 天、回落半衰期 3–10 天）。

### CRP_INFLUENZA_COVID19_PMC7362677（COVID-19，C 2.774，A 1.651）

| 小时 | 实测 | C 加权 | C 中点 |
| --- | --- | --- | --- |
| 216 | 79.1 | 80.4 | 150.4 |
| 240 | 79.4 | 86.5 | 166.8 |
| 264 | 66.2 | 91.4 | 175.0 |
| 288 | 43.7 | 94.6 | 175.0 |
| 312 | 19.7 | 96.6 | 175.0 |
| 336 | 9.3 | 96.6 | 175.0 |
| 408 | 2.1 | 90.5 | 175.0 |
| 456 | 1.3 | 80.8 | 141.9 |
| 528 | 0.9 | 59.4 | 103.7 |
| 576 | 0.3 | 48.5 | 84.3 |

前两个点对得很准，之后实测按约一天的半衰期往下掉，v5 的回落最快也是 3 天半衰期，跟不上。

### CRP_ADULT_ONSET_STILL_PMC13627597（成人スチル病 / adult-onset Still disease，C 2.506，A 1.880）

| 小时 | 实测 | C 加权 | C 中点 |
| --- | --- | --- | --- |
| −480 | 103.9 | 5.0 | 2.8 |
| −408 | 74 | 5.0 | 2.8 |
| −336 | 118 | 5.0 | 2.8 |
| −288 | 97 | 5.0 | 2.8 |
| −240 | 40 | 5.0 | 2.8 |
| −192 | 53 | 5.0 | 2.8 |
| −144 | 98 | 5.0 | 2.8 |
| −72 | 7 | 5.0 | 2.8 |
| 0 | 3 | 5.0 | 2.8 |
| 24 | 18 | 20.1 | 18.4 |
| 96 | 2.4 | 65.2 | 65.2 |
| 168 | 1 | 109.4 | 112.0 |
| 264 | 1 | 151.6 | 174.4 |

这一例的 0 点在第一个 CRP 点之后（时间是负的）。v5 折线在 0 点以前一律是基线，前两个点只能碰到基线区间，加权等于没加；
0 点以后折线开始往上走，而实测在往下。这是 0 点定义与 v5"起病当天在基线"的画法对不上，不是 C 的代码错。

### CRP_ADULT_ONSET_STILL_PMC3957001（成人スチル病 / adult-onset Still disease，C 2.267，A 2.491）

| 小时 | 实测 | C 加权 | C 中点 |
| --- | --- | --- | --- |
| 336 | 118 | 116.7 | 190.0 |
| 432 | 111 | 124.8 | 190.0 |
| 600 | 18 | 123.8 | 190.0 |
| 672 | 14.7 | 121.7 | 190.0 |
| 768 | 31 | 118.6 | 190.0 |
| 792 | 35.4 | 118.0 | 190.0 |
| 936 | 6.1 | 111.8 | 190.0 |
| 1032 | 4.6 | 105.8 | 190.0 |
| 1128 | 7.5 | 96.9 | 168.4 |
| 1272 | 2 | 73.3 | 104.3 |
| 1656 | 4.2 | 21.0 | 30.3 |

v5 的成人スチル病 平台 7–60 天，治疗起效后的下降它没有输入可用（v5 不读药），A 在这一例也错得多。

## 6. 推测（未验证，标明是推测）

- 推测：C 在练习集上输给 A 的部分，大半是"v5 的回落太慢 + 不读治疗"：v5 把"病好得多快"和 CRP 自身清除混成一个
  1.5–14 天的半衰期，而实测在病好之后按约一天掉（`FACTS.md` U1）。COVID-19 两例最明显。
- 推测：保留集里 SLE＋細菌感染 / SLE with bacterial infection 的两条叠加会把峰抬得很高（SLE 的偏移加上肺炎球菌的偏移），
  这条路径在练习集没有病例可看。
