"""Small networks (``neural_blocks``): field checks and the forward pass (写法约定 定稿 §3).

One block: ``block_id``; ``inputs`` (each a ``var`` or ``vars`` sum as in §2.2,
optionally through a §2.3 ``transform``); ``layers`` (``weights`` of shape
[n_out, n_in], ``bias`` of n_out, ``activation`` from the §3 list, optional
``residual: true`` = h_in + f(h_in) when n_out == n_in, ``gate_weights`` /
``gate_bias`` only and always with ``gated_silu`` = silu(W h + b) *
sigmoid(Wg h + bg)); ``outputs`` (``var``, ``as`` = rate_per_h /
target_equilibrium / derived, optional ``space``, ``rate_unit``, ``gates``;
``tau_h`` only and always with target_equilibrium).

Readings where §3 does not spell it out (listed in the handback):
- ``bias`` and ``activation`` are required (§3 gives no default);
- an output's value is the last layer's unit k (in output order) times the
  product of its ``gates``; the last layer must have one unit per output;
- ``tau_h`` is a number > 0 (§3 shows only the number form);
- an ``as: derived`` output names a new derived quantity, so it carries what
  §0.2 / §0.4 ask of every derived quantity: ``name_ja``, ``name_en``, ``unit``
  (``category`` optional, as in ``derived``); ``space`` / ``rate_unit`` /
  ``tau_h`` mean nothing on it and are reported;
- ``softplus`` is ln(1 + e^x), ``silu`` is x * sigmoid(x).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy.special import expit

from .flux_schema import RATE_UNITS, SPACES, Factor, FluxSchema, Part, Reader
from .names import Place, closest
from .problems import Problem
from .schema import CATEGORY_DOMAIN, CELL_NAME, Fields, Schema, describe, is_number
from .yaml_load import Tree, YMap, YSeq, where_join

ACTIVATIONS = ("silu", "softplus", "tanh", "sigmoid", "linear", "gated_silu")
AS = ("rate_per_h", "target_equilibrium", "derived")
BLOCK_FIELDS = ("block_id", "inputs", "outputs", "layers")
INPUT_FIELDS = ("var", "vars", "transform")
OUTPUT_FIELDS = ("var", "as", "space", "rate_unit", "tau_h", "gates")
DERIVED_OUTPUT_FIELDS = ("name_ja", "name_en", "unit", "category")
LAYER_FIELDS = ("weights", "bias", "activation", "residual", "gate_weights", "gate_bias")


@dataclass(frozen=True)
class Input:
    parts: tuple[Part, ...]
    curve: str | None             # None = the sum itself
    params: tuple[float, ...]
    place: Place


@dataclass(frozen=True, eq=False)
class Layer:
    weights: np.ndarray           # (n_out, n_in)
    bias: np.ndarray              # (n_out,)
    activation: str
    residual: bool
    gate_weights: np.ndarray | None
    gate_bias: np.ndarray | None
    place: Place


@dataclass(frozen=True)
class Output:
    var: str
    as_: str
    space: str
    per_year: bool
    tau_h: float | None
    gates: tuple[Factor, ...]
    place: Place
    name_ja: str | None = None    # as: derived only
    name_en: str | None = None
    unit: str | None = None
    category: str | None = None
    domain: str | None = None


@dataclass(frozen=True, eq=False)
class Block:
    block_id: str
    place: Place
    inputs: tuple[Input, ...]
    layers: tuple[Layer, ...]
    outputs: tuple[Output, ...]

    def input_reads(self) -> tuple[Part, ...]:
        return tuple(p for i in self.inputs for p in i.parts)

    def gate_reads(self, as_: tuple[str, ...]) -> tuple[Part, ...]:
        return tuple(p for o in self.outputs if o.as_ in as_ for g in o.gates for p in g.parts)


@dataclass
class NeuralSchema:
    blocks: list[Block] = field(default_factory=list)       # readable blocks, in file / line order
    problems: list[Problem] = field(default_factory=list)


# ------------------------------------------------------------------ reading ---

class BlockReader:
    def __init__(self, s: Schema, fs: FluxSchema, file: str, problems: list[Problem]):
        self.file, self.problems = file, problems
        self.r = Reader(s, FluxSchema(inputs=fs.inputs, derived=fs.derived, problems=problems), file)
        self.s, self.fs = s, fs
        self.bad = False

    def report(self, line: int | None, where: str, message: str) -> None:
        self.bad = True
        self.problems.append(Problem(self.file, line, where, message))

    def seq(self, m: YMap, key: str, where: str) -> YSeq | None:
        if key not in m:
            self.report(m.line, where, f"缺 {key}")
            return None
        v = m[key]
        if not isinstance(v, YSeq) or len(v) == 0:
            self.report(m.key_lines[key], where_join(where, key), f"要写成非空列表，读到的是{describe(v)}")
            return None
        return v

    def items(self, seq: YSeq, where: str, what: str):
        for i, item in enumerate(seq):
            w = where_join(where, i)
            if not isinstance(item, YMap):
                self.report(seq.item_lines[i], w, f"每个{what}要写成映射，读到的是{describe(item)}")
                yield i, w, None
            else:
                yield i, w, item

    # ---------------------------------------------------------- inputs ---
    def input(self, m: YMap, where: str) -> Input | None:
        problems_before = len(self.problems)
        self.r.unknown_fields(m, where, INPUT_FIELDS, "transform")
        parts = self.r.parts(m, "var", "vars", where, required=True)
        curve, params = self.r.curve(m, "transform", where, required=False)
        if parts is None or len(self.problems) > problems_before:
            self.bad = True
            return None
        return Input(parts, curve, params, Place(self.file, m.line, where))

    # --------------------------------------------------------- outputs ---
    def output(self, m: YMap, where: str) -> Output | None:
        before = len(self.problems)
        as_ = m.get("as")
        if "as" not in m:
            self.report(m.line, where, f"缺 as（{' / '.join(AS)}，约定 3 第 3 条）")
        elif as_ not in AS:
            hint = closest(as_, list(AS)) if isinstance(as_, str) else None
            self.report(m.key_lines["as"], where_join(where, "as"),
                        f"要写 {' / '.join(AS)} 之一，读到的是{describe(as_)}" + (f"（最像：{hint}）" if hint else ""))
            as_ = None
        known = OUTPUT_FIELDS + (DERIVED_OUTPUT_FIELDS if as_ == "derived" else ())
        self.r.unknown_fields(m, where, known)
        for key in ("space", "rate_unit", "tau_h"):
            if key in m and as_ == "derived":
                self.report(m.key_lines[key], where_join(where, key), f"{key} 对 as: derived 的输出没有意义（约定 3 第 3 条）")
        if "tau_h" in m and as_ == "rate_per_h":
            self.report(m.key_lines["tau_h"], where_join(where, "tau_h"),
                        "tau_h 只在 as: target_equilibrium 时写（约定 3）")
        space = self.r.choice(m, "space", where, SPACES, "native")
        per_year = self.r.choice(m, "rate_unit", where, RATE_UNITS, "per_hour") == "per_year"
        tau = None
        if as_ == "target_equilibrium":
            if "tau_h" not in m:
                self.report(m.line, where, "缺 tau_h（as: target_equilibrium 必填，约定 3 第 3 条）")
            else:
                tau = self.r.number(m, "tau_h", where, None)
            if tau is not None and not tau > 0:
                self.report(m.key_lines["tau_h"], where_join(where, "tau_h"), f"时间常数要 > 0，读到的是 {tau!r}")
        gates = self.r.gates(m, where)
        var = self.output_var(m, where, as_)
        extra = self.derived_fields(m, where) if as_ == "derived" else {}
        if len(self.problems) > before or var is None or as_ is None:
            self.bad = True
            return None
        return Output(var, as_, space, per_year, tau, gates, Place(self.file, m.line, where), **extra)

    def output_var(self, m: YMap, where: str, as_: str | None) -> str | None:
        if "var" not in m:
            self.report(m.line, where, "缺 var")
            return None
        if as_ != "derived":
            return self.r.write_name(m["var"], m.key_lines["var"], where_join(where, "var"))
        name, here = m["var"], where_join(where, "var")
        if not isinstance(name, str) or not CELL_NAME.match(name):
            self.report(m.key_lines["var"], here, f"名字要写成「域.名字」，只用小写字母、数字、下划线、点（约定 0.2）：{name!r}")
            return None
        if name in self.s.cells or name in self.fs.inputs:
            what = "格" if name in self.s.cells else "从格以外给的输入"
            self.report(m.key_lines["var"], here, f"as: derived 的输出产出一个新的代数量，{name} 却已是{what}")
            return None
        return name

    def derived_fields(self, m: YMap, where: str) -> dict:
        f = Fields(self.problems, self.file, m, where)
        for key in ("name_ja", "name_en", "unit"):
            if key not in m:
                f.report(None, f"缺 {key}（as: derived 产出代数量，约定 0.2 / 0.4 要求每个代数量都写）")
        category = f.choice("category", tuple(CATEGORY_DOMAIN), "约定 1.2 物理类别")
        return dict(name_ja=f.text("name_ja"), name_en=f.text("name_en"), unit=f.text("unit"), category=category,
                    domain=CATEGORY_DOMAIN.get(category) if category else None)

    # ---------------------------------------------------------- layers ---
    def matrix(self, m: YMap, key: str, where: str) -> np.ndarray | None:
        v, here = m[key], where_join(where, key)
        if not isinstance(v, YSeq) or len(v) == 0 or not all(isinstance(row, YSeq) and len(row) for row in v):
            self.report(m.key_lines[key], here, f"要写成非空的二维列表 [n_out, n_in]（约定 3 第 4 条），读到的是{describe(v)}")
            return None
        width = len(v[0])
        ok = True
        for k, row in enumerate(v):
            if len(row) != width:
                self.report(v.item_lines[k], where_join(here, k),
                            f"这一行有 {len(row)} 个数，第 0 行有 {width} 个；每行要一样长（形状 [n_out, n_in]）")
                ok = False
            for j, x in enumerate(row):
                if not (is_number(x) and math.isfinite(x)):
                    self.report(row.item_lines[j], where_join(where_join(here, k), j), f"要一个有限的数，读到的是{describe(x)}")
                    ok = False
        return np.array([[float(x) for x in row] for row in v], dtype=float) if ok else None

    def vector(self, m: YMap, key: str, where: str, n: int | None) -> np.ndarray | None:
        v, here = m[key], where_join(where, key)
        if not isinstance(v, YSeq) or not all(is_number(x) and math.isfinite(x) for x in v):
            self.report(m.key_lines[key], here, f"要写成有限数的列表，读到的是{describe(v)}")
            return None
        if n is not None and len(v) != n:
            self.report(m.key_lines[key], here, f"有 {len(v)} 个数，要和 weights 的行数（n_out = {n}）一样")
            return None
        return np.array([float(x) for x in v], dtype=float)

    def layer(self, m: YMap, where: str, n_in: int | None) -> tuple[Layer | None, int | None]:
        """The layer (None when it has a problem) and its n_out (None when unreadable)."""
        before = len(self.problems)
        self.r.unknown_fields(m, where, LAYER_FIELDS)
        for key in ("weights", "bias", "activation"):
            if key not in m:
                self.report(m.line, where, f"缺 {key}（约定 3 没给默认值）")
        act = m.get("activation")
        if "activation" in m and act not in ACTIVATIONS:
            hint = closest(act, list(ACTIVATIONS)) if isinstance(act, str) else None
            self.report(m.key_lines["activation"], where_join(where, "activation"),
                        f"不在约定 3 的激活名单里（{' / '.join(ACTIVATIONS)}）：{describe(act)}"
                        + (f"（最像：{hint}）" if hint else ""))
        W = self.matrix(m, "weights", where) if "weights" in m else None
        n_out = None if W is None else W.shape[0]
        b = self.vector(m, "bias", where, n_out) if "bias" in m else None
        if W is not None and n_in is not None and W.shape[1] != n_in:
            self.report(m.key_lines["weights"], where_join(where, "weights"),
                        f"每行 {W.shape[1]} 个数（n_in = {W.shape[1]}），进这一层的却是 {n_in} 个"
                        f"（形状 [n_out, n_in]，约定 3 第 4 条）")
        residual = m.get("residual", False)
        if not isinstance(residual, bool):
            self.report(m.key_lines["residual"], where_join(where, "residual"), f"要写 true 或 false，读到的是{describe(residual)}")
        elif residual and W is not None and W.shape[0] != W.shape[1]:
            self.report(m.key_lines["residual"], where_join(where, "residual"),
                        f"residual: true 要 n_out == n_in，这一层是 [{W.shape[0]}, {W.shape[1]}]（约定 3 第 1 条）")
        Wg = bg = None
        if act == "gated_silu":
            for key in ("gate_weights", "gate_bias"):
                if key not in m:
                    self.report(m.line, where, f"缺 {key}（activation: gated_silu 必填，约定 3）")
            Wg = self.matrix(m, "gate_weights", where) if "gate_weights" in m else None
            if Wg is not None and W is not None and Wg.shape != W.shape:
                self.report(m.key_lines["gate_weights"], where_join(where, "gate_weights"),
                            f"形状 {list(Wg.shape)} 要和 weights {list(W.shape)} 一样（约定 3）")
            bg = self.vector(m, "gate_bias", where, n_out) if "gate_bias" in m else None
        else:
            for key in ("gate_weights", "gate_bias"):
                if key in m:
                    self.report(m.key_lines[key], where_join(where, key), f"{key} 只跟 activation: gated_silu 写（约定 3）")
        if len(self.problems) > before or W is None:
            self.bad = True
            return None, n_out
        return Layer(W, b, act, residual, Wg, bg, Place(self.file, m.line, where)), n_out

    # ----------------------------------------------------------- block ---
    def block(self, m: Any, where: str, line: int) -> Block | None:
        self.bad = False
        if not isinstance(m, YMap):
            self.report(line, where, f"每个小网络要写成映射，读到的是{describe(m)}")
            return None
        self.r.unknown_fields(m, where, BLOCK_FIELDS)
        bid = m.get("block_id")
        if "block_id" not in m:
            self.report(m.line, where, "缺 block_id")
        elif not (isinstance(bid, str) and bid):
            self.report(m.key_lines["block_id"], where_join(where, "block_id"), f"要写文字，读到的是{describe(bid)}")
        in_seq, out_seq = self.seq(m, "inputs", where), self.seq(m, "outputs", where)
        inputs = [self.input(it, w) if it is not None else None
                  for _, w, it in self.items(in_seq or (), where_join(where, "inputs"), "输入")]
        outputs = [self.output(it, w) if it is not None else None
                   for _, w, it in self.items(out_seq or (), where_join(where, "outputs"), "输出")]
        layers, n_in = [], len(in_seq) if in_seq else None
        seq = self.seq(m, "layers", where)
        for _, w, it in self.items(seq or (), where_join(where, "layers"), "层"):
            got, n_in = self.layer(it, w, n_in) if it is not None else (None, None)
            layers.append(got)
        if layers and n_in is not None and out_seq and n_in != len(out_seq):
            last = seq[-1]
            self.report(last.key_lines.get("weights", last.line), where_join(where_join(where_join(where, "layers"),
                                                                                       len(seq) - 1), "weights"),
                        f"最后一层出来 {n_in} 个，outputs 却有 {len(out_seq)} 路（每路一个单元）")
        if self.bad or None in inputs or None in outputs or None in layers or not layers:
            return None
        return Block(bid, Place(self.file, m.line, where), tuple(inputs), tuple(layers), tuple(outputs))


def check_neural(tree: Tree, s: Schema, fs: FluxSchema) -> NeuralSchema:
    """Every ``neural_blocks`` list in every file (disease files excepted), all problems at once."""
    ns = NeuralSchema()
    seen: dict[str, Place] = {}
    for display in sorted(tree.docs):
        doc = tree.docs[display]
        if not isinstance(doc, YMap) or "neural_blocks" not in doc or "disease_id" in doc:
            continue
        seq = doc["neural_blocks"]
        if not isinstance(seq, YSeq):
            ns.problems.append(Problem(display, doc.key_lines["neural_blocks"], "neural_blocks",
                                       f"要写成列表，读到的是{describe(seq)}"))
            continue
        reader = BlockReader(s, fs, display, ns.problems)
        for i, item in enumerate(seq):
            where = where_join("neural_blocks", i)
            bid = item.get("block_id") if isinstance(item, YMap) else None
            if isinstance(bid, str) and bid in seen:
                ns.problems.append(Problem(display, item.line, where, f"block_id {bid} 重复（另一处在 {seen[bid].text()}）"))
            elif isinstance(bid, str):
                seen[bid] = Place(display, item.line, where)
            got = reader.block(item, where, seq.item_lines[i])
            if got is not None:
                ns.blocks.append(got)
    return ns


# ------------------------------------------------------------------ forward ---

def silu(a: np.ndarray) -> np.ndarray:
    return a * expit(a)


def activate(layer: Layer, h: np.ndarray) -> np.ndarray:
    """One layer: act(W h + b), plus h itself when residual."""
    with np.errstate(all="ignore"):
        a = layer.weights @ h + layer.bias
        name = layer.activation
        if name == "silu":
            f = silu(a)
        elif name == "softplus":
            f = np.logaddexp(0.0, a)
        elif name == "tanh":
            f = np.tanh(a)
        elif name == "sigmoid":
            f = expit(a)
        elif name == "linear":
            f = a
        elif name == "gated_silu":
            f = silu(a) * expit(layer.gate_weights @ h + layer.gate_bias)
        else:
            raise ValueError(f"unknown activation {name!r}")
        return h + f if layer.residual else f


def forward(block: Block, z: np.ndarray) -> np.ndarray:
    """The last layer's units for input vector ``z`` (one value per output, before the output gates)."""
    h = np.asarray(z, dtype=float)
    for layer in block.layers:
        h = activate(layer, h)
    return h
