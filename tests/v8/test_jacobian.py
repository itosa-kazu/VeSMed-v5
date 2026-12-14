"""The analytic Jacobian against central differences: every curve, every role and piece of a flux, derived
quantities and small networks, absent cells; and the walk with it."""
from __future__ import annotations

import math
import unittest

import numpy as np

import _algebra_model as fx
from _model import Model, problems
from v8 import absent, curves, expr, integrate
from v8.jacobian import AnalyticJacobian, curve_slope, curve_slopes, network_jacobian
from v8.neural import forward
from v8.rhs import Inputs, Rhs

FLUXES = """\
  - target: c.a
    role: production
    source: c.b
    kernel: hill
    K: 1.3
    n: 2.2
    weight: 0.7
    gates:
      - {var: c.s, transform: sigmoid, midpoint: 0.2, slope: 1.5}
      - {vars: [{var: c.l, transform: exp}, {var: c.a, weight: 0.5}], transform: ratio_to_ref, ref: 3.0}
  - {target: c.a, role: clearance, source: c.a, kernel: linear, weight: 0.2,
     gates: [{var: c.f, transform: inv_hill, K: 0.5, n: 1.7, floor: 0.2, ceil: 0.9}]}
  - {target: c.b, role: clearance, source: c.b, kernel: power, exponent: 1.5, ref: 2.0, weight: 0.1}
  - {target: c.b, role: production, weight: 0.3,
     gates: [{var: bg.dose, transform: linear}, {var: c.k, transform: exp_log_cap, scale: -1.0}]}
  - {role: transfer, from: c.a, to: c.b, source: c.a, kernel: linear, weight: 0.15, stoichiometry: 2.5,
     gates: [{var: c.s, transform: tanh, scale: 0.7, floor: 0.1, ceil: 0.6}]}
  - {target: c.f, role: production, source: c.f, kernel: one_minus, weight: 0.05,
     gates: [{var: c.a, transform: softplus, threshold: 1.0, slope: 1.5}]}
  - {target: c.f, role: clearance, source: c.f, kernel: linear, weight: 0.03}
  - {target: c.s, role: signed_rate, source: c.l, kernel: tanh, center: 0.1, scale: 1.2, weight: -0.4,
     rate_unit: per_year}
  - {target: c.l, role: signed_rate, source: c.s, kernel: exp, scale: 0.5, weight: 0.2, space: physical}
  - {target: c.l, role: clearance, weight: 0.1}
  - {target: c.k, role: signed_rate, source: c.a, kernel: inv_ratio_to_ref, ref: 2.0, offset: 0.5, weight: 0.01,
     rate_unit: per_year, space: physical}
  - target: c.t
    role: target_equilibrium
    base_from: c.s
    tau_h: {base: 4.0, gates: [{var: c.a, transform: inv_hill, K: 1.0, n: 2.0}]}
    gates: [{var: c.b, transform: sigmoid, midpoint: 1.0, slope: 0.8}]
    add_terms:
      - {var: c.l, weight: 0.3}
      - {vars: [{var: c.s}, {var: c.f, weight: 2.0}], transform: tanh, weight: -0.5,
         gates: [{var: c.a, transform: hill, K: 1.2, n: 1.5}, {var: c.k, transform: exp_log_cap}]}
  - {target: c.q, role: target_equilibrium, base: 2.5, tau_h: 6.0, space: physical,
     gates: [{var: c.k, transform: exp_log_cap}],
     add_terms: [{var: c.a, weight: 0.4, gates: [{var: c.f, transform: one_minus}]}]}
  - {target: c.s, role: signed_rate, source: c.t, kernel: linear, center: 0.3, scale: 2.0, bias: 0.1, weight: 0.1}
  - {target: c.q, role: signed_rate, source: c.b, kernel: ln, ref: 1.0, offset: 0.1, weight: 0.05}
  - {target: c.z, role: clearance, weight: 1.0}
  - {target: c.s, role: production, weight: 0.2,
     gates: [{vars: [{var: c.z, transform: exp}], transform: hill, K: 1.0, n: 2.0, when_absent: 0.25}]}
  - {target: c.f, role: clearance, source: c.f, kernel: linear, weight: 0.02,
     gates: [{vars: [{var: c.z, transform: exp, when_absent: 0.3}, {var: c.b, weight: 0.5}], transform: hill, K: 1.0,
              n: 1.5}]}
  - {role: transfer, from: c.z, to: c.b, source: c.a, kernel: linear, weight: 0.01}
"""
CELLS = (("c.a", "linear", "concentration"), ("c.b", "linear", "concentration"), ("c.f", "linear", "fraction"),
         ("c.s", "signed", "balance"), ("c.l", "log", "concentration"), ("c.k", "log_capacity", "capacity"),
         ("c.t", "signed", "balance"), ("c.q", "log", "concentration"))
RANGES = {"c.a": (0.5, 3.0), "c.b": (0.5, 3.0), "c.f": (0.1, 0.9), "c.s": (-1.0, 1.0), "c.l": (-1.0, 1.0),
          "c.k": (-0.5, 0.5), "c.t": (-1.0, 1.0), "c.q": (-0.5, 1.5)}


def flux_model():
    m = Model()
    for name, scale, cat in CELLS:
        m.cell(name, scale=scale, category=cat)
    m.cell("c.z", scale="log", category="load", absent=True)
    loaded = m.mech(FLUXES, [name for name, *_ in CELLS] + ["c.z"]).load(["bg.dose"])
    assert problems(loaded) == [], problems(loaded)
    return loaded.compiled


def central(rhs, t, y, present) -> np.ndarray:
    n = len(y)
    J = np.zeros((n, n))
    for j in range(n):
        if not present[j]:
            continue
        h = 1e-6 * max(1.0, abs(y[j]))
        up, down = y.copy(), y.copy()
        up[j] += h
        down[j] -= h
        J[:, j] = (rhs(t, up) - rhs(t, down)) / (2 * h)
    return J


class Curves(unittest.TestCase):
    def test_every_curve_slope_against_central_differences(self):
        cases = {
            "linear": [(-1.3, 2.0, 0.4)], "softplus": [(0.5, 2.0)], "sigmoid": [(0.2, -1.5, 0.1, 0.7)],
            "hill": [(1.3, 2.2), (0.8, 0.6, 0.2, 0.9)], "inv_hill": [(1.3, 2.2, 0.1, 0.8)], "ratio_to_ref": [(3.0,)],
            "inv_ratio_to_ref": [(2.0, 0.5)], "exp": [(0.5, 0.2)], "exp_log_cap": [(-1.0, 0.0)], "ln": [(2.0, 0.1)],
            "power": [(1.5, 2.0), (-0.7, 1.0)], "tanh": [(0.1, 1.2, 0.2, 0.6)], "one_minus": [()],
        }
        self.assertEqual(set(cases), set(curves.CURVES))
        for name, rows in cases.items():
            for given in rows:
                spec = curves.CURVES[name]
                row = [given[i] if i < len(given) else d for i, (_, d) in enumerate(spec.params)]
                row = np.array(row + [0.0] * (curves.WIDTH - len(row)), dtype=float)
                for x in (0.37, 1.1, 2.9):
                    h = 1e-6
                    fd = (curves.apply(name, np.array([x + h]), row[None])[0]
                          - curves.apply(name, np.array([x - h]), row[None])[0]) / (2 * h)
                    self.assertAlmostEqual(curve_slope(name, x, row), fd, delta=1e-7 * max(1.0, abs(fd)), msg=(name, x))

    def test_hill_slope_at_zero_is_its_limit(self):
        row = lambda n: np.array([[2.0, n, 0.0, 1.0]])   # noqa: E731
        self.assertEqual(curve_slopes("hill", np.array([0.0]), row(2.0))[0], 0.0)
        self.assertEqual(curve_slopes("hill", np.array([0.0]), row(1.0))[0], 0.5)
        self.assertEqual(curve_slopes("hill", np.array([0.0]), row(0.5))[0], np.inf)


class Formula(unittest.TestCase):
    def test_reverse_sweep_against_central_differences(self):
        text = ("a.x ^ 2.5 * exp(-0.3 * b.y) / (1 + sigmoid(b.y, 1, 2)) - log10(a.x) + abs(b.y - 3) "
                "+ hill(a.x, 1.5, 2.2) + sqrt(a.x * b.y + 4) - a.x ^ b.y")
        tape = expr.parse(text)
        env = {"a.x": 1.7, "b.y": 0.4}
        _, regs = expr.evaluate(tape, env.__getitem__)
        grad = expr.gradient(tape, regs, curve_slope)
        for name in env:
            h = 1e-6
            up, down = dict(env), dict(env)
            up[name] += h
            down[name] -= h
            fd = (expr.evaluate(tape, up.__getitem__)[0] - expr.evaluate(tape, down.__getitem__)[0]) / (2 * h)
            self.assertAlmostEqual(grad[name], fd, delta=1e-7 * max(1.0, abs(fd)))


class Network(unittest.TestCase):
    def test_layer_chain_against_central_differences(self):
        c = compiled_algebra()
        block = next(n.block for n in c.algebra.nodes if n.block is not None)
        from v8.neural import Layer
        gated = Layer(np.array([[0.4, -0.2, 0.3, 0.1], [0.2, 0.5, -0.6, 0.3], [0.1, 0.1, 0.2, -0.4], [0.3, -0.3, 0.1, 0.2]]),
                      np.array([0.1, 0.0, -0.1, 0.2]), "gated_silu", True,
                      np.array([[0.2, 0.1, -0.3, 0.4], [0.5, -0.1, 0.2, 0.0], [-0.2, 0.3, 0.1, 0.1], [0.1, 0.2, 0.3, 0.4]]),
                      np.array([0.0, 0.1, 0.2, -0.1]), block.layers[0].place)
        tails = [Layer(np.eye(4), np.zeros(4), act, False, None, None, block.layers[0].place)
                 for act in ("softplus", "sigmoid", "tanh")]
        block = block.__class__(block.block_id, block.place, block.inputs, block.layers + (gated, *tails), block.outputs)
        z = np.array([0.3, -0.6])
        J = network_jacobian(block, z)
        for k in range(2):
            h = 1e-6
            dz = np.zeros(2)
            dz[k] = h
            fd = (forward(block, z + dz) - forward(block, z - dz)) / (2 * h)
            np.testing.assert_allclose(J[:, k], fd, rtol=1e-6, atol=1e-9)


def compiled_algebra():
    loaded = fx.model().load()
    assert problems(loaded) == [], problems(loaded)
    return loaded.compiled


class Assembled(unittest.TestCase):
    def check_states(self, c, states, present, inputs=None):
        rhs = Rhs(c)
        rhs.present = present
        if inputs is not None:
            rhs.inputs = inputs
        jac = AnalyticJacobian(c, rhs)
        for y in states:
            got = jac(0.0, y).toarray()
            want = central(rhs, 0.0, y, present)
            scale = max(1.0, float(np.abs(want).max()))
            np.testing.assert_allclose(got, want, rtol=1e-6, atol=1e-8 * scale)
            pattern = np.zeros_like(want, dtype=bool)
            pattern[c.jac_rows, c.jac_cols] = True
            self.assertFalse(np.any((np.abs(want) > 1e-12) & ~pattern))

    def test_every_role_and_piece_at_random_states(self):
        c = flux_model()
        rng = np.random.default_rng(0)
        states = []
        for _ in range(6):
            y = np.zeros(c.n)
            for name, (lo, hi) in RANGES.items():
                y[c.cells.index(name)] = rng.uniform(lo, hi)
            states.append(y)
        inputs = Inputs(np.array([0.8]), np.zeros(1), 0.0)
        present = np.ones(c.n, dtype=bool)
        present[c.cells.index("c.z")] = False
        self.check_states(c, states, present, inputs)            # c.z absent: its gate is a constant
        for y in states:
            y[c.cells.index("c.z")] = rng.uniform(-1.0, 1.0)
        self.check_states(c, states, np.ones(c.n, dtype=bool), inputs)

    def test_derived_quantities_and_small_networks_at_random_states(self):
        c = compiled_algebra()
        y0, present, found = absent.initial_state(c, fx.START)
        self.assertEqual(found, [])
        rng = np.random.default_rng(1)
        states = [y0] + [y0 + rng.uniform(-0.1, 0.1, c.n) for _ in range(5)]
        self.check_states(c, states, present)


def inputs_model():
    """The algebra fixture with three outside inputs read by a flux gate, a formula, a product item, a block input
    (a vars sum) and a block output gate (arbitrary numbers, no medical content)."""
    m = fx.model()
    m.files["mechanisms/00_derived.yaml"] = (fx.DERIVED
        .replace('expr: "a.x * exp(a.l) + a.y"', 'expr: "a.x * exp(a.l) + a.y + bg.k1 * a.x"')
        .replace("      - {var: a.x, transform: hill, K: 2.0, n: 2.0}\n",
                 "      - {var: a.x, transform: hill, K: 2.0, n: 2.0}\n      - {var: bg.k2, transform: linear}\n"))
    m.files["mechanisms/01_mech.yaml"] = (fx.MECH
        .replace("{target: a.l, role: production, weight: 0.3, space: physical}",
                 "{target: a.l, role: production, weight: 0.3, space: physical, gates: [{var: bg.k2, transform: linear}]}")
        .replace("      - {var: a.y, transform: tanh}\n",
                 "      - {vars: [{var: a.y}, {var: bg.k3, weight: 0.5}], transform: tanh}\n")
        .replace("gates: [{var: a.f, transform: linear}]",
                 "gates: [{vars: [{var: a.f}, {var: bg.k1, weight: 0.2}], transform: linear}]"))
    loaded = m.load(["bg.k1", "bg.k2", "bg.k3"])
    assert problems(loaded) == [], problems(loaded)
    return loaded.compiled


def central_inputs(rhs, t, y) -> np.ndarray:
    keep = rhs.inputs
    out = np.zeros((len(y), len(keep.value)))
    try:
        for j in range(len(keep.value)):
            h = 1e-6 * max(1.0, abs(keep.value[j]))
            e = np.zeros(len(keep.value))
            e[j] = h
            rhs.inputs = Inputs(keep.value + e, keep.slope, keep.since)
            up = rhs.evaluate(t, y).dy
            rhs.inputs = Inputs(keep.value - e, keep.slope, keep.since)
            out[:, j] = (up - rhs.evaluate(t, y).dy) / (2 * h)
    finally:
        rhs.inputs = keep
    return out


class InputColumns(unittest.TestCase):
    """d(rate)/d(input): the columns the state Jacobian leaves out, against central differences on the inputs."""

    def check(self, c, states, present, value):
        rhs = Rhs(c)
        rhs.present = present
        rhs.inputs = Inputs(np.asarray(value, dtype=float), np.zeros(len(value)), 0.0)
        jac = AnalyticJacobian(c, rhs)
        for y in states:
            got = jac.inputs(0.0, y).toarray()
            want = central_inputs(rhs, 0.0, y)
            self.assertEqual(got.shape, (c.n, len(c.inputs)))
            np.testing.assert_allclose(got, want, rtol=1e-6, atol=1e-8 * max(1.0, float(np.abs(want).max())))
            self.assertTrue(np.all(np.abs(want).max(axis=0) > 1e-3), want)   # every input is really read
            np.testing.assert_array_equal(jac(0.0, y).toarray(), AnalyticJacobian(c, rhs)(0.0, y).toarray())

    def test_through_fluxes_formulas_products_and_a_block(self):
        c = inputs_model()
        self.assertEqual(c.inputs, ("bg.k1", "bg.k2", "bg.k3"))
        y0, present, found = absent.initial_state(c, fx.START)
        self.assertEqual(found, [])
        rng = np.random.default_rng(2)
        states = [y0] + [y0 + rng.uniform(-0.1, 0.1, c.n) for _ in range(4)]
        self.check(c, states, present, [0.7, 1.3, -0.4])

    def test_flux_only_model_and_absent_rows(self):
        c = flux_model()
        y = np.zeros(c.n)
        for name, (lo, hi) in RANGES.items():
            y[c.cells.index(name)] = 0.5 * (lo + hi)
        present = np.ones(c.n, dtype=bool)
        present[c.cells.index("c.z")] = False
        self.check(c, [y], present, [0.8])


class AgainstFdjac(unittest.TestCase):
    def test_entry_by_entry_against_the_grouped_forward_difference(self):
        from v8.fdjac import GroupedDifference
        for c, start, inputs in ((flux_model(), {n: 0.5 * sum(RANGES[n]) for n in RANGES}, np.array([0.8])),
                                 (compiled_algebra(), fx.START, np.zeros(0))):
            y, present, _ = absent.initial_state(c, start)
            rhs = Rhs(c)
            rhs.present = present
            rhs.inputs = Inputs(inputs, np.zeros(len(inputs)), 0.0)
            got = AnalyticJacobian(c, rhs)(0.0, y)
            ref = GroupedDifference(c, rhs)(0.0, y)
            self.assertEqual(got.shape, ref.shape)
            a, b = got.toarray()[c.jac_rows, c.jac_cols], ref.toarray()[c.jac_rows, c.jac_cols]
            np.testing.assert_allclose(a, b, rtol=1e-5, atol=1e-6 * max(1.0, float(np.abs(b).max())))


class Walk(unittest.TestCase):
    def test_analytic_walk_matches_the_default(self):
        for c, start, inputs in ((flux_model(), {n: 0.5 * sum(RANGES[n]) + 0.1 for n in RANGES}, {"bg.dose": 0.8}),
                                 (compiled_algebra(), fx.START, {})):
            y, present, found = absent.initial_state(c, start)
            self.assertEqual(found, [])
            a = integrate.run(c, y, present, 0.0, 300.0, inputs0=inputs, t_out=[30.0, 300.0], rtol=1e-8, atol=1e-10)
            b = integrate.run(c, y, present, 0.0, 300.0, inputs0=inputs, t_out=[30.0, 300.0], rtol=1e-8, atol=1e-10,
                              jacobian="analytic")
            self.assertEqual((a.stopped, b.stopped), ([], []))
            np.testing.assert_allclose(b.y, a.y, rtol=1e-6, atol=1e-8)
            self.assertGreater(b.stats["njev"], 0)
        with self.assertRaises(ValueError):
            integrate.run(c, y, present, 0.0, 1.0, jacobian="exact")


if __name__ == "__main__":
    unittest.main()
