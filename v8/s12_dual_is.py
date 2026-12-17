"""写法约定 12.2 第 4 条 (lines 976-987), 12.2 第 5 条场景 D (line 991), 12.4 第 4 条 (lines 1034-1039) & 12.4 第 5 条 LOO 款
(lines 1048-1049): dual-disease 4D fixed-budget deterministic Halton quasi-Monte Carlo defensive importance quadrature
for E(d1, d2) and ESS.

Importance particles are 4D summation nodes in standardized coordinates x~ = (u~_1, xi~_1, u~_2, xi~_2) truncated to
u~_i <= u~_max,d_i with exact normalization:
- Defensive mixture proposal q_MIS (lines 977-984): q_prior (truncated standard normal on u~_i, standard normal or
  standard Student-t on xi~_i) mixed with q_local (4D independent truncated normal: Path A scales raw moments by
  ``dual_prop_scale`` and floors at ``dual_prop_min_sd``; Path B centers at given 4D block optimum with SD
  ``dual_path_b_prop_sd``; symmetrized 1/2 [q_raw(x1, x2) + q_raw(x2, x1)] when d1 == d2).
- Deterministic 1-based 4D Halton sequence in prime bases [2, 3, 5, 7] mapped via exact componentwise inverse CDFs
  (line 983), zero random numbers and zero seeds.
- Shared active-axis selection once on the Batch 1 valid particle maximizing W_raw^0 = exp(ln pi~_0 - ln q_MIS) (ties
  by generation order; non-finite observation gradient/curvature marks ``trial_invalid`` and advances to the next
  candidate, all candidates failing -> ``failed_physical_boundary``, line 951; reused in Batch 2 if triggered), 0-step
  linear estimate ln pi~_lin, upgrade set R covering ``ax_refine_mass_cover`` clamped to [1, ``ax_refine_max_nodes``],
  nonlinear offset delta_bar over R_ok, and log-space evidence / ESS reduction (lines 985-986).
- Optional single adaptive batch of N particles from q_adapt up to hard cap 2N (line 987), and LOO mode reusing the
  full-observation 2-component q_MIS without consulting E_max (12.4 第 5 条 lines 1048-1049).

This module runs no ODEs and does not call ``s12_axis`` directly; base evaluation, active-axis selection, linear
estimation, and nonlinear axis upgrades are supplied by the caller via ``DualCallbacks``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence

import numpy as np
from scipy import special, stats

from . import model_config

HALTON_PRIMES: tuple[int, int, int, int] = (2, 3, 5, 7)
LOG_SQRT_2PI: float = 0.5 * math.log(2.0 * math.pi)

STATUS_OK = "ok"
TRIAL_INVALID = "trial_invalid"
FAILED_PHYSICAL_BOUNDARY = "failed_physical_boundary"

SLOPES_NONFINITE = "SLOPES_NONFINITE"
PI0_NONFINITE = "PI0_NONFINITE"
LINEAR_ESTIMATE_NONFINITE = "LINEAR_ESTIMATE_NONFINITE"
NL_MARGINAL_NONFINITE = "NL_MARGINAL_NONFINITE"

STOP_Q_REM_TOL = "q_rem_tol"
STOP_NOT_IMPROVED = "not_improved"
STOP_MAX_STEPS = "max_steps"
STOP_NO_ACTIVE_AXES = "no_active_axes"
_VALID_STOP_REASONS: frozenset[str] = frozenset({
    STOP_Q_REM_TOL,
    STOP_NOT_IMPROVED,
    STOP_MAX_STEPS,
    STOP_NO_ACTIVE_AXES,
})

SOURCE_PATH_A = "path_a"
SOURCE_PATH_B = "path_b"
SOURCE_ADAPT = "adapt"

STRATUM_PRIOR = "prior"
STRATUM_LOCAL = "local"
STRATUM_LOCAL_RAW = "local_raw"
STRATUM_LOCAL_SWAP = "local_swap"
STRATUM_ADAPT = "adapt"
STRATUM_ADAPT_RAW = "adapt_raw"
STRATUM_ADAPT_SWAP = "adapt_swap"


# ----------------------------------------------------------- json helpers ---

def _json_num(v: float | None) -> float | None:
    if v is None:
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def _json_array(a: np.ndarray) -> list[Any]:
    arr = np.asarray(a)
    if arr.dtype == bool:
        return arr.tolist()
    if arr.ndim == 0:
        return [_json_num(float(arr))]
    if arr.ndim == 1:
        return [_json_num(float(x)) for x in arr.tolist()]
    return [_json_array(sub) for sub in arr]


def _json_obj(obj: Any) -> Any:
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        return _json_num(obj)
    if hasattr(obj, "to_dict") and callable(obj.to_dict):
        return obj.to_dict()
    if isinstance(obj, np.ndarray):
        return _json_array(obj)
    if isinstance(obj, Mapping):
        return {str(k): _json_obj(val) for k, val in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_obj(item) for item in obj]
    return str(obj)


def _infer_d_ax(active_axes: Any) -> int:
    if active_axes is None:
        return 0
    if hasattr(active_axes, "d_ax"):
        return int(active_axes.d_ax)
    if isinstance(active_axes, Sequence) and not isinstance(active_axes, (str, bytes)):
        return len(active_axes)
    return 0


# ---------------------------------------------- config reading (0.1 strict) ---

@dataclass(frozen=True)
class _DualConfig:
    dual_is_samples: int
    dual_prop_prior_mix: float
    dual_prop_scale: float
    dual_prop_min_sd: float
    dual_path_b_prop_sd: float
    ax_refine_mass_cover: float
    ax_refine_max_nodes: int
    dual_is_min_ess: float
    dual_is_adapt_gap_nats: float


def _pos_real(section: Mapping[str, Any], key: str) -> float:
    v = section[key]
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) and float(v) > 0.0):
        raise ValueError(f"{key} 须为有限正实数（> 0），读到 {v!r}")
    return float(v)


def _open_unit_real(section: Mapping[str, Any], key: str) -> float:
    v = section[key]
    if not (
        isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
        and 0.0 < float(v) < 1.0
    ):
        raise ValueError(f"{key} 须满足 0 < p < 1.0，读到 {v!r}")
    return float(v)


def _unit_hi_real(section: Mapping[str, Any], key: str) -> float:
    v = section[key]
    if not (
        isinstance(v, (int, float))
        and not isinstance(v, bool)
        and math.isfinite(float(v))
        and 0.0 < float(v) <= 1.0
    ):
        raise ValueError(f"{key} 须满足 0 < p <= 1.0，读到 {v!r}")
    return float(v)


def _pos_int(section: Mapping[str, Any], key: str) -> int:
    v = section[key]
    if not (isinstance(v, int) and not isinstance(v, bool) and v >= 1):
        raise ValueError(f"{key} 须为正整数（int >= 1），读到 {v!r}")
    return int(v)


def _read_dual_config(config: model_config.Config) -> _DualConfig:
    """约定 0.1 lines 35-38: read every required inference_config key without defaults."""
    inf = config.inference
    return _DualConfig(
        dual_is_samples=_pos_int(inf, "dual_is_samples"),
        dual_prop_prior_mix=_open_unit_real(inf, "dual_prop_prior_mix"),
        dual_prop_scale=_pos_real(inf, "dual_prop_scale"),
        dual_prop_min_sd=_pos_real(inf, "dual_prop_min_sd"),
        dual_path_b_prop_sd=_pos_real(inf, "dual_path_b_prop_sd"),
        ax_refine_mass_cover=_unit_hi_real(inf, "ax_refine_mass_cover"),
        ax_refine_max_nodes=_pos_int(inf, "ax_refine_max_nodes"),
        dual_is_min_ess=_pos_real(inf, "dual_is_min_ess"),
        dual_is_adapt_gap_nats=_pos_real(inf, "dual_is_adapt_gap_nats"),
    )


# ----------------------------------------- Halton & 1D truncated normal ---

def radical_inverse(index: int, base: int) -> float:
    """1-based radical inverse phi_base(index) as one exact integer numerator / denominator division (line 983)."""
    if not (isinstance(index, int) and not isinstance(index, bool) and index >= 1):
        raise ValueError(f"Halton 序号须为 >= 1 的正整数，读到 {index!r}")
    if not (isinstance(base, int) and not isinstance(base, bool) and base >= 2):
        raise ValueError(f"Halton 基须为 >= 2 的整数，读到 {base!r}")
    num = 0
    denom = 1
    k = index
    while k > 0:
        k, rem = divmod(k, base)
        num = num * base + rem
        denom *= base
    return float(num / denom)


def halton_4d(n: int) -> np.ndarray:
    """12.2 第 4 条 line 983: 1-based 4D deterministic Halton sequence j = 1, ..., n in prime bases [2, 3, 5, 7]."""
    if not (isinstance(n, int) and not isinstance(n, bool) and n >= 0):
        raise ValueError(f"Halton 点数须为非负整数，读到 {n!r}")
    if n == 0:
        return np.zeros((0, 4), dtype=float)
    out = np.empty((n, 4), dtype=float)
    for row_idx, j in enumerate(range(1, n + 1)):
        for col_idx, p in enumerate(HALTON_PRIMES):
            out[row_idx, col_idx] = radical_inverse(j, p)
    return out


def _check_tn_params(mu: float, sigma: float, u_max: float) -> tuple[float, float, float]:
    mu_f = float(mu)
    sd_f = float(sigma)
    um_f = float(u_max)
    if not math.isfinite(mu_f):
        raise ValueError(f"截断正态均值须有限，读到 {mu!r}")
    if not (math.isfinite(sd_f) and sd_f > 0.0):
        raise ValueError(f"截断正态标准差须为有限正实数，读到 {sigma!r}")
    if not math.isfinite(um_f):
        raise ValueError(f"截断上界 u_max 须为有限实数，读到 {u_max!r}")
    return mu_f, sd_f, um_f


def _norm_logpdf(x: float, mu: float, sigma: float) -> float:
    xf = float(x)
    if math.isnan(xf):
        raise ValueError("正态密度自变量为 NaN")
    if not math.isfinite(xf):
        return -math.inf
    z = (xf - mu) / sigma
    return float(-LOG_SQRT_2PI - math.log(sigma) - 0.5 * z * z)


def trunc_norm_logpdf(x: float, mu: float, sigma: float, u_max: float) -> float:
    """Log-density of N(mu, sigma^2) right-truncated to (-inf, u_max] and normalized by Phi((u_max - mu)/sigma)."""
    mu_f, sd_f, um_f = _check_tn_params(mu, sigma, u_max)
    xf = float(x)
    if math.isnan(xf):
        raise ValueError("截断正态自变量为 NaN")
    if xf > um_f or not math.isfinite(xf):
        return -math.inf
    z_x = (xf - mu_f) / sd_f
    z_b = (um_f - mu_f) / sd_f
    return float(-LOG_SQRT_2PI - math.log(sd_f) - 0.5 * z_x * z_x - float(special.log_ndtr(z_b)))


def trunc_norm_cdf(x: float, mu: float, sigma: float, u_max: float) -> float:
    """Exact CDF of N(mu, sigma^2) right-truncated to (-inf, u_max]."""
    mu_f, sd_f, um_f = _check_tn_params(mu, sigma, u_max)
    xf = float(x)
    if math.isnan(xf):
        raise ValueError("截断正态自变量为 NaN")
    if xf >= um_f:
        return 1.0
    if xf == -math.inf:
        return 0.0
    z_x = (xf - mu_f) / sd_f
    z_b = (um_f - mu_f) / sd_f
    return float(math.exp(float(special.log_ndtr(z_x)) - float(special.log_ndtr(z_b))))


def trunc_norm_ppf(q: float | np.ndarray, mu: float, sigma: float, u_max: float) -> float | np.ndarray:
    """Exact inverse CDF of N(mu, sigma^2) right-truncated to (-inf, u_max] via scipy.special.ndtri_exp."""
    mu_f, sd_f, um_f = _check_tn_params(mu, sigma, u_max)
    z_b = (um_f - mu_f) / sd_f
    log_fb = float(special.log_ndtr(z_b))
    if isinstance(q, np.ndarray):
        q_arr = np.asarray(q, dtype=float)
        if np.any(~np.isfinite(q_arr) | (q_arr <= 0.0) | (q_arr >= 1.0)):
            raise ValueError("逆 CDF 分位点须严格在 (0, 1) 内")
        return mu_f + sd_f * special.ndtri_exp(np.log(q_arr) + log_fb)
    qf = float(q)
    if not (math.isfinite(qf) and 0.0 < qf < 1.0):
        raise ValueError(f"逆 CDF 分位点须严格在 (0, 1) 内，读到 {q!r}")
    return float(mu_f + sd_f * float(special.ndtri_exp(math.log(qf) + log_fb)))


def prior_sample_count(n_samples: int, prior_mix: float) -> int:
    """12.2 第 4 条 line 983: N_prior = max(1, round(dual_prop_prior_mix * N))."""
    if not (isinstance(n_samples, int) and not isinstance(n_samples, bool) and n_samples >= 1):
        raise ValueError(f"dual_is_samples 须为正整数，读到 {n_samples!r}")
    pm = float(prior_mix)
    if not (math.isfinite(pm) and 0.0 < pm < 1.0):
        raise ValueError(f"dual_prop_prior_mix 须满足 0 < p < 1.0，读到 {prior_mix!r}")
    return max(1, int(round(pm * n_samples)))


def _as_4tuple(vals: Sequence[float], label: str, *, allow_zero: bool = True, require_nonneg: bool = False
               ) -> tuple[float, float, float, float]:
    seq = tuple(vals)
    if len(seq) != 4:
        raise ValueError(f"{label} 长度须为 4，读到 {len(seq)}")
    out: list[float] = []
    for k, v in enumerate(seq):
        if isinstance(v, bool) or not isinstance(v, (int, float, np.number)):
            raise ValueError(f"{label}[{k}] 须为实数，读到 {v!r}")
        fv = float(v)
        if not math.isfinite(fv):
            raise ValueError(f"{label}[{k}] 须为有限实数，读到 {v!r}")
        if require_nonneg and (fv < 0.0 if allow_zero else fv <= 0.0):
            op = ">= 0" if allow_zero else "> 0"
            raise ValueError(f"{label}[{k}] 须 {op}，读到 {v!r}")
        out.append(fv)
    return (out[0], out[1], out[2], out[3])


def _mixture_logpdf(weights_and_logs: Sequence[tuple[float, float]]) -> float:
    """Compute ln(sum_{w_k > 0} w_k * exp(ell_k)) factoring out max(ell_k) first so equal ell_k stay bit-exact."""
    active = [(float(w), float(ell)) for w, ell in weights_and_logs if float(w) > 0.0]
    if not active:
        return -math.inf
    finite_ells = [ell for _, ell in active if ell > -math.inf]
    if not finite_ells:
        return -math.inf
    top = max(finite_ells)
    acc = 0.0
    for w, ell in active:
        if ell > -math.inf:
            acc += w * math.exp(ell - top)
    return float(top + math.log(acc)) if acc > 0.0 else -math.inf


# ------------------------------------------------ proposal specifications ---

@dataclass(frozen=True)
class DiseasePriorSpec:
    """Standardized prior specification of one disease instance (12.2 第 1 条 lines 939-940, 第 4 条 line 978)."""
    disease_id: str
    u_max: float
    intensity_family: str
    intensity_df: float | None = None

    def __post_init__(self) -> None:
        if not (isinstance(self.disease_id, str) and self.disease_id):
            raise ValueError(f"disease_id 须为非空字符串，读到 {self.disease_id!r}")
        if isinstance(self.u_max, bool) or not math.isfinite(float(self.u_max)):
            raise ValueError(f"{self.disease_id}: u_max 须为有限实数，读到 {self.u_max!r}")
        object.__setattr__(self, "u_max", float(self.u_max))
        if self.intensity_family == "normal":
            if self.intensity_df is not None:
                raise ValueError(f"{self.disease_id}: normal 强度不收 intensity_df，读到 {self.intensity_df!r}")
        elif self.intensity_family == "student_t":
            if (
                self.intensity_df is None
                or isinstance(self.intensity_df, bool)
                or not (math.isfinite(float(self.intensity_df)) and float(self.intensity_df) > 0.0)
            ):
                raise ValueError(f"{self.disease_id}: student_t 强度的 df 须为有限正实数，读到 {self.intensity_df!r}")
            object.__setattr__(self, "intensity_df", float(self.intensity_df))
        else:
            raise ValueError(f"{self.disease_id}: 未知强度分布 {self.intensity_family!r}")

    @classmethod
    def from_disease(cls, d: Any, u_max: float) -> DiseasePriorSpec:
        fam = str(d.intensity.family)
        df = float(d.intensity.df) if fam == "student_t" else None
        return cls(disease_id=str(d.disease_id), u_max=float(u_max), intensity_family=fam, intensity_df=df)

    def logpdf_u(self, u_tilde: float) -> float:
        return trunc_norm_logpdf(u_tilde, 0.0, 1.0, self.u_max)

    def logpdf_xi(self, xi_tilde: float) -> float:
        xt = float(xi_tilde)
        if math.isnan(xt):
            raise ValueError("xi_tilde 为 NaN")
        if not math.isfinite(xt):
            return -math.inf
        if self.intensity_family == "normal":
            return _norm_logpdf(xt, 0.0, 1.0)
        assert self.intensity_df is not None
        return float(stats.t.logpdf(xt, df=self.intensity_df))

    def ppf_u(self, q: np.ndarray) -> np.ndarray:
        res = trunc_norm_ppf(q, 0.0, 1.0, self.u_max)
        assert isinstance(res, np.ndarray)
        return res

    def ppf_xi(self, q: np.ndarray) -> np.ndarray:
        q_arr = np.asarray(q, dtype=float)
        if np.any(~np.isfinite(q_arr) | (q_arr <= 0.0) | (q_arr >= 1.0)):
            raise ValueError("逆 CDF 分位点须严格在 (0, 1) 内")
        if self.intensity_family == "normal":
            return np.asarray(special.ndtri(q_arr), dtype=float)
        assert self.intensity_df is not None
        return np.asarray(stats.t.ppf(q_arr, df=self.intensity_df), dtype=float)

    def to_dict(self) -> dict[str, Any]:
        return {
            "disease_id": self.disease_id,
            "u_max": _json_num(self.u_max),
            "intensity_family": self.intensity_family,
            "intensity_df": _json_num(self.intensity_df),
        }


@dataclass(frozen=True)
class PathALocalSpec:
    """12.2 第 4 条 line 980: caller-supplied 4D moments (mean, raw_sd) for Path A before scale and min_sd floor."""
    mean: tuple[float, float, float, float]
    raw_sd: tuple[float, float, float, float]

    def __init__(self, mean: Sequence[float], raw_sd: Sequence[float]) -> None:
        object.__setattr__(self, "mean", _as_4tuple(mean, "PathALocalSpec.mean"))
        object.__setattr__(
            self,
            "raw_sd",
            _as_4tuple(raw_sd, "PathALocalSpec.raw_sd", allow_zero=True, require_nonneg=True),
        )


@dataclass(frozen=True)
class PathBLocalSpec:
    """12.2 第 4 条 line 981: caller-supplied 4D block-optimum center for Path B."""
    center: tuple[float, float, float, float]

    def __init__(self, center: Sequence[float]) -> None:
        object.__setattr__(self, "center", _as_4tuple(center, "PathBLocalSpec.center"))


@dataclass(frozen=True)
class PriorProposal:
    """12.2 第 4 条 line 978: 4D standardized prior component q_prior(x~) truncated to u~_i <= u~_max,d_i."""
    d1: DiseasePriorSpec
    d2: DiseasePriorSpec

    def logpdf(self, x: Sequence[float] | np.ndarray) -> float:
        seq = tuple(float(v) for v in x)
        if len(seq) != 4 or any(math.isnan(v) for v in seq):
            raise ValueError(f"x_tilde 须为长度为 4 的非 NaN 实数序列，读到 {x!r}")
        u1, xi1, u2, xi2 = seq
        lp_u1 = self.d1.logpdf_u(u1)
        if lp_u1 == -math.inf:
            return -math.inf
        lp_u2 = self.d2.logpdf_u(u2)
        if lp_u2 == -math.inf:
            return -math.inf
        lp_xi1 = self.d1.logpdf_xi(xi1)
        lp_xi2 = self.d2.logpdf_xi(xi2)
        if lp_xi1 == -math.inf or lp_xi2 == -math.inf:
            return -math.inf
        return float((lp_u1 + lp_xi1) + (lp_u2 + lp_xi2))

    def sample_halton(self, n: int) -> np.ndarray:
        h = halton_4d(n)
        if n == 0:
            return h
        out = np.empty((n, 4), dtype=float)
        out[:, 0] = self.d1.ppf_u(h[:, 0])
        out[:, 1] = self.d1.ppf_xi(h[:, 1])
        out[:, 2] = self.d2.ppf_u(h[:, 2])
        out[:, 3] = self.d2.ppf_xi(h[:, 3])
        return out

    def to_dict(self) -> dict[str, Any]:
        return {"d1": self.d1.to_dict(), "d2": self.d2.to_dict()}


@dataclass(frozen=True)
class LocalProposal:
    """12.2 第 4 条 lines 979-982 & 987: 4D independent truncated-normal proposal (optionally symmetrized for d1 == d2)."""
    source: str
    mean: tuple[float, float, float, float]
    sd: tuple[float, float, float, float]
    u_max: tuple[float, float]
    symmetrized: bool

    def __post_init__(self) -> None:
        m = _as_4tuple(self.mean, "LocalProposal.mean")
        s = _as_4tuple(self.sd, "LocalProposal.sd", allow_zero=False, require_nonneg=True)
        if len(self.u_max) != 2 or not (math.isfinite(float(self.u_max[0])) and math.isfinite(float(self.u_max[1]))):
            raise ValueError(f"u_max 须为两个有限实数，读到 {self.u_max!r}")
        um = (float(self.u_max[0]), float(self.u_max[1]))
        if self.symmetrized and um[0] != um[1]:
            raise ValueError(f"同病对称化要求两实例 u_max 一致，读到 {um!r}")
        object.__setattr__(self, "mean", m)
        object.__setattr__(self, "sd", s)
        object.__setattr__(self, "u_max", um)

    def raw_logpdf(self, x: Sequence[float] | np.ndarray) -> float:
        seq = tuple(float(v) for v in x)
        if len(seq) != 4 or any(math.isnan(v) for v in seq):
            raise ValueError(f"x_tilde 须为长度为 4 的非 NaN 实数序列，读到 {x!r}")
        u1, xi1, u2, xi2 = seq
        lp0 = trunc_norm_logpdf(u1, self.mean[0], self.sd[0], self.u_max[0])
        if lp0 == -math.inf:
            return -math.inf
        lp2 = trunc_norm_logpdf(u2, self.mean[2], self.sd[2], self.u_max[1])
        if lp2 == -math.inf:
            return -math.inf
        lp1 = _norm_logpdf(xi1, self.mean[1], self.sd[1])
        lp3 = _norm_logpdf(xi2, self.mean[3], self.sd[3])
        return float(lp0 + lp1 + lp2 + lp3)

    def logpdf(self, x: Sequence[float] | np.ndarray) -> float:
        if not self.symmetrized:
            return self.raw_logpdf(x)
        seq = tuple(float(v) for v in x)
        if len(seq) != 4:
            raise ValueError(f"x_tilde 长度须为 4，读到 {len(seq)}")
        lp_12 = self.raw_logpdf(seq)
        lp_21 = self.raw_logpdf((seq[2], seq[3], seq[0], seq[1]))
        return _mixture_logpdf(((0.5, lp_12), (0.5, lp_21)))

    def _map_halton(self, h: np.ndarray, *, swapped: bool) -> np.ndarray:
        n = h.shape[0]
        if n == 0:
            return np.zeros((0, 4), dtype=float)
        if not swapped:
            m0, m1, m2, m3 = self.mean
            s0, s1, s2, s3 = self.sd
            um0, um1 = self.u_max
        else:
            # 临时读法：约定 12.2 第 4 条 982-983 行，对调序分布 q_raw^swap(x~_1, x~_2) = q_raw(x~_2, x~_1) 在
            # (u~_1, xi~_1, u~_2, xi~_2) 四维上的边缘分布依次为原 q_raw 的第 3、4、1、2 维边缘；后 ceil(n/2) 颗粒子
            # 对自 j = 1 起始的素数基 [2, 3, 5, 7] Halton 点按该四维边缘逐维做逆 CDF（而非将前半批点直接对调坐标）。
            m0, m1, m2, m3 = self.mean[2], self.mean[3], self.mean[0], self.mean[1]
            s0, s1, s2, s3 = self.sd[2], self.sd[3], self.sd[0], self.sd[1]
            um0, um1 = self.u_max[1], self.u_max[0]
        out = np.empty((n, 4), dtype=float)
        out[:, 0] = np.asarray(trunc_norm_ppf(h[:, 0], m0, s0, um0), dtype=float)
        out[:, 1] = m1 + s1 * np.asarray(special.ndtri(h[:, 1]), dtype=float)
        out[:, 2] = np.asarray(trunc_norm_ppf(h[:, 2], m2, s2, um1), dtype=float)
        out[:, 3] = m3 + s3 * np.asarray(special.ndtri(h[:, 3]), dtype=float)
        return out

    def sample_halton(self, n: int) -> tuple[np.ndarray, tuple[str, ...]]:
        if not (isinstance(n, int) and not isinstance(n, bool) and n >= 0):
            raise ValueError(f"抽样数须为非负整数，读到 {n!r}")
        is_adapt = (self.source == SOURCE_ADAPT)
        if n == 0:
            return np.zeros((0, 4), dtype=float), ()
        if not self.symmetrized:
            lbl = STRATUM_ADAPT if is_adapt else STRATUM_LOCAL
            return self._map_halton(halton_4d(n), swapped=False), (lbl,) * n
        n_first = n // 2
        n_second = n - n_first
        pts_first = self._map_halton(halton_4d(n_first), swapped=False)
        pts_second = self._map_halton(halton_4d(n_second), swapped=True)
        lbl_raw = STRATUM_ADAPT_RAW if is_adapt else STRATUM_LOCAL_RAW
        lbl_swap = STRATUM_ADAPT_SWAP if is_adapt else STRATUM_LOCAL_SWAP
        pts = np.vstack([pts_first, pts_second]) if n_first > 0 else pts_second
        return pts, (lbl_raw,) * n_first + (lbl_swap,) * n_second

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "mean": [_json_num(v) for v in self.mean],
            "sd": [_json_num(v) for v in self.sd],
            "u_max": [_json_num(v) for v in self.u_max],
            "symmetrized": bool(self.symmetrized),
        }


@dataclass(frozen=True)
class DualProposal:
    """12.2 第 4 条 lines 977-984 & 12.4 第 5 条 line 1048: reusable 2-component Batch 1 proposal q_MIS."""
    d1: DiseasePriorSpec
    d2: DiseasePriorSpec
    n_samples: int
    prior_mix: float
    n_prior: int
    n_local: int
    q_prior: PriorProposal
    q_local: LocalProposal

    @property
    def same_disease(self) -> bool:
        return self.d1.disease_id == self.d2.disease_id

    def log_q_mis(self, x: Sequence[float] | np.ndarray) -> float:
        """12.2 第 4 条 line 984: ln [ (N_local / N) q_local(x~) + (N_prior / N) q_prior(x~) ]."""
        w_loc = self.n_local / self.n_samples
        w_pri = self.n_prior / self.n_samples
        lp_loc = self.q_local.logpdf(x) if self.n_local > 0 else -math.inf
        lp_pri = self.q_prior.logpdf(x) if self.n_prior > 0 else -math.inf
        return _mixture_logpdf(((w_loc, lp_loc), (w_pri, lp_pri)))

    def sample_batch1(self) -> tuple[np.ndarray, tuple[str, ...]]:
        """12.2 第 4 条 line 983: deterministic Batch 1 particles (prior stratum followed by local stratum)."""
        # 临时读法：约定 12.2 第 4 条 983 行，首批 N 颗粒子的生成序固定为先排先验层 j = 1..N_prior（下标 0..N_prior-1），
        # 再排局域层 j = 1..N_local（下标 N_prior..N-1），若触发第二批则适应层粒子接在下标 N..2N-1，供同值按生成序决胜。
        pts_pri = self.q_prior.sample_halton(self.n_prior)
        pts_loc, strata_loc = self.q_local.sample_halton(self.n_local)
        pts = np.vstack([pts_pri, pts_loc]) if self.n_local > 0 else pts_pri
        strata = (STRATUM_PRIOR,) * self.n_prior + strata_loc
        return pts, strata

    def to_dict(self) -> dict[str, Any]:
        return {
            "d1": self.d1.to_dict(),
            "d2": self.d2.to_dict(),
            "same_disease": self.same_disease,
            "n_samples": int(self.n_samples),
            "prior_mix": _json_num(self.prior_mix),
            "n_prior": int(self.n_prior),
            "n_local": int(self.n_local),
            "q_prior": self.q_prior.to_dict(),
            "q_local": self.q_local.to_dict(),
        }


def _check_pair_specs(d1: DiseasePriorSpec, d2: DiseasePriorSpec) -> bool:
    same = (d1.disease_id == d2.disease_id)
    if same and (
        d1.u_max != d2.u_max
        or d1.intensity_family != d2.intensity_family
        or d1.intensity_df != d2.intensity_df
    ):
        raise ValueError(f"同病双实例 {d1.disease_id!r} 的两个先验规格不一致：{d1} vs {d2}")
    return same


def _scale_and_floor_sd(
    raw_sd: tuple[float, float, float, float],
    scale: float,
    min_sd: float,
) -> tuple[float, float, float, float]:
    scaled = tuple(max(min_sd, scale * s) for s in raw_sd)
    return (scaled[0], scaled[1], scaled[2], scaled[3])


def build_local_proposal(
    d1: DiseasePriorSpec,
    d2: DiseasePriorSpec,
    local_spec: PathALocalSpec | PathBLocalSpec,
    config: model_config.Config,
) -> LocalProposal:
    """12.2 第 4 条 lines 979-982: build Path A or Path B 4D truncated-normal local proposal (symmetrized if d1 == d2)."""
    cfg = _read_dual_config(config)
    same = _check_pair_specs(d1, d2)
    if isinstance(local_spec, PathALocalSpec):
        mean = local_spec.mean
        sd = _scale_and_floor_sd(local_spec.raw_sd, cfg.dual_prop_scale, cfg.dual_prop_min_sd)
        source = SOURCE_PATH_A
    elif isinstance(local_spec, PathBLocalSpec):
        mean = local_spec.center
        s_b = cfg.dual_path_b_prop_sd
        sd = (s_b, s_b, s_b, s_b)
        source = SOURCE_PATH_B
    else:
        raise TypeError(f"local_spec 须为 PathALocalSpec 或 PathBLocalSpec，读到 {type(local_spec)!r}")
    return LocalProposal(
        source=source,
        mean=mean,
        sd=sd,
        u_max=(d1.u_max, d2.u_max),
        symmetrized=same,
    )


def build_proposal(
    d1: DiseasePriorSpec,
    d2: DiseasePriorSpec,
    local_spec: PathALocalSpec | PathBLocalSpec,
    config: model_config.Config,
) -> DualProposal:
    """12.2 第 4 条 lines 977-984: construct full-observation 2-component defensive mixture proposal q_MIS."""
    cfg = _read_dual_config(config)
    _check_pair_specs(d1, d2)
    n_samples = cfg.dual_is_samples
    n_prior = prior_sample_count(n_samples, cfg.dual_prop_prior_mix)
    n_local = n_samples - n_prior
    q_prior = PriorProposal(d1, d2)
    q_local = build_local_proposal(d1, d2, local_spec, config)
    return DualProposal(
        d1=d1,
        d2=d2,
        n_samples=n_samples,
        prior_mix=cfg.dual_prop_prior_mix,
        n_prior=n_prior,
        n_local=n_local,
        q_prior=q_prior,
        q_local=q_local,
    )


def weighted_moments_4d(
    points: np.ndarray,
    log_weights: Sequence[float],
) -> tuple[tuple[float, float, float, float], tuple[float, float, float, float]]:
    """Compute normalized weighted mean and weighted SD (square-root 2nd central moment) over finite log-weights."""
    pts = np.asarray(points, dtype=float)
    n = len(log_weights)
    if pts.shape != (n, 4):
        raise ValueError(f"points 形状须为 ({n}, 4)，读到 {pts.shape}")
    valid_idx: list[int] = []
    valid_lw: list[float] = []
    for i, lw in enumerate(log_weights):
        lw_f = float(lw)
        if math.isnan(lw_f) or lw_f == math.inf:
            raise ValueError(f"对数重要性权重只能为有限实数或 -inf，读到 {lw!r}")
        if math.isfinite(lw_f):
            valid_idx.append(i)
            valid_lw.append(lw_f)
    if not valid_idx:
        raise ValueError("没有有效粒子（全部权重为 0），无法计算加权矩")

    # 临时读法：约定 12.2 第 4 条 987 行，第一批加权矩按归一化权重 p_n = W_n / sum_m W_m（失效粒子 p_n = 0）取一阶矩
    # mu_k = sum_n p_n x~_{n,k} 与二阶中心矩平方根 s_k = sqrt(sum_n p_n (x~_{n,k} - mu_k)^2)，不用 1 - sum p_n^2 分母，
    # 防止单粒子占优 ESS -> 1 时除零；随后再按 max(dual_prop_min_sd, dual_prop_scale * s_k) 缩放与保底，同病双实例对称化
    # 且按与 q_local 相同的前 floor(N/2)、后 ceil(N/2) 自 j = 1 分半方式抽样。
    top = max(valid_lw)
    unnorm = np.array([math.exp(v - top) for v in valid_lw], dtype=float)
    p = unnorm / float(np.sum(unnorm))
    sub_pts = pts[valid_idx]
    mean_vec = p @ sub_pts
    diff = sub_pts - mean_vec
    var_vec = p @ (diff * diff)
    sd_vec = np.sqrt(np.maximum(0.0, var_vec))
    mean_t = (float(mean_vec[0]), float(mean_vec[1]), float(mean_vec[2]), float(mean_vec[3]))
    sd_t = (float(sd_vec[0]), float(sd_vec[1]), float(sd_vec[2]), float(sd_vec[3]))
    return mean_t, sd_t


def build_adapt_proposal(
    d1: DiseasePriorSpec,
    d2: DiseasePriorSpec,
    batch1_points: np.ndarray,
    batch1_log_weights: Sequence[float],
    config: model_config.Config,
) -> LocalProposal:
    """12.2 第 4 条 line 987: construct adaptive proposal q_adapt from Batch 1 weighted moments."""
    cfg = _read_dual_config(config)
    same = _check_pair_specs(d1, d2)
    mean_t, raw_sd_t = weighted_moments_4d(batch1_points, batch1_log_weights)
    sd_t = _scale_and_floor_sd(raw_sd_t, cfg.dual_prop_scale, cfg.dual_prop_min_sd)
    return LocalProposal(
        source=SOURCE_ADAPT,
        mean=mean_t,
        sd=sd_t,
        u_max=(d1.u_max, d2.u_max),
        symmetrized=same,
    )


def log_q_mis_batch2(
    proposal: DualProposal,
    q_adapt: LocalProposal,
    x: Sequence[float] | np.ndarray,
) -> float:
    """12.2 第 4 条 line 987: 3-component mixture q_MIS^(2) = (N_local/2N) q_local + (N_prior/2N) q_prior + (1/2) q_adapt."""
    two_n = 2.0 * proposal.n_samples
    w_loc = proposal.n_local / two_n
    w_pri = proposal.n_prior / two_n
    w_adp = 0.5
    lp_loc = proposal.q_local.logpdf(x) if proposal.n_local > 0 else -math.inf
    lp_pri = proposal.q_prior.logpdf(x) if proposal.n_prior > 0 else -math.inf
    lp_adp = q_adapt.logpdf(x)
    return _mixture_logpdf(((w_loc, lp_loc), (w_pri, lp_pri), (w_adp, lp_adp)))


# ------------------------------------ pure selection & IS accounting rules ---

def multiplicity_log_factorial(d1_id: str, d2_id: str) -> float:
    """12.2 第 1 条 line 940 & 第 4 条 line 986: sum_d ln(m_d!) = ln(2!) = ln(2) when d1 == d2, else 0.0."""
    return math.log(2.0) if str(d1_id) == str(d2_id) else 0.0


def pick_reference_particle(ln_pi0s: Sequence[float], ln_q_mis: Sequence[float]) -> int | None:
    """12.2 第 2 条 line 951 & 第 4 条 line 985: pick valid Batch 1 particle maximizing W_raw^0 = exp(ln pi~_0 - ln q_MIS)
    with ties broken by generation order."""
    if len(ln_pi0s) != len(ln_q_mis):
        raise ValueError(f"ln_pi0s 与 ln_q_mis 长度须一致，读到 {len(ln_pi0s)} 与 {len(ln_q_mis)}")
    best_idx: int | None = None
    best_lw = -math.inf
    for idx, (lp0, lq) in enumerate(zip(ln_pi0s, ln_q_mis)):
        lp0_f, lq_f = float(lp0), float(lq)
        if math.isnan(lp0_f) or lp0_f == math.inf:
            raise ValueError(f"ln pi~_0 只能为有限实数或 -inf，读到 {lp0!r}")
        if not math.isfinite(lp0_f):
            continue
        if not math.isfinite(lq_f):
            raise ValueError(f"有效粒子 {idx} 的 ln q_MIS 须有限，读到 {lq!r}")
        lw = lp0_f - lq_f
        if best_idx is None or lw > best_lw:
            best_idx = idx
            best_lw = lw
    return best_idx


def select_upgrade_particles(
    ln_pi_lins: Sequence[float],
    ln_q_mis: Sequence[float],
    mass_cover: float,
    max_nodes: int,
) -> tuple[int, ...]:
    """12.2 第 4 条 line 985: sort valid particles by W_n^(0) = exp(ln pi~_lin(n) - ln q_MIS(x~_n)) descending (ties by
    generation order), take cumulative normalized weight >= ``mass_cover`` clamped to [1, ``max_nodes``]."""
    if len(ln_pi_lins) != len(ln_q_mis):
        raise ValueError(f"ln_pi_lins 与 ln_q_mis 长度须一致，读到 {len(ln_pi_lins)} 与 {len(ln_q_mis)}")
    if not (math.isfinite(float(mass_cover)) and 0.0 < float(mass_cover) <= 1.0):
        raise ValueError(f"ax_refine_mass_cover 须满足 0 < p <= 1.0，读到 {mass_cover!r}")
    if not (isinstance(max_nodes, int) and not isinstance(max_nodes, bool) and max_nodes >= 1):
        raise ValueError(f"ax_refine_max_nodes 须为正整数，读到 {max_nodes!r}")

    log_w0: dict[int, float] = {}
    for idx, (llin, lq) in enumerate(zip(ln_pi_lins, ln_q_mis)):
        llin_f, lq_f = float(llin), float(lq)
        if math.isnan(llin_f) or llin_f == math.inf:
            raise ValueError(f"ln pi~_lin 只能为有限实数或 -inf，读到 {llin!r}")
        if math.isfinite(llin_f):
            if not math.isfinite(lq_f):
                raise ValueError(f"有效粒子 {idx} 的 ln q_MIS 须有限，读到 {lq!r}")
            log_w0[idx] = llin_f - lq_f

    if not log_w0:
        return ()

    ranked = sorted(log_w0, key=lambda idx: (-log_w0[idx], idx))
    top = log_w0[ranked[0]]
    unnorm = [math.exp(log_w0[idx] - top) for idx in ranked]
    denom = float(sum(unnorm))
    cap = min(len(ranked), max_nodes)
    cum = 0.0
    for k in range(1, cap + 1):
        cum += unnorm[k - 1] / denom
        if cum >= float(mass_cover):
            return tuple(ranked[:k])
    return tuple(ranked[:cap])


def evidence_and_ess(
    ln_weights: Sequence[float],
    total_particles: int,
    log_mult_fact: float,
) -> tuple[float, float, tuple[float, ...]]:
    """12.2 第 4 条 line 986 & 12.4 第 4 条 line 1036: E = ln((1 / N_total) sum W_n) - sum ln(m_d!), ESS = (sum W)^2 / sum W^2,
    and normalized posterior weights p_n = W_n / sum W_m (all reduced in log space).

    Failed particles have W_n = 0 (ln_weight = -inf) and enter ONLY ``total_particles`` in the denominator of E.
    """
    if not (isinstance(total_particles, int) and not isinstance(total_particles, bool) and total_particles >= 1):
        raise ValueError(f"total_particles 须为正整数，读到 {total_particles!r}")
    if len(ln_weights) != total_particles:
        raise ValueError(f"ln_weights 长度 {len(ln_weights)} 与 total_particles = {total_particles} 不一致")
    lm_f = float(log_mult_fact)
    if not (math.isfinite(lm_f) and lm_f >= 0.0):
        raise ValueError(f"log_mult_fact 须为有限非负实数，读到 {log_mult_fact!r}")

    valid_pairs: list[tuple[int, float]] = []
    for i, lw in enumerate(ln_weights):
        lw_f = float(lw)
        if math.isnan(lw_f) or lw_f == math.inf:
            raise ValueError(f"ln_weight[{i}] 只能为有限实数或 -inf，读到 {lw!r}")
        if math.isfinite(lw_f):
            valid_pairs.append((i, lw_f))

    if not valid_pairs:
        # 临时读法：约定 12.2 第 4 条 985-987 行与 12.4 第 5 条 1048 行，全部粒子失效（sum W_n = 0）时记
        # E = -inf、ESS = 0.0；因无正权重粒子可计算加权矩构造 q_adapt，全观测与 LOO 模式均不再追加第二批。
        return -math.inf, 0.0, (0.0,) * total_particles

    top = max(lw for _, lw in valid_pairs)
    scaled = [(i, math.exp(lw - top)) for i, lw in valid_pairs]
    sum_u = float(math.fsum(u for _, u in scaled))
    sum_u2 = float(math.fsum(u * u for _, u in scaled))
    evidence = float(top + math.log(sum_u) - math.log(float(total_particles)) - lm_f)
    ess = float((sum_u * sum_u) / sum_u2)
    norm_w = [0.0] * total_particles
    for i, u in scaled:
        norm_w[i] = float(u / sum_u)
    return evidence, ess, tuple(norm_w)


# ------------------------------------------- callbacks & result data types ---

@dataclass(frozen=True)
class Pi0Eval:
    """Caller callback output for one particle's z_ax = 0 base integrand ln pi~_0 (12.2 第 2 条 line 950)."""
    valid: bool
    ln_pi0: float
    f0: float | None = None
    failure_reason: str | None = None
    trajectory: Any = None


@dataclass(frozen=True)
class LinearEval:
    """Caller callback output for one particle's 0-step linear estimate ln pi~_lin (12.2 第 2 条 line 951)."""
    valid: bool
    ln_pi_lin: float
    ln_z_lin: float | None = None
    delta_act: float | None = None
    failure_reason: str | None = None


@dataclass(frozen=True)
class UpgradeEval:
    """Caller callback output for one R-particle's fixed-step GN axis upgrade (12.2 第 2 条 lines 952-964)."""
    valid: bool
    ln_pi_marg: float
    nl_minus_lin: float
    grad_norm: float
    z_star: np.ndarray
    ln_z_lin: float | None = None
    ln_z_nl: float | None = None
    failure_reason: str | None = None
    trajectory: Any = None
    stop_reason: str | None = None
    q_rem_star: float | None = None


@dataclass(frozen=True)
class DualCallbacks:
    """Caller-provided callbacks keeping ODE forward walks and axis algebra outside ``s12_dual_is``:
    - ``eval_pi0(points, observations)`` -> sequence of ``Pi0Eval | float`` of length ``len(points)``;
    - ``select_active(particle_index, point, observations)`` -> shared active-axis subset (or ``None`` on scenario D);
    - ``eval_linear(particle_indices, points, active_axes, observations)`` -> sequence of ``LinearEval | float``;
    - ``upgrade_nodes(r_indices, points, active_axes, observations)`` -> ``Mapping[int, UpgradeEval]`` or sequence.
    """
    eval_pi0: Callable[[np.ndarray, Any], Sequence[Pi0Eval | float]]
    select_active: Callable[[int, np.ndarray, Any], Any]
    eval_linear: Callable[[tuple[int, ...], np.ndarray, Any, Any], Sequence[LinearEval | float]]
    upgrade_nodes: Callable[
        [tuple[int, ...], np.ndarray, Any, Any],
        Mapping[int, UpgradeEval] | Sequence[UpgradeEval],
    ]


@dataclass(frozen=True)
class ParticleRecord:
    """One 4D importance particle record (12.2 第 4 条 lines 983-987, 12.4 第 4 条 line 1036).

    Unnormalized weights are stored strictly on the log scale (``ln_weight = ln_pi_marg - ln_q_mis``, ``-inf`` when
    invalid and serialized as ``None`` in JSON) alongside the underflow/overflow-safe normalized posterior weight
    ``norm_weight = W_n / sum_m W_m`` in ``[0, 1]`` (``0.0`` when invalid), avoiding raw ``exp(ln_weight)`` float64
    underflow to ``0.0`` or overflow to ``inf`` on valid particles.
    """
    index: int
    batch: int
    stratum: str
    x_tilde: tuple[float, float, float, float]
    valid: bool
    status: str
    failure_reason: str | None
    ln_q_mis_batch1: float | None
    ln_q_mis: float
    ln_pi0: float
    ln_pi_lin: float
    ln_pi_marg: float
    ln_weight: float
    norm_weight: float
    in_r: bool
    in_r_ok: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": int(self.index),
            "batch": int(self.batch),
            "stratum": self.stratum,
            "x_tilde": [_json_num(v) for v in self.x_tilde],
            "valid": bool(self.valid),
            "status": self.status,
            "failure_reason": self.failure_reason,
            "ln_q_mis_batch1": _json_num(self.ln_q_mis_batch1),
            "ln_q_mis": _json_num(self.ln_q_mis),
            "ln_pi0": _json_num(self.ln_pi0),
            "ln_pi_lin": _json_num(self.ln_pi_lin),
            "ln_pi_marg": _json_num(self.ln_pi_marg),
            "ln_weight": _json_num(self.ln_weight),
            "norm_weight": _json_num(self.norm_weight),
            "in_r": bool(self.in_r),
            "in_r_ok": bool(self.in_r_ok),
        }


@dataclass(frozen=True)
class UpgradeParticleDiag:
    particle_index: int
    batch: int
    x_tilde: tuple[float, float, float, float]
    valid: bool
    status: str
    failure_reason: str | None
    ln_z_lin: float | None
    ln_z_nl: float | None
    nl_minus_lin: float
    grad_norm: float
    z_star: np.ndarray
    in_final_r: bool
    in_final_r_ok: bool
    stop_reason: str | None = None
    q_rem_star: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "particle_index": int(self.particle_index),
            "batch": int(self.batch),
            "x_tilde": [_json_num(v) for v in self.x_tilde],
            "valid": bool(self.valid),
            "status": self.status,
            "failure_reason": self.failure_reason,
            "ln_z_lin": _json_num(self.ln_z_lin),
            "ln_z_nl": _json_num(self.ln_z_nl),
            "nl_minus_lin": _json_num(self.nl_minus_lin),
            "grad_norm": _json_num(self.grad_norm),
            "q_rem_star": _json_num(self.q_rem_star),
            "stop_reason": self.stop_reason,
            "z_star": _json_array(self.z_star),
            "in_final_r": bool(self.in_final_r),
            "in_final_r_ok": bool(self.in_final_r_ok),
        }


@dataclass
class DualISResult:
    d1_id: str
    d2_id: str
    same_disease: bool
    loo: bool
    evidence: float
    ess: float
    evidence_batch1: float
    ess_batch1: float
    adapted: bool
    total_particles: int
    failed_physical_boundary: bool
    delta_bar_batch1: float
    delta_bar: float
    proposal: DualProposal
    q_adapt: LocalProposal | None
    reference_particle_index: int | None
    reference_particle: ParticleRecord | None
    active_axes: Any
    particles: tuple[ParticleRecord, ...]
    r_batch1_indices: tuple[int, ...]
    r_indices: tuple[int, ...]
    r_ok_indices: tuple[int, ...]
    r_diagnostics: tuple[UpgradeParticleDiag, ...]
    representative_particle_index: int | None
    representative_particle: ParticleRecord | None
    representative_z_star: np.ndarray
    representative_trajectory: Any
    counts: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "d1_id": self.d1_id,
            "d2_id": self.d2_id,
            "same_disease": bool(self.same_disease),
            "loo": bool(self.loo),
            "evidence": _json_num(self.evidence),
            "ess": _json_num(self.ess),
            "evidence_batch1": _json_num(self.evidence_batch1),
            "ess_batch1": _json_num(self.ess_batch1),
            "adapted": bool(self.adapted),
            "total_particles": int(self.total_particles),
            "failed_physical_boundary": bool(self.failed_physical_boundary),
            "delta_bar_batch1": _json_num(self.delta_bar_batch1),
            "delta_bar": _json_num(self.delta_bar),
            "proposal": self.proposal.to_dict(),
            "q_adapt": None if self.q_adapt is None else self.q_adapt.to_dict(),
            "reference_particle_index": self.reference_particle_index,
            "reference_particle": None if self.reference_particle is None else self.reference_particle.to_dict(),
            "active_axes": _json_obj(self.active_axes),
            "particles": [p.to_dict() for p in self.particles],
            "r_batch1_indices": list(self.r_batch1_indices),
            "r_indices": list(self.r_indices),
            "r_ok_indices": list(self.r_ok_indices),
            "r_diagnostics": [d.to_dict() for d in self.r_diagnostics],
            "representative_particle_index": self.representative_particle_index,
            "representative_particle": (
                None if self.representative_particle is None else self.representative_particle.to_dict()
            ),
            "representative_z_star": _json_array(self.representative_z_star),
            "representative_trajectory": _json_obj(self.representative_trajectory),
            "counts": dict(self.counts),
        }


# ----------------------------------------- internal accounting & execution ---

def _coerce_pi0_eval(item: Pi0Eval | float) -> Pi0Eval:
    if isinstance(item, Pi0Eval):
        return item
    if isinstance(item, bool) or not isinstance(item, (int, float, np.number)):
        raise TypeError(f"eval_pi0 返回项须为 Pi0Eval 或实数，读到 {item!r}")
    fv = float(item)
    if math.isnan(fv) or fv == math.inf:
        raise ValueError(f"eval_pi0 原始实数返回项只能为有限实数或 -inf，读到 {item!r}")
    if math.isfinite(fv):
        return Pi0Eval(valid=True, ln_pi0=fv)
    return Pi0Eval(valid=False, ln_pi0=-math.inf, failure_reason=TRIAL_INVALID)


def _coerce_linear_eval(item: LinearEval | float) -> LinearEval:
    if isinstance(item, LinearEval):
        return item
    if isinstance(item, bool) or not isinstance(item, (int, float, np.number)):
        raise TypeError(f"eval_linear 返回项须为 LinearEval 或实数，读到 {item!r}")
    fv = float(item)
    if math.isnan(fv) or fv == math.inf:
        raise ValueError(f"eval_linear 原始实数返回项只能为有限实数或 -inf，读到 {item!r}")
    if math.isfinite(fv):
        return LinearEval(valid=True, ln_pi_lin=fv)
    return LinearEval(valid=False, ln_pi_lin=-math.inf, failure_reason=SLOPES_NONFINITE)


def _normalize_upgrade_map(
    r_indices: tuple[int, ...],
    raw_out: Mapping[int, UpgradeEval] | Sequence[UpgradeEval],
) -> dict[int, UpgradeEval]:
    if isinstance(raw_out, Mapping):
        out: dict[int, UpgradeEval] = {}
        for idx in r_indices:
            if idx not in raw_out:
                raise KeyError(f"upgrade_nodes 缺少升级粒子 {idx} 的结果")
            ev = raw_out[idx]
            if not isinstance(ev, UpgradeEval):
                raise TypeError(f"粒子 {idx} 的升级结果须为 UpgradeEval，读到 {type(ev)!r}")
            out[idx] = ev
        return out
    seq = tuple(raw_out)
    if len(seq) != len(r_indices):
        raise ValueError(f"upgrade_nodes 返回长度 {len(seq)} 与请求粒子数 {len(r_indices)} 不一致")
    out_seq: dict[int, UpgradeEval] = {}
    for idx, ev in zip(r_indices, seq):
        if not isinstance(ev, UpgradeEval):
            raise TypeError(f"粒子 {idx} 的升级结果须为 UpgradeEval，读到 {type(ev)!r}")
        out_seq[idx] = ev
    return out_seq


def _combine_pool_margins(
    ln_pi_lins: Sequence[float],
    ln_q_mis: Sequence[float],
    r_indices: tuple[int, ...],
    upgrade_outcomes: Mapping[int, tuple[bool, float, float]],
    invalid_upgraded: set[int] | frozenset[int],
) -> tuple[tuple[int, ...], float, tuple[float, ...], tuple[float, ...]]:
    """Combine upgraded outcomes (ok, ln_pi_marg, nl_minus_lin) on ``r_indices`` with remaining linear estimates via
    W^(0)-weighted delta_bar over R_ok (12.2 第 3 条 line 973 & 第 4 条 line 985).

    Particles in ``invalid_upgraded`` failed scenario D during an upgrade attempt and stay ``-inf`` even if excluded
    from a later re-selected ``r_indices``; valid Batch 1 upgraded particles outside ``r_indices`` revert to
    ``ln_pi_lin + delta_bar``.
    """
    n_total = len(ln_pi_lins)
    r_set = set(r_indices)
    r_ok = tuple(i for i in r_indices if upgrade_outcomes[i][0])
    r_ok_set = set(r_ok)

    if r_ok:
        log_w0_ok = [float(ln_pi_lins[i]) - float(ln_q_mis[i]) for i in r_ok]
        top_ok = max(log_w0_ok)
        raw_w = [math.exp(lw - top_ok) for lw in log_w0_ok]
        w_sum = float(math.fsum(raw_w))
        delta_bar = float(
            math.fsum((w / w_sum) * float(upgrade_outcomes[i][2]) for w, i in zip(raw_w, r_ok))
        )
    else:
        delta_bar = 0.0

    margs: list[float] = []
    ln_ws: list[float] = []
    for i in range(n_total):
        llin_i = float(ln_pi_lins[i])
        if (not math.isfinite(llin_i)) or (i in invalid_upgraded):
            margs.append(-math.inf)
            ln_ws.append(-math.inf)
        elif i in r_set:
            if i in r_ok_set:
                mp = float(upgrade_outcomes[i][1])
                margs.append(mp)
                ln_ws.append(mp - float(ln_q_mis[i]))
            else:
                margs.append(-math.inf)
                ln_ws.append(-math.inf)
        else:
            mp = llin_i + delta_bar
            margs.append(mp)
            ln_ws.append(mp - float(ln_q_mis[i]))
    return r_ok, delta_bar, tuple(margs), tuple(ln_ws)


def evaluate_dual_with_proposal(
    proposal: DualProposal,
    callbacks: DualCallbacks,
    config: model_config.Config,
    *,
    e_max: float | None = None,
    observations: Any = None,
    loo: bool = False,
) -> DualISResult:
    """12.2 第 4 条 (lines 976-987) & 12.4 第 5 条 LOO 款 (lines 1048-1049): run dual-disease 4D Halton IS using an
    already-constructed 2-component ``DualProposal``."""
    if not isinstance(proposal, DualProposal):
        raise TypeError(f"proposal 须为两成分 DualProposal，读到 {type(proposal)!r}")
    if not isinstance(callbacks, DualCallbacks):
        raise TypeError(f"callbacks 须为 DualCallbacks，读到 {type(callbacks)!r}")
    cfg = _read_dual_config(config)
    _check_pair_specs(proposal.d1, proposal.d2)
    if proposal.n_samples != cfg.dual_is_samples:
        raise ValueError(
            f"proposal.n_samples = {proposal.n_samples} 与 inference_config.dual_is_samples = {cfg.dual_is_samples} 不一致"
        )
    if proposal.prior_mix != cfg.dual_prop_prior_mix:
        raise ValueError(
            f"proposal.prior_mix = {proposal.prior_mix} 与 inference_config.dual_prop_prior_mix = "
            f"{cfg.dual_prop_prior_mix} 不一致"
        )

    if not loo:
        if e_max is None or isinstance(e_max, bool) or not isinstance(e_max, (int, float, np.number)):
            raise ValueError(f"全观测模式须显式传入实数 e_max，读到 {e_max!r}")
        e_max_f = float(e_max)
        if math.isnan(e_max_f) or e_max_f == math.inf:
            raise ValueError(f"e_max 只能为有限实数或 -inf，读到 {e_max!r}")
    else:
        e_max_f = -math.inf

    n = cfg.dual_is_samples
    log_mult = multiplicity_log_factorial(proposal.d1.disease_id, proposal.d2.disease_id)

    trial_invalid_pi0_b1 = 0
    trial_invalid_pi0_b2 = 0
    trial_invalid_active_select = 0
    trial_invalid_linear_b1 = 0
    trial_invalid_linear_b2 = 0
    trial_invalid_r_zero = 0
    trial_invalid_r_nonfinite = 0
    trial_invalid_by_reason: dict[str, int] = {}

    def record_reason(reason: str | None) -> str:
        key = str(reason or TRIAL_INVALID)
        trial_invalid_by_reason[key] = trial_invalid_by_reason.get(key, 0) + 1
        return key

    # --- Batch 1: deterministic Halton draw, ln q_MIS, and ln pi~_0 ---
    pts_b1, strata_b1 = proposal.sample_batch1()
    lq_b1 = [proposal.log_q_mis(pts_b1[i]) for i in range(n)]

    raw_pi0_b1 = tuple(callbacks.eval_pi0(pts_b1.copy(), observations))
    if len(raw_pi0_b1) != n:
        raise ValueError(f"首批 eval_pi0 返回长度 {len(raw_pi0_b1)} 与粒子数 {n} 不一致")

    pi0_evals: list[Pi0Eval] = []
    raw_ln_pi0: list[float] = []
    working_pi0: list[float] = []
    fail_reasons: list[str | None] = []
    batches: list[int] = [1] * n
    strata: list[str] = list(strata_b1)
    all_pts_list: list[tuple[float, float, float, float]] = [
        (float(pts_b1[i, 0]), float(pts_b1[i, 1]), float(pts_b1[i, 2]), float(pts_b1[i, 3])) for i in range(n)
    ]

    for i, item in enumerate(raw_pi0_b1):
        ev0 = _coerce_pi0_eval(item)
        pi0_evals.append(ev0)
        lp0_val = float(ev0.ln_pi0)
        if ev0.valid and math.isfinite(lp0_val):
            raw_ln_pi0.append(lp0_val)
            working_pi0.append(lp0_val)
            fail_reasons.append(None)
        elif ev0.valid:
            raw_ln_pi0.append(-math.inf)
            working_pi0.append(-math.inf)
            trial_invalid_pi0_b1 += 1
            fail_reasons.append(record_reason(PI0_NONFINITE))
        else:
            raw_ln_pi0.append(-math.inf)
            working_pi0.append(-math.inf)
            trial_invalid_pi0_b1 += 1
            fail_reasons.append(record_reason(ev0.failure_reason or TRIAL_INVALID))

    valid_pi0_b1_count = sum(1 for v in working_pi0 if math.isfinite(v))

    # --- Shared active-axis selection once on Batch 1 highest W_raw^0 valid particle ---
    # 约定 12.2 第 2 条 951 行（与第 4 条 985、987 行，第 3 条 973、975 行及第 5 条场景 D 991 行）：取首批有效粒子中
    # W_raw^(0) = exp(ln pi~_0 - ln q_MIS) 最高者（同值按生成序）定集；若定集粒子上观测梯度/曲率出现非有限值，照场景 D
    # 判 trial_invalid（记 SLOPES_NONFINITE）剔除、记下回退次数并顺延取下一颗有效粒子重定；若首批全部候选粒子均失败则该假设
    # 标记 failed_physical_boundary、不进 H_exact。若 R_ok 为空但仍有 R 外有效粒子存活，照步骤 C 同一容错规矩取
    # delta_bar = 0.0，代表粒子取存活粒子中 ln pi~_lin 最高者配 z_ax* = 0。
    ref_idx: int | None = None
    active_axes: Any = None
    while True:
        cand_idx = pick_reference_particle(working_pi0, lq_b1)
        if cand_idx is None:
            break
        cand_act = callbacks.select_active(cand_idx, pts_b1[cand_idx].copy(), observations)
        if cand_act is not None:
            ref_idx = cand_idx
            active_axes = cand_act
            break
        working_pi0[cand_idx] = -math.inf
        trial_invalid_active_select += 1
        fail_reasons[cand_idx] = record_reason(SLOPES_NONFINITE)

    # --- Batch 1: 0-step linear estimate ln pi~_lin ---
    ln_pi_lins: list[float] = [-math.inf] * n
    linear_ln_z: dict[int, float | None] = {}
    if active_axes is not None:
        valid_b1_indices = tuple(i for i in range(n) if math.isfinite(working_pi0[i]))
        if valid_b1_indices:
            lin_raw_b1 = tuple(
                callbacks.eval_linear(
                    valid_b1_indices,
                    pts_b1[list(valid_b1_indices)].copy(),
                    active_axes,
                    observations,
                )
            )
            if len(lin_raw_b1) != len(valid_b1_indices):
                raise ValueError(
                    f"首批 eval_linear 返回长度 {len(lin_raw_b1)} 与有效粒子数 {len(valid_b1_indices)} 不一致"
                )
            for gi, lin_item in zip(valid_b1_indices, lin_raw_b1):
                lev = _coerce_linear_eval(lin_item)
                llin_val = float(lev.ln_pi_lin)
                if lev.valid and math.isfinite(llin_val):
                    ln_pi_lins[gi] = llin_val
                    linear_ln_z[gi] = None if lev.ln_z_lin is None else float(lev.ln_z_lin)
                elif lev.valid:
                    working_pi0[gi] = -math.inf
                    trial_invalid_linear_b1 += 1
                    fail_reasons[gi] = record_reason(LINEAR_ESTIMATE_NONFINITE)
                else:
                    working_pi0[gi] = -math.inf
                    trial_invalid_linear_b1 += 1
                    fail_reasons[gi] = record_reason(lev.failure_reason or SLOPES_NONFINITE)

    valid_lin_b1_count = sum(1 for v in ln_pi_lins if math.isfinite(v))

    # --- Batch 1: upgrade set R_1, nonlinear GN upgrades, delta_bar^(1), E^(1) and ESS^(1) ---
    d_ax = _infer_d_ax(active_axes)
    upgraded_order_list: list[int] = []
    upgrade_evals_by_idx: dict[int, UpgradeEval] = {}
    upgrade_outcomes: dict[int, tuple[bool, float, float]] = {}
    r_diags_list: list[UpgradeParticleDiag] = []

    def run_upgrades(target_indices: tuple[int, ...], pts_matrix: np.ndarray) -> None:
        nonlocal trial_invalid_r_zero, trial_invalid_r_nonfinite
        if not target_indices:
            return
        sub_pts = np.asarray([pts_matrix[idx] for idx in target_indices], dtype=float)
        upg_map = _normalize_upgrade_map(
            target_indices,
            callbacks.upgrade_nodes(target_indices, sub_pts, active_axes, observations),
        )
        for idx in target_indices:
            upgraded_order_list.append(idx)
            uev = upg_map[idx]
            upgrade_evals_by_idx[idx] = uev
            x_t = all_pts_list[idx]
            b_num = batches[idx]
            if uev.valid:
                if uev.stop_reason is not None:
                    sr_val: str | None = str(uev.stop_reason)
                    if sr_val not in _VALID_STOP_REASONS:
                        raise ValueError(f"粒子 {idx} 的 GN stop_reason 非法: {uev.stop_reason!r}")
                else:
                    sr_val = None
                if uev.q_rem_star is not None:
                    if isinstance(uev.q_rem_star, bool) or not isinstance(uev.q_rem_star, (int, float, np.number)):
                        raise TypeError(f"粒子 {idx} 的 q_rem_star 须为实数或 None，读到 {uev.q_rem_star!r}")
                    qr_val: float | None = float(uev.q_rem_star)
                    qr_ok = math.isfinite(qr_val)
                else:
                    qr_val = None
                    qr_ok = True
                mp = float(uev.ln_pi_marg)
                sh = float(uev.nl_minus_lin)
                gn = float(uev.grad_norm)
                zs = np.asarray(uev.z_star, dtype=float).copy()
                lz_lin = uev.ln_z_lin if uev.ln_z_lin is not None else linear_ln_z.get(idx)
                lz_nl = uev.ln_z_nl if uev.ln_z_nl is not None else (
                    (float(lz_lin) + sh) if (lz_lin is not None and math.isfinite(float(lz_lin))) else None
                )
                if (
                    math.isfinite(mp)
                    and math.isfinite(sh)
                    and math.isfinite(gn)
                    and bool(np.all(np.isfinite(zs)))
                    and qr_ok
                ):
                    upgrade_outcomes[idx] = (True, mp, sh)
                    r_diags_list.append(
                        UpgradeParticleDiag(
                            particle_index=idx,
                            batch=b_num,
                            x_tilde=x_t,
                            valid=True,
                            status=STATUS_OK,
                            failure_reason=None,
                            ln_z_lin=lz_lin,
                            ln_z_nl=lz_nl,
                            nl_minus_lin=sh,
                            grad_norm=gn,
                            z_star=zs,
                            in_final_r=True,
                            in_final_r_ok=True,
                            stop_reason=sr_val,
                            q_rem_star=qr_val,
                        )
                    )
                else:
                    rsn_nf = record_reason(NL_MARGINAL_NONFINITE)
                    trial_invalid_r_nonfinite += 1
                    fail_reasons[idx] = rsn_nf
                    upgrade_outcomes[idx] = (False, -math.inf, math.nan)
                    r_diags_list.append(
                        UpgradeParticleDiag(
                            particle_index=idx,
                            batch=b_num,
                            x_tilde=x_t,
                            valid=False,
                            status=TRIAL_INVALID,
                            failure_reason=rsn_nf,
                            ln_z_lin=lz_lin,
                            ln_z_nl=uev.ln_z_nl,
                            nl_minus_lin=math.nan,
                            grad_norm=gn,
                            z_star=zs,
                            in_final_r=True,
                            in_final_r_ok=False,
                            stop_reason=sr_val,
                            q_rem_star=qr_val,
                        )
                    )
            else:
                rsn_z0 = record_reason(uev.failure_reason or TRIAL_INVALID)
                trial_invalid_r_zero += 1
                fail_reasons[idx] = rsn_z0
                upgrade_outcomes[idx] = (False, -math.inf, math.nan)
                r_diags_list.append(
                    UpgradeParticleDiag(
                        particle_index=idx,
                        batch=b_num,
                        x_tilde=x_t,
                        valid=False,
                        status=TRIAL_INVALID,
                        failure_reason=rsn_z0,
                        ln_z_lin=None,
                        ln_z_nl=None,
                        nl_minus_lin=math.nan,
                        grad_norm=math.nan,
                        z_star=np.zeros(d_ax, dtype=float),
                        in_final_r=True,
                        in_final_r_ok=False,
                        stop_reason=None,
                        q_rem_star=None,
                    )
                )

    r_batch1_indices = (
        select_upgrade_particles(ln_pi_lins, lq_b1, cfg.ax_refine_mass_cover, cfg.ax_refine_max_nodes)
        if active_axes is not None
        else ()
    )
    run_upgrades(r_batch1_indices, pts_b1)

    failed_r1_set = {idx for idx, outcome in upgrade_outcomes.items() if not outcome[0]}
    r_ok_b1, delta_bar_b1, margs_b1, ln_weights_b1 = _combine_pool_margins(
        ln_pi_lins, lq_b1, r_batch1_indices, upgrade_outcomes, failed_r1_set
    )
    evidence_b1, ess_b1, norm_weights_b1 = evidence_and_ess(ln_weights_b1, n, log_mult)
    has_valid_b1 = any(math.isfinite(v) for v in ln_weights_b1)

    # --- Check single adaptive doubling trigger (line 987 & LOO line 1048, hard cap 2N) ---
    if not has_valid_b1:
        should_adapt = False
    elif loo:
        should_adapt = (ess_b1 < cfg.dual_is_min_ess)
    else:
        should_adapt = (ess_b1 < cfg.dual_is_min_ess) and (evidence_b1 >= e_max_f - cfg.dual_is_adapt_gap_nats)

    q_adapt: LocalProposal | None = None
    valid_pi0_b2_count = 0
    valid_lin_b2_count = 0
    r_upgrade_calls_batch1 = len(r_batch1_indices)
    r_upgrade_calls_batch2_new = 0
    r_reused_from_batch1 = 0
    r_reverted_to_linear = 0

    if not should_adapt:
        final_total = n
        final_lq = list(lq_b1)
        r_indices_tuple = r_batch1_indices
        final_r_ok = r_ok_b1
        final_delta_bar = delta_bar_b1
        final_margs = margs_b1
        final_ln_weights = ln_weights_b1
        final_evidence = evidence_b1
        final_ess = ess_b1
        final_norm_weights = norm_weights_b1
    else:
        assert active_axes is not None
        q_adapt = build_adapt_proposal(proposal.d1, proposal.d2, pts_b1, ln_weights_b1, config)
        pts_b2, strata_b2 = q_adapt.sample_halton(n)
        all_pts_matrix = np.vstack([pts_b1, pts_b2])

        for i2 in range(n):
            batches.append(2)
            strata.append(strata_b2[i2])
            all_pts_list.append(
                (float(pts_b2[i2, 0]), float(pts_b2[i2, 1]), float(pts_b2[i2, 2]), float(pts_b2[i2, 3]))
            )

        raw_pi0_b2 = tuple(callbacks.eval_pi0(pts_b2.copy(), observations))
        if len(raw_pi0_b2) != n:
            raise ValueError(f"第二批 eval_pi0 返回长度 {len(raw_pi0_b2)} 与粒子数 {n} 不一致")

        for i2, item2 in enumerate(raw_pi0_b2):
            ev2 = _coerce_pi0_eval(item2)
            pi0_evals.append(ev2)
            lp0_2 = float(ev2.ln_pi0)
            if ev2.valid and math.isfinite(lp0_2):
                raw_ln_pi0.append(lp0_2)
                working_pi0.append(lp0_2)
                fail_reasons.append(None)
                valid_pi0_b2_count += 1
            elif ev2.valid:
                raw_ln_pi0.append(-math.inf)
                working_pi0.append(-math.inf)
                trial_invalid_pi0_b2 += 1
                fail_reasons.append(record_reason(PI0_NONFINITE))
            else:
                raw_ln_pi0.append(-math.inf)
                working_pi0.append(-math.inf)
                trial_invalid_pi0_b2 += 1
                fail_reasons.append(record_reason(ev2.failure_reason or TRIAL_INVALID))

        # Reuse the single shared active_axes fixed in Batch 1 (never re-selected in Batch 2, line 951 & 987).
        ln_pi_lins.extend([-math.inf] * n)
        valid_b2_indices = tuple(n + i2 for i2 in range(n) if math.isfinite(working_pi0[n + i2]))
        if valid_b2_indices:
            lin_raw_b2 = tuple(
                callbacks.eval_linear(
                    valid_b2_indices,
                    all_pts_matrix[list(valid_b2_indices)].copy(),
                    active_axes,
                    observations,
                )
            )
            if len(lin_raw_b2) != len(valid_b2_indices):
                raise ValueError(
                    f"第二批 eval_linear 返回长度 {len(lin_raw_b2)} 与有效粒子数 {len(valid_b2_indices)} 不一致"
                )
            for gi, lin_item2 in zip(valid_b2_indices, lin_raw_b2):
                lev2 = _coerce_linear_eval(lin_item2)
                llin_2 = float(lev2.ln_pi_lin)
                if lev2.valid and math.isfinite(llin_2):
                    ln_pi_lins[gi] = llin_2
                    linear_ln_z[gi] = None if lev2.ln_z_lin is None else float(lev2.ln_z_lin)
                    valid_lin_b2_count += 1
                elif lev2.valid:
                    working_pi0[gi] = -math.inf
                    trial_invalid_linear_b2 += 1
                    fail_reasons[gi] = record_reason(LINEAR_ESTIMATE_NONFINITE)
                else:
                    working_pi0[gi] = -math.inf
                    trial_invalid_linear_b2 += 1
                    fail_reasons[gi] = record_reason(lev2.failure_reason or SLOPES_NONFINITE)

        # 3-component balance heuristic mixture density q_MIS^(2) over all 2N particles (line 987):
        final_total = 2 * n
        final_lq = [log_q_mis_batch2(proposal, q_adapt, all_pts_matrix[idx]) for idx in range(final_total)]

        # 临时读法：约定 12.2 第 4 条 985、987 行，触发第二批合并 2N 颗粒子后，在 2N 有效池（排除首批升级时已失效的
        # 粒子）上按 q_MIS^(2) 下的 W_n^(0,2) = exp(ln pi~_lin(n) - ln q_MIS^(2)(x~_n)) 重选最终升级集合 R = R^(2)，
        # 个数仍严格夹在 [1, ax_refine_max_nodes]；R^(2) 中已在首批升级过的粒子直接复用结果、不重调回调，仅对
        # R^(2) \ R_1 新粒子调升级回调；首批已升级有效但未进入 R^(2) 的粒子不再用其首批非线性值，统一退回
        # ln pi~_lin + delta_bar（delta_bar 仅在最终 R_ok 上按 q_MIS^(2) 下的 W_n^(0,2) 加权）。
        already_failed_r1 = {idx for idx in r_batch1_indices if not upgrade_outcomes[idx][0]}
        eligible_lins = [
            (-math.inf if idx in already_failed_r1 else ln_pi_lins[idx]) for idx in range(final_total)
        ]
        r_merged_target = select_upgrade_particles(
            eligible_lins, final_lq, cfg.ax_refine_mass_cover, cfg.ax_refine_max_nodes
        )
        r_batch1_set = set(r_batch1_indices)
        r_merged_set = set(r_merged_target)
        r_new = tuple(idx for idx in r_merged_target if idx not in r_batch1_set)
        r_upgrade_calls_batch2_new = len(r_new)
        r_reused_from_batch1 = sum(1 for idx in r_merged_target if idx in r_batch1_set)
        r_reverted_to_linear = sum(1 for idx in r_ok_b1 if idx not in r_merged_set)
        run_upgrades(r_new, all_pts_matrix)

        all_failed_upgrades = {idx for idx, outcome in upgrade_outcomes.items() if not outcome[0]}
        r_indices_tuple = r_merged_target
        final_r_ok, final_delta_bar, final_margs, final_ln_weights = _combine_pool_margins(
            ln_pi_lins,
            final_lq,
            r_indices_tuple,
            upgrade_outcomes,
            invalid_upgraded=all_failed_upgrades,
        )
        final_evidence, final_ess, final_norm_weights = evidence_and_ess(final_ln_weights, final_total, log_mult)

    r_set = set(r_indices_tuple)
    r_ok_set = set(final_r_ok)
    final_r_diags = tuple(
        UpgradeParticleDiag(
            particle_index=d.particle_index,
            batch=d.batch,
            x_tilde=d.x_tilde,
            valid=d.valid,
            status=d.status,
            failure_reason=d.failure_reason,
            ln_z_lin=d.ln_z_lin,
            ln_z_nl=d.ln_z_nl,
            nl_minus_lin=d.nl_minus_lin,
            grad_norm=d.grad_norm,
            z_star=d.z_star,
            in_final_r=(d.particle_index in r_set),
            in_final_r_ok=(d.particle_index in r_ok_set),
            stop_reason=d.stop_reason,
            q_rem_star=d.q_rem_star,
        )
        for d in r_diags_list
    )

    particles_out: list[ParticleRecord] = []
    for idx in range(final_total):
        marg_i = final_margs[idx]
        lw_i = final_ln_weights[idx]
        is_valid = math.isfinite(marg_i) and math.isfinite(lw_i)
        particles_out.append(
            ParticleRecord(
                index=idx,
                batch=batches[idx],
                stratum=strata[idx],
                x_tilde=all_pts_list[idx],
                valid=is_valid,
                status=STATUS_OK if is_valid else TRIAL_INVALID,
                failure_reason=None if is_valid else (fail_reasons[idx] or TRIAL_INVALID),
                ln_q_mis_batch1=lq_b1[idx] if idx < n else None,
                ln_q_mis=final_lq[idx],
                ln_pi0=raw_ln_pi0[idx],
                ln_pi_lin=ln_pi_lins[idx],
                ln_pi_marg=marg_i,
                ln_weight=lw_i,
                norm_weight=final_norm_weights[idx] if is_valid else 0.0,
                in_r=(idx in r_set),
                in_r_ok=(idx in r_ok_set),
            )
        )
    particles_tuple = tuple(particles_out)

    valid_final_indices = [idx for idx, p in enumerate(particles_tuple) if p.valid]
    failed_boundary = (len(valid_final_indices) == 0)

    if final_r_ok:
        rep_idx: int | None = max(final_r_ok, key=lambda i: (final_margs[i], -i))
        rep_uev = upgrade_evals_by_idx[rep_idx]
        rep_z_star = np.asarray(rep_uev.z_star, dtype=float).copy()
        rep_traj = rep_uev.trajectory if rep_uev.trajectory is not None else pi0_evals[rep_idx].trajectory
    elif valid_final_indices:
        rep_idx = max(valid_final_indices, key=lambda i: (ln_pi_lins[i], -i))
        rep_z_star = np.zeros(d_ax, dtype=float)
        rep_traj = pi0_evals[rep_idx].trajectory
    else:
        rep_idx = None
        rep_z_star = np.zeros(d_ax, dtype=float)
        rep_traj = None

    ref_particle = None if ref_idx is None else particles_tuple[ref_idx]
    rep_particle = None if rep_idx is None else particles_tuple[rep_idx]

    total_trial_invalid = (
        trial_invalid_pi0_b1
        + trial_invalid_pi0_b2
        + trial_invalid_active_select
        + trial_invalid_linear_b1
        + trial_invalid_linear_b2
        + trial_invalid_r_zero
        + trial_invalid_r_nonfinite
    )

    # 临时读法：约定 12.2 第 2 条 960-962 行与第 4 条 985、987 行中，两病 GN 三种终止计数在最终有效升级集合 final_r_ok
    # 上统计（与 r_ok_size 同口径；第一批升级有效但第二批移出 R^(2) 退回线性+偏移的粒子保留在 r_diagnostics 中并标
    # in_final_r=False，不计入最终 R_ok 的 GN 终止计数）。
    gn_stop_q_rem_tol = sum(
        1 for idx in final_r_ok if upgrade_evals_by_idx[idx].stop_reason == STOP_Q_REM_TOL
    )
    gn_stop_not_improved = sum(
        1 for idx in final_r_ok if upgrade_evals_by_idx[idx].stop_reason == STOP_NOT_IMPROVED
    )
    gn_stop_max_steps = sum(
        1 for idx in final_r_ok if upgrade_evals_by_idx[idx].stop_reason == STOP_MAX_STEPS
    )

    counts: dict[str, Any] = {
        "n_per_batch": n,
        "n_prior_batch1": proposal.n_prior,
        "n_local_batch1": proposal.n_local,
        "batches_run": 2 if should_adapt else 1,
        "adapted": bool(should_adapt),
        "loo": bool(loo),
        "total_particles": final_total,
        "valid_pi0_batch1": valid_pi0_b1_count,
        "valid_pi0_batch2": valid_pi0_b2_count,
        "valid_lin_batch1": valid_lin_b1_count,
        "valid_lin_batch2": valid_lin_b2_count,
        "valid_marg_particles": len(valid_final_indices),
        "r_batch1_size": len(r_batch1_indices),
        "r_size": len(r_indices_tuple),
        "r_ok_size": len(final_r_ok),
        "gn_stop_q_rem_tol": gn_stop_q_rem_tol,
        "gn_stop_not_improved": gn_stop_not_improved,
        "gn_stop_max_steps": gn_stop_max_steps,
        "r_upgrade_calls_batch1": r_upgrade_calls_batch1,
        "r_upgrade_calls_batch2_new": r_upgrade_calls_batch2_new,
        "r_upgrade_calls_total": r_upgrade_calls_batch1 + r_upgrade_calls_batch2_new,
        "r_reused_from_batch1": r_reused_from_batch1,
        "r_reverted_to_linear": r_reverted_to_linear,
        "trial_invalid": total_trial_invalid,
        "trial_invalid_pi0_batch1": trial_invalid_pi0_b1,
        "trial_invalid_pi0_batch2": trial_invalid_pi0_b2,
        "trial_invalid_active_select": trial_invalid_active_select,
        "trial_invalid_linear_batch1": trial_invalid_linear_b1,
        "trial_invalid_linear_batch2": trial_invalid_linear_b2,
        "trial_invalid_r_zero": trial_invalid_r_zero,
        "trial_invalid_r_nonfinite": trial_invalid_r_nonfinite,
        "trial_invalid_by_reason": dict(trial_invalid_by_reason),
        "failed_physical_boundary": bool(failed_boundary),
    }

    return DualISResult(
        d1_id=proposal.d1.disease_id,
        d2_id=proposal.d2.disease_id,
        same_disease=proposal.same_disease,
        loo=bool(loo),
        evidence=final_evidence,
        ess=final_ess,
        evidence_batch1=evidence_b1,
        ess_batch1=ess_b1,
        adapted=bool(should_adapt),
        total_particles=final_total,
        failed_physical_boundary=failed_boundary,
        delta_bar_batch1=delta_bar_b1,
        delta_bar=final_delta_bar,
        proposal=proposal,
        q_adapt=q_adapt,
        reference_particle_index=ref_idx,
        reference_particle=ref_particle,
        active_axes=active_axes,
        particles=particles_tuple,
        r_batch1_indices=r_batch1_indices,
        r_indices=r_indices_tuple,
        r_ok_indices=final_r_ok,
        r_diagnostics=final_r_diags,
        representative_particle_index=rep_idx,
        representative_particle=rep_particle,
        representative_z_star=rep_z_star,
        representative_trajectory=rep_traj,
        counts=counts,
    )


def evaluate_dual(
    d1: DiseasePriorSpec,
    d2: DiseasePriorSpec,
    local_spec: PathALocalSpec | PathBLocalSpec,
    callbacks: DualCallbacks,
    config: model_config.Config,
    *,
    e_max: float,
    observations: Any = None,
) -> DualISResult:
    """12.2 第 4 条 (lines 976-987): construct defensive proposal q_MIS for (d1, d2) and compute E(d1, d2) and ESS."""
    proposal = build_proposal(d1, d2, local_spec, config)
    return evaluate_dual_with_proposal(
        proposal,
        callbacks,
        config,
        e_max=e_max,
        observations=observations,
        loo=False,
    )


def evaluate_dual_loo(
    proposal: DualProposal,
    callbacks: DualCallbacks,
    config: model_config.Config,
    *,
    observations: Any = None,
) -> DualISResult:
    """12.4 第 5 条 LOO 款 (lines 1048-1049): reuse full-observation 2-component ``DualProposal`` on ``observations``
    without consulting ``E_max`` (adapts to 2N whenever Batch 1 ESS < ``dual_is_min_ess``)."""
    return evaluate_dual_with_proposal(
        proposal,
        callbacks,
        config,
        e_max=None,
        observations=observations,
        loo=True,
    )
