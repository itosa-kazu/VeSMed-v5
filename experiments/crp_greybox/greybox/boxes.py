"""盒子接口与加载。

两种盒子：
- 疾病盒 h（每个病一个）：输入 起病后小时数、严重度（0 到 1）；输出 推（IL-6 样）与 刹（IFN-α 样），都在 0 到 1。
  病不直接写 CRP。
- 肝脏盒 g（全局一个）：输入 推、刹、IL-6 受体阻断程度（0 到 1）、肝能力（0 到 1）、病人旋钮 z；输出 产量
  （mg/L 每小时）。血中 CRP 由 bathtub.py 从产量算出来。

两种形（CEO 2026-11-09 15:49 同意的设计，见 TASK_FOREMAN_A_20261109.md）：
- control_points（默认，A1 用）：每个数都有名字，写手直接改数字。
- nn（A2 用）：小神经网络，隐藏层 ≤ 2、每层 ≤ 32。

每个盒子文件都必须带一段 description（这个盒子在算什么）。加载时严格校验：缺字段、多字段、越界一律报错。
文件布局：一个目录里放 liver.json 与 disease_<key>.json（key 见 DISEASE_BOX_KEYS）。

控制点形的疾病盒怎么算（写手要知道的全部规则）：
1. 推在固定时刻网格 DISEASE_GRID_H 上各有一个 0 到 1 的值（push_h0 … push_h240），中间用保形单调插值连起来，
   240 小时之后保持最后一个值；刹同理（brake_h0 … brake_h240）。起病前（小时数 < 0）推和刹都是 0。
2. 这条推曲线就是"严重度 0.5"的那个病人。严重度不是 0.5 时，推曲线做两件事：
   - 高度乘一个倍数：严重度每比 0.5 高 0.5，高度乘一次 severity_peak_gain；每低 0.5，除一次。
   - 时间提前：严重度每比 0.5 高 0.5，整条推曲线提前 severity_peak_shift_h 小时；每低 0.5，推迟同样小时数。
   乘完后截在 0 到 1 之间。刹不随严重度变。
肝脏盒控制点形的固定接线见 ControlPointLiverBox 的说明。
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field

import numpy as np

from . import bathtub
from .errors import BoxFormatError
from .limits import U8_MAX_RESIDUAL_FRACTION
from .monotone import pchip

DISEASE_GRID_H = (0, 6, 12, 24, 36, 48, 72, 96, 120, 168, 240)
SEVERITY_REFERENCE = 0.5
MAX_NN_HIDDEN_LAYERS = 2
MAX_NN_WIDTH = 32
MAX_CONTROL_POINTS = 20

# 有疾病盒的病。sle_with_bacterial_infection 没有自己的盒子，由 combine.py 用两个盒子叠出来。
DISEASE_BOX_KEYS = (
    "bacterial_pneumonia",
    "acute_pyelonephritis",
    "influenza_covid19",
    "sle_active_no_infection",
    "adult_onset_still",
)

FORMS = ("control_points", "nn")
NN_ACTIVATIONS = ("tanh", "relu")


def _require(d: dict, keys, where: str):
    missing = [k for k in keys if k not in d]
    if missing:
        raise BoxFormatError(f"{where}: missing {missing}")


def _no_extra(d: dict, keys, where: str):
    extra = [k for k in d if k not in keys]
    if extra:
        raise BoxFormatError(f"{where}: unknown fields {extra}")


def _num(v, where: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        raise BoxFormatError(f"{where}: must be a finite number, got {v!r}")
    return float(v)


def _num_in(v, lo, hi, where: str) -> float:
    x = _num(v, where)
    if not (lo <= x <= hi):
        raise BoxFormatError(f"{where}: {x} not in [{lo}, {hi}]")
    return x


def _description(raw: dict, where: str) -> str:
    desc = raw["description"]
    if not isinstance(desc, str) or len(desc.strip()) < 20:
        raise BoxFormatError(f"{where}: description must be a paragraph saying what the box computes")
    return desc


# ------------------------------------------------------------------ 小神经网络（两种盒子共用）


@dataclass
class MLP:
    weights: list  # 每层 (out, in) 的数组
    biases: list
    activation: str

    @staticmethod
    def from_json(layers, activation, n_in: int, n_out: int, where: str) -> "MLP":
        if activation not in NN_ACTIVATIONS:
            raise BoxFormatError(f"{where}: activation must be one of {NN_ACTIVATIONS}")
        if not isinstance(layers, list) or not layers:
            raise BoxFormatError(f"{where}: layers must be a non-empty list")
        if len(layers) - 1 > MAX_NN_HIDDEN_LAYERS:
            raise BoxFormatError(f"{where}: {len(layers) - 1} hidden layers > {MAX_NN_HIDDEN_LAYERS}")
        ws, bs = [], []
        width_in = n_in
        for i, layer in enumerate(layers):
            lw = f"{where}.layers[{i}]"
            if not isinstance(layer, dict):
                raise BoxFormatError(f"{lw}: must be an object with W and b")
            _require(layer, ("W", "b"), lw)
            _no_extra(layer, ("W", "b"), lw)
            w = np.asarray(layer["W"], dtype=float)
            b = np.asarray(layer["b"], dtype=float)
            if w.ndim != 2 or b.ndim != 1 or w.shape[0] != b.shape[0] or w.shape[1] != width_in:
                raise BoxFormatError(f"{lw}: W must be (out, {width_in}) and b (out,), got {w.shape} {b.shape}")
            if not (np.all(np.isfinite(w)) and np.all(np.isfinite(b))):
                raise BoxFormatError(f"{lw}: non-finite weight")
            last = i == len(layers) - 1
            if last and w.shape[0] != n_out:
                raise BoxFormatError(f"{lw}: output layer must have {n_out} units")
            if not last and w.shape[0] > MAX_NN_WIDTH:
                raise BoxFormatError(f"{lw}: width {w.shape[0]} > {MAX_NN_WIDTH}")
            ws.append(w)
            bs.append(b)
            width_in = w.shape[0]
        return MLP(ws, bs, activation)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        """x: (..., n_in) → (..., n_out)，最后一层不加激活。"""
        h = x
        for i, (w, b) in enumerate(zip(self.weights, self.biases)):
            h = h @ w.T + b
            if i < len(self.weights) - 1:
                h = np.tanh(h) if self.activation == "tanh" else np.maximum(h, 0.0)
        return h

    def n_params(self) -> int:
        return int(sum(w.size + b.size for w, b in zip(self.weights, self.biases)))


def _sigmoid(x):
    return 0.5 * (1.0 + np.tanh(0.5 * x))


def _softplus(x):
    return np.logaddexp(0.0, x)


# ------------------------------------------------------------------ 疾病盒


class DiseaseBox:
    key: str
    form: str
    description: str
    source_path: str | None

    def signals(self, t_h, severity: float):
        """返回 (push, brake)，形状同 t_h，都在 0 到 1。"""
        raise NotImplementedError


def _push_names():
    return tuple(f"push_h{h}" for h in DISEASE_GRID_H)


def _brake_names():
    return tuple(f"brake_h{h}" for h in DISEASE_GRID_H)


DISEASE_CP_PARAM_NAMES = _push_names() + _brake_names() + ("severity_peak_gain", "severity_peak_shift_h")


@dataclass
class ControlPointDiseaseBox(DiseaseBox):
    key: str
    description: str
    push_values: np.ndarray
    brake_values: np.ndarray
    severity_peak_gain: float
    severity_peak_shift_h: float
    source_path: str | None = None
    form: str = "control_points"

    @staticmethod
    def from_params(key: str, description: str, params: dict, where: str, source_path=None):
        if not isinstance(params, dict):
            raise BoxFormatError(f"{where}.params must be an object")
        _require(params, DISEASE_CP_PARAM_NAMES, f"{where}.params")
        _no_extra(params, DISEASE_CP_PARAM_NAMES, f"{where}.params")
        push = np.array([_num_in(params[n], 0.0, 1.0, f"{where}.{n}") for n in _push_names()])
        brake = np.array([_num_in(params[n], 0.0, 1.0, f"{where}.{n}") for n in _brake_names()])
        gain = _num(params["severity_peak_gain"], f"{where}.severity_peak_gain")
        if gain <= 0:
            raise BoxFormatError(f"{where}.severity_peak_gain must be > 0")
        shift = _num_in(params["severity_peak_shift_h"], -240.0, 240.0, f"{where}.severity_peak_shift_h")
        return ControlPointDiseaseBox(key, description, push, brake, gain, shift, source_path)

    def signals(self, t_h, severity: float):
        t = np.asarray(t_h, dtype=float)
        s = float(severity)
        if not (0.0 <= s <= 1.0):
            raise BoxFormatError(f"severity {s} not in [0, 1]")
        steps = (s - SEVERITY_REFERENCE) / 0.5
        t_eff = np.maximum(t + self.severity_peak_shift_h * steps, 0.0)
        grid = np.asarray(DISEASE_GRID_H, dtype=float)
        push = np.clip(pchip(grid, self.push_values, t_eff) * self.severity_peak_gain ** steps, 0.0, 1.0)
        brake = np.clip(pchip(grid, self.brake_values, np.maximum(t, 0.0)), 0.0, 1.0)
        before = t < 0
        push = np.where(before, 0.0, push)
        brake = np.where(before, 0.0, brake)
        return push, brake

    def to_params(self) -> dict:
        d = {f"push_h{h}": float(v) for h, v in zip(DISEASE_GRID_H, self.push_values)}
        d.update({f"brake_h{h}": float(v) for h, v in zip(DISEASE_GRID_H, self.brake_values)})
        d["severity_peak_gain"] = self.severity_peak_gain
        d["severity_peak_shift_h"] = self.severity_peak_shift_h
        return d


@dataclass
class NNDiseaseBox(DiseaseBox):
    """输入 [起病后小时 / t_h_divisor, 严重度]，两个输出各过 sigmoid → (推, 刹)。起病前两者都是 0。"""

    key: str
    description: str
    net: MLP
    t_h_divisor: float
    source_path: str | None = None
    form: str = "nn"

    def signals(self, t_h, severity: float):
        t = np.asarray(t_h, dtype=float)
        s = float(severity)
        if not (0.0 <= s <= 1.0):
            raise BoxFormatError(f"severity {s} not in [0, 1]")
        x = np.stack([np.maximum(t, 0.0) / self.t_h_divisor, np.full_like(t, s)], axis=-1)
        y = _sigmoid(self.net(x))
        before = t < 0
        return np.where(before, 0.0, y[..., 0]), np.where(before, 0.0, y[..., 1])


def disease_box_from_json(raw: dict, where: str, source_path=None) -> DiseaseBox:
    if not isinstance(raw, dict):
        raise BoxFormatError(f"{where}: top level must be an object")
    _require(raw, ("box", "form", "disease_key", "description"), where)
    if raw["box"] != "disease":
        raise BoxFormatError(f"{where}: box must be 'disease'")
    key = raw["disease_key"]
    if key not in DISEASE_BOX_KEYS:
        raise BoxFormatError(f"{where}: disease_key {key!r} not in {DISEASE_BOX_KEYS}")
    desc = _description(raw, where)
    if raw["form"] == "control_points":
        _no_extra(raw, ("box", "form", "disease_key", "description", "params"), where)
        _require(raw, ("params",), where)
        return ControlPointDiseaseBox.from_params(key, desc, raw["params"], where, source_path)
    if raw["form"] == "nn":
        allowed = ("box", "form", "disease_key", "description", "activation", "t_h_divisor", "layers")
        _require(raw, allowed, where)
        _no_extra(raw, allowed, where)
        div = _num(raw["t_h_divisor"], f"{where}.t_h_divisor")
        if div <= 0:
            raise BoxFormatError(f"{where}.t_h_divisor must be > 0")
        net = MLP.from_json(raw["layers"], raw["activation"], 2, 2, where)
        return NNDiseaseBox(key, desc, net, div, source_path)
    raise BoxFormatError(f"{where}: form must be one of {FORMS}")


# ------------------------------------------------------------------ 肝脏盒


class LiverBox:
    form: str
    description: str
    n_patient_knobs: int
    source_path: str | None

    def production(self, push, brake, block, liver, z1=0.0, z2=0.0):
        """产量（mg/L 每小时）。所有输入可广播。刹会先截在 0 到 1（combine.py 已截过一次）。"""
        raise NotImplementedError

    def basal(self, z2=0.0):
        """没有推时的基础产量：固定的 bathtub.BASAL_PRODUCTION_MG_L_PER_H，乘病人旋钮 z2 的倍数。"""
        return bathtub.BASAL_PRODUCTION_MG_L_PER_H * np.exp(self.z_basal_log_sd * np.asarray(z2, dtype=float))


LIVER_CP_SCALARS = (
    "brake_max_suppression",
    "block_residual_at_full",
    "liver_residual_at_zero",
    "z_push_amplitude_log_sd",
    "z_basal_log_sd",
)


@dataclass
class ControlPointLiverBox(LiverBox):
    """固定的乘法接线（CEO 15:49 同意），写手只改下面这些有名字的数：

    产量 = 基础产量 × 病人 z2 的倍数
         + 推→产量曲线(推) × 病人 z1 的倍数 × 刹的压低 × 阻断的压低 × 肝能力的比例

    - push_to_production：推→产量的控制点（≤ 20 个，推从 0 开始、严格递增，产量单调不减、≥ 0；
      单位 mg/L 每小时；最后一个点之后保持水平。多病并存时推可以加到 1 以上）。
    - brake_max_suppression：刹到满（1）时，推那部分产量最多压掉几成（0 到 1）。刹在中间时按比例。
    - block_residual_at_full：IL-6 受体阻断到 1 时，推那部分产量剩几成（0 到 U8 阈值）。阻断在中间时按比例。
    - liver_residual_at_zero：肝能力为 0 时，推那部分产量剩几成（0 到 1）。肝能力在中间时按比例。
    - z_push_amplitude_log_sd：病人旋钮 z1 每高一个标准差，推那部分产量乘 e 的这个次方。
    - z_basal_log_sd：病人旋钮 z2 每高一个标准差，基础产量乘 e 的这个次方；只用一个旋钮时必须是 0。
    """

    description: str
    push_points: np.ndarray
    production_points: np.ndarray
    brake_max_suppression: float
    block_residual_at_full: float
    liver_residual_at_zero: float
    z_push_amplitude_log_sd: float
    z_basal_log_sd: float
    n_patient_knobs: int
    source_path: str | None = None
    form: str = "control_points"

    def f(self, push):
        return pchip(self.push_points, self.production_points, np.asarray(push, dtype=float))

    def production(self, push, brake, block, liver, z1=0.0, z2=0.0):
        push = np.asarray(push, dtype=float)
        brake = np.clip(np.asarray(brake, dtype=float), 0.0, 1.0)
        block = np.asarray(block, dtype=float)
        liver = np.asarray(liver, dtype=float)
        driven = (
            self.f(push)
            * np.exp(self.z_push_amplitude_log_sd * np.asarray(z1, dtype=float))
            * (1.0 - self.brake_max_suppression * brake)
            * (1.0 - (1.0 - self.block_residual_at_full) * block)
            * (self.liver_residual_at_zero + (1.0 - self.liver_residual_at_zero) * liver)
        )
        return self.basal(z2) + driven


@dataclass
class NNLiverBox(LiverBox):
    """产量 = 基础产量 × 病人 z2 的倍数 + softplus(网络(推, 刹, 阻断, 肝能力, z1))。

    网络输入 5 个、输出 1 个。单调方向、阻断阈值不由结构保证，全靠 constraints.py 的网格扫描查。
    """

    description: str
    net: MLP
    z_basal_log_sd: float
    n_patient_knobs: int
    source_path: str | None = None
    form: str = "nn"

    def production(self, push, brake, block, liver, z1=0.0, z2=0.0):
        push, brake, block, liver, z1 = np.broadcast_arrays(
            np.asarray(push, dtype=float),
            np.clip(np.asarray(brake, dtype=float), 0.0, 1.0),
            np.asarray(block, dtype=float),
            np.asarray(liver, dtype=float),
            np.asarray(z1, dtype=float),
        )
        x = np.stack([push, brake, block, liver, z1], axis=-1)
        flat = x.reshape(-1, 5)
        out = np.empty(flat.shape[0])
        chunk = 65536  # 分块算，网格扫描时不至于占满内存
        for i in range(0, flat.shape[0], chunk):
            out[i : i + chunk] = _softplus(self.net(flat[i : i + chunk])[:, 0])
        return self.basal(z2) + out.reshape(x.shape[:-1])


def liver_box_from_json(raw: dict, where: str, source_path=None) -> LiverBox:
    if not isinstance(raw, dict):
        raise BoxFormatError(f"{where}: top level must be an object")
    _require(raw, ("box", "form", "description", "n_patient_knobs"), where)
    if raw["box"] != "liver":
        raise BoxFormatError(f"{where}: box must be 'liver'")
    desc = _description(raw, where)
    nz = raw["n_patient_knobs"]
    if nz not in (1, 2) or isinstance(nz, bool):
        raise BoxFormatError(f"{where}.n_patient_knobs must be 1 or 2")
    if raw["form"] == "control_points":
        _no_extra(raw, ("box", "form", "description", "n_patient_knobs", "params"), where)
        _require(raw, ("params",), where)
        p = raw["params"]
        if not isinstance(p, dict):
            raise BoxFormatError(f"{where}.params must be an object")
        names = ("push_to_production",) + LIVER_CP_SCALARS
        _require(p, names, f"{where}.params")
        _no_extra(p, names, f"{where}.params")
        pts = p["push_to_production"]
        if not isinstance(pts, list) or not (2 <= len(pts) <= MAX_CONTROL_POINTS):
            raise BoxFormatError(f"{where}.push_to_production must list 2..{MAX_CONTROL_POINTS} points")
        xs, ys = [], []
        for i, pt in enumerate(pts):
            pw = f"{where}.push_to_production[{i}]"
            if not isinstance(pt, dict):
                raise BoxFormatError(f"{pw}: must be an object")
            _require(pt, ("push", "production_mg_per_L_per_h"), pw)
            _no_extra(pt, ("push", "production_mg_per_L_per_h"), pw)
            xs.append(_num(pt["push"], f"{pw}.push"))
            ys.append(_num(pt["production_mg_per_L_per_h"], f"{pw}.production_mg_per_L_per_h"))
        xs, ys = np.array(xs), np.array(ys)
        if xs[0] != 0.0 or not np.all(np.diff(xs) > 0):
            raise BoxFormatError(f"{where}.push_to_production: push must start at 0 and strictly increase")
        if np.any(ys < 0) or np.any(np.diff(ys) < 0):
            raise BoxFormatError(f"{where}.push_to_production: production must be >= 0 and non-decreasing")
        brake_s = _num_in(p["brake_max_suppression"], 0.0, 1.0, f"{where}.brake_max_suppression")
        block_r = _num_in(p["block_residual_at_full"], 0.0, U8_MAX_RESIDUAL_FRACTION, f"{where}.block_residual_at_full")
        liver_r = _num_in(p["liver_residual_at_zero"], 0.0, 1.0, f"{where}.liver_residual_at_zero")
        zp = _num_in(p["z_push_amplitude_log_sd"], 0.0, 3.0, f"{where}.z_push_amplitude_log_sd")
        zb = _num_in(p["z_basal_log_sd"], 0.0, 3.0, f"{where}.z_basal_log_sd")
        if nz == 1 and zb != 0.0:
            raise BoxFormatError(f"{where}: n_patient_knobs = 1 requires z_basal_log_sd = 0")
        return ControlPointLiverBox(desc, xs, ys, brake_s, block_r, liver_r, zp, zb, nz, source_path)
    if raw["form"] == "nn":
        allowed = ("box", "form", "description", "n_patient_knobs", "activation", "z_basal_log_sd", "layers")
        _require(raw, allowed, where)
        _no_extra(raw, allowed, where)
        zb = _num_in(raw["z_basal_log_sd"], 0.0, 3.0, f"{where}.z_basal_log_sd")
        if nz == 1 and zb != 0.0:
            raise BoxFormatError(f"{where}: n_patient_knobs = 1 requires z_basal_log_sd = 0")
        net = MLP.from_json(raw["layers"], raw["activation"], 5, 1, where)
        return NNLiverBox(desc, net, zb, nz, source_path)
    raise BoxFormatError(f"{where}: form must be one of {FORMS}")


# ------------------------------------------------------------------ 一套盒子


@dataclass
class BoxSet:
    liver: LiverBox
    diseases: dict = field(default_factory=dict)  # key → DiseaseBox
    directory: str | None = None

    def disease(self, key: str) -> DiseaseBox:
        if key not in self.diseases:
            raise BoxFormatError(f"box set {self.directory} has no disease box {key!r}")
        return self.diseases[key]


def _read_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_disease_box(path: str) -> DiseaseBox:
    return disease_box_from_json(_read_json(path), os.path.basename(path), source_path=path)


def load_liver_box(path: str) -> LiverBox:
    return liver_box_from_json(_read_json(path), os.path.basename(path), source_path=path)


def load_box_set(directory: str, require_all: bool = True) -> BoxSet:
    """读一个目录：liver.json + disease_<key>.json。require_all = True 时五个疾病盒缺一个就报错。

    目录里其他 .json 文件（不是 liver.json、也不是 disease_*.json）报错，防止放错文件没人发现。
    """
    if not os.path.isdir(directory):
        raise BoxFormatError(f"box directory not found: {directory}")
    liver_path = os.path.join(directory, "liver.json")
    if not os.path.isfile(liver_path):
        raise BoxFormatError(f"{directory}: missing liver.json")
    bs = BoxSet(load_liver_box(liver_path), {}, directory)
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".json") or name == "liver.json":
            continue
        if not name.startswith("disease_"):
            raise BoxFormatError(f"{directory}: unexpected json file {name}")
        box = load_disease_box(os.path.join(directory, name))
        if name != f"disease_{box.key}.json":
            raise BoxFormatError(f"{name}: file name must be disease_{box.key}.json")
        bs.diseases[box.key] = box
    if require_all:
        missing = [k for k in DISEASE_BOX_KEYS if k not in bs.diseases]
        if missing:
            raise BoxFormatError(f"{directory}: missing disease boxes {missing}")
    return bs
