"""所有报错类型集中在这里。骨架里任何地方都不吞错：要么抛这里的类型，要么让原错往上走。"""


class GreyboxError(Exception):
    """骨架所有报错的父类。"""


class BoxFormatError(GreyboxError):
    """盒子 JSON 缺字段、多字段、数值越界、结构超限（层数 / 宽度 / 控制点数）。"""


class HardConstraintViolation(GreyboxError):
    """盒子违反硬约束（P ≥ 0、单调方向、阻断阈值、信号范围）。"""


class FixtureError(GreyboxError):
    """病例 fixture 不符合 corpus/SCHEMA.md：缺字段、类型错、取值不在枚举里。"""


class SealedPathError(GreyboxError, PermissionError):
    """写手那一侧的代码碰到了保留集的路径（守卫在 greybox/sealed.py）。"""


class BathtubInputError(GreyboxError):
    """浴缸的输入不合法：时间不递增、产量为负或非有限、初值为负。"""
