"""Small networks (§3): forward pass against numpy by hand for every activation; every field problem by name."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from _model import Model
from v8.flux_schema import check_fluxes
from v8.neural import check_neural, forward
from v8.schema import check_tree
from v8.yaml_load import load_tree

F = "model/mechanisms/nn.yaml"


def checked(blocks: str, written=("a.x", "a.y")):
    m = Model()
    for name in ("a.x", "a.y", "a.z"):
        m.cell(name, scale="signed", category="balance")
    m.files["mechanisms/nn.yaml"] = ("module_id: nn\nvariables_written: [" + ", ".join(written) + "]\n"
                                     "neural_blocks:\n" + blocks)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "model"
        m.write(root)
        tree = load_tree(root)
        s = check_tree(tree)
        fs = check_fluxes(tree, s)
        return check_neural(tree, s, fs), fs


def block(layers: str, outputs: str | None = None, inputs: str | None = None) -> str:
    inputs = inputs or ("      - {var: a.x, transform: linear, center: 1.0, scale: 2.0}\n"
                        "      - {vars: [{var: a.y, weight: 0.5}, {var: a.z}]}\n")
    outputs = outputs or ("      - {var: a.x, as: rate_per_h}\n"
                          "      - {var: a.y, as: target_equilibrium, tau_h: 3.0, space: physical}\n")
    return ("  - block_id: nn_one\n    inputs:\n" + inputs + "    outputs:\n" + outputs + "    layers:\n" + layers)


W1 = "[[0.3, -0.7], [1.1, 0.4], [-0.5, 0.9]]"
W2 = "[[0.2, -0.6, 0.8], [0.5, 0.1, -0.3]]"
A1 = np.array([[0.3, -0.7], [1.1, 0.4], [-0.5, 0.9]])
A2 = np.array([[0.2, -0.6, 0.8], [0.5, 0.1, -0.3]])
B1, B2 = np.array([0.1, -0.2, 0.05]), np.array([-0.4, 0.3])


def sig(a):
    return 1.0 / (1.0 + np.exp(-a))


class Forward(unittest.TestCase):
    def two_layers(self, act: str, extra: str = ""):
        ns, _ = checked(block(f"      - {{weights: {W1}, bias: [0.1, -0.2, 0.05], activation: {act}{extra}}}\n"
                              f"      - {{weights: {W2}, bias: [-0.4, 0.3], activation: linear}}\n"))
        self.assertEqual([p.text() for p in ns.problems], [])
        return ns.blocks[0]

    def test_every_activation_against_numpy(self):
        z = np.array([0.7, -1.3])
        hand = {
            "silu": lambda a: a * sig(a),
            "softplus": lambda a: np.log1p(np.exp(a)),
            "tanh": np.tanh,
            "sigmoid": sig,
            "linear": lambda a: a,
        }
        for act, f in hand.items():
            b = self.two_layers(act)
            np.testing.assert_allclose(forward(b, z), A2 @ f(A1 @ z + B1) + B2, rtol=1e-14, err_msg=act)
        G, GB = np.array([[0.6, 0.2], [-0.3, 0.5], [0.4, -0.8]]), np.array([0.0, 0.2, -0.1])
        b = self.two_layers("gated_silu", ", gate_weights: [[0.6, 0.2], [-0.3, 0.5], [0.4, -0.8]], "
                                          "gate_bias: [0.0, 0.2, -0.1]")
        a = A1 @ z + B1
        np.testing.assert_allclose(forward(b, z), A2 @ (a * sig(a) * sig(G @ z + GB)) + B2, rtol=1e-14)

    def test_residual_layer_adds_its_input(self):
        ns, _ = checked(block("      - {weights: [[0.5, -0.2], [0.3, 0.8]], bias: [0.1, 0.0], activation: tanh, residual: true}\n"
                              "      - {weights: [[1.0, 0.0], [0.0, 1.0]], bias: [0.0, 0.0], activation: linear}\n"))
        self.assertEqual([p.text() for p in ns.problems], [])
        z = np.array([0.4, -0.9])
        np.testing.assert_allclose(forward(ns.blocks[0], z),
                                   z + np.tanh(np.array([[0.5, -0.2], [0.3, 0.8]]) @ z + np.array([0.1, 0.0])), rtol=1e-15)

    def test_the_three_kinds_of_output_are_read(self):
        outs = ("      - {var: a.x, as: rate_per_h, rate_unit: per_year, gates: [{var: a.z, transform: exp}]}\n"
                "      - {var: a.y, as: target_equilibrium, tau_h: 3.0}\n"
                "      - {var: b.nn_out, as: derived, name_ja: 出力, name_en: Output, unit: u, category: fraction}\n")
        ns, fs = checked(block(f"      - {{weights: {W1}, bias: [0.1, -0.2, 0.05], activation: silu}}\n", outs))
        self.assertEqual([p.text() for p in ns.problems], [])
        o = ns.blocks[0].outputs
        self.assertEqual([(x.var, x.as_, x.per_year, x.tau_h, x.space) for x in o],
                         [("a.x", "rate_per_h", True, None, "native"), ("a.y", "target_equilibrium", False, 3.0, "native"),
                          ("b.nn_out", "derived", False, None, "native")])
        self.assertEqual((o[2].name_ja, o[2].unit, o[2].domain), ("出力", "u", "unit"))
        self.assertEqual(o[0].gates[0].curve, "exp")
        self.assertIn("b.nn_out", fs.derived)                      # readable by fluxes as a derived quantity


class Problems(unittest.TestCase):
    def test_shapes_fields_and_activations_by_name_and_line(self):
        bad = ("  - block_id: nn_bad\n"
               "    inputs:\n      - {var: a.x}\n      - {var: a.qq, transform: hil}\n"
               "    outputs:\n"
               "      - {var: a.x, as: rate_per_h, tau_h: 2.0}\n"
               "      - {var: a.y, as: target_equilibrium}\n"
               "      - {var: b.d, as: derived, space: native}\n"
               "      - {var: a.y, as: rates}\n"
               "    layers:\n"
               "      - {weights: [[1.0, 2.0], [3.0]], bias: [0.0, 0.0], activation: silu}\n"
               "      - {weights: [[1.0, 2.0, 3.0]], bias: [0.0, 0.0], activation: relu}\n"
               "      - {weights: [[1.0], [2.0]], bias: [0.0, 0.0], activation: tanh, residual: true}\n"
               "      - {weights: [[1.0, 2.0, 3.0]], activation: gated_silu}\n"
               "      - {weights: [[1.0]], bias: [0.0], activation: linear, gate_bias: [0.0]}\n")
        ns, _ = checked(bad)
        self.assertEqual(ns.blocks, [])
        self.assertEqual(sorted(p.text() for p in ns.problems), sorted([
            f"{F}:7: neural_blocks[0].inputs[1].var: 名字 a.qq 不存在",
            f"{F}:7: neural_blocks[0].inputs[1].transform: 不在约定 2.3 曲线表里：文字 'hil'（最像：hill）",
            f"{F}:9: neural_blocks[0].outputs[0].tau_h: tau_h 只在 as: target_equilibrium 时写（约定 3）",
            f"{F}:10: neural_blocks[0].outputs[1]: 缺 tau_h（as: target_equilibrium 必填，约定 3 第 3 条）",
            f"{F}:11: neural_blocks[0].outputs[2].space: space 对 as: derived 的输出没有意义（约定 3 第 3 条）",
            f"{F}:11: neural_blocks[0].outputs[2]: 缺 name_ja（as: derived 产出代数量，约定 0.2 / 0.4 要求每个代数量都写）",
            f"{F}:11: neural_blocks[0].outputs[2]: 缺 name_en（as: derived 产出代数量，约定 0.2 / 0.4 要求每个代数量都写）",
            f"{F}:11: neural_blocks[0].outputs[2]: 缺 unit（as: derived 产出代数量，约定 0.2 / 0.4 要求每个代数量都写）",
            f"{F}:12: neural_blocks[0].outputs[3].as: 要写 rate_per_h / target_equilibrium / derived 之一，读到的是文字 'rates'",
            f"{F}:14: neural_blocks[0].layers[0].weights[1]: 这一行有 1 个数，第 0 行有 2 个；每行要一样长（形状 [n_out, n_in]）",
            f"{F}:15: neural_blocks[0].layers[1].bias: 有 2 个数，要和 weights 的行数（n_out = 1）一样",
            f"{F}:15: neural_blocks[0].layers[1].activation: 不在约定 3 的激活名单里（silu / softplus / tanh / sigmoid / linear / gated_silu）：文字 'relu'",
            f"{F}:16: neural_blocks[0].layers[2].residual: residual: true 要 n_out == n_in，这一层是 [2, 1]（约定 3 第 1 条）",
            f"{F}:17: neural_blocks[0].layers[3].weights: 每行 3 个数（n_in = 3），进这一层的却是 2 个（形状 [n_out, n_in]，约定 3 第 4 条）",
            f"{F}:17: neural_blocks[0].layers[3]: 缺 bias（约定 3 没给默认值）",
            f"{F}:17: neural_blocks[0].layers[3]: 缺 gate_weights（activation: gated_silu 必填，约定 3）",
            f"{F}:17: neural_blocks[0].layers[3]: 缺 gate_bias（activation: gated_silu 必填，约定 3）",
            f"{F}:18: neural_blocks[0].layers[4].gate_bias: gate_bias 只跟 activation: gated_silu 写（约定 3）",
            f"{F}:18: neural_blocks[0].layers[4].weights: 最后一层出来 1 个，outputs 却有 4 路（每路一个单元）",
        ]))

    def test_missing_parts_and_duplicate_ids(self):
        ns, _ = checked("  - {block_id: nn_a, inputs: [], outputs: [{var: a.x, as: rate_per_h}], layers: []}\n"
                        "  - {block_id: nn_a, inputs: [{var: a.x}], extra: 1,\n"
                        "     outputs: [{var: a.z, as: rate_per_h}], layers: [{weights: [[1.0]], bias: [0.0], activation: linear}]}\n",
                        written=("a.x", "a.z"))
        self.assertEqual(sorted(p.text() for p in ns.problems), sorted([
            f"{F}:4: neural_blocks[0].inputs: 要写成非空列表，读到的是一个列表",
            f"{F}:4: neural_blocks[0].layers: 要写成非空列表，读到的是一个列表",
            f"{F}:5: neural_blocks[1]: block_id nn_a 重复（另一处在 {F}:4）",
            f"{F}:5: neural_blocks[1].extra: 认不出的字段 'extra'",
        ]))
        self.assertEqual(len(ns.blocks), 1)


if __name__ == "__main__":
    unittest.main()
