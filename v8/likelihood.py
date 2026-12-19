"""Predicted distribution and log-likelihood of an observation (写法约定 t5c §9, §1.1, §1.3).

Values (§1.1, §1.3): every name read gives the stored value.  A cell that is absent (§1.3) is read as physical
load 0: in a term or gate the absent part contributes its ``when_absent`` (0.0 when not written), a term all of
whose parts are absent contributes 0, a gate all of whose parts are absent gives its ``when_absent`` or the
default (0.0; inv_hill 1.0); in a continuous ``reads`` / ``expr`` an absent log cell is ln 0 = -inf, so that
``exp`` of it is 0.

Prediction: continuous gives the location mu (the median: both noise families are symmetric on the scale they
act on); binary p = p_min + (p_max - p_min) * sigmoid(intercept + sum w_k phi_k prod g) (§9 rule 1); ordinal the
latent score eta and P(level <= k) = sigmoid(c_k - eta) (cumulative logistic).  Each with its partial derivative
by every stored cell value (through derived quantities by the analytic chain of ``jacobian.derived_rows``).
One shape for every slope: ``Prediction.slope`` and ``State.row`` are (n,), over the stored cells only.
``derived_rows`` runs on over the outside inputs (columns n ..); those columns are left out here: nothing the
likelihood is asked about moves an input (the fit's unknowns act on the cells), and an input's own value is read
as it is.

Likelihood (§9 rules 2, 3): a number with ``resolution`` r is the rounding interval [y - r/2, y + r/2]
(probability by the CDF); without resolution, the density of the reading y in its unit; "< L" is P(Y <= L) and
"> U" is P(Y >= U) by the CDF (never the bound used as a value); binary "有/没有"; ordinal a level name.
``delay_h``: the reading at time t reflects the state at t - delay_h (``state_time``); the caller hands in that
state.  Nothing is clipped: a value outside a curve's or function's domain, mu <= 0 under ``on: log``, a scale
<= 0 make the observation not computable, said by name.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import stats
from scipy.special import expit, log_expit

from . import curves, expr
from .names import closest
from .observe import Noise, Observation



def sigmoid_slope(x):
    """σ'(x) written as exp(ln σ(x) + ln σ(−x)): the same number as σ(x)(1 − σ(x)), without the digits 1 − σ(x)
    loses once σ(x) is near 1 (x above ~18; s12 card 1 step 0, 12-15)."""
    return np.exp(log_expit(x) + log_expit(-x))


# ------------------------------------------------------------------ state ---

class State:
    """One person at one moment: stored cell values, which cells are there, input values; the derived quantities
    evaluated from them, and d(derived)/d(stored cells) by the analytic chain (``jacobian.derived_rows``, its first
    n columns: the cells; the input columns after them are left out, see the module text)."""

    def __init__(self, c, y: np.ndarray, present: np.ndarray, inputs: np.ndarray | None = None,
                 slopes: bool = True, t: float = 0.0):
        from . import algebra
        self.c, self.t = c, t
        self.n = c.n
        self.y, self.present = np.asarray(y, dtype=float), np.asarray(present, dtype=bool)
        self.inputs = np.zeros(len(c.inputs)) if inputs is None else np.asarray(inputs, dtype=float)
        self.cell, self.input, evaluator = _per_system(c)      # made once per compiled system, only read here
        self.derived: dict[str, float] = {}
        self.derived_bad: dict[str, str] = {}
        self.rows: dict[str, np.ndarray] = {}
        p = getattr(c, "algebra", None)
        if p is None or not len(p.derived):
            return
        ev = evaluator.evaluate(np.concatenate([self.y, self.inputs]),
                                           np.concatenate([~self.present, np.zeros(len(c.inputs), dtype=bool)]))
        for k, name in enumerate(p.derived):
            self.derived[name] = float(ev.v[p.first_slot + k])
        for prob in algebra.problems_at(c, ev, t, self.present):
            name = prob.where if prob.where in self.derived else None
            for k, dname in enumerate(p.derived):
                if p.places[k].file == prob.file and p.places[k].line == prob.line:
                    name = dname
            if name is not None:
                self.derived_bad.setdefault(name, prob.message)
        if slopes:
            from .jacobian import AnalyticJacobian
            jac = _jacobian(c)
            G, _ = jac.derived_rows(_Ev(ev))
            for k, name in enumerate(p.derived):
                self.rows[name] = np.asarray(G.get(p.first_slot + k, np.zeros(self.n)), dtype=float)[:self.n].copy()

    def absent(self, name: str) -> bool:
        i = self.cell.get(name)
        return i is not None and not self.present[i]

    def value(self, name: str) -> float:
        """Stored value (§1.1); an absent cell is physical load 0 (§1.3): 0 for linear, ln 0 = -inf for log."""
        i = self.cell.get(name)
        if i is not None:
            if self.present[i]:
                return float(self.y[i])
            return -math.inf if self.c.scale[i] == 1 else 0.0
        if name in self.input:
            return float(self.inputs[self.input[name]])
        return self.derived[name]

    def row(self, name: str) -> np.ndarray | None:
        """d(value)/d(stored cells); None for an input or an absent cell (not a state)."""
        i = self.cell.get(name)
        if i is not None:
            if not self.present[i]:
                return None
            r = np.zeros(self.n)
            r[i] = 1.0
            return r
        return self.rows.get(name)


@dataclass
class _Ev:
    algebra: object


_SYSTEMS: dict[int, tuple] = {}     # id(c) -> (c, cell index, input index, algebra.Evaluator or None); a few systems
SYSTEMS_KEPT = 8                    # systems kept (a walk reads a handful; not a model number)


def _per_system(c) -> tuple[dict, dict, object]:
    """What every State of one compiled system shares and never writes: the name -> index maps and the algebra's
    evaluator (``Rhs`` keeps one evaluator for all its evaluations in the same way)."""
    got = _SYSTEMS.get(id(c))
    if got is None or got[0] is not c:
        from . import algebra
        p = getattr(c, "algebra", None)
        got = (c, {name: i for i, name in enumerate(c.cells)}, {name: i for i, name in enumerate(c.inputs)},
               algebra.Evaluator(c) if p is not None and len(p.derived) else None)
        if len(_SYSTEMS) >= SYSTEMS_KEPT:
            _SYSTEMS.pop(next(iter(_SYSTEMS)))
        _SYSTEMS[id(c)] = got
    return got[1], got[2], got[3]


_JAC: dict[int, object] = {}


def _jacobian(c):
    from .jacobian import AnalyticJacobian
    from .rhs import Rhs
    key = id(c)
    if key not in _JAC:
        _JAC.clear()
        _JAC[key] = AnalyticJacobian(c, Rhs(c))
    return _JAC[key]


# ------------------------------------------------------------- prediction ---

@dataclass(frozen=True)
class Prediction:
    kind: str
    value: float                      # continuous: mu; binary: p; ordinal: eta
    slope: np.ndarray | None          # d value / d stored cells (None when not asked or not computable)
    probs: tuple[float, ...] = ()     # ordinal: P(level k)
    problem: str | None = None        # why it cannot be computed

    @property
    def ok(self) -> bool:
        return self.problem is None


class _Stop(Exception):
    pass


def _curve(name: str, x: float, params, who: str) -> float:
    if name in curves.DOMAIN_WORDS and curves.domain_bad(name, np.array([x]), np.array([params]))[0]:
        raise _Stop(f"{who}: {curves.DOMAIN_WORDS[name]}，读到 {x:.6g}")
    return float(expr._one(name, x, params))


def _slope(name: str, x: float, params) -> float:
    from .jacobian import curve_slope
    return float(curve_slope(name, x, params))


def _read(st: State, name: str, who: str) -> float:
    if name in st.derived_bad:
        raise _Stop(f"{who} 读的代数量 {name} 算不出来：{st.derived_bad[name]}")
    return st.value(name)


def _factor(st: State, f, curve: str, params, gate: bool, who: str, slopes: bool):
    """(value, d value / d cells or None, whether every part was absent) of a summed input through a curve."""
    parts = f.parts
    absent = [st.absent(p.name) for p in parts]
    if all(absent):
        if gate:
            v = f.when_absent if f.when_absent is not None else (1.0 if curve in curves.ABSENT_GATE_DEFAULT_ONE else 0.0)
            return v, (np.zeros(st.n) if slopes else None), True
        return 0.0, (np.zeros(st.n) if slopes else None), True
    total, dz = 0.0, (np.zeros(st.n) if slopes else None)
    for p, gone in zip(parts, absent):
        if gone:
            total += p.when_absent if p.when_absent is not None else 0.0
            continue
        x = _read(st, p.name, who)
        d = 1.0
        if p.curve is not None:
            d = _slope(p.curve, x, p.params) if slopes else 1.0
            x = _curve(p.curve, x, p.params, f"{who} 的 {p.name}")
        total += p.weight * x
        if slopes:
            r = st.row(p.name)
            if r is not None:
                dz += p.weight * d * r
    value = _curve(curve, total, params, who)
    if slopes:
        dz *= _slope(curve, total, params)
    return value, dz, False


def score(o: Observation, st: State, slopes: bool) -> tuple[float, np.ndarray | None]:
    """intercept + sum_k w_k phi_k prod g (binary probability's argument, ordinal latent score)."""
    eta, d = o.intercept, (np.zeros(st.n) if slopes else None)
    for k, t in enumerate(o.terms):
        who = f"{o.id} 的 terms[{k}]"
        phi, dphi, gone = _factor(st, t, t.curve, t.params, False, who, slopes)
        if gone:
            continue        # §1.3: the term contributes 0
        gs = [_factor(st, g, g.curve, g.params, True, f"{who} 的 gates[{m}]", slopes) for m, g in enumerate(t.gates)]
        prod = float(np.prod([g[0] for g in gs])) if gs else 1.0
        eta += t.weight * phi * prod
        if slopes:
            d += t.weight * prod * dphi
            for m, (gv, dg, _) in enumerate(gs):
                other = float(np.prod([g[0] for j, g in enumerate(gs) if j != m]))
                d += t.weight * phi * other * dg
    return eta, d


def location(o: Observation, st: State, slopes: bool) -> tuple[float, np.ndarray | None]:
    """mu of a continuous observation and its slope by the stored cells."""
    if o.reads is not None:
        v = _read(st, o.reads, o.id)
        r = st.row(o.reads)
        return v, ((np.zeros(st.n) if r is None else r.copy()) if slopes else None)
    loads = {name: _read(st, name, o.id) for name in o.tape.names}
    with np.errstate(all="ignore"):
        v, regs = expr.evaluate(o.tape, loads.__getitem__)
    for cname, x, row in expr.curve_inputs(o.tape, regs):
        if cname in curves.DOMAIN_WORDS and curves.domain_bad(cname, np.array([x]), np.array([row]))[0]:
            raise _Stop(f"{o.id}: 式子里 {curves.DOMAIN_WORDS[cname]}，读到 {x:.6g}")
    for fname, x in expr.math_inputs(o.tape, regs):
        if expr.math_domain_bad(fname, x):
            raise _Stop(f"{o.id}: 式子里 {expr.MATH_DOMAIN_WORDS[fname]}，读到 {x:.6g}")
    if not slopes:
        return v, None
    d = np.zeros(st.n)
    live = [name for name in o.tape.names if st.row(name) is not None]
    if live:
        from .jacobian import curve_slope
        grad = expr.gradient(o.tape, regs, curve_slope)
        for name in live:
            d += grad.get(name, 0.0) * st.row(name)
    return v, d


def predict(o: Observation, st: State, slopes: bool = True) -> Prediction:
    """The predicted distribution of one observation at one state (see the module text)."""
    try:
        if o.kind == "continuous":
            mu, d = location(o, st, slopes)
            if not math.isfinite(mu):
                raise _Stop(f"{o.id}: 预测值成了 {mu!r}，不是有限数")
            if o.noise.on == "log" and not mu > 0:
                raise _Stop(f"{o.id}: noise on: log 要预测值 > 0，算出来是 {mu:.6g}")
            return Prediction(o.kind, mu, d)
        eta, d = score(o, st, slopes)
        if not math.isfinite(eta):
            raise _Stop(f"{o.id}: 潜在分成了 {eta!r}，不是有限数")
        if o.kind == "binary":
            s = float(expit(eta))
            span = o.p_max - o.p_min
            return Prediction(o.kind, o.p_min + span * s, None if d is None else span * float(sigmoid_slope(eta)) * d)
        return Prediction(o.kind, eta, d, tuple(float(math.exp(x)) for x in level_logprobs(o, eta)))
    except _Stop as exc:
        return Prediction(o.kind, math.nan, None, problem=str(exc))


def state_time(o: Observation, t: float) -> float:
    """§9 rule 2: a finding at time t reflects the body at t - delay_h."""
    return t - o.delay_h


# ------------------------------------------------------------- likelihood ---

@dataclass(frozen=True)
class Reading:
    kind: str                  # value / below / above / yes / no / level
    value: float | None = None # value / below / above, in the observation's own unit
    level: str | None = None


YES = ("有", "yes", "positive", "+", "true")
NO = ("没有", "无", "no", "negative", "-", "false")


def reading(o: Observation, raw: Any, unit: str | None = None) -> Reading:
    """A case's reading as the program scores it.  Continuous: a number, "<x", ">x", "<" or ">" alone (then the
    file's detection limit); ``unit`` one of ``alt_units`` (value in the main unit = value * scale + offset).  Binary:
    True / False or 有 / 没有.  Ordinal: a level name."""
    if o.kind == "binary":
        if isinstance(raw, bool):
            return Reading("yes" if raw else "no")
        text = str(raw).strip().lower()
        if text in YES:
            return Reading("yes")
        if text in NO:
            return Reading("no")
        raise ValueError(f"{o.id}: 二值检查的读数要 有 / 没有，读到 {raw!r}")
    if o.kind == "ordinal":
        if raw in o.levels:
            return Reading("level", level=raw)
        raise ValueError(f"{o.id}: 等级要是 {' / '.join(o.levels)} 之一，读到 {raw!r}"
                         + (f"（最像：{closest(str(raw), list(o.levels))}）" if closest(str(raw), list(o.levels)) else ""))
    factor, offset = 1.0, 0.0
    if unit is not None and unit != o.unit:
        alt = {u: (sc, off) for u, sc, off in o.alt_units}
        if unit not in alt:
            raise ValueError(f"{o.id}: 单位 {unit} 不是 {o.unit}，也不在 alt_units 里")
        factor, offset = alt[unit]      # §9 rule 1: main = other * scale + offset
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return Reading("value", float(raw) * factor + offset)
    text = str(raw).strip()
    for sign, kind, limit in (("<", "below", o.lower), (">", "above", o.upper)):
        if text.startswith(sign):
            rest = text[1:].strip().lstrip("=").strip()
            if rest:
                return Reading(kind, float(rest) * factor + offset)
            if limit is None:
                raise ValueError(f"{o.id}: 读数写 {sign} 没写数，文件里也没有 detection_limit 的 {'lower' if sign == '<' else 'upper'}")
            return Reading(kind, limit)
    return Reading("value", float(text) * factor + offset)


_DISTS: dict = {}


def _dist(noise: Noise):
    """The frozen distribution of a noise (one per family and df, made once and reused: freezing builds a new
    object with its documentation every time, and a frozen distribution is only read)."""
    key = (noise.family, noise.df) if noise.family == "student_t" else (noise.family,)
    d = _DISTS.get(key)
    if d is None:
        d = _DISTS[key] = stats.t(noise.df) if noise.family == "student_t" else stats.norm()
    return d


def _dlogpdf(noise: Noise, z: float) -> float:
    if noise.family == "student_t":
        return -(noise.df + 1.0) * z / (noise.df + z * z)
    return -z


def _sigma(o: Observation, mu: float) -> tuple[float, float]:
    """(spread on the noise's own scale, its derivative by mu)."""
    n = o.noise
    if n.on == "linear" and n.scale_rel:
        t = n.scale_rel * mu
        # as written where (scale_rel mu)² is a number; a far trial point (a log cell carried up and read through
        # exp(...)) squares it past the floats (Python raises): there the same length without the square
        s = math.sqrt(n.scale ** 2 + t ** 2) if math.isfinite(t * t) else math.hypot(n.scale, t)
        return s, n.scale_rel ** 2 * mu / s
    return n.scale, 0.0


def _g(o: Observation, y: float) -> float:
    if o.noise.on == "log":
        return math.log(y) if y > 0 else -math.inf
    return y


def _z(o: Observation, y: float, mu: float) -> tuple[float, float]:
    """(z, dz/dmu) of a bound or value y."""
    s, ds = _sigma(o, mu)
    gy, gm = _g(o, y), _g(o, mu)
    dg = 1.0 / mu if o.noise.on == "log" else 1.0
    z = (gy - gm) / s
    if not math.isfinite(z):
        return z, 0.0
    return z, -dg / s - z * ds / s


def _log_between(dist, za: float, zb: float) -> float:
    """log(F(zb) - F(za)), za < zb, without losing the tails."""
    if za > 0:
        la, lb = dist.logsf(za), dist.logsf(zb)
        return float(la + np.log1p(-np.exp(lb - la)))
    la, lb = dist.logcdf(za), dist.logcdf(zb)
    return float(lb + np.log1p(-np.exp(la - lb)))


def _ratio(dist, z: float, logmass: float) -> float:
    """f(z) / mass, by logs."""
    if not math.isfinite(z):
        return 0.0
    return float(np.exp(dist.logpdf(z) - logmass))


def loglik(o: Observation, pred: Prediction, r: Reading) -> tuple[float, float]:
    """(log-likelihood of the reading, its derivative by the predicted value: mu / p / eta)."""
    if not pred.ok:
        raise ValueError(f"{o.id}: 预测算不出来：{pred.problem}")
    if o.kind == "binary":
        p = pred.value
        if r.kind not in ("yes", "no"):
            raise ValueError(f"{o.id}: 二值检查的读数要 有 / 没有")
        with np.errstate(divide="ignore"):
            if r.kind == "yes":
                return float(np.log(p)), (1.0 / p if p > 0 else math.inf)
            return float(np.log1p(-p)), (-1.0 / (1.0 - p) if p < 1 else -math.inf)
    if o.kind == "ordinal":
        if r.kind != "level" or r.level not in o.levels:
            raise ValueError(f"{o.id}: 等级要是 {' / '.join(o.levels)} 之一")
        return level_loglik(o, pred.value, o.levels.index(r.level))
    mu, dist = pred.value, _dist(o.noise)
    if r.kind == "below":
        z, dz = _z(o, r.value, mu)
        lm = float(dist.logcdf(z))
        return lm, _ratio(dist, z, lm) * dz
    if r.kind == "above":
        z, dz = _z(o, r.value, mu)
        lm = float(dist.logsf(z))
        return lm, -_ratio(dist, z, lm) * dz
    if r.kind != "value":
        raise ValueError(f"{o.id}: 连续检查的读数要一个数、<数 或 >数")
    y = r.value
    if o.resolution is not None:
        za, dza = _z(o, y - 0.5 * o.resolution, mu)
        zb, dzb = _z(o, y + 0.5 * o.resolution, mu)
        lm = _log_between(dist, za, zb)
        return lm, _ratio(dist, zb, lm) * dzb - _ratio(dist, za, lm) * dza
    if o.noise.on == "log" and not y > 0:
        return -math.inf, 0.0
    z, dz = _z(o, y, mu)
    s, ds = _sigma(o, mu)
    jac = math.log(y) if o.noise.on == "log" else 0.0
    return float(dist.logpdf(z)) - math.log(s) - jac, _dlogpdf(o.noise, z) * dz - ds / s


def _norm_dist():
    d = _DISTS.get(("normal",))
    if d is None:
        d = _DISTS[("normal",)] = stats.norm()
    return d


def _wide_log_between(dist, za: float, zb: float) -> float:
    """log(Phi(zb) - Phi(za)) on the standard normal wide distribution without losing the tails."""
    if not (zb > za):
        return -math.inf
    if za > 0.0:
        la, lb = float(dist.logsf(za)), float(dist.logsf(zb))
        if la == -math.inf or lb >= la:
            return -math.inf
        return float(la + np.log1p(-np.exp(lb - la)))
    la, lb = float(dist.logcdf(za)), float(dist.logcdf(zb))
    if lb == -math.inf or la >= lb:
        return -math.inf
    return float(lb + np.log1p(-np.exp(la - lb)))


def wide_loglik(
    o: Observation,
    r: Reading,
    mu0: float,
    wide_log_sd: float,
    wide_lin_mult: float,
) -> float:
    """写法约定 t6r 第 9 节细则 2（812-818 行）：连续量参考宽分布（正态）对数似然 ln p_wide(y)。"""
    if o.kind != "continuous":
        raise ValueError(f"{o.id}: wide_loglik 只用于连续检查，读到 {o.kind!r}")
    if isinstance(mu0, bool) or not isinstance(mu0, (int, float)) or not math.isfinite(float(mu0)):
        raise ValueError(f"{o.id}: 宽分布中心 mu0 须为有限实数，读到 {mu0!r}")
    if (
        isinstance(wide_log_sd, bool)
        or not isinstance(wide_log_sd, (int, float))
        or not (math.isfinite(float(wide_log_sd)) and float(wide_log_sd) > 0.0)
    ):
        raise ValueError(f"surprise_wide_log_sd 须为有限正实数（> 0），读到 {wide_log_sd!r}")
    if (
        isinstance(wide_lin_mult, bool)
        or not isinstance(wide_lin_mult, (int, float))
        or not (math.isfinite(float(wide_lin_mult)) and float(wide_lin_mult) > 0.0)
    ):
        raise ValueError(f"surprise_wide_lin_mult 须为有限正实数（> 0），读到 {wide_lin_mult!r}")

    mu0_f = float(mu0)
    norm_dist = _norm_dist()
    is_log = o.noise.on == "log"
    if is_log:
        if not (mu0_f > 0.0):
            raise ValueError(f"{o.id}: on: log 的宽分布中心 mu0 须 > 0，读到 {mu0!r}")
        center_g = math.log(mu0_f)
        s_wide = float(wide_log_sd)
    else:
        s0, _ = _sigma(o, mu0_f)
        center_g = mu0_f
        s_wide = float(wide_lin_mult) * s0
        if not (math.isfinite(s_wide) and s_wide > 0.0):
            raise ValueError(f"{o.id}: 宽分布标准差非有限正数：{s_wide!r}")

    if r.kind == "below":
        zw = (_g(o, float(r.value)) - center_g) / s_wide
        return float(norm_dist.logcdf(zw))
    if r.kind == "above":
        zw = (_g(o, float(r.value)) - center_g) / s_wide
        return float(norm_dist.logsf(zw))
    if r.kind != "value":
        raise ValueError(f"{o.id}: 连续检查的读数要一个数、<数 或 >数")
    y = float(r.value)
    if o.resolution is not None:
        half_res = 0.5 * float(o.resolution)
        za = (_g(o, y - half_res) - center_g) / s_wide
        zb = (_g(o, y + half_res) - center_g) / s_wide
        return _wide_log_between(norm_dist, za, zb)
    if is_log and not (y > 0.0):
        return -math.inf
    zw = (_g(o, y) - center_g) / s_wide
    jac = math.log(y) if is_log else 0.0
    return float(norm_dist.logpdf(zw)) - math.log(s_wide) - jac


def loglik_mix(
    o: Observation,
    pred: Prediction,
    r: Reading,
    eps: float,
    mu0: float | None,
    wide_log_sd: float,
    wide_lin_mult: float,
) -> tuple[float, float, float]:
    """写法约定 t6r 第 9 节细则 2（812-818 行）：单条读数混合宽尾对数似然。

    返回 ``(ln p_mix, d ln p_mix / d pred.value = gamma * d ln p_model, gamma)``。
    ``binary`` / ``ordinal``、``eps == 0``、显式跳过宽尾（``mu0 is None``）以及 ``on: log`` 且 ``mu0 <= 0`` 或非有限时，
    不加宽尾（``gamma == 1.0``），前两项与 ``loglik(o, pred, r)`` 逐位相同。
    """
    if (
        isinstance(eps, bool)
        or not isinstance(eps, (int, float))
        or not (math.isfinite(float(eps)) and 0.0 <= float(eps) < 1.0)
    ):
        raise ValueError(f"surprise_eps 须满足 0.0 <= eps < 1.0，读到 {eps!r}")
    if (
        isinstance(wide_log_sd, bool)
        or not isinstance(wide_log_sd, (int, float))
        or not (math.isfinite(float(wide_log_sd)) and float(wide_log_sd) > 0.0)
    ):
        raise ValueError(f"surprise_wide_log_sd 须为有限正实数（> 0），读到 {wide_log_sd!r}")
    if (
        isinstance(wide_lin_mult, bool)
        or not isinstance(wide_lin_mult, (int, float))
        or not (math.isfinite(float(wide_lin_mult)) and float(wide_lin_mult) > 0.0)
    ):
        raise ValueError(f"surprise_wide_lin_mult 须为有限正实数（> 0），读到 {wide_lin_mult!r}")

    eps_f = float(eps)
    ln_p_model, d_model = loglik(o, pred, r)
    if o.kind != "continuous" or mu0 is None:
        return ln_p_model, d_model, 1.0
    if isinstance(mu0, bool) or not isinstance(mu0, (int, float)):
        raise ValueError(f"{o.id}: 宽分布中心 mu0 须为实数或 None，读到 {mu0!r}")
    mu0_f = float(mu0)
    if o.noise.on == "log":
        if not (math.isfinite(mu0_f) and mu0_f > 0.0):
            return ln_p_model, d_model, 1.0
    elif not math.isfinite(mu0_f):
        raise ValueError(f"{o.id}: on: linear 的宽分布中心 mu0 须为有限实数（跳过宽尾传 None），读到 {mu0!r}")

    if eps_f == 0.0:
        return ln_p_model, d_model, 1.0

    ln_p_wide = wide_loglik(o, r, mu0_f, float(wide_log_sd), float(wide_lin_mult))
    if math.isnan(ln_p_model) or math.isnan(ln_p_wide):
        return math.nan, math.nan, math.nan
    a = math.log1p(-eps_f) + ln_p_model
    b = math.log(eps_f) + ln_p_wide
    if a == -math.inf and b == -math.inf:
        return -math.inf, 0.0, 1.0
    hi = a if a >= b else b
    lo = b if a >= b else a
    if hi == math.inf:
        return math.inf, math.nan, math.nan
    ln_p_mix = hi + math.log1p(math.exp(lo - hi))
    gamma = math.exp(a - ln_p_mix)
    if a == -math.inf and math.isfinite(ln_p_mix) and gamma == 0.0:
        d_mix = 0.0
    else:
        d_mix = gamma * d_model
    return ln_p_mix, d_mix, gamma


def level_logprobs(o: Observation, eta: float) -> list[float]:
    return [level_loglik(o, eta, k)[0] for k in range(len(o.levels))]


def level_loglik(o: Observation, eta: float, k: int) -> tuple[float, float]:
    """log P(level k) under P(Y <= j) = sigmoid(c_j - eta), and its derivative by eta."""
    c, last = o.cutpoints, len(o.levels) - 1
    if k == 0:
        a = c[0] - eta
        return float(log_expit(a)), -float(expit(-a))
    if k == last:
        b = c[-1] - eta
        return float(log_expit(-b)), float(expit(b))
    a, b = c[k] - eta, c[k - 1] - eta
    if b > 0:
        la, lb = log_expit(-b), log_expit(-a)          # sigma(a) - sigma(b) = sigma(-b) - sigma(-a)
    else:
        la, lb = log_expit(a), log_expit(b)
    lp = float(la + np.log1p(-np.exp(lb - la)))
    # d ln p / d eta = sigma'(b) / p - sigma'(a) / p with ln sigma'(x) = ln sigma(x) + ln sigma(-x), each term an
    # ordinary number.  Written as sigma(x)(1 - sigma(x)) the slope lost digits once sigma(x) neared 1 (eta 18 to 37
    # below the cut points: about 1e-16 e^x relative), all of them where it rounded to 1 (slope 0 where it is about
    # 1), and dp * e^(-ln p) was 0 * inf where ln p is below about -709 (run9 12-15; one writing everywhere since
    # s12 card 1 step 0).
    lsa = float(log_expit(a) + log_expit(-a))
    lsb = float(log_expit(b) + log_expit(-b))
    return lp, math.exp(lsb - lp) - math.exp(lsa - lp)
