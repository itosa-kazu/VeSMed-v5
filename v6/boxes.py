"""V6 灰箱神经网络权重容器（Weight-Space Programming Neural Boxes）。

设计原则（对齐 MIT Weight-Space Programming + UDE 灰箱规范）：
1. 外部接线、输入输出通道名字、因果门控（起病前恒为 0、完全解除病灶后归 0）与器官清除半衰期全部由固定代码锁死；
2. 盒子内部不写死任何代数/Hill 公式，全部采用由 AI 直接编写权重矩阵 (W, b) 的多层感知机（MLP，纯数值 JSON + 文字机理说明）；
3. 支持两种神经网络盒：
   - 器官水龙头权重组（OrganFaucetBank，`v6/weights/organ_faucets.json`）：4 个具名生理子网络
     (`shock_domino`, `inflammation_marrow`, `hepatobiliary`, `cardiorespiratory_renal`)；
   - 疾病机制权重盒（DiseaseMechanismBox，内嵌于 `v6/cards/<disease_id>.json` 的 `"mechanism_box"` 字段）：
     输入 `[tau_week, tau_log_month, severity, lesion_drive, untreated_integral]` (5 维)，
     输出 6 条无量纲上游生理通道 `[il6_push, ifna_brake, hepatocyte_necrosis, biliary_stasis, alveolar_shunt, direct_shock]`。
4. 所有神经网络权重盒在加载或自检时必须通过多维网格扫描硬约束检验（无 NaN/越界、健康零点、单调性方向、受体阻断上限）。
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

MAX_NN_HIDDEN_LAYERS: int = 3
MAX_NN_WIDTH: int = 64
NN_ACTIVATIONS: tuple[str, ...] = ("relu", "tanh", "softplus")

DISEASE_BOX_INPUTS: tuple[str, ...] = (
    "tau_week",            # min(max(t - t_onset, 0) / 168.0, 4.0)  —— 急性天~周尺度时钟 [0, 4]
    "tau_log_month",       # ln(1 + max(t - t_onset, 0) / 168.0)    —— 亚急性~跨月对数时钟 [0, ~3.5]
    "severity",            # 个体病程严重度隐变量 (如 0.55 ~ 2.10)
    "lesion_drive",        # 当前残留病灶/暴露因果活性 [0, 1]（含医生治疗动作压制后的动态）
    "untreated_integral",  # 96h 累积未解除病灶负荷 [0, 1]（表达迁延未治导致的坏疽/失代偿演化）
)

ORGAN_CHANNELS: tuple[str, ...] = (
    "il6_push",
    "ifna_brake",
    "hepatocyte_necrosis",
    "biliary_stasis",
    "alveolar_shunt",
    "direct_shock",
)
ORGAN_CHANNEL_INDEX: dict[str, int] = {name: i for i, name in enumerate(ORGAN_CHANNELS)}


class BoxFormatError(ValueError):
    """灰箱权重 JSON 格式、维度或硬约束不合法时抛出。"""


def _require_keys(d: Mapping[str, Any], keys: Sequence[str], where: str) -> None:
    missing = [k for k in keys if k not in d]
    if missing:
        raise BoxFormatError(f"{where}: missing required keys {missing}")


def _no_extra_keys(d: Mapping[str, Any], allowed: Sequence[str], where: str) -> None:
    extra = [k for k in d if k not in allowed]
    if extra:
        raise BoxFormatError(f"{where}: unexpected extra keys {extra}")


def _require_description(raw: Mapping[str, Any], where: str) -> str:
    desc = raw.get("description")
    if not isinstance(desc, str) or len(desc.strip()) < 20:
        raise BoxFormatError(f"{where}: 'description' must be >= 20 chars explaining what the weights compute")
    return desc.strip()


@dataclass(frozen=True)
class MLP:
    """纯权重多层感知机（最后一层为线性输出，中间隐藏层使用 activation）。

    所有前向计算先展平为二维 (N, n_in) 调用单次 BLAS dgemm 矩阵乘，零 Python 时间步循环。
    """

    weights: tuple[np.ndarray, ...]  # 每层 shape = (n_out_i, n_in_i), float64 C-contiguous
    biases: tuple[np.ndarray, ...]   # 每层 shape = (n_out_i,), float64 C-contiguous
    activation: str
    n_in: int
    n_out: int

    @staticmethod
    def from_json(
        layers_raw: Any,
        activation: str,
        n_in: int,
        n_out: int,
        where: str,
        max_hidden_layers: int = MAX_NN_HIDDEN_LAYERS,
        max_width: int = MAX_NN_WIDTH,
    ) -> "MLP":
        if activation not in NN_ACTIVATIONS:
            raise BoxFormatError(f"{where}: activation {activation!r} must be one of {NN_ACTIVATIONS}")
        if not isinstance(layers_raw, list) or len(layers_raw) < 1:
            raise BoxFormatError(f"{where}: 'layers' must be a non-empty list of {{W, b}} objects")
        if len(layers_raw) - 1 > max_hidden_layers:
            raise BoxFormatError(f"{where}: {len(layers_raw) - 1} hidden layers exceeds limit {max_hidden_layers}")

        ws: list[np.ndarray] = []
        bs: list[np.ndarray] = []
        cur_in = n_in
        for idx, layer in enumerate(layers_raw):
            lw = f"{where}.layers[{idx}]"
            if not isinstance(layer, Mapping):
                raise BoxFormatError(f"{lw}: layer must be a JSON object with 'W' and 'b'")
            _require_keys(layer, ("W", "b"), lw)
            _no_extra_keys(layer, ("W", "b", "note"), lw)
            w = np.ascontiguousarray(np.asarray(layer["W"], dtype=np.float64))
            b = np.ascontiguousarray(np.asarray(layer["b"], dtype=np.float64))
            if w.ndim != 2 or b.ndim != 1:
                raise BoxFormatError(f"{lw}: W must be 2D and b must be 1D, got {w.shape} and {b.shape}")
            if w.shape[1] != cur_in or w.shape[0] != b.shape[0]:
                raise BoxFormatError(
                    f"{lw}: expected W shape (out, {cur_in}) matching b (out,), got W={w.shape}, b={b.shape}"
                )
            if not (np.all(np.isfinite(w)) and np.all(np.isfinite(b))):
                raise BoxFormatError(f"{lw}: non-finite values in W or b")
            is_last = idx == len(layers_raw) - 1
            if is_last and w.shape[0] != n_out:
                raise BoxFormatError(f"{lw}: final layer output size {w.shape[0]} != expected {n_out}")
            if not is_last and (w.shape[0] < 1 or w.shape[0] > max_width):
                raise BoxFormatError(f"{lw}: hidden width {w.shape[0]} out of [1, {max_width}]")
            ws.append(w)
            bs.append(b)
            cur_in = int(w.shape[0])

        return MLP(
            weights=tuple(ws),
            biases=tuple(bs),
            activation=activation,
            n_in=n_in,
            n_out=n_out,
        )

    def __call__(self, x: np.ndarray) -> np.ndarray:
        arr = np.asarray(x, dtype=np.float64)
        if arr.shape[-1] != self.n_in:
            raise ValueError(f"MLP expected last axis {self.n_in}, got shape {arr.shape}")
        prefix_shape = arr.shape[:-1]
        h = np.ascontiguousarray(arr.reshape(-1, self.n_in))
        last_idx = len(self.weights) - 1
        for i, (w, b) in enumerate(zip(self.weights, self.biases)):
            h = h @ w.T + b
            if i < last_idx:
                if self.activation == "relu":
                    np.maximum(h, 0.0, out=h)
                elif self.activation == "tanh":
                    np.tanh(h, out=h)
                else:
                    h = np.logaddexp(0.0, np.clip(h, -40.0, 40.0))
        return h.reshape(*prefix_shape, self.n_out)

    def n_params(self) -> int:
        return int(sum(w.size + b.size for w, b in zip(self.weights, self.biases)))

    def to_json_layers(self) -> list[dict[str, Any]]:
        return [
            {"W": w.tolist(), "b": b.tolist()}
            for w, b in zip(self.weights, self.biases)
        ]


# ---------------------------------------------------------------------------
# 1. 疾病机制神经网络权重盒 (DiseaseMechanismBox)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DiseaseMechanismBox:
    """单张疾病卡内部的神经权重机制盒 h_d。

    外部固定接线：
      输入特征 x = [tau_week, tau_log_month, severity, lesion_drive, untreated_integral] (shape ..., 5)
      输出通道 u = lesion_drive * relu(MLP(x)) * active_mask, 截断在 [0, 3.0] (shape ..., 6)
    因果硬护栏：
      - 起病前 lesion_drive == 0 -> 所有通道输出恒为 0；
      - 根治解除动作使 lesion_drive -> 0 -> 所有上游通道随之熄火；
      - 未声明在 active_channels 中的通道硬掩码为 0，杜绝幽灵跨器官泄漏；
      - 激活期间的多通道双相错峰、严重度非线性分型转换、迁延恶化全部由 MLP 权重 (W, b) 自由表达。
    """

    description: str
    net: MLP
    active_channels: tuple[str, ...]
    active_mask: np.ndarray  # shape (6,), float64 in {0.0, 1.0}
    form: str = "nn"

    @staticmethod
    def from_json(raw: Mapping[str, Any], where: str) -> "DiseaseMechanismBox":
        if not isinstance(raw, Mapping):
            raise BoxFormatError(f"{where}: mechanism_box must be a JSON object")
        allowed = ("form", "description", "activation", "inputs", "outputs", "active_channels", "layers")
        _require_keys(raw, ("form", "description", "activation", "active_channels", "layers"), where)
        _no_extra_keys(raw, allowed, where)
        if raw["form"] != "nn":
            raise BoxFormatError(f"{where}: mechanism_box.form must be 'nn', got {raw['form']!r}")

        if "inputs" in raw and tuple(raw["inputs"]) != DISEASE_BOX_INPUTS:
            raise BoxFormatError(f"{where}: inputs must match {list(DISEASE_BOX_INPUTS)}, got {raw['inputs']}")
        if "outputs" in raw and tuple(raw["outputs"]) != ORGAN_CHANNELS:
            raise BoxFormatError(f"{where}: outputs must match {list(ORGAN_CHANNELS)}, got {raw['outputs']}")

        desc = _require_description(raw, where)
        act_ch = raw["active_channels"]
        if not isinstance(act_ch, list) or not act_ch:
            raise BoxFormatError(f"{where}: active_channels must be a non-empty list of channel names")
        unknown_ch = [c for c in act_ch if c not in ORGAN_CHANNEL_INDEX]
        if unknown_ch:
            raise BoxFormatError(f"{where}: unknown active_channels {unknown_ch}; valid: {ORGAN_CHANNELS}")
        if len(set(act_ch)) != len(act_ch):
            raise BoxFormatError(f"{where}: duplicate entries in active_channels {act_ch}")

        mask = np.zeros(len(ORGAN_CHANNELS), dtype=np.float64)
        for c in act_ch:
            mask[ORGAN_CHANNEL_INDEX[c]] = 1.0

        net = MLP.from_json(
            raw["layers"],
            activation=str(raw["activation"]),
            n_in=len(DISEASE_BOX_INPUTS),
            n_out=len(ORGAN_CHANNELS),
            where=where,
        )
        box = DiseaseMechanismBox(
            description=desc,
            net=net,
            active_channels=tuple(act_ch),
            active_mask=mask,
        )
        violations = box.verify_constraints(where=where)
        if violations:
            raise BoxFormatError(f"{where}: mechanism_box failed hard constraint scan: {'; '.join(violations)}")
        return box

    @staticmethod
    def from_simple_channel_ranges(
        channels: Mapping[str, tuple[float, float]],
        description: str = "Compiled linear weight-space box from simple channel range fixture for unit tests.",
    ) -> "DiseaseMechanismBox":
        """将单元测试 fixture 的简单通道区间编译成等价的 1 层神经网络权重盒 (W, b)。"""
        w = np.zeros((len(ORGAN_CHANNELS), len(DISEASE_BOX_INPUTS)), dtype=np.float64)
        b = np.zeros(len(ORGAN_CHANNELS), dtype=np.float64)
        act_list: list[str] = []
        mask = np.zeros(len(ORGAN_CHANNELS), dtype=np.float64)
        for ch_name, (lo, hi) in channels.items():
            if ch_name not in ORGAN_CHANNEL_INDEX:
                raise BoxFormatError(f"Unknown channel {ch_name!r}")
            mid = 0.5 * (float(lo) + float(hi))
            if mid > 0.0:
                idx = ORGAN_CHANNEL_INDEX[ch_name]
                # 输入第 2 维是 severity -> 输出 mid * severity
                w[idx, 2] = mid
                act_list.append(ch_name)
                mask[idx] = 1.0
        if not act_list:
            act_list = ["il6_push"]
            mask[0] = 1.0
        net = MLP(
            weights=(w,),
            biases=(b,),
            activation="relu",
            n_in=len(DISEASE_BOX_INPUTS),
            n_out=len(ORGAN_CHANNELS),
        )
        return DiseaseMechanismBox(
            description=description,
            net=net,
            active_channels=tuple(act_list),
            active_mask=mask,
        )

    def evaluate_channels(
        self,
        tau_week: np.ndarray,
        tau_log_month: np.ndarray,
        severity_grid: np.ndarray,
        lesion_drive: np.ndarray,
        untreated_integral: np.ndarray,
    ) -> np.ndarray:
        """批量计算上游 6 通道信号，所有时间网格输入形状为 (G, T)，severity_grid 为 (G,) 或 (G, T)。
        返回 shape = (G, 6, T)。
        """
        g_len, t_len = lesion_drive.shape
        if severity_grid.ndim == 1:
            sev_2d = np.broadcast_to(severity_grid[:, None], (g_len, t_len))
        else:
            sev_2d = severity_grid

        feats = np.stack(
            (tau_week, tau_log_month, sev_2d, lesion_drive, untreated_integral),
            axis=-1,
        )  # (G, T, 5)
        raw = self.net(feats)  # (G, T, 6)
        np.maximum(raw, 0.0, out=raw)
        gated = raw * (lesion_drive[:, :, None] * self.active_mask[None, None, :])
        np.clip(gated, 0.0, 3.0, out=gated)
        return np.ascontiguousarray(np.transpose(gated, (0, 2, 1)))  # (G, 6, T)

    def max_channel_drives(self) -> dict[str, float]:
        """在标准生理扫描网格上探测每个激活通道可达的最大驱动强度（用于推导受影响的器官浴缸项）。"""
        taus_w = np.linspace(0.05, 3.0, 16)
        taus_m = np.log1p(taus_w)
        sevs = np.array([0.6, 1.0, 1.4, 1.85], dtype=np.float64)
        unt = np.clip(taus_w / 0.6, 0.0, 1.0)

        g_len = len(sevs)
        t_len = len(taus_w)
        tw = np.broadcast_to(taus_w[None, :], (g_len, t_len))
        tm = np.broadcast_to(taus_m[None, :], (g_len, t_len))
        ld = np.ones((g_len, t_len), dtype=np.float64)
        ui = np.broadcast_to(unt[None, :], (g_len, t_len))
        u = self.evaluate_channels(tw, tm, sevs, ld, ui)  # (G, 6, T)
        max_per_ch = np.max(u, axis=(0, 2))
        return {ch: float(max_per_ch[ORGAN_CHANNEL_INDEX[ch]]) for ch in self.active_channels}

    def verify_constraints(self, where: str = "mechanism_box") -> list[str]:
        """网格扫描校验疾病神经权重盒：
        1. 无 NaN/Inf，起病前 (lesion_drive=0) 严格输出 0；
        2. 每个声明在 active_channels 里的通道在扫描域上必须真正有活性 (peak >= 0.04)，禁止空壳声明；
        3. 严重度单调方向合理性：高严重度 (1.85) 在病程上的峰值总驱动不得低于轻度 (0.60) 的 95%。
        """
        violations: list[str] = []
        taus_w = np.linspace(0.0, 3.0, 20)
        taus_m = np.log1p(taus_w)
        sevs = np.array([0.60, 1.15, 1.85], dtype=np.float64)
        g_len, t_len = len(sevs), len(taus_w)

        tw = np.broadcast_to(taus_w[None, :], (g_len, t_len))
        tm = np.broadcast_to(taus_m[None, :], (g_len, t_len))
        ui = np.broadcast_to(np.clip(taus_w / 0.6, 0.0, 1.0)[None, :], (g_len, t_len))

        # 起病前 / 完全熄火时必须恒为 0
        u_zero = self.evaluate_channels(tw, tm, sevs, np.zeros((g_len, t_len)), np.zeros((g_len, t_len)))
        if float(np.max(np.abs(u_zero))) > 1e-12:
            violations.append(f"{where}: non-zero output when lesion_drive == 0")

        u_act = self.evaluate_channels(tw, tm, sevs, np.ones((g_len, t_len)), ui)
        if not np.all(np.isfinite(u_act)):
            violations.append(f"{where}: non-finite values on grid scan")
            return violations

        for ch in self.active_channels:
            c_idx = ORGAN_CHANNEL_INDEX[ch]
            peak_val = float(np.max(u_act[:, c_idx, :]))
            if peak_val < 0.04:
                violations.append(f"{where}: declared active channel {ch!r} is silent (max={peak_val:.4f} < 0.04)")

        # 严重度总体强度不倒挂（允许双相变形，但重症峰值综合推力不应低于轻症）
        total_mild = float(np.max(np.sum(u_act[0, :, :], axis=0)))
        total_severe = float(np.max(np.sum(u_act[2, :, :], axis=0)))
        if total_severe + 1e-6 < 0.95 * total_mild:
            violations.append(
                f"{where}: severity inversion (severe peak total drive {total_severe:.3f} < mild {total_mild:.3f})"
            )
        return violations


# ---------------------------------------------------------------------------
# 2. 器官水龙头神经网络权重组 (OrganFaucetBank)
# ---------------------------------------------------------------------------

SHOCK_BOX_INPUTS: tuple[str, ...] = (
    "il6_push",
    "alveolar_shunt",
    "direct_shock",
    "hepatocyte_necrosis",
)
SHOCK_BOX_OUTPUTS: tuple[str, ...] = ("hypoperfusion_shock",)

INFLAM_BOX_INPUTS: tuple[str, ...] = (
    "il6_push",
    "ifna_brake",
    "hypoperfusion_shock",
    "hepatocyte_necrosis",
    "liver_capacity",
    "tocilizumab_block",
    "antipyretic_block",
    "marrow_mobilized",
)
INFLAM_BOX_OUTPUTS: tuple[str, ...] = (
    "serum_crp",
    "serum_procalcitonin",
    "serum_ferritin",
    "white_blood_cell_count",
    "neutrophil_fraction",
    "body_temperature",
    "serum_albumin",
)

HEPATOBILIARY_BOX_INPUTS: tuple[str, ...] = (
    "hepatocyte_necrosis",
    "biliary_stasis",
    "biliary_adapted",
    "hypoperfusion_shock",
    "il6_push",
    "liver_capacity",
)
HEPATOBILIARY_BOX_OUTPUTS: tuple[str, ...] = (
    "serum_alt",
    "serum_ast",
    "serum_ldh_hepatic",
    "serum_alkaline_phosphatase",
    "serum_gamma_glutamyl_transferase",
    "serum_bilirubin_total",
    "serum_bilirubin_direct",
    "prothrombin_time_inr",
)

CARDIORESP_BOX_INPUTS: tuple[str, ...] = (
    "alveolar_shunt",
    "hypoperfusion_shock",
    "il6_push",
    "ifna_brake",
    "renal_capacity",
    "liver_capacity",
    "antipyretic_block",
    "tubular_injury",
)
CARDIORESP_BOX_OUTPUTS: tuple[str, ...] = (
    "pao2_fio2_ratio",
    "arterial_pao2",
    "oxygen_saturation",
    "respiratory_rate",
    "heart_rate",
    "systolic_blood_pressure",
    "mean_arterial_pressure",
    "serum_lactate",
    "serum_creatinine",
    "blood_urea_nitrogen",
    "platelet_count",
    "serum_ldh_extra",
)


@dataclass(frozen=True)
class NamedOrganSubBox:
    name: str
    description: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    net: MLP


@dataclass(frozen=True)
class OrganFaucetBank:
    """器官水龙头层完整神经网络权重组（从 `v6/weights/organ_faucets.json` 加载）。"""

    schema_version: str
    description: str
    shock_domino: NamedOrganSubBox
    inflammation_marrow: NamedOrganSubBox
    hepatobiliary: NamedOrganSubBox
    cardiorespiratory_renal: NamedOrganSubBox
    source_path: str | None = None

    @staticmethod
    def load(path: str | Path) -> "OrganFaucetBank":
        p = Path(path)
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, Mapping):
            raise BoxFormatError(f"{p}: top level must be a JSON object")
        _require_keys(raw, ("schema_version", "description", "boxes"), str(p))
        desc = _require_description(raw, str(p))
        boxes_raw = raw["boxes"]
        if not isinstance(boxes_raw, Mapping):
            raise BoxFormatError(f"{p}.boxes: must be an object")

        specs = (
            ("shock_domino", SHOCK_BOX_INPUTS, SHOCK_BOX_OUTPUTS),
            ("inflammation_marrow", INFLAM_BOX_INPUTS, INFLAM_BOX_OUTPUTS),
            ("hepatobiliary", HEPATOBILIARY_BOX_INPUTS, HEPATOBILIARY_BOX_OUTPUTS),
            ("cardiorespiratory_renal", CARDIORESP_BOX_INPUTS, CARDIORESP_BOX_OUTPUTS),
        )
        _require_keys(boxes_raw, [s[0] for s in specs], f"{p}.boxes")
        _no_extra_keys(boxes_raw, [s[0] for s in specs], f"{p}.boxes")

        built: dict[str, NamedOrganSubBox] = {}
        for bname, exp_in, exp_out in specs:
            braw = boxes_raw[bname]
            bw = f"{p}.boxes.{bname}"
            if not isinstance(braw, Mapping):
                raise BoxFormatError(f"{bw}: must be an object")
            _require_keys(braw, ("description", "activation", "inputs", "outputs", "layers"), bw)
            _no_extra_keys(braw, ("description", "activation", "inputs", "outputs", "layers"), bw)
            bdesc = _require_description(braw, bw)
            if tuple(braw["inputs"]) != exp_in:
                raise BoxFormatError(f"{bw}.inputs: expected {list(exp_in)}, got {braw['inputs']}")
            if tuple(braw["outputs"]) != exp_out:
                raise BoxFormatError(f"{bw}.outputs: expected {list(exp_out)}, got {braw['outputs']}")
            mlp = MLP.from_json(
                braw["layers"],
                activation=str(braw["activation"]),
                n_in=len(exp_in),
                n_out=len(exp_out),
                where=bw,
            )
            built[bname] = NamedOrganSubBox(
                name=bname,
                description=bdesc,
                inputs=exp_in,
                outputs=exp_out,
                net=mlp,
            )

        return OrganFaucetBank(
            schema_version=str(raw["schema_version"]),
            description=desc,
            shock_domino=built["shock_domino"],
            inflammation_marrow=built["inflammation_marrow"],
            hepatobiliary=built["hepatobiliary"],
            cardiorespiratory_renal=built["cardiorespiratory_renal"],
            source_path=str(p),
        )

    def total_params(self) -> int:
        return (
            self.shock_domino.net.n_params()
            + self.inflammation_marrow.net.n_params()
            + self.hepatobiliary.net.n_params()
            + self.cardiorespiratory_renal.net.n_params()
        )
