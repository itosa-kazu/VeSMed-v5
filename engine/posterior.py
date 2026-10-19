"""逆方向（诊断）：拿观察到的轨迹，反推"哪个故事 + 空格填什么"，并判断是否都不像。

似然按"项"分块（同一项的多次观察是一块）：
- continuous 项：这个病人要么"动了"（故事曲线，权重 fraction_affected），要么"没动"（健康），要么"都不像"（健康中点 + 宽尾）。
  三种成分各自是整条轨迹的联合高斯，同一项相邻几天的残差按 AR(1) 相关（相关时间常数 AR_TAU_DAYS），
  所以每天抽一次血不会被当成互相独立的十张票。"动没动"是按病人决定的，不是按每条观察决定的。
- 只知道"低于/高于阈值"的派生标志：单条独立处理（区间概率）。
- binary 项：p = 健康患病率 + (p_present − 健康患病率) × r(t)，夹到 [0.05, 0.95]；有/无都计分，逐条独立。
- 没观察到的项不计分。

像不像单独判（后验是相对的）：取该故事最佳填法，按同一个模型模拟几百份同样采样日的假数据（每份也重新挑最佳填法），
看真实数据的离谱程度排第几。判决只看故事声称要解释的项；故事说"不动"却离健康很远的项列为"故事外的残余发现"。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from vocab.vocab import Vocab

from .generator import DEV_FRAC, curves, free_grid, healthy_mu, model_sigma, obs_sigma, total_sigma_healthy, total_sigma_story
from .schema import Observation, Patient, Story

DEFAULT_ALPHA = 0.02
EPS_WIDE = 0.05          # 每个连续项"都不像"成分的权重
SIGMA_OUT_LOG = 2.5
SIGMA_OUT_LIN_MULT = 8.0
AR_TAU_DAYS = 1.0        # 逐日抖动的相关时间常数
DEV_TAU_DAYS = 5.0       # 病人级"形状偏离"的相关时间常数（曲线本身只精确到蒸馏范围声明的程度）
LOG_BF_UNKNOWN = math.log(10.0)  # 最佳故事相对"未知"零模型的 Bayes factor 门槛（BF>10 惯例）
P_CLAMP = (0.05, 0.95)
LOG2PI = math.log(2 * math.pi)


def _logsumexp(a: np.ndarray, axis: int = -1) -> np.ndarray:
    m = np.max(a, axis=axis, keepdims=True)
    return (m + np.log(np.sum(np.exp(a - m), axis=axis, keepdims=True))).squeeze(axis)


def _erf(x):
    # Abramowitz–Stegun 7.1.26，误差 < 1.5e-7；避免依赖 scipy
    sign = np.sign(x)
    ax = np.abs(x)
    t = 1.0 / (1.0 + 0.3275911 * ax)
    y = 1.0 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-ax * ax)
    return sign * y


def _norm_logcdf(x, mu, s):
    return np.log(np.clip(0.5 * (1.0 + _erf((x - mu) / (s * math.sqrt(2.0)))), 1e-12, 1.0))


# ---------------------------------------------------------------- 观察分块


@dataclass
class Comp:
    """一个成分的联合协方差：
    Σ = s_off² · 11ᵀ（病人级持久偏移）+ s_dev² · C_AR(τ=5d)（病人级形状偏离）+ s_jit² · C_AR(τ=1d)（逐日抖动）。"""

    L: np.ndarray
    logdet: float


def _make_comp(days: np.ndarray, s_off: float, s_dev: float, s_jit: float) -> Comp:
    n = len(days)
    dt = np.abs(days[:, None] - days[None, :])
    sigma = (s_off ** 2) * np.ones((n, n)) + (s_dev ** 2) * np.exp(-dt / DEV_TAU_DAYS) + (s_jit ** 2) * np.exp(-dt / AR_TAU_DAYS) + 1e-9 * np.eye(n)
    L = np.linalg.cholesky(sigma)
    return Comp(L, float(2.0 * np.sum(np.log(np.diag(L)))))


@dataclass
class ContBlock:
    """一个 continuous 项的全部数值观察。"""

    item: str
    idx: list[int]          # 在 obs 列表中的位置
    days: np.ndarray        # [n]
    x: np.ndarray           # [n] 打分空间
    mu_s: np.ndarray        # [G, n] 故事曲线
    s_s: float              # 单点总噪声（报告用）
    frac: float
    mu_h: float
    s_h: float
    s_out: float
    comp_s: Comp            # 故事成分协方差
    comp_h: Comp            # 健康成分
    comp_o: Comp            # 宽尾成分
    claimed: bool

    @staticmethod
    def _joint(X: np.ndarray, mu, comp: Comp) -> np.ndarray:
        """X: [..., n]; mu: 可广播到 X 的均值。返回 [...] 联合高斯对数密度。"""
        r = X - mu
        shp = r.shape
        flat = r.reshape(-1, shp[-1]).T                      # [n, M]
        w = np.linalg.solve(comp.L, flat)                    # L^{-1} r
        q = np.sum(w * w, axis=0).reshape(shp[:-1])
        n = shp[-1]
        return -0.5 * q - 0.5 * comp.logdet - 0.5 * n * LOG2PI

    def loglik(self, X: np.ndarray) -> np.ndarray:
        """X: [R, n] → [R, G]。"""
        R = X.shape[0]
        G = self.mu_s.shape[0]
        ls = self._joint(X[:, None, :], self.mu_s[None, :, :], self.comp_s)         # [R, G]
        lh = self._joint(X, self.mu_h, self.comp_h)[:, None]                         # [R, 1]
        lo = self._joint(X, self.mu_h, self.comp_o)[:, None]                         # [R, 1]
        f = self.frac
        comps = np.stack([
            math.log(max(f * (1 - EPS_WIDE), 1e-12)) + ls,
            math.log(max((1 - f) * (1 - EPS_WIDE), 1e-12)) + np.broadcast_to(lh, (R, G)),
            math.log(EPS_WIDE) + np.broadcast_to(lo, (R, G)),
        ], axis=-1)
        return _logsumexp(comps, axis=-1)

    def sample(self, g: int, n_rep: int, rng: np.random.Generator) -> np.ndarray:
        """从填法 g 的预测分布抽 n_rep 份 [n_rep, n]。
        只从"动了 / 没动"两个成分抽，不抽宽尾：宽尾只用来让排名时一条离谱观察扣分有限；
        若假数据也含宽尾，模型等于宣布自己 5% 的项"怎样都行"，拟合检验就永远不会不过。"""
        n = len(self.days)
        u = rng.random(n_rep)
        z = rng.standard_normal((n_rep, n))
        story = self.mu_s[g][None, :] + z @ self.comp_s.L.T
        healthy = self.mu_h + z @ self.comp_h.L.T
        return np.where((u < self.frac)[:, None], story, healthy)


@dataclass
class IndepBlock:
    """逐条独立的观察：binary（kind 2）与截断连续（kind 1）。"""

    kind: np.ndarray   # [m]
    idx: list[int]
    x: np.ndarray      # [m]
    thr: np.ndarray
    below: np.ndarray
    mu_s: np.ndarray   # [G, m]
    s_s: np.ndarray    # [m]
    frac: np.ndarray
    mu_h: np.ndarray
    s_h: np.ndarray
    s_out: np.ndarray
    p: np.ndarray      # [G, m]
    items: list[str]
    claimed: np.ndarray  # [m] bool

    def loglik(self, X: np.ndarray, mask: np.ndarray | None = None) -> np.ndarray:
        """X: [R, m] → [R, G]。mask 选择参与的列。"""
        sel = np.arange(len(self.kind)) if mask is None else np.where(mask)[0]
        R = X.shape[0]
        G = self.mu_s.shape[0]
        out = np.zeros((R, G))
        cens = [i for i in sel if self.kind[i] == 1]
        binr = [i for i in sel if self.kind[i] == 2]
        if cens:
            cens = np.array(cens)
            d = X[:, None, cens]
            thr = self.thr[cens]
            bl = self.below[cens]

            def _lp(mu, s):
                lc = _norm_logcdf(thr, mu, s)
                lt = np.log(np.clip(1.0 - np.exp(lc), 1e-12, 1.0))
                return np.where(bl > 0.5, lc, lt), np.where(bl > 0.5, lt, lc)

            bs, ns = _lp(self.mu_s[None, :, cens], self.s_s[cens])
            bh, nh = _lp(self.mu_h[cens], self.s_h[cens])
            bo, no = _lp(self.mu_h[cens], self.s_out[cens])
            f = self.frac[cens]

            def _mix(a_s, a_h, a_o):
                return _logsumexp(np.stack([
                    np.log(np.maximum(f * (1 - EPS_WIDE), 1e-12)) + a_s,
                    np.log(np.maximum((1 - f) * (1 - EPS_WIDE), 1e-12)) + np.broadcast_to(a_h, a_s.shape),
                    math.log(EPS_WIDE) + np.broadcast_to(a_o, a_s.shape),
                ], axis=-1), axis=-1)

            out += np.where(d > 0.5, _mix(bs, bh, bo), _mix(ns, nh, no)).sum(axis=-1)
        if binr:
            binr = np.array(binr)
            xb = X[:, None, binr]
            pb = self.p[None, :, binr]
            out += (xb * np.log(pb) + (1 - xb) * np.log(1 - pb)).sum(axis=-1)
        return out

    def sample(self, g: int, n_rep: int, rng: np.random.Generator) -> np.ndarray:
        m = len(self.kind)
        X = np.zeros((n_rep, m))
        for i in range(m):
            if self.kind[i] == 2:
                X[:, i] = (rng.random(n_rep) < self.p[g, i]).astype(float)
            else:
                u = rng.random(n_rep)
                z = rng.standard_normal(n_rep)
                v = np.where(u < self.frac[i], self.mu_s[g, i] + self.s_s[i] * z, self.mu_h[i] + self.s_h[i] * z)
                X[:, i] = ((v < self.thr[i]) if self.below[i] > 0.5 else (v >= self.thr[i])).astype(float)
        return X


@dataclass
class Blocks:
    obs: list[Observation]
    cont: list[ContBlock]
    indep: IndepBlock | None
    G: int

    def loglik(self, cont_X: list[np.ndarray] | None = None, indep_X: np.ndarray | None = None, claimed_only: bool = False, only_item: str | None = None) -> np.ndarray:
        """返回 [R, G]。cont_X[k] 对应 self.cont[k]（None = 真实数据，R=1）。"""
        R = 1 if cont_X is None and indep_X is None else (cont_X[0].shape[0] if cont_X else indep_X.shape[0])
        out = np.zeros((R, self.G))
        for k, b in enumerate(self.cont):
            if claimed_only and not b.claimed:
                continue
            if only_item is not None and b.item != only_item:
                continue
            X = b.x[None, :] if cont_X is None else cont_X[k]
            out += b.loglik(X)
        if self.indep is not None:
            mask = np.ones(len(self.indep.kind), dtype=bool)
            if claimed_only:
                mask &= self.indep.claimed
            if only_item is not None:
                mask &= np.array([it == only_item for it in self.indep.items])
            if mask.any():
                X = self.indep.x[None, :] if indep_X is None else indep_X
                out += self.indep.loglik(X, mask)
        return out

    def sample(self, g: int, n_rep: int, rng: np.random.Generator):
        cont_X = [b.sample(g, n_rep, rng) for b in self.cont]
        indep_X = self.indep.sample(g, n_rep, rng) if self.indep is not None else None
        return cont_X, indep_X

    def items(self) -> list[str]:
        s = [b.item for b in self.cont]
        if self.indep is not None:
            s += self.indep.items
        return sorted(set(s))

    def null_loglik(self) -> float:
        """"未知"零模型：每个连续项水平任意（宽尾偏移）、形状只有健康程度的起伏；二值项 p=0.5；截断项按宽尾算。
        与故事无关，用来问"最佳故事比'不知道是什么病'好多少"。"""
        ll = 0.0
        for b in self.cont:
            ll += float(ContBlock._joint(b.x[None, :], b.mu_h, b.comp_o)[0])
        if self.indep is not None:
            I = self.indep
            for j in range(len(I.kind)):
                if I.kind[j] == 2:
                    ll += math.log(0.5)
                else:
                    lc = float(_norm_logcdf(np.array([I.thr[j]]), I.mu_h[j], I.s_out[j])[0])
                    lt = math.log(max(1.0 - math.exp(lc), 1e-12))
                    ll += (lc if I.below[j] > 0.5 else lt)
        return ll


def _obs_list(patient: Patient, vocab: Vocab) -> list[Observation]:
    out = []
    for o in patient.observations:
        if o.item not in vocab.items:
            continue
        it = vocab.items[o.item]
        if it.kind == "binary":
            if o.value is None:
                continue
            out.append(o)
        else:
            if o.censor is None and (o.value is None or (it.log_scale and o.value + it.log_offset <= 0)):
                continue
            out.append(o)
    return out


def _is_claimed(story: Story, item: str) -> bool:
    ro = story.readout(item)
    return ro is not None and ro.effect != "none"


def build_blocks(story: Story, vocab: Vocab, patient: Patient, obs: list[Observation], grid: list[dict[str, float]]) -> Blocks:
    G = len(grid)
    t1 = patient.now() + 1.0
    curve_cache = [curves(story, vocab, patient, free, t1=t1) for free in grid]
    # continuous 数值观察按项分块
    cont_idx: dict[str, list[int]] = {}
    indep_idx: list[int] = []
    for i, o in enumerate(obs):
        it = vocab.items[o.item]
        if it.kind != "binary" and o.censor is None:
            cont_idx.setdefault(o.item, []).append(i)
        else:
            indep_idx.append(i)
    cont_blocks: list[ContBlock] = []
    for item, idx in cont_idx.items():
        it = vocab.items[item]
        ro = story.readout(item)
        days = np.array([obs[i].day for i in idx], dtype=float)
        x = np.array([it.transform(float(obs[i].value)) for i in idx])
        mu_s = np.stack([c.at_z(item, days) for c in curve_cache])            # [G, n]
        s_jit = obs_sigma(it)
        s_off_s = model_sigma(it, ro)
        s_off_h = it.healthy_sigma()
        s_out = SIGMA_OUT_LOG if it.log_scale else SIGMA_OUT_LIN_MULT * it.healthy_sigma()
        cont_blocks.append(ContBlock(
            item=item, idx=idx, days=days, x=x, mu_s=mu_s,
            s_s=total_sigma_story(it, ro),
            frac=ro.fraction_affected if (ro is not None and ro.effect in ("up", "down")) else 1.0,
            mu_h=healthy_mu(it), s_h=total_sigma_healthy(it),
            s_out=s_out,
            comp_s=_make_comp(days, s_off_s, DEV_FRAC * s_off_s, s_jit),
            comp_h=_make_comp(days, s_off_h, DEV_FRAC * s_off_h, s_jit),
            comp_o=_make_comp(days, s_out, DEV_FRAC * s_off_h, s_jit),  # 零模型：水平任意，但形状只允许健康程度的起伏
            claimed=_is_claimed(story, item),
        ))
    indep = None
    if indep_idx:
        m = len(indep_idx)
        kind = np.zeros(m, dtype=int)
        x = np.zeros(m)
        thr = np.zeros(m)
        below = np.ones(m)
        s_s = np.ones(m)
        frac = np.ones(m)
        mu_h = np.zeros(m)
        s_h = np.ones(m)
        s_out = np.ones(m)
        mu_s = np.zeros((G, m))
        p = np.full((G, m), 0.5)
        items = []
        claimed = np.zeros(m, dtype=bool)
        for j, i in enumerate(indep_idx):
            o = obs[i]
            it = vocab.items[o.item]
            ro = story.readout(o.item)
            items.append(o.item)
            claimed[j] = _is_claimed(story, o.item)
            day = np.array([o.day])
            if it.kind == "binary":
                kind[j] = 2
                x[j] = float(o.value)
                for g, c in enumerate(curve_cache):
                    p[g, j] = float(np.clip(c.at_p(o.item, day)[0], P_CLAMP[0], P_CLAMP[1]))
            else:
                kind[j] = 1
                thr[j] = it.transform(o.censor[1])
                below[j] = 1.0 if o.censor[0] == "below" else 0.0
                x[j] = 1.0
                s_s[j] = total_sigma_story(it, ro)
                frac[j] = ro.fraction_affected if (ro is not None and ro.effect in ("up", "down")) else 1.0
                mu_h[j] = healthy_mu(it)
                s_h[j] = total_sigma_healthy(it)
                s_out[j] = SIGMA_OUT_LOG if it.log_scale else SIGMA_OUT_LIN_MULT * it.healthy_sigma()
                for g, c in enumerate(curve_cache):
                    mu_s[g, j] = float(c.at_z(o.item, day)[0])
        indep = IndepBlock(kind, indep_idx, x, thr, below, mu_s, s_s, frac, mu_h, s_h, s_out, p, items, claimed)
    return Blocks(obs, cont_blocks, indep, G)


# ---------------------------------------------------------------- 拟合


@dataclass
class StoryFit:
    story_id: str
    n_obs: int
    grid: list[dict[str, float]]
    log_lik_grid: np.ndarray
    log_post_grid: np.ndarray
    log_marginal: float
    map_free: dict[str, float]
    map_log_lik: float
    residuals: list[tuple[str, float, float, float]]  # (item, day, 观察值打分空间, 标准化残差；binary 用 p 代替)
    per_obs_ll: list[tuple[str, float, float]]       # (item, day, 该项/该条在 MAP 下的对数似然，连续项按块平均到每条并减去峰值密度常数)
    ppc_stat: float = float("nan")
    ppc_p: float = float("nan")                       # 全局（所有观察）
    ppc_p_claimed: float = float("nan")               # 只看故事声称要解释的项；用于判决
    ppc_p_by_item: dict[str, float] = field(default_factory=dict)
    worst_claimed_item: str = ""
    unexplained: list[tuple[str, float, float]] = field(default_factory=list)  # 故事说"不动"但观察离健康很远的 (item, day, z)
    null_log_lik: float = float("nan")                # "未知"零模型的对数似然（与故事无关）

    def log_bf_vs_unknown(self) -> float:
        return self.log_marginal - self.null_log_lik

    def free_posterior(self, name: str) -> dict[float, float]:
        out: dict[float, float] = {}
        for g, lp in zip(self.grid, self.log_post_grid):
            out[g[name]] = out.get(g[name], 0.0) + math.exp(lp)
        return out


def fit_story(story: Story, vocab: Vocab, patient: Patient, rng: np.random.Generator | None = None, ppc_n: int = 200) -> StoryFit:
    obs = _obs_list(patient, vocab)
    grid = free_grid(story)
    B = build_blocks(story, vocab, patient, obs, grid)
    ll = B.loglik()[0]
    log_prior = -math.log(len(grid))
    log_marg = float(_logsumexp(ll + log_prior))
    log_post = ll + log_prior - log_marg
    g = int(np.argmax(ll))
    residuals: list[tuple[str, float, float, float]] = []
    per_obs: list[tuple[str, float, float]] = []
    unexplained: list[tuple[str, float, float]] = []
    for b in B.cont:
        n = len(b.idx)
        blk_ll = float(b.loglik(b.x[None, :])[0, g]) + 0.5 * b.comp_s.logdet + 0.5 * n * LOG2PI
        for k, i in enumerate(b.idx):
            z = float((b.x[k] - b.mu_s[g, k]) / b.s_s)
            residuals.append((b.item, b.days[k], float(b.x[k]), z))
            per_obs.append((b.item, b.days[k], blk_ll / n))
            if not b.claimed:
                zh = float((b.x[k] - b.mu_h) / b.s_h)
                if abs(zh) > 3.0:
                    unexplained.append((b.item, b.days[k], zh))
    if B.indep is not None:
        for j, i in enumerate(B.indep.idx):
            o = obs[i]
            mask = np.zeros(len(B.indep.kind), dtype=bool)
            mask[j] = True
            l = float(B.indep.loglik(B.indep.x[None, :], mask)[0, g])
            if B.indep.kind[j] == 2:
                residuals.append((o.item, o.day, float(B.indep.x[j]), float(B.indep.p[g, j])))
                if not B.indep.claimed[j] and B.indep.x[j] > 0.5 and vocab.items[o.item].healthy_prevalence < 0.05:
                    unexplained.append((o.item, o.day, float("inf")))
            per_obs.append((o.item, o.day, l))
    fit = StoryFit(story.story_id, len(obs), grid, ll, log_post, log_marg, grid[g], float(ll[g]), residuals, per_obs, unexplained=unexplained, null_log_lik=B.null_loglik())
    if ppc_n > 0 and obs:
        rng = rng or np.random.default_rng(0)
        cont_X, indep_X = B.sample(g, ppc_n, rng)
        # 全局
        T_obs = -2.0 * float(ll[g])
        T_rep = -2.0 * np.max(B.loglik(cont_X, indep_X), axis=1)
        fit.ppc_stat = T_obs
        fit.ppc_p = float(np.mean(T_rep >= T_obs))
        # 只看声称项（全局统计量，复制数据也重新挑最佳填法）
        claimed_items = [it for it in B.items() if _is_claimed(story, it)]
        if claimed_items:
            t_obs = -2.0 * float(np.max(B.loglik(claimed_only=True)[0]))
            t_rep = -2.0 * np.max(B.loglik(cont_X, indep_X, claimed_only=True), axis=1)
            fit.ppc_p_claimed = float(np.mean(t_rep >= t_obs))
            for item in claimed_items:
                t_o = -2.0 * float(B.loglik(only_item=item)[0, g])
                t_r = -2.0 * B.loglik(cont_X, indep_X, only_item=item)[:, g]
                fit.ppc_p_by_item[item] = float(np.mean(t_r >= t_o))
            fit.worst_claimed_item = min(fit.ppc_p_by_item, key=fit.ppc_p_by_item.get)
        else:
            fit.ppc_p_claimed = 1.0
    return fit


@dataclass
class PosteriorResult:
    fits: dict[str, StoryFit]
    story_post: dict[str, float]
    alpha: float
    fits_ok: dict[str, bool] = field(default_factory=dict)
    verdict: str = ""
    reason_cn: str = ""
    # 树：叶子按 parent 分组（没有 parent 的叶子自成一组）。父层的后验 = 组内叶子后验之和；
    # 父层 identified = 组后验 ≥ 0.9 且组内至少一叶通过两道检验。叶层 split 而父层 identified 就是"病定了、亚型没定"。
    group_of: dict[str, str] = field(default_factory=dict)
    group_post: dict[str, float] = field(default_factory=dict)
    group_ok: dict[str, bool] = field(default_factory=dict)
    verdict_group: str = ""
    reason_group_cn: str = ""

    def entropy(self) -> float:
        return float(-sum(p * math.log(p) for p in self.story_post.values() if p > 0))

    def top(self) -> tuple[str, float]:
        sid = max(self.story_post, key=self.story_post.get)
        return sid, self.story_post[sid]

    def ranked(self) -> list[tuple[str, float]]:
        return sorted(self.story_post.items(), key=lambda kv: -kv[1])

    def top_group(self) -> tuple[str, float]:
        g = max(self.group_post, key=self.group_post.get)
        return g, self.group_post[g]

    def ranked_groups(self) -> list[tuple[str, float]]:
        return sorted(self.group_post.items(), key=lambda kv: -kv[1])

    def members(self, group: str) -> list[str]:
        return [s for s, g in self.group_of.items() if g == group]


def posterior(stories: dict[str, Story], vocab: Vocab, patient: Patient, story_prior: dict[str, float] | None = None, alpha: float = DEFAULT_ALPHA, rng: np.random.Generator | None = None, ppc_n: int = 200) -> PosteriorResult:
    rng = rng or np.random.default_rng(0)
    fits = {sid: fit_story(s, vocab, patient, rng, ppc_n) for sid, s in stories.items()}
    ids = list(stories)
    lp = np.array([fits[s].log_marginal for s in ids])
    if story_prior:
        lp = lp + np.array([math.log(story_prior.get(s, 1e-12)) for s in ids])
    post = np.exp(lp - _logsumexp(lp))
    res = PosteriorResult(fits=fits, story_post={s: float(p) for s, p in zip(ids, post)}, alpha=alpha)
    # "像不像"要过两关：比"未知"零模型好（Bayes factor），且数据不与故事自己的预测分布明显冲突（声称项的拟合检验）。
    # 没做拟合检验时（ppc_n=0，用于"下一项查什么"的快速更新）只看 Bayes factor。
    res.fits_ok = {
        s: fits[s].log_bf_vs_unknown() >= LOG_BF_UNKNOWN and (ppc_n == 0 or (not math.isnan(fits[s].ppc_p_claimed) and fits[s].ppc_p_claimed >= alpha))
        for s in ids
    }
    top, p_top = res.top()
    extra = ""
    if fits[top].unexplained:
        items = sorted({u[0] for u in fits[top].unexplained})
        extra = f"；故事外的残余发现：{', '.join(items)}"
    lbf = fits[top].log_bf_vs_unknown()
    if fits[top].n_obs == 0:
        res.verdict, res.reason_cn = "no_data", "没有可用的观察"
    elif not any(res.fits_ok.values()):
        res.verdict = "expand_list"
        why = f"log BF={lbf:.1f} < {LOG_BF_UNKNOWN:.1f}" if lbf < LOG_BF_UNKNOWN else f"声称项拟合检验 p={fits[top].ppc_p_claimed:.3f} < {alpha}"
        res.reason_cn = f"名单里没有故事同时做到'比未知好'和'与自己的预测不冲突'（最佳 {top}：{why}），不在名单里挑最像的；应扩名单" + extra
    elif p_top >= 0.9 and res.fits_ok[top]:
        res.verdict = "identified"
        res.reason_cn = f"{top} 后验 {p_top:.2f}，比'未知'好 log BF={lbf:.1f}，声称项拟合检验 p={fits[top].ppc_p_claimed:.3f}" + extra
    else:
        res.verdict = "split"
        res.reason_cn = "几个故事都还说得通，后验没有集中；需要更多观察或检查" + extra
    # 父层
    res.group_of = {s: stories[s].group() for s in ids}
    for s in ids:
        g = res.group_of[s]
        res.group_post[g] = res.group_post.get(g, 0.0) + res.story_post[s]
        res.group_ok[g] = res.group_ok.get(g, False) or res.fits_ok[s]
    if res.verdict != "split":
        res.verdict_group, res.reason_group_cn = res.verdict, "同叶层"
    else:
        g, p_g = res.top_group()
        mem = res.members(g)
        if len(mem) > 1 and p_g >= 0.9 and res.group_ok[g]:
            res.verdict_group = "identified"
            parts = "，".join(f"{s} {res.story_post[s]:.2f}{'' if res.fits_ok[s] else '(不过)'}" for s in sorted(mem, key=lambda s: -res.story_post[s]))
            res.reason_group_cn = f"父层 {g} 合计后验 {p_g:.2f}（{parts}），组内至少一叶通过检验；病定了，亚型没定"
        else:
            res.verdict_group = "split"
            res.reason_group_cn = "父层也没有集中"
    return res


def update_with(stories: dict[str, Story], vocab: Vocab, patient: Patient, extra_obs: tuple[Observation, ...] = ()) -> PosteriorResult:
    """给"下一项查什么"用：加假想观察后的后验（不做拟合检验，省时间）。"""
    return posterior(stories, vocab, patient.with_observations(extra_obs), ppc_n=0)
