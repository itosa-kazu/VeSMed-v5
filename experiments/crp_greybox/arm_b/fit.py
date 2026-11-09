"""B 臂梯度拟合的接口（第一批不实现，只定签名与约定，见 arm_b/README.md）。"""
from __future__ import annotations

OPTIMIZER = "scipy.optimize.minimize(method='L-BFGS-B')"
SOFT_PENALTY_WEIGHT = None  # λ：实现时事先定一个数写在这里，不按保留集调


def pack(box_set):
    """控制点形的一套盒子 → (向量, 上下界列表, 名字列表)。推→产量曲线按"起点 + 每段非负增量"摊开。"""
    raise NotImplementedError("arm B is not implemented in batch 1")


def unpack(vector, names, template_box_set):
    """向量写回一套盒子（与 A 臂同格式的 JSON 字典）。"""
    raise NotImplementedError("arm B is not implemented in batch 1")


def objective(vector, names, template_box_set, practice_cases):
    """练习集主指标 + SOFT_PENALTY_WEIGHT × 软考题偏差之和。"""
    raise NotImplementedError("arm B is not implemented in batch 1")


def fit(template_box_set, practice_cases, starts):
    """多起点 L-BFGS-B，返回练习集上最好的一套盒子与拟合记录。"""
    raise NotImplementedError("arm B is not implemented in batch 1")
