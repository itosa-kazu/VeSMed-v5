"""从文献来的结构性界限（只放有出处的数；出处见 experiments/crp_greybox/FACTS.md）。

本文件与 bathtub.py、constraints.py 一起锁定（哈希在 tests/FROZEN_MANIFEST.json）：CEO 规格规定清除速度与硬约束
代码不得改动。tests/test_skeleton.py 还核这里的值与冻结考题 tests/test_units.py 里写死的值一致。
"""

# U8：IL-6 受体阻断到 1（トシリズマブ / tocilizumab 持续给药）时，"推"带来的那部分产量最多剩几成。
# 文献支持的是中等的推（普通肺炎、关节手术）下"几乎不升、通常不到一成"；极强的推能冲破阻断（FACTS.md 第 2 条）。
# CEO 规格要求阻断 = 1 时响应接近零，所以网格扫描对所有推都查这个界；与"强推冲破"的冲突已写进 FACTS.md，待工头 / CEO 定。
U8_MAX_RESIDUAL_FRACTION = 0.10
