"""CRP 灰箱实验骨架。

一个文件一个职责：
    errors.py         所有报错类型
    limits.py         从文献来的结构性界限（U8 阈值）
    bathtub.py        浴缸与下水口（清除锁死，固定代码）
    monotone.py       保形单调插值（控制点曲线用）
    boxes.py          盒子接口：疾病盒 h、肝脏盒 g；控制点形与神经网络形的 JSON 加载
    constraints.py    硬约束网格扫描（违反直接抛错）
    combine.py        多病并存：推相加、刹相加（固定代码）
    fixture.py        病例 fixture 严格加载（格式见 corpus/SCHEMA.md）
    forward.py        整条链：病例或场景 → 推 / 刹 / 阻断 / 肝能力 → 产量 → 血中 CRP
    patient_knobs.py  病人旋钮 z：用前两个 CRP 值做网格最大后验
    metrics.py        主指标与按病例 bootstrap；次要的二选一后验只留接口
    evaluate.py       一批病例跑主任务（三个臂共用）；保留集只经命令行 --holdout-dir 读
    sealed.py         保留集路径守卫与练习病例的守卫读取（唯一定义处）

运行测试需要 pytest（默认 python 只有 numpy）：pytest / scipy 用 pip --target 装在仓库外的目录，
PYTHONPATH 指过去，例如
    $env:PYTHONPATH = "C:\\Users\\wangw\\.yakuai\\vesmed_crp_staging\\pylib"
    python -m pytest experiments/crp_greybox/tests -q
"""
