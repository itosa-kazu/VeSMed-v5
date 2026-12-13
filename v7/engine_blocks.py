"""VeSMed V7 统一权重网络块原语、状态线手册与治疗统一表示（零临床硬编码、零临床填数）。

对齐 v7/SPEC.md 第 2–5 节与第九节四条规模约束：
1. 状态线格数 D 完全参数化（从 StateManual 动态读取，任何代码不依赖固定 D）；
2. 只许往后加格（StateManual.append_slots），旧格编号与含义永不变；
3. 四种块统一基于 SparseMLPBlock（原始输入严格 <= 8 维，仅存储碰到的格索引与权重，不存整行零）；
4. 宿主向量 h 以 FiLM 仿射方式 γ(h)⊙a + β(h) 乘加进入块内隐藏层（h=0 时严格 γ=1, β=0 恒等）；
5. 治疗统一表示为带时刻的脉冲（pulse）或阶跃（step），按靶点分流至病块 / 机制块 / 读数块；
6. 连续项生理上下限截断沿用 v6/physiology.py BATHTUB_SPECS + v7/v6_fix7.py NON_LOG_CONTINUOUS_BOUNDS + 词表兜底。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

import numpy as np

from v6.physiology import BATHTUB_SPECS
from vocab.vocab import Item, Vocab

from .v6_fix7 import get_non_log_continuous_bounds

MAX_BLOCK_INPUT_DIM: int = 8
DEFAULT_DT_H: float = 2.0
DEFAULT_MAX_LAG_H: float = 48.0
DEFAULT_H_DIM: int = 8
STATE_CLIP_MIN: float = 0.0
STATE_CLIP_MAX: float = 4.0
ALLOWED_ACTIVATIONS: tuple[str, ...] = ("relu", "softplus", "tanh")
ONSET_GRID_MIN_H: float = -2160.0  # 卡上 onset_grid_h 的下限（90 天）：倒推时间轴的计算量上限


def _apply_activation(x: np.ndarray, activation: str) -> np.ndarray:
    if activation == "relu":
        return np.maximum(x, 0.0)
    if activation == "tanh":
        return np.tanh(x)
    if activation == "softplus":
        # 数值稳定 softplus: log(1 + exp(x))
        return np.where(x > 20.0, x, np.log1p(np.exp(np.clip(x, -40.0, 20.0))))
    raise ValueError(f"Unsupported activation: {activation!r}")


def _sigmoid(x: np.ndarray) -> np.ndarray:
    xc = np.clip(x, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-xc))


def get_v7_continuous_bounds(v_item: Item) -> tuple[float, float]:
    """V7 读数块连续项生理上下限（写死优先级，与 v7/SPEC.md 第 5 节及 v7/v6_fix7.py 一致）：
    1. 27 项共享浴缸：沿用 v6/physiology.py BATHTUB_SPECS.(min_val, max_val)；
    2. 非对数非浴缸项：沿用 v7/v6_fix7.py get_non_log_continuous_bounds(v_item)；
    3. 对数非浴缸项：按词表 healthy_range 构造正值宽生理界。
    """
    iid = v_item.id
    if iid in BATHTUB_SPECS:
        sp = BATHTUB_SPECS[iid]
        return float(sp.min_val), float(sp.max_val)
    if not v_item.log_scale:
        return get_non_log_continuous_bounds(v_item)
    if v_item.healthy_range is not None:
        h_lo, h_hi = v_item.healthy_range
        lo = max(1e-6, 0.05 * max(h_lo, 1e-4))
        hi = max(50.0 * max(h_hi, 1.0), 1000.0)
        return float(lo), float(hi)
    return 1e-6, 1e6


def get_v7_item_kinetics(v_item: Item) -> tuple[float, float]:
    """返回词表连续项的 (half_life_h, lag_h)：27 项浴缸继承 v6 文献值，其余给中性默认动力学。"""
    if v_item.id in BATHTUB_SPECS:
        sp = BATHTUB_SPECS[v_item.id]
        return float(sp.half_life_h), float(sp.lag_h)
    return 24.0, 4.0


# ---------------------------------------------------------------------------
# 1. 状态线手册（格数 D 完全参数化，只许往后加格）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SlotSpec:
    slot_id: int
    hint: str
    added_on: str
    default_tau_h: float = 8.0
    deprecated: bool = False


@dataclass(frozen=True)
class TreatmentChannelSpec:
    """手册治疗表新写法里的一路信号（第五步起：病例动作 -> 治疗信号的对照由手册声明，不再只靠代码）。"""

    target: str               # "etio" | "phys" | "readout"
    channel_idx: int
    waveform: str = "step"    # "step" | "pulse"
    pulse_duration_h: float = 24.0


@dataclass(frozen=True)
class StateManual:
    slots: tuple[SlotSpec, ...]
    dt_h: float = DEFAULT_DT_H
    max_lag_h: float = DEFAULT_MAX_LAG_H
    h_dim: int = DEFAULT_H_DIM
    # 手册 treatments 里带 action_ids + channels 的条目：动作名 -> 该动作触发的各路信号。
    # 空 = 全部动作走 engine_inference.map_v6_actions_to_v7_treatments 里原有的对照（与第五步之前逐字节一致）。
    treatment_table: Mapping[str, tuple[TreatmentChannelSpec, ...]] = field(default_factory=dict, compare=False, hash=False)

    def __post_init__(self) -> None:
        if len(self.slots) == 0:
            raise ValueError("StateManual must have at least 1 slot")
        for idx, sp in enumerate(self.slots):
            if sp.slot_id != idx:
                raise ValueError(f"Slot IDs must be contiguous 0..D-1; got {sp.slot_id} at index {idx}")
            if sp.default_tau_h <= 0.0:
                raise ValueError(f"Slot {sp.slot_id}: default_tau_h must be > 0, got {sp.default_tau_h}")
        if self.dt_h <= 0.0:
            raise ValueError(f"dt_h must be > 0, got {self.dt_h}")

    @property
    def state_dim(self) -> int:
        return len(self.slots)

    def tau_array(self) -> np.ndarray:
        return np.asarray([s.default_tau_h for s in self.slots], dtype=np.float64)

    def append_slots(self, new_specs: Sequence[SlotSpec]) -> "StateManual":
        """只许往后追加新格；旧格编号与顺序严格不可变。"""
        base = self.state_dim
        reindexed: list[SlotSpec] = []
        for offset, sp in enumerate(new_specs):
            expected_id = base + offset
            if sp.slot_id != expected_id:
                raise ValueError(
                    f"append_slots requires contiguous new slot_id={expected_id}, got {sp.slot_id}"
                )
            reindexed.append(sp)
        return StateManual(
            slots=self.slots + tuple(reindexed),
            dt_h=self.dt_h,
            max_lag_h=self.max_lag_h,
            h_dim=self.h_dim,
            treatment_table=self.treatment_table,
        )


# ---------------------------------------------------------------------------
# 2. 治疗统一表示（带时刻脉冲或阶跃）
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TreatmentEvent:
    treatment_id: str
    t_start_h: float
    t_end_h: float | None = None
    waveform: str = "step"        # "step" | "pulse"
    dose_scale: float = 1.0
    target: str = "etio"          # "etio" (病块) | "phys" (机制块) | "readout" (读数块)
    channel_idx: int = 0
    pulse_duration_h: float = 24.0

    def __post_init__(self) -> None:
        if self.waveform not in ("step", "pulse"):
            raise ValueError(f"Invalid waveform: {self.waveform!r}")
        if self.target not in ("etio", "phys", "readout"):
            raise ValueError(f"Invalid treatment target: {self.target!r}")
        if self.channel_idx < 0:
            raise ValueError(f"channel_idx must be >= 0, got {self.channel_idx}")


def evaluate_treatments_grid(
    events: Sequence[TreatmentEvent],
    t_h: np.ndarray,
    *,
    target: str,
    n_channels: int,
) -> np.ndarray:
    """将指定靶点的脉冲/阶跃治疗事件求值为形状 (n_channels, T) 的时间波形。"""
    t_len = len(t_h)
    out = np.zeros((n_channels, t_len), dtype=np.float64)
    if n_channels == 0 or t_len == 0 or not events:
        return out
    for ev in events:
        if ev.target != target or ev.channel_idx >= n_channels:
            continue
        if ev.waveform == "step":
            active = t_h >= ev.t_start_h - 1e-9
            if ev.t_end_h is not None:
                active = active & (t_h <= ev.t_end_h + 1e-9)
            sig = np.where(active, float(ev.dose_scale), 0.0)
        else:
            dt = t_h - ev.t_start_h
            dur = max(float(ev.pulse_duration_h), 1.0)
            active = (dt >= -1e-9) & (dt <= dur + 1e-9)
            decay = np.exp(-np.maximum(dt, 0.0) / (0.5 * dur))
            sig = np.where(active, float(ev.dose_scale) * decay, 0.0)
        out[ev.channel_idx] = np.maximum(out[ev.channel_idx], sig)
    return out


# ---------------------------------------------------------------------------
# 3. 统一轻量权重网络原语：SparseMLPBlock（输入 <= 8 维 + FiLM 仿射调制 h）
# ---------------------------------------------------------------------------


@dataclass
class SparseMLPBlock:
    """四种块共用的小型权重网络原语（1–2 隐藏层，原始输入 <= 8 维，支持 FiLM 宿主仿射调制）。"""

    weights: tuple[np.ndarray, ...]            # 每层 shape = (out_i, in_i)
    biases: tuple[np.ndarray, ...]             # 每层 shape = (out_i,)
    activation: str = "relu"
    film_h_indices: tuple[int, ...] = ()       # 读取宿主向量 h 的子集索引
    film_w_gamma: np.ndarray | None = None     # shape = (hidden_0, len(film_h_indices))
    film_w_beta: np.ndarray | None = None      # shape = (hidden_0, len(film_h_indices))

    def __post_init__(self) -> None:
        if self.activation not in ALLOWED_ACTIVATIONS:
            raise ValueError(f"Unsupported activation {self.activation!r}")
        if not self.weights or len(self.weights) != len(self.biases):
            raise ValueError("weights and biases must be non-empty and same length")
        if len(self.weights) > 3:
            raise ValueError(f"Expected <= 2 hidden layers (<= 3 linear layers), got {len(self.weights)}")
        if self.n_in > MAX_BLOCK_INPUT_DIM:
            raise ValueError(f"Block input dim {self.n_in} exceeds hard limit {MAX_BLOCK_INPUT_DIM}")
        prev_out = self.weights[0].shape[1]
        for idx, (w, b) in enumerate(zip(self.weights, self.biases)):
            if w.ndim != 2 or b.ndim != 1 or w.shape[0] != b.shape[0] or w.shape[1] != prev_out:
                raise ValueError(f"Layer {idx} shape mismatch: W={w.shape}, b={b.shape}, expected in={prev_out}")
            prev_out = w.shape[0]
        if self.film_h_indices:
            h0 = self.weights[0].shape[0]
            k = len(self.film_h_indices)
            if self.film_w_gamma is None or self.film_w_gamma.shape != (h0, k):
                raise ValueError(f"film_w_gamma shape must be ({h0}, {k})")
            if self.film_w_beta is None or self.film_w_beta.shape != (h0, k):
                raise ValueError(f"film_w_beta shape must be ({h0}, {k})")

    @property
    def n_in(self) -> int:
        return int(self.weights[0].shape[1])

    @property
    def n_out(self) -> int:
        return int(self.weights[-1].shape[0])

    def n_params(self) -> int:
        total = sum(int(w.size + b.size) for w, b in zip(self.weights, self.biases))
        if self.film_w_gamma is not None:
            total += int(self.film_w_gamma.size)
        if self.film_w_beta is not None:
            total += int(self.film_w_beta.size)
        return total

    def forward(self, x: np.ndarray, h: np.ndarray | None = None) -> np.ndarray:
        """x: (..., n_in), h: (..., h_dim) or None -> (..., n_out)."""
        a = x @ self.weights[0].T + self.biases[0]
        if self.film_h_indices and h is not None and self.film_w_gamma is not None and self.film_w_beta is not None:
            h_sub = h[..., list(self.film_h_indices)]
            gamma = 1.0 + h_sub @ self.film_w_gamma.T
            beta = h_sub @ self.film_w_beta.T
            a = gamma * a + beta
        if len(self.weights) == 1:
            return a
        a = _apply_activation(a, self.activation)
        for idx in range(1, len(self.weights) - 1):
            a = _apply_activation(a @ self.weights[idx].T + self.biases[idx], self.activation)
        return a @ self.weights[-1].T + self.biases[-1]

    def flat_params(self) -> np.ndarray:
        parts = [w.ravel() for w in self.weights] + [b.ravel() for b in self.biases]
        if self.film_w_gamma is not None:
            parts.append(self.film_w_gamma.ravel())
        if self.film_w_beta is not None:
            parts.append(self.film_w_beta.ravel())
        return np.concatenate(parts).astype(np.float64, copy=False)

    def with_flat_params(self, vec: np.ndarray) -> "SparseMLPBlock":
        pos = 0
        ws = []
        for w in self.weights:
            sz = w.size
            ws.append(vec[pos : pos + sz].reshape(w.shape).copy())
            pos += sz
        bs = []
        for b in self.biases:
            sz = b.size
            bs.append(vec[pos : pos + sz].reshape(b.shape).copy())
            pos += sz
        fg = None
        fb = None
        if self.film_w_gamma is not None:
            sz = self.film_w_gamma.size
            fg = vec[pos : pos + sz].reshape(self.film_w_gamma.shape).copy()
            pos += sz
        if self.film_w_beta is not None:
            sz = self.film_w_beta.size
            fb = vec[pos : pos + sz].reshape(self.film_w_beta.shape).copy()
            pos += sz
        return SparseMLPBlock(
            weights=tuple(ws),
            biases=tuple(bs),
            activation=self.activation,
            film_h_indices=self.film_h_indices,
            film_w_gamma=fg,
            film_w_beta=fb,
        )


def make_random_mlp(
    rng: np.random.Generator,
    n_in: int,
    hidden_dims: Sequence[int],
    n_out: int,
    *,
    activation: str = "relu",
    film_h_indices: tuple[int, ...] = (),
    scale: float = 0.25,
    zero_bias: bool = False,
) -> SparseMLPBlock:
    dims = [n_in, *hidden_dims, n_out]
    ws: list[np.ndarray] = []
    bs: list[np.ndarray] = []
    for i in range(len(dims) - 1):
        fan_in = dims[i]
        fan_out = dims[i + 1]
        std = scale / math.sqrt(max(fan_in, 1))
        ws.append(rng.normal(0.0, std, size=(fan_out, fan_in)).astype(np.float64))
        bs.append(np.zeros(fan_out, dtype=np.float64) if zero_bias else rng.normal(0.0, 0.05 * scale, size=(fan_out,)).astype(np.float64))
    fg = None
    fb = None
    if film_h_indices:
        h0 = dims[1]
        k = len(film_h_indices)
        fg = rng.normal(0.0, 0.1 * scale, size=(h0, k)).astype(np.float64)
        fb = rng.normal(0.0, 0.1 * scale, size=(h0, k)).astype(np.float64)
    return SparseMLPBlock(
        weights=tuple(ws),
        biases=tuple(bs),
        activation=activation,
        film_h_indices=film_h_indices,
        film_w_gamma=fg,
        film_w_beta=fb,
    )


def make_zero_mlp(
    n_in: int,
    hidden_dims: Sequence[int],
    n_out: int,
    *,
    activation: str = "relu",
    film_h_indices: tuple[int, ...] = (),
) -> SparseMLPBlock:
    dims = [n_in, *hidden_dims, n_out]
    ws = tuple(np.zeros((dims[i + 1], dims[i]), dtype=np.float64) for i in range(len(dims) - 1))
    bs = tuple(np.zeros((dims[i + 1],), dtype=np.float64) for i in range(len(dims) - 1))
    fg = np.zeros((dims[1], len(film_h_indices)), dtype=np.float64) if film_h_indices else None
    fb = np.zeros((dims[1], len(film_h_indices)), dtype=np.float64) if film_h_indices else None
    return SparseMLPBlock(
        weights=ws,
        biases=bs,
        activation=activation,
        film_h_indices=film_h_indices,
        film_w_gamma=fg,
        film_w_beta=fb,
    )


# ---------------------------------------------------------------------------
# 4. 四种统一形态的块（病人块、病块、机制块、读数块）
# ---------------------------------------------------------------------------


@dataclass
class PatientBlock:
    """全系统唯一的病人块：输入 <= 8 维，稀疏写出 s0、宿主调制向量 h 及个人基础化验偏移。"""

    write_s0_slots: tuple[int, ...]
    h_dim: int
    s0_net: SparseMLPBlock
    h_net: SparseMLPBlock
    baseline_item_ids: tuple[str, ...] = ()
    baseline_net: SparseMLPBlock | None = None
    n_host_latents: int = 1  # 推理时去猜的个体差异格数（限 1–2 个，防网格爆炸）

    def __post_init__(self) -> None:
        if self.n_host_latents not in (1, 2):
            raise ValueError(f"n_host_latents must be 1 or 2, got {self.n_host_latents}")
        if self.s0_net.n_out != len(self.write_s0_slots):
            raise ValueError("s0_net.n_out must match len(write_s0_slots)")
        if self.h_net.n_out != self.h_dim:
            raise ValueError("h_net.n_out must match h_dim")
        if self.baseline_net is not None and self.baseline_net.n_out != len(self.baseline_item_ids):
            raise ValueError("baseline_net.n_out must match len(baseline_item_ids)")

    def n_params(self) -> int:
        return self.s0_net.n_params() + self.h_net.n_params() + (self.baseline_net.n_params() if self.baseline_net else 0)

    def evaluate(
        self,
        patient_features: np.ndarray,  # (G, n_in <= 8)
        state_dim: int,
    ) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
        """返回 (s0: (G, state_dim), h: (G, h_dim), baseline_z_shifts: dict[item_id -> (G,)])。"""
        g_len = patient_features.shape[0]
        s0 = np.zeros((g_len, state_dim), dtype=np.float64)
        if self.write_s0_slots:
            raw_s0 = self.s0_net.forward(patient_features)
            s0[:, list(self.write_s0_slots)] = np.clip(raw_s0, STATE_CLIP_MIN, STATE_CLIP_MAX)
        h = np.tanh(self.h_net.forward(patient_features))
        base_shifts: dict[str, np.ndarray] = {}
        if self.baseline_net is not None and self.baseline_item_ids:
            shifts = self.baseline_net.forward(patient_features)
            for idx, iid in enumerate(self.baseline_item_ids):
                base_shifts[iid] = shifts[:, idx]
        return s0, h, base_shifts


@dataclass
class FocalHead:
    """病块专属的局部输出头（影像、培养、特异抗原或局灶体征/化验）。"""

    item_id: str
    kind: str  # "binary" | "continuous"
    net: SparseMLPBlock  # 输入 4 维 [z0, z1, severity, tau_log] + FiLM(h); binary 输出 1 维, continuous 输出 2 维 (delta_z, p_logit)
    lag_h: float = 0.0
    half_life_h: float = 12.0

    def __post_init__(self) -> None:
        if self.kind not in ("binary", "continuous"):
            raise ValueError(f"Invalid FocalHead kind: {self.kind!r}")
        expected_out = 1 if self.kind == "binary" else 2
        if self.net.n_out != expected_out:
            raise ValueError(f"FocalHead {self.item_id}: expected n_out={expected_out}, got {self.net.n_out}")

    def n_params(self) -> int:
        return self.net.n_params()


@dataclass
class DiseaseBlock:
    """单病块：输入 <= 8 维，输出 2 维病灶内态 z_k 更新、稀疏状态线推力 Δu_k 及局部专属输出头。"""

    disease_id: str
    parent_group: str
    name_ja: str
    name_en: str
    read_global_slots: tuple[int, ...]     # 从状态线读回的 0–2 格全身状态
    write_drive_slots: tuple[int, ...]     # 往状态线施力的 1–8 格稀疏索引
    core_net: SparseMLPBlock               # 输入 [z0, z1, severity, tau_log, a_etio_0, a_etio_1, s_glob...] <= 8 维
    tau_z_h: tuple[float, float] = (12.0, 48.0)
    etio_treatment_channels: tuple[int, int] = (0, 1)
    focal_heads: dict[str, FocalHead] = field(default_factory=dict)
    differentials: tuple[str, ...] = ()    # 仅给人和填数上下文看的鉴别对象病卡 id 列表，不进前向/倒推、不计参数量
    # 第五步起：这张卡自己声明的倒推起病时刻网格（小时，相对第一个所见，<= 0）；None = 用 infer_v7 的默认网格。
    onset_grid_h: tuple[float, ...] | None = None

    def __post_init__(self) -> None:
        if len(self.read_global_slots) > 2:
            raise ValueError(f"{self.disease_id}: read_global_slots must be <= 2, got {len(self.read_global_slots)}")
        expected_in = 6 + len(self.read_global_slots)
        if self.core_net.n_in != expected_in:
            raise ValueError(
                f"{self.disease_id}: core_net.n_in={self.core_net.n_in} != expected {expected_in} (6 + {len(self.read_global_slots)})"
            )
        expected_out = 2 + len(self.write_drive_slots)
        if self.core_net.n_out != expected_out:
            raise ValueError(
                f"{self.disease_id}: core_net.n_out={self.core_net.n_out} != expected {expected_out} (2 + {len(self.write_drive_slots)})"
            )
        if self.onset_grid_h is not None:
            if len(self.onset_grid_h) == 0:
                raise ValueError(f"{self.disease_id}: onset_grid_h must be non-empty when given")
            for v in self.onset_grid_h:
                if not math.isfinite(v) or v > 0.0 or v < ONSET_GRID_MIN_H:
                    raise ValueError(
                        f"{self.disease_id}: onset_grid_h values must be finite and in [{ONSET_GRID_MIN_H}, 0], got {self.onset_grid_h}"
                    )

    def n_params(self) -> int:
        return self.core_net.n_params() + sum(fh.n_params() for fh in self.focal_heads.values())


@dataclass
class MechanismSubblock:
    """机制块的一个邻近并行子块：总输入严格 <= 8 维，只写状态线上的一段 write_slots。"""

    subblock_id: str
    read_slots: tuple[int, ...]
    read_lags_h: tuple[float, ...]
    drive_slots: tuple[int, ...]
    phys_treatment_channels: tuple[int, ...]
    write_slots: tuple[int, ...]
    net: SparseMLPBlock
    is_feedback: bool = False

    def __post_init__(self) -> None:
        if len(self.read_slots) != len(self.read_lags_h):
            raise ValueError(f"{self.subblock_id}: read_slots and read_lags_h length mismatch")
        total_in = len(self.read_slots) + len(self.drive_slots) + len(self.phys_treatment_channels)
        if total_in > MAX_BLOCK_INPUT_DIM:
            raise ValueError(f"{self.subblock_id}: total input dim {total_in} > {MAX_BLOCK_INPUT_DIM}")
        if self.net.n_in != total_in:
            raise ValueError(f"{self.subblock_id}: net.n_in={self.net.n_in} != total_in={total_in}")
        if self.net.n_out != len(self.write_slots):
            raise ValueError(f"{self.subblock_id}: net.n_out={self.net.n_out} != len(write_slots)={len(self.write_slots)}")

    def n_params(self) -> int:
        return self.net.n_params()


@dataclass
class MechanismBlock:
    """全系统唯一的机制块（由多个邻近并行子块组成；加格时追加子块、不改旧子块）。"""

    subblocks: tuple[MechanismSubblock, ...]

    def n_params(self) -> int:
        return sum(sb.n_params() for sb in self.subblocks)

    def active_subblocks(self, enable_feedback: bool = True) -> tuple[MechanismSubblock, ...]:
        if enable_feedback:
            return self.subblocks
        return tuple(sb for sb in self.subblocks if not sb.is_feedback)


@dataclass
class ReadoutHead:
    """全系统读数块中单个词表项的轻量稀疏读数头。"""

    item_id: str
    kind: str                                    # "continuous" | "binary"
    read_slots: tuple[int, ...]                  # 读状态线的稀疏索引
    read_lags_h: tuple[float, ...]               # 各读格的延迟小时数
    readout_treatment_channels: tuple[int, ...]  # 读数类治疗通道（如托珠单抗/退热药/激素/ERCP脉冲）
    net: SparseMLPBlock                          # continuous 输出 2 维 (delta_z, p_logit); binary 输出 1 维 (p_logit)
    half_life_h: float = 24.0
    lag_h: float = 0.0

    def __post_init__(self) -> None:
        if len(self.read_slots) != len(self.read_lags_h):
            raise ValueError(f"ReadoutHead {self.item_id}: read_slots and read_lags_h mismatch")
        total_in = len(self.read_slots) + len(self.readout_treatment_channels)
        if total_in > MAX_BLOCK_INPUT_DIM:
            raise ValueError(f"ReadoutHead {self.item_id}: total input dim {total_in} > {MAX_BLOCK_INPUT_DIM}")
        if self.net.n_in != total_in:
            raise ValueError(f"ReadoutHead {self.item_id}: net.n_in={self.net.n_in} != {total_in}")
        expected_out = 2 if self.kind == "continuous" else 1
        if self.net.n_out != expected_out:
            raise ValueError(f"ReadoutHead {self.item_id}: expected n_out={expected_out}, got {self.net.n_out}")

    def n_params(self) -> int:
        return self.net.n_params()


@dataclass
class ReadoutBlock:
    """全系统唯一的读数块：覆盖请求项的期望轨迹 μ(t) 与出现概率 p(t)。"""

    heads: dict[str, ReadoutHead]

    def n_params(self) -> int:
        return sum(h.n_params() for h in self.heads.values())


# ---------------------------------------------------------------------------
# 5. 随机 / 空系统构造工厂（供第二段测速、自检与容量诊断用，不含任何临床数）
# ---------------------------------------------------------------------------


@dataclass
class V7System:
    manual: StateManual
    patient_block: PatientBlock
    mechanism_block: MechanismBlock
    readout_block: ReadoutBlock
    disease_blocks: dict[str, DiseaseBlock]


def build_synthetic_manual(state_dim: int, dt_h: float = DEFAULT_DT_H, max_lag_h: float = DEFAULT_MAX_LAG_H) -> StateManual:
    """构造参数化 D 格状态线手册（无临床含义，纯编号占位）。"""
    taus = (4.0, 8.0, 12.0, 18.0, 24.0, 36.0, 48.0, 72.0)
    slots = tuple(
        SlotSpec(
            slot_id=i,
            hint=f"latent_slot_{i:04d}",
            added_on="2026-12-13",
            default_tau_h=taus[i % len(taus)],
        )
        for i in range(state_dim)
    )
    return StateManual(slots=slots, dt_h=dt_h, max_lag_h=max_lag_h, h_dim=DEFAULT_H_DIM)


def build_random_system(
    vocab: Vocab,
    *,
    state_dim: int = 24,
    n_diseases: int = 10,
    seed: int = 20261213,
    readout_items: Sequence[str] | None = None,
    subblock_write_width: int = 6,
    enable_focal_heads_per_disease: int = 2,
    zero_init: bool = False,
) -> V7System:
    """按 SPEC 形状（每块输入 <= 8 维、150–250 参数、稀疏读写、邻近机制子块）构造随机/空 V7 系统。"""
    rng = np.random.default_rng(seed)
    manual = build_synthetic_manual(state_dim)
    h_dim = manual.h_dim

    # 1. 病人块：输入 7 维（年龄、性别、4 个慢病位 + 1 个个体差异隐格 z_host），稀疏写前 min(6, D) 格
    s0_slots = tuple(range(min(6, state_dim)))
    maker = (lambda ni, hd, no, **kw: make_zero_mlp(ni, hd, no, activation=kw.get("activation", "relu"), film_h_indices=kw.get("film_h_indices", ()))) if zero_init else (
        lambda ni, hd, no, **kw: make_random_mlp(rng, ni, hd, no, **kw)
    )
    pat_block = PatientBlock(
        write_s0_slots=s0_slots,
        h_dim=h_dim,
        s0_net=maker(7, (10,), len(s0_slots), activation="relu", scale=0.15, zero_bias=True),
        h_net=maker(7, (10,), h_dim, activation="tanh", scale=0.15, zero_bias=True),
        baseline_item_ids=(),
        baseline_net=None,
        n_host_latents=1,
    )

    # 2. 机制块：按邻近分段拆成 ceil(D / subblock_write_width) 个并行子块，每子块输入严格 <= 8 维
    subblocks: list[MechanismSubblock] = []
    block_idx = 0
    for start in range(0, state_dim, subblock_write_width):
        end = min(start + subblock_write_width, state_dim)
        write_slots = tuple(range(start, end))
        # 每子块读本段前 3 格（其中 1 格带延迟）+ 3 格外部推力 + 2 格生理治疗通道 = 8 维 <= 8
        n_r = min(3, len(write_slots))
        read_slots = tuple(write_slots[:n_r])
        read_lags = tuple(0.0 if j < n_r - 1 else 6.0 for j in range(n_r))
        drive_slots = tuple(write_slots[: min(3, len(write_slots))])
        phys_ch = (block_idx % 2, (block_idx + 1) % 2) if (len(read_slots) + len(drive_slots) <= 6) else ()
        total_in = len(read_slots) + len(drive_slots) + len(phys_ch)
        h_idx = (block_idx % h_dim, (block_idx + 1) % h_dim)
        # 隐藏层宽度 12 -> 参数量 ≈ 8*12 + 12 + 12*6 + 6 + 2*(12*2) = 234（落在 SPEC 150–250 区间）
        sb_net = maker(total_in, (12,), len(write_slots), activation="relu", film_h_indices=h_idx, scale=0.22)
        subblocks.append(
            MechanismSubblock(
                subblock_id=f"mech_sub_{block_idx:03d}",
                read_slots=read_slots,
                read_lags_h=read_lags,
                drive_slots=drive_slots,
                phys_treatment_channels=phys_ch,
                write_slots=write_slots,
                net=sb_net,
                is_feedback=False,
            )
        )
        block_idx += 1
    mech_block = MechanismBlock(subblocks=tuple(subblocks))

    # 3. 读数块：覆盖指定项（默认 27 项共享浴缸 + 10 项代表性局灶/二值项）
    if readout_items is None:
        default_extra = [
            iid for iid in ("serum_sodium", "serum_fibrinogen", "d_dimer", "arterial_ph", "glasgow_coma_scale",
                            "fever_history", "cough", "dyspnea", "pulmonary_consolidation", "biliary_duct_dilation")
            if iid in vocab.items
        ]
        chosen_items = list(BATHTUB_SPECS.keys()) + default_extra
    else:
        chosen_items = [iid for iid in readout_items if iid in vocab.items]

    heads: dict[str, ReadoutHead] = {}
    for idx, iid in enumerate(chosen_items):
        v_item = vocab.items[iid]
        # 每读数头读 3–4 格状态 + 1 格读数类治疗通道 = 4–5 维 <= 8
        n_read = min(4, state_dim)
        base_slot = (idx * 2) % state_dim
        r_slots = tuple((base_slot + j) % state_dim for j in range(n_read))
        r_lags = tuple(0.0 for _ in r_slots)
        r_tx = (idx % 2,)
        hl, lag = get_v7_item_kinetics(v_item) if v_item.kind == "continuous" else (12.0, 0.0)
        n_out = 2 if v_item.kind == "continuous" else 1
        h_idx = (idx % h_dim, (idx + 3) % h_dim)
        head_net = maker(n_read + len(r_tx), (6,), n_out, activation="relu", film_h_indices=h_idx, scale=0.25)
        heads[iid] = ReadoutHead(
            item_id=iid,
            kind=v_item.kind,
            read_slots=r_slots,
            read_lags_h=r_lags,
            readout_treatment_channels=r_tx,
            net=head_net,
            half_life_h=hl,
            lag_h=lag,
        )
    readout_block = ReadoutBlock(heads=heads)

    # 4. 病块：每病 1 个，输入严格 8 维（2 维 z + sev + tau + 2 维病因治疗 + 2 格全身读回），写 4 格稀疏推力
    binary_pool = [iid for iid, it in vocab.items.items() if it.kind == "binary"]
    diseases: dict[str, DiseaseBlock] = {}
    for d_i in range(n_diseases):
        did = f"syn_disease_{d_i:05d}"
        pg = f"syn_group_{d_i % max(1, min(20, n_diseases)):03d}"
        n_glob = min(2, state_dim)
        g_slots = tuple((d_i * 3 + j) % state_dim for j in range(n_glob))
        n_write = min(4, state_dim)
        w_slots = tuple((d_i * 5 + j) % state_dim for j in range(n_write))
        h_idx = (d_i % h_dim, (d_i + 2) % h_dim)
        # 隐藏层 12 -> 8*12 + 12 + 12*6 + 6 + 2*(12*2) = 234 参数（落在 SPEC 150–250 区间）
        c_net = maker(6 + n_glob, (12,), 2 + n_write, activation="relu", film_h_indices=h_idx, scale=0.25)

        fheads: dict[str, FocalHead] = {}
        for f_j in range(min(enable_focal_heads_per_disease, len(binary_pool))):
            fiid = binary_pool[(d_i * 7 + f_j) % len(binary_pool)]
            fheads[fiid] = FocalHead(
                item_id=fiid,
                kind="binary",
                net=maker(4, (4,), 1, activation="relu", scale=0.25),
                lag_h=2.0 * f_j,
                half_life_h=12.0,
            )

        diseases[did] = DiseaseBlock(
            disease_id=did,
            parent_group=pg,
            name_ja=f"合成テスト疾患{d_i:05d}",
            name_en=f"Synthetic test disease {d_i:05d}",
            read_global_slots=g_slots,
            write_drive_slots=w_slots,
            core_net=c_net,
            tau_z_h=(12.0, 48.0),
            etio_treatment_channels=(0, 1),
            focal_heads=fheads,
        )

    return V7System(
        manual=manual,
        patient_block=pat_block,
        mechanism_block=mech_block,
        readout_block=readout_block,
        disease_blocks=diseases,
    )
