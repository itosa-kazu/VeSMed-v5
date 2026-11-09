"""保留集路径守卫（唯一定义处）。

保留集放在仓库外的封存目录（目录名含 vesmed_crp_sealed）。写手那一侧的代码（arm_a/loop.py）打开任何病例文件前
都要过 assert_not_sealed：先解析成真实路径（跟随链接），路径里出现下面任一标记就报 SealedPathError 停下，不静默跳过。
读保留集的唯一入口是 greybox/evaluate.py 的 --holdout-dir 参数。
"""
from __future__ import annotations

import os

from . import fixture
from .errors import SealedPathError

SEALED_MARKERS = ("vesmed_crp_sealed", "sealed", "holdout")


def is_sealed_path(path: str) -> bool:
    low = os.path.realpath(os.path.abspath(path)).lower()
    return any(m in low for m in SEALED_MARKERS)


def assert_not_sealed(path: str) -> None:
    if is_sealed_path(path):
        raise SealedPathError(f"{path}: looks like the sealed holdout (markers {SEALED_MARKERS}); "
                              "writer-side code may not open it; holdout is read only via evaluate --holdout-dir")


def load_practice_cases(practice_dir: str) -> list:
    """读练习病例的唯一入口：目录和每个文件在打开前都过守卫（碰到就报 SealedPathError 停下）。"""
    assert_not_sealed(practice_dir)
    names = sorted(n for n in os.listdir(practice_dir) if n.startswith("CRP_") and n.endswith(".json"))
    paths = [os.path.join(practice_dir, n) for n in names]
    for p in paths:
        assert_not_sealed(p)
    return [fixture.load_case(p) for p in paths]
