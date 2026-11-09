"""arm_b 自检的 pytest 设置：fit.py 会 import 冻结考题 test_units.py（读软题定义），这里登记它用的 hard / soft 两个 marker。"""


def pytest_configure(config):
    config.addinivalue_line("markers", "hard: hard unit test; must pass 100%")
    config.addinivalue_line("markers", "soft: soft unit test; reports deviation, never fails")
