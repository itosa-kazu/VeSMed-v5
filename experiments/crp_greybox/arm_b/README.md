# B 臂：同一结构，用练习病例做梯度拟合（UDE 做法）

和 A 臂用同一个骨架、同一种盒子形（control_points）、同一批练习病例。区别只在数值怎么来：B 臂由优化器拟合，考题作罚项。

- 优化器：scipy.optimize.minimize 的 L-BFGS-B（有上下界，梯度用有限差分；scipy 装在仓库外的 pylib，不进系统 python）。
- 要拟合的数：控制点形盒子里每一个有名字的数（`fit.pack` 摊成一条向量，`fit.unpack` 写回 JSON），共 132 个。
  上下界从加载器（greybox/boxes.py）本身探出来（推 / 刹 0 到 1，阻断残余 0 到 U8 阈值，等等），所以大部分硬约束由界保证；
  推→产量曲线的"单调不减"用"推 = 0 处的产量 + 每段增量 ≥ 0"的参数化保证；推轴上的控制点位置沿用 v000 的网格，不拟。
- 目标：练习病例上的主指标（每例前两个点推 z，从第 3 个点起算误差；greybox.evaluate 口径）+ λ × 软考题偏差之和；
  硬考题与网格扫描在拟合结束后再查一遍（arm_a/loop.py 的 run_unit_tests），不过就记 FAIL，不偷偷修。λ 事先定一个数写进 `fit.py`（1/26，理由见 REPORT_practice.md 第 1 节），不按保留集调。
- 梯度：z 是 61 点网格的 argmax，目标分段光滑、分段边界上有跳变；梯度在每例当前的 z 上做前向差分（分段内部的真实导数），函数值照原样算；线搜索撞上跳变失败时从最好点重启（细节见 fit.py 文件头）。
- 多起点：A 臂第 0 版（只凭机制写的那版）+ 5 个随机起点（种子与抽法写死在 fit.py 顶部），每个起点一个进程并行；终版取硬考题全过的起点里练习主指标最低的。

跑法（PYTHONPATH 指 staging pylib；解释器 = AGENTS.md 的默认 `python`）：

```powershell
cd experiments/crp_greybox
python arm_b/run_fit.py --maxiter N --deadline 2026-11-10T06:30:00+09:00 --out-root arm_b --starts 0,1,2,3,4,5
python -m pytest arm_b/tests -q
```

输出：`arm_b/weights/start_<k>/`（每个起点的终点）、`arm_b/weights/final/`（终版六个盒子文件）、`arm_b/fit_records/start_<k>.json`、
`arm_b/fit_log.txt`（每起点每次迭代：目标、主指标、软偏差、硬约束快查）、`arm_b/fit_worker_<k>.log`、`arm_b/REPORT_practice.md`。
`arm_b/smoke_run/` 是整条链的小预算（maxiter 2）跑通记录。
