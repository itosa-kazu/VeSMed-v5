"""Per-cell absolute ODE tolerances from the 20-year deterministic start (写法约定 t6k 2.4, lines 302-303).

2.4: ``scale: log`` and ``scale: log_capacity`` cells take ``rtol * 1.0``; every other cell (``linear`` / ``signed``)
takes ``rtol * |y_i|`` when its 20-year deterministic start value (``z_ax = 0``, residuals ``0``, population mean before
``baseline_shifts``) is non-zero, and ``ode_atol_zero`` when that start value is ``0.0``.  ``rtol`` and ``atol_zero``
are plain numbers passed by the caller from ``inference_config`` (``ode_rtol_chronic`` or ``ode_rtol_acute``, and
``ode_atol_zero``); this function does not choose which ``rtol`` tier applies.
"""
from __future__ import annotations

import math

import numpy as np

from .flux_compile import SCALE_CODE, Compiled

LOG_UNIT = 1.0
_LOG_SCALES = (SCALE_CODE["log"], SCALE_CODE["log_capacity"])


def atol(c: Compiled, y_start: np.ndarray, rtol: float, atol_zero: float) -> np.ndarray:
    """Per-cell ``atol`` vector of shape ``(c.n,)`` for ``c`` from its 20-year deterministic start ``y_start``."""
    if not (isinstance(rtol, (int, float)) and not isinstance(rtol, bool) and math.isfinite(rtol) and rtol > 0):
        raise ValueError(f"rtol 要是有限正实数，读到 {rtol!r}")
    if not (isinstance(atol_zero, (int, float)) and not isinstance(atol_zero, bool)
            and math.isfinite(atol_zero) and atol_zero > 0):
        raise ValueError(f"atol_zero 要是有限正实数，读到 {atol_zero!r}")
    y = np.asarray(y_start, dtype=float)
    if y.shape != (c.n,):
        raise ValueError(f"y_start 形状要是 ({c.n},)，读到 {y.shape}")
    log = np.isin(c.scale, _LOG_SCALES)
    if not np.all(np.isfinite(y[~log])):
        raise ValueError("linear / signed 格的 20 岁起点值必须都是有限数")
    rtol_f, zero_f = float(rtol), float(atol_zero)
    out = np.empty(c.n, dtype=float)
    out[log] = rtol_f * LOG_UNIT
    size = np.abs(y[~log])
    out[~log] = np.where(size != 0.0, rtol_f * size, zero_f)
    return out
