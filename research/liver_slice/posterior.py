"""逆方向（诊断）：拿观察到的化验轨迹，反推"哪个故事 + 空格填什么"，并判断是否两个都不像。

做法（日常话）：
1. 每个故事的每一种空格填法，算一条期望曲线，看观察值离曲线多远（对数尺度，按噪声标准化）。
2. 一个故事的"总分" = 所有填法的平均好坏（边际似然）；故事之间按总分分配后验。
3. "像不像"单独判：用该故事最好的填法，模拟几百份同样采样日的假数据，
   看真实数据的离谱程度排在第几。如果每个故事都排在最离谱的 2% 之外 → 扩名单。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.special import logsumexp

from .generator import curves, free_grid, total_sigma
from .schema import CheckResult, LabSpec, Observation, Patient, Story

DEFAULT_ALPHA = 0.02


@dataclass
class StoryFit:
    story_id: str
    n_obs: int
    grid: list[dict[str, float]]
    log_lik_grid: np.ndarray          # 每种填法的对数似然（含检查项）
    log_post_grid: np.ndarray         # 故事内归一化后验
    log_marginal: float
    map_free: dict[str, float]
    map_log_lik: float
    map_residuals: list[tuple[str, float, float, float]]  # (lab, day, 观察 log 倍数, 标准化残差)
    ppc_stat: float = float("nan")
    ppc_p: float = float("nan")

    def free_posterior(self, name: str) -> dict[float, float]:
        out: dict[float, float] = {}
        for g, lp in zip(self.grid, self.log_post_grid):
            out[g[name]] = out.get(g[name], 0.0) + math.exp(lp)
        return out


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


def _obs_arrays(patient: Patient, labs: dict[str, LabSpec]) -> tuple[list[Observation], np.ndarray]:
    obs = [o for o in patient.observations if o.lab in labs and o.value > 0]
    z = np.array([math.log(o.value / labs[o.lab].uln) for o in obs])
    return obs, z


def prediction_matrix(story: Story, labs: dict[str, LabSpec], patient: Patient, obs: list[Observation]) -> tuple[list[dict[str, float]], np.ndarray, np.ndarray]:
    """返回 (填法列表, 预测矩阵 P[g, i], 每个观察的总噪声 sigma_i)。"""
    grid = free_grid(story)
    P = np.zeros((len(grid), len(obs)))
    by_lab: dict[str, list[int]] = {}
    for i, o in enumerate(obs):
        by_lab.setdefault(o.lab, []).append(i)
    t1 = patient.now() + 1.0
    for g, free in enumerate(grid):
        c = curves(story, labs, patient, free, t1=t1)
        for lab, idx in by_lab.items():
            days = np.array([obs[i].day for i in idx])
            P[g, idx] = c.at(lab, days)
    sigma = np.array([total_sigma(story, labs, o.lab) for o in obs])
    return grid, P, sigma


def _check_log_lik(story: Story, patient: Patient) -> float:
    ll = 0.0
    for c in patient.checks:
        if c.check_id in story.check_likelihoods:
            p = story.check_likelihoods[c.check_id].mid()
            ll += math.log(p if c.positive else 1.0 - p)
    return ll


def fit_story(story: Story, labs: dict[str, LabSpec], patient: Patient, rng: np.random.Generator | None = None, ppc_n: int = 300) -> StoryFit:
    obs, z = _obs_arrays(patient, labs)
    grid, P, sigma = prediction_matrix(story, labs, patient, obs)
    resid = (z[None, :] - P) / sigma[None, :]
    ll_grid = -0.5 * np.sum(resid**2, axis=1) - np.sum(np.log(sigma)) - 0.5 * len(obs) * math.log(2 * math.pi)
    ll_grid = ll_grid + _check_log_lik(story, patient)
    log_prior = -math.log(len(grid))
    log_marg = float(logsumexp(ll_grid + log_prior))
    log_post = ll_grid + log_prior - log_marg
    g_star = int(np.argmax(ll_grid))
    fit = StoryFit(
        story_id=story.story_id,
        n_obs=len(obs),
        grid=grid,
        log_lik_grid=ll_grid,
        log_post_grid=log_post,
        log_marginal=log_marg,
        map_free=grid[g_star],
        map_log_lik=float(ll_grid[g_star]),
        map_residuals=[(o.lab, o.day, float(z[i]), float(resid[g_star, i])) for i, o in enumerate(obs)],
    )
    if ppc_n > 0 and len(obs) > 0:
        rng = rng or np.random.default_rng(0)
        T_obs = float(np.sum(resid[g_star] ** 2))
        # 复制数据：从最佳填法的曲线加噪声；每份复制数据也允许重新挑最佳填法（和真实数据同等待遇）
        eps = rng.standard_normal((ppc_n, len(obs)))
        z_rep = P[g_star][None, :] + sigma[None, :] * eps
        r_rep = (z_rep[:, None, :] - P[None, :, :]) / sigma[None, None, :]
        T_rep = np.min(np.sum(r_rep**2, axis=2), axis=1)
        fit.ppc_stat = T_obs
        fit.ppc_p = float(np.mean(T_rep >= T_obs))
    return fit


def posterior(stories: dict[str, Story], labs: dict[str, LabSpec], patient: Patient, story_prior: dict[str, float] | None = None, alpha: float = DEFAULT_ALPHA, rng: np.random.Generator | None = None, ppc_n: int = 300) -> PosteriorResult:
    rng = rng or np.random.default_rng(0)
    fits = {sid: fit_story(s, labs, patient, rng, ppc_n) for sid, s in stories.items()}
    ids = list(stories)
    lp = np.array([fits[s].log_marginal for s in ids])
    if story_prior:
        lp = lp + np.array([math.log(story_prior.get(s, 1e-12)) for s in ids])
    post = np.exp(lp - logsumexp(lp))
    res = PosteriorResult(fits=fits, story_post={s: float(p) for s, p in zip(ids, post)}, alpha=alpha)
    if ppc_n > 0:
        res.fits_ok = {s: (not math.isnan(fits[s].ppc_p)) and fits[s].ppc_p >= alpha for s in ids}
    else:
        res.fits_ok = {s: True for s in ids}
    top, p_top = res.top()
    n_obs = fits[top].n_obs
    if n_obs == 0:
        res.verdict, res.reason_cn = "no_data", "没有可用的化验观察"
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


def update_with(stories: dict[str, Story], labs: dict[str, LabSpec], patient: Patient, extra_obs: tuple[Observation, ...] = (), extra_checks: tuple[CheckResult, ...] = ()) -> PosteriorResult:
    """给"下一项查什么"用：加一条假想观察后的后验（不做拟合检验，省时间）。"""
    p = patient.with_observations(extra_obs).with_checks(extra_checks)
    return posterior(stories, labs, p, ppc_n=0)
