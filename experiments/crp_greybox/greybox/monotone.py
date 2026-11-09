"""保形单调插值（Fritsch–Carlson 那一类，与 scipy 的 PchipInterpolator 同一算法），numpy 自写。

性质：两个控制点之间的曲线只往一个方向走（或者是平的），不会冲过两端的值再折回来；
所以控制点单调，整条曲线就单调。控制点范围之外取端点值（水平延伸）。
"""
from __future__ import annotations

import numpy as np


def _end_slope(h0, h1, d0, d1):
    s = ((2.0 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
    if np.sign(s) != np.sign(d0):
        return 0.0
    if np.sign(d0) != np.sign(d1) and abs(s) > abs(3.0 * d0):
        return 3.0 * d0
    return s


def slopes(xk, yk):
    """各控制点处的切线斜率。"""
    x = np.asarray(xk, dtype=float)
    y = np.asarray(yk, dtype=float)
    n = len(x)
    h = np.diff(x)
    delta = np.diff(y) / h
    d = np.zeros(n)
    if n == 2:
        d[:] = delta[0]
        return d
    for i in range(1, n - 1):
        if delta[i - 1] * delta[i] <= 0:
            d[i] = 0.0
        else:
            w1 = 2.0 * h[i] + h[i - 1]
            w2 = h[i] + 2.0 * h[i - 1]
            d[i] = (w1 + w2) / (w1 / delta[i - 1] + w2 / delta[i])
    d[0] = _end_slope(h[0], h[1], delta[0], delta[1])
    d[-1] = _end_slope(h[-1], h[-2], delta[-1], delta[-2])
    return d


def pchip(xk, yk, x):
    """在 x 处取保形单调插值的值。xk 必须严格递增、至少 2 个点。"""
    xk = np.asarray(xk, dtype=float)
    yk = np.asarray(yk, dtype=float)
    if xk.ndim != 1 or len(xk) < 2 or len(xk) != len(yk):
        raise ValueError("need >= 2 control points with matching x and y")
    if not np.all(np.diff(xk) > 0):
        raise ValueError("control-point x must be strictly increasing")
    d = slopes(xk, yk)
    xq = np.asarray(x, dtype=float)
    xc = np.clip(xq, xk[0], xk[-1])
    i = np.clip(np.searchsorted(xk, xc, side="right") - 1, 0, len(xk) - 2)
    h = xk[i + 1] - xk[i]
    s = (xc - xk[i]) / h
    h00 = (1 + 2 * s) * (1 - s) ** 2
    h10 = s * (1 - s) ** 2
    h01 = s * s * (3 - 2 * s)
    h11 = s * s * (s - 1)
    return h00 * yk[i] + h10 * h * d[i] + h01 * yk[i + 1] + h11 * h * d[i + 1]
