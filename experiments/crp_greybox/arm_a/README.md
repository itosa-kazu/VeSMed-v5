# A 臂：写手 AI 直接写盒子里的数

写手是 Opus（订阅）。禁用梯度、优化器、自动参数搜索，也不得用病例数据自动拟合；可以跑前向看行为。
写手不得读保留集（包括文件名和病例 ID）。第一批只搭接口，不写盒子、不跑。
练习病例在 `corpus/practice/`；循环读病例只经 `greybox/sealed.py` 的 `load_practice_cases`，目录和每个文件打开前都过守卫，
路径里出现 `vesmed_crp_sealed` / `sealed` / `holdout` 就报 `SealedPathError` 停下。保留集只经 `python -m greybox.evaluate --holdout-dir` 读。
守卫只管代码路径；写手进程本身能不能读仓库外的封存目录，由派写手的人限定读取范围。

## 两支

| 支 | 目录 | 盒子的形 | 用途 |
| --- | --- | --- | --- |
| A1 | `A1_control_points/` | control_points（每个数有名字） | 默认 |
| A2 | `A2_nn/` | nn（隐藏层 ≤ 2、每层 ≤ 32） | 第二支 |

两支用同一个写手、同一套考题（`tests/test_units.py`）、同一批练习病例、同一份循环代码（`loop.py`）；
各放各的 `weights/` 与 `edit_log.md`。盒子格式与固定接线见 `greybox/boxes.py` 开头的说明。

每一版盒子放 `<支>/weights/v000/`、`v001/` …：一个 `liver.json` 加五个 `disease_<key>.json`，每个文件带 description。
改了就开新版本目录，旧版本不覆盖。

## 循环（最多 50 轮）

1. `loop.run_practice("A1", 版本号, 练习病例目录)`：硬约束扫描 → 跑考题 → 跑练习病例 → 写失败报告
   `<支>/reports/v<版本>.md`（硬测试结果、软测试偏差、每例误差、最差的几例的预测与实测并排）。
2. 写手读报告，复制上一版目录成新版本，改数字。
3. 每处改动用 `loop.append_edit_log` 记一条：轮次、form（control_points | nn）、改了哪个盒子的哪个数（或哪层）、改前、改后、一句理由。

第 0 版只凭机制知识和考题写，不看任何病例（回答 CEO 的问题 1）。

## 升级规则（CEO 2026-11-09 15:49 同意）

先用能读的形（A1 控制点）。只有考不过、而且失败确实是"这个形画不出那条曲线"时，才换神经网络；
换的那一步要在 edit_log 里留一条记录，`form_change_reason` 写明是哪条曲线、为什么控制点画不出来。
A2 作为第二支照常并行跑，它和 A1 的比较只看结果，不作为"换形"的理由。
