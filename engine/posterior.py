"""逆方向（诊断）：拿观察到的轨迹，反推"哪个故事 + 空格填什么"，并判断是否都不像。

似然（每条观察）：
- continuous 有数值：f × N(故事曲线) + (1−f) × N(健康)，再混 2% 宽尾；所以一条观察最多扣几个对数单位
- continuous 只知道"低于/高于阈值"：同上但用区间概率
- binary：p = 健康患病率 + (p_present − 健康患病率) × r(t)，夹到 [0.05, 0.95]；有/无都计分
- 没观察到的项不计分

像不像单独判（后验是相对的）：取该故事最佳填法，模拟几百份同样采样日的假数据（每份也允许重新挑最佳填法），
看真实数据的离谱程度排第几。每个故事都排在最离谱的 2% 之外 → 扩名单。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from vocab.vocab import Vocab

from .generator import curves, free_grid, healthy_mu, total_sigma_healthy, total_sigma_story
from .schema import Observation, Patient, Story

DEFAULT_ALPHA = 0.02
EPS_OUTLIER = 0.02
SIGMA_OUT_LOG = 2.5
SIGMA_OUT_LIN_MULT = 8.0
P_CLAMP = (0.05, 0.95)
LOG2PI = math.log(2 * math.pi)


def _logsumexp(a: np.ndarray, axis: int = -1) -> np.ndarray:
    m = np.max(a, axis=axis, keepdims=True)
    return (m + np.log(np.sum(np.exp(a - m), axis=axis, keepdims=True))).squeeze(axis)


def _norm_logpdf(x, mu, s):
    return -0.5 * ((x - mu) / s) ** 2 - np.log(s) - 0.5 * LOG2PI


def _erf(x):
    # Abramowitz–Stegun 7.1.26，误差 < 1.5e-7；避免依赖 scipy
    sign = np.sign(x)
    ax = np.abs(x)
    t = 1.0 / (1.0 + 0.3275911 * ax)
    y = 1.0 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-ax * ax)
    return sign * y


def _norm_logcdf(x, mu, s):
    return np.log(np.clip(0.5 * (1.0 + _erf((x - mu) / (s * math.sqrt(2.0)))), 1e-12, 1.0))


# ---------------------------------------------------------------- 观察的参数化


@dataclass
class ObsParams:
    """每个故事 × 每种填法 × 每条观察的似然参数，矩阵形状 [G, N]。"""

    obs: list[Observation]
    kind: np.ndarray      # 0 = continuous value, 1 = censored continuous, 2 = binary
    x: np.ndarray         # 观察值（打分空间；censored 为 1.0 表示"条件成立"；binary 0/1）
    thr: np.ndarray       # censored 阈值（打分空间）
    below: np.ndarray     # censored 方向：1 = below, 0 = above
    mu_s: np.ndarray      # [G, N] 故事曲线
    s_s: np.ndarray       # [N] 故事噪声
    frac: np.ndarray      # [N] fraction_affected
    mu_h: np.ndarray      # [N] 健康中点
    s_h: np.ndarray       # [N] 健康噪声
    s_out: np.ndarray     # [N] 宽尾噪声
    p: np.ndarray         # [G, N] binary 概率（已夹紧）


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
            if o.censor is None and (o.value is None or (it.log_scale and o.value <= 0)):
                continue
            out.append(o)
    return out


def obs_params(story: Story, vocab: Vocab, patient: Patient, obs: list[Observation], grid: list[dict[str, float]]) -> ObsParams:
    N, G = len(obs), len(grid)
    kind = np.zeros(N, dtype=int)
    x = np.zeros(N)
    thr = np.zeros(N)
    below = np.ones(N)
    s_s = np.ones(N)
    frac = np.ones(N)
    mu_h = np.zeros(N)
    s_h = np.ones(N)
    s_out = np.ones(N)
    mu_s = np.zeros((G, N))
    p = np.full((G, N), 0.5)
    for i, o in enumerate(obs):
        it = vocab.items[o.item]
        ro = story.readout(o.item)
        if it.kind == "binary":
            kind[i] = 2
            x[i] = float(o.value)
        else:
            if o.censor is not None:
                kind[i] = 1
                thr[i] = it.transform(o.censor[1])
                below[i] = 1.0 if o.censor[0] == "below" else 0.0
                x[i] = 1.0
            else:
                kind[i] = 0
                x[i] = it.transform(float(o.value))
            s_s[i] = total_sigma_story(it, ro)
            frac[i] = ro.fraction_affected if (ro is not None and ro.effect in ("up", "down")) else 1.0
            mu_h[i] = healthy_mu(it)
            s_h[i] = total_sigma_healthy(it)
            s_out[i] = SIGMA_OUT_LOG if it.log_scale else SIGMA_OUT_LIN_MULT * it.healthy_sigma()
    by_item: dict[str, list[int]] = {}
    for i, o in enumerate(obs):
        by_item.setdefault(o.item, []).append(i)
    t1 = patient.now() + 1.0
    for g, free in enumerate(grid):
        c = curves(story, vocab, patient, free, t1=t1)
        for item, idx in by_item.items():
            days = np.array([obs[i].day for i in idx])
            if vocab.items[item].kind == "binary":
                p[g, idx] = np.clip(c.at_p(item, days), P_CLAMP[0], P_CLAMP[1])
            else:
                mu_s[g, idx] = c.at_z(item, days)
    return ObsParams(obs, kind, x, thr, below, mu_s, s_s, frac, mu_h, s_h, s_out, p)


def loglik(P: ObsParams, X: np.ndarray | None = None) -> np.ndarray:
    """X: [R, N] 数据矩阵（None = 真实观察，R=1）。返回 [R, G] 每种填法的对数似然。"""
    if X is None:
        X = P.x[None, :]
    R, N = X.shape
    G = P.mu_s.shape[0]
    out = np.zeros((R, G))
    cont = np.where(P.kind == 0)[0]
    cens = np.where(P.kind == 1)[0]
    binr = np.where(P.kind == 2)[0]
    if len(cont):
        xc = X[:, None, cont]                                  # [R,1,n]
        ls = _norm_logpdf(xc, P.mu_s[None, :, cont], P.s_s[cont])  # [R,G,n]
        lh = _norm_logpdf(xc, P.mu_h[cont], P.s_h[cont])       # [R,1,n]
        lo = _norm_logpdf(xc, P.mu_h[cont], P.s_out[cont])     # [R,1,n]
        f = P.frac[cont]
        mix = _logsumexp(np.stack([np.log(f) + ls, np.log(np.maximum(1 - f, 1e-12)) + np.broadcast_to(lh, ls.shape)], axis=-1), axis=-1)
        robust = _logsumexp(np.stack([math.log(1 - EPS_OUTLIER) + mix, math.log(EPS_OUTLIER) + np.broadcast_to(lo, ls.shape)], axis=-1), axis=-1)
        out += robust.sum(axis=-1)
    if len(cens):
        d = X[:, None, cens]                                   # [R,1,n] 1 = 条件成立
        thr = P.thr[cens]
        bl = P.below[cens]
        def _lp(mu, s):
            lc = _norm_logcdf(thr, mu, s)                      # log P(X < thr)
            lt = np.log(np.clip(1.0 - np.exp(lc), 1e-12, 1.0))
            l_below = np.where(bl > 0.5, lc, lt)               # log P(条件成立)
            l_not = np.where(bl > 0.5, lt, lc)
            return l_below, l_not
        bs, ns = _lp(P.mu_s[None, :, cens], P.s_s[cens])
        bh, nh = _lp(P.mu_h[cens], P.s_h[cens])
        bo, no = _lp(P.mu_h[cens], P.s_out[cens])
        f = P.frac[cens]
        def _mixp(a_s, a_h, a_o):
            mix = _logsumexp(np.stack([np.log(f) + a_s, np.log(np.maximum(1 - f, 1e-12)) + np.broadcast_to(a_h, a_s.shape)], axis=-1), axis=-1)
            return _logsumexp(np.stack([math.log(1 - EPS_OUTLIER) + mix, math.log(EPS_OUTLIER) + np.broadcast_to(a_o, a_s.shape)], axis=-1), axis=-1)
        l_true = _mixp(bs, bh, bo)
        l_false = _mixp(ns, nh, no)
        out += np.where(d > 0.5, l_true, l_false).sum(axis=-1)
    if len(binr):
        xb = X[:, None, binr]
        pb = P.p[None, :, binr]
        out += (xb * np.log(pb) + (1 - xb) * np.log(1 - pb)).sum(axis=-1)
    return out


def sample_replicates(P: ObsParams, g: int, n: int, rng: np.random.Generator) -> np.ndarray:
    """从填法 g 的预测分布抽 n 份假数据，形状 [n, N]。"""
    N = len(P.obs)
    X = np.zeros((n, N))
    for i in range(N):
        if P.kind[i] == 2:
            X[:, i] = (rng.random(n) < P.p[g, i]).astype(float)
        else:
            use_story = rng.random(n) < P.frac[i]
            v = np.where(use_story, P.mu_s[g, i] + P.s_s[i] * rng.standard_normal(n), P.mu_h[i] + P.s_h[i] * rng.standard_normal(n))
            if P.kind[i] == 1:
                X[:, i] = ((v < P.thr[i]) if P.below[i] > 0.5 else (v >= P.thr[i])).astype(float)
            else:
                X[:, i] = v
    return X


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
    per_obs_ll: list[tuple[str, float, float]]       # (item, day, 该观察在 MAP 下的对数似然)
    ppc_stat: float = float("nan")
    ppc_p: float = float("nan")

    def free_posterior(self, name: str) -> dict[float, float]:
        out: dict[float, float] = {}
        for g, lp in zip(self.grid, self.log_post_grid):
            out[g[name]] = out.get(g[name], 0.0) + math.exp(lp)
        return out


def fit_story(story: Story, vocab: Vocab, patient: Patient, rng: np.random.Generator | None = None, ppc_n: int = 200) -> StoryFit:
    obs = _obs_list(patient, vocab)
    grid = free_grid(story)
    P = obs_params(story, vocab, patient, obs, grid)
    ll = loglik(P)[0]
    log_prior = -math.log(len(grid))
    log_marg = float(_logsumexp(ll + log_prior))
    log_post = ll + log_prior - log_marg
    g = int(np.argmax(ll))
    residuals = []
    per_obs = []
    for i, o in enumerate(obs):
        if P.kind[i] == 0:
            residuals.append((o.item, o.day, float(P.x[i]), float((P.x[i] - P.mu_s[g, i]) / P.s_s[i])))
        elif P.kind[i] == 2:
            residuals.append((o.item, o.day, float(P.x[i]), float(P.p[g, i])))
    # 每条观察单独的对数似然（解释用）
    for i, o in enumerate(obs):
        sub = ObsParams([o], P.kind[i : i + 1], P.x[i : i + 1], P.thr[i : i + 1], P.below[i : i + 1], P.mu_s[g : g + 1, i : i + 1], P.s_s[i : i + 1], P.frac[i : i + 1], P.mu_h[i : i + 1], P.s_h[i : i + 1], P.s_out[i : i + 1], P.p[g : g + 1, i : i + 1])
        per_obs.append((o.item, o.day, float(loglik(sub)[0, 0])))
    fit = StoryFit(story.story_id, len(obs), grid, ll, log_post, log_marg, grid[g], float(ll[g]), residuals, per_obs)
    if ppc_n > 0 and obs:
        rng = rng or np.random.default_rng(0)
        T_obs = -2.0 * float(ll[g])
        X_rep = sample_replicates(P, g, ppc_n, rng)
        T_rep = -2.0 * np.max(loglik(P, X_rep), axis=1)
        fit.ppc_stat = T_obs
        fit.ppc_p = float(np.mean(T_rep >= T_obs))
    return fit


@dataclass
class PosteriorResult:
    fits: dict[str, StoryFit]
    story_post: dict[str, float]
    alpha: float
    fits_ok: dict[str, bool] = field(default_factory=dict)
    verdict: str = ""
    reason_cn: str = ""

    def entropy(self) -> float:
        return float(-sum(p * math.log(p) for p in self.story_post.values() if p > 0))

    def top(self) -> tuple[str, float]:
        sid = max(self.story_post, key=self.story_post.get)
        return sid, self.story_post[sid]

    def ranked(self) -> list[tuple[str, float]]:
        return sorted(self.story_post.items(), key=lambda kv: -kv[1])


def posterior(stories: dict[str, Story], vocab: Vocab, patient: Patient, story_prior: dict[str, float] | None = None, alpha: float = DEFAULT_ALPHA, rng: np.random.Generator | None = None, ppc_n: int = 200) -> PosteriorResult:
    rng = rng or np.random.default_rng(0)
    fits = {sid: fit_story(s, vocab, patient, rng, ppc_n) for sid, s in stories.items()}
    ids = list(stories)
    lp = np.array([fits[s].log_marginal for s in ids])
    if story_prior:
        lp = lp + np.array([math.log(story_prior.get(s, 1e-12)) for s in ids])
    post = np.exp(lp - _logsumexp(lp))
    res = PosteriorResult(fits=fits, story_post={s: float(p) for s, p in zip(ids, post)}, alpha=alpha)
    if ppc_n > 0:
        res.fits_ok = {s: (not math.isnan(fits[s].ppc_p)) and fits[s].ppc_p >= alpha for s in ids}
    else:
        res.fits_ok = {s: True for s in ids}
    top, p_top = res.top()
    if fits[top].n_obs == 0:
        res.verdict, res.reason_cn = "no_data", "没有可用的观察"
    elif not any(res.fits_ok.values()):
        res.verdict = "expand_list"
        res.reason_cn = "名单里每个故事都解释不了这条轨迹（拟合检验全部不过），不在名单里挑最像的；应扩名单"
    elif p_top >= 0.9 and res.fits_ok[top]:
        res.verdict = "identified"
        res.reason_cn = f"{top} 后验 {p_top:.2f} 且拟合检验通过"
    else:
        res.verdict = "split"
        res.reason_cn = "几个故事都还说得通，后验没有集中；需要更多观察或检查"
    return res


def update_with(stories: dict[str, Story], vocab: Vocab, patient: Patient, extra_obs: tuple[Observation, ...] = ()) -> PosteriorResult:
    """给"下一项查什么"用：加假想观察后的后验（不做拟合检验，省时间）。"""
    return posterior(stories, vocab, patient.with_observations(extra_obs), ppc_n=0)
