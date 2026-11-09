"""pytest 公共设置：把 experiments/crp_greybox 放进导入路径，注册 hard / soft 两个 marker。

本文件与 test_units.py 一起冻结（哈希在 FROZEN_MANIFEST.json）。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXPERIMENT_ROOT = os.path.dirname(HERE)
if EXPERIMENT_ROOT not in sys.path:
    sys.path.insert(0, EXPERIMENT_ROOT)


def pytest_configure(config):
    config.addinivalue_line("markers", "hard: hard unit test; must pass 100%")
    config.addinivalue_line("markers", "soft: soft unit test; reports deviation, never fails")
