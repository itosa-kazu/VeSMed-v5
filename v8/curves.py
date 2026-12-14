"""The twelve smooth curves of the final convention (写法约定 定稿 §2.3; 答问 10, 11, 13).

A flux ``kernel`` and a gate ``transform`` share this one table.  Every
parameter name, every default and every "must be > 0" below is copied from the
table in §2.3; the program adds no curve, no parameter and no range of its own.
A parameter whose default the table does not state has to be written.

Parameters of one curve are kept as a row of ``WIDTH`` numbers in the order the
spec lists them (unused places hold 0.0 and are never read).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.special import expit


@dataclass(frozen=True)
class CurveSpec:
    params: tuple[tuple[str, float | None], ...]   # (name, default); None = must be written
    positive: tuple[str, ...]                      # parameters §2.3 says must be > 0
    bounded: tuple[float, float] | None            # raw output range that floor/ceil map from


CURVES: dict[str, CurveSpec] = {
    "linear": CurveSpec((("center", 0.0), ("scale", 1.0), ("bias", 0.0)), (), None),
    "softplus": CurveSpec((("threshold", 0.0), ("slope", 1.0)), ("slope",), None),
    "sigmoid": CurveSpec((("midpoint", None), ("slope", None), ("floor", 0.0), ("ceil", 1.0)), (), (0.0, 1.0)),
    "hill": CurveSpec((("K", None), ("n", None), ("floor", 0.0), ("ceil", 1.0)), ("K", "n"), (0.0, 1.0)),
    "inv_hill": CurveSpec((("K", None), ("n", None), ("floor", 0.0), ("ceil", 1.0)), ("K", "n"), (0.0, 1.0)),
    "ratio_to_ref": CurveSpec((("ref", None),), ("ref",), None),
    "inv_ratio_to_ref": CurveSpec((("ref", None), ("offset", 0.0)), ("ref",), None),
    "exp": CurveSpec((("scale", 1.0), ("center", 0.0)), (), None),
    "exp_log_cap": CurveSpec((("scale", 1.0), ("center", 0.0)), (), None),
    "ln": CurveSpec((("ref", 1.0), ("offset", 0.0)), (), None),
    "power": CurveSpec((("exponent", None), ("ref", 1.0)), (), None),
    "tanh": CurveSpec((("center", 0.0), ("scale", 1.0), ("floor", -1.0), ("ceil", 1.0)), (), (-1.0, 1.0)),
    "one_minus": CurveSpec((), (), None),
}
NAMES = tuple(sorted(CURVES))
CURVE_ID = {name: i for i, name in enumerate(NAMES)}
WIDTH = max(len(spec.params) for spec in CURVES.values())

# 约定 1.3: an inhibitory gate whose source is absent defaults to 1.0; every other gate to 0.0.
ABSENT_GATE_DEFAULT_ONE = ("inv_hill",)


def param_names(name: str) -> tuple[str, ...]:
    return tuple(p for p, _ in CURVES[name].params)


def apply(name: str, x: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Curve ``name`` at inputs ``x`` (shape n) with parameter rows ``p`` (shape n x WIDTH).

    Out-of-domain inputs give whatever the formula gives (often nan); ``domain_bad``
    says which inputs those are so the caller can stop and report by name.
    """
    x = np.asarray(x, dtype=float)
    c = [p[:, i] for i in range(WIDTH)]
    with np.errstate(all="ignore"):
        if name == "linear":
            return c[1] * (x - c[0]) + c[2]
        if name == "softplus":
            return np.logaddexp(0.0, c[1] * (x - c[0])) / c[1]
        if name == "sigmoid":
            return _map01(expit(c[1] * (x - c[0])), c[2], c[3])
        if name in ("hill", "inv_hill"):
            return _map01(_hill(x, c[0], c[1], name == "inv_hill"), c[2], c[3])
        if name == "ratio_to_ref":
            return x / c[0]
        if name == "inv_ratio_to_ref":
            return c[0] / (x + c[1])
        if name in ("exp", "exp_log_cap"):
            return np.exp(c[0] * (x - c[1]))
        if name == "ln":
            return np.log((x + c[1]) / c[0])
        if name == "power":
            return (x / c[1]) ** c[0]
        if name == "tanh":
            # The linear map sending tanh's -1 to floor and +1 to ceil (defaults give tanh itself).
            return 0.5 * (c[2] + c[3]) + 0.5 * (c[3] - c[2]) * np.tanh(c[1] * (x - c[0]))
        if name == "one_minus":
            return 1.0 - x
    raise ValueError(f"unknown curve {name!r}")


def _map01(raw: np.ndarray, floor: np.ndarray, ceil: np.ndarray) -> np.ndarray:
    return floor + (ceil - floor) * raw


def _hill(x: np.ndarray, K: np.ndarray, n: np.ndarray, inverse: bool) -> np.ndarray:
    """x^n / (K^n + x^n) (or its complement) written as a logistic in n·ln(x/K), exact 0 / 1 at x = 0."""
    out = np.full(x.shape, np.nan)
    zero, pos = x == 0, x > 0
    out[zero] = 1.0 if inverse else 0.0
    s = n[pos] * (np.log(x[pos]) - np.log(K[pos]))
    out[pos] = expit(-s if inverse else s)
    return out


def domain_bad(name: str, x: np.ndarray, p: np.ndarray) -> np.ndarray:
    """Inputs outside the curve's stated domain (§2.3 '适用与备注' column)."""
    x = np.asarray(x, dtype=float)
    if name in ("hill", "inv_hill"):
        return ~(x >= 0)
    if name in ("ln", "inv_ratio_to_ref"):
        return ~(x + p[:, 1] > 0)
    if name == "power":
        return ~(x >= 0) | ((p[:, 0] < 0) & ~(x > 0))
    return np.zeros(x.shape, dtype=bool)


DOMAIN_WORDS = {
    "hill": "hill 要求输入 x ≥ 0",
    "inv_hill": "inv_hill 要求输入 x ≥ 0",
    "ln": "ln 要求 x + offset > 0",
    "inv_ratio_to_ref": "inv_ratio_to_ref 要求分母 x + offset > 0",
    "power": "power 要求 x ≥ 0（负指数要求 x > 0）",
}
