"""A small fixture system with derived quantities and one small network (no medical content), and its rates by hand."""
from __future__ import annotations

import math

import numpy as np

from _model import Model

W1 = np.array([[0.6, -0.4], [0.3, 0.9]])
B1 = np.array([0.1, -0.2])
W2 = np.array([[0.5, -0.7], [0.8, 0.2], [-0.3, 0.6], [0.4, 0.4]])
B2 = np.array([0.05, 0.3, 0.6, 0.2])

DERIVED = """\
module_id: d
derived:
  - {name: b.s, name_ja: 和, name_en: Sum, unit: u, category: balance, expr: "a.x * exp(a.l) + a.y"}
  - name: b.h
    name_ja: 飽和
    name_en: Saturation
    unit: "1"
    category: fraction
    product:
      - {var: a.x, transform: hill, K: 2.0, n: 2.0}
  - {name: b.t, name_ja: 合計, name_en: Total, unit: u, expr: "b.s / 2 + nn.d - sigmoid(a.p, 0.5, 2)"}
"""

MECH = """\
module_id: m
variables_written: [a.x, a.l, a.f, a.y, a.p, a.q]
fluxes:
  - {target: a.x, role: clearance, source: a.x, kernel: linear, weight: 0.1}
  - {target: a.x, role: production, weight: 0.2, gates: [{var: b.t, transform: sigmoid, midpoint: 0.0, slope: 1.0}]}
  - {target: a.l, role: clearance, weight: 0.05}
  - {target: a.l, role: production, weight: 0.3, space: physical}
  - {target: a.f, role: target_equilibrium, base: 0.4, tau_h: 5.0, gates: [{var: b.h, transform: linear}]}
  - {target: a.y, role: signed_rate, source: a.y, kernel: linear, weight: -0.3}
neural_blocks:
  - block_id: nn_k
    inputs:
      - {var: b.h}
      - {var: a.y, transform: tanh}
    outputs:
      - {var: a.y, as: rate_per_h, gates: [{var: a.f, transform: linear}]}
      - {var: a.p, as: target_equilibrium, tau_h: 2.0}
      - {var: a.q, as: target_equilibrium, tau_h: 3.0, space: physical, rate_unit: per_year}
      - {var: nn.d, as: derived, name_ja: 網出力, name_en: Net output, unit: u}
    layers:
      - weights: [[0.6, -0.4], [0.3, 0.9]]
        bias: [0.1, -0.2]
        activation: silu
      - weights: [[0.5, -0.7], [0.8, 0.2], [-0.3, 0.6], [0.4, 0.4]]
        bias: [0.05, 0.3, 0.6, 0.2]
        activation: linear
"""

START = {"a.x": 1.5, "a.l": math.log(2.0), "a.f": 0.3, "a.y": -0.4, "a.p": 0.2, "a.q": math.log(1.5)}


def model() -> Model:
    m = Model()
    m.cell("a.x", category="concentration").cell("a.l", scale="log").cell("a.f", category="fraction")
    m.cell("a.y", scale="signed", category="balance").cell("a.p", scale="signed", category="balance")
    m.cell("a.q", scale="log")
    m.files["mechanisms/00_derived.yaml"] = DERIVED
    m.files["mechanisms/01_mech.yaml"] = MECH
    return m


def sig(a):
    return 1.0 / (1.0 + np.exp(-a))


def by_hand(v: dict) -> tuple[dict, dict]:
    """(derived values, rate of every cell) written out from the fixture's formulas."""
    x, l, f, y, p, q = (v[k] for k in ("a.x", "a.l", "a.f", "a.y", "a.p", "a.q"))
    s = x * math.exp(l) + y
    h = x ** 2 / (4.0 + x ** 2)
    z = np.array([h, math.tanh(y)])
    a1 = W1 @ z + B1
    out = W2 @ (a1 * sig(a1)) + B2
    d = out[3]
    t = s / 2 + d - sig(2 * (p - 0.5))
    rate = {
        "a.x": -0.1 * x + 0.2 * sig(t),
        "a.l": -0.05 + 0.3 * math.exp(-l),
        "a.f": (0.4 * h - f) / 5.0,
        "a.y": -0.3 * y + out[0] * f,
        "a.p": (out[1] - p) / 2.0,
        "a.q": (math.log(out[2]) - q) / 3.0 / 8766.0,
    }
    return {"b.s": s, "b.h": h, "nn.d": d, "b.t": t}, rate
