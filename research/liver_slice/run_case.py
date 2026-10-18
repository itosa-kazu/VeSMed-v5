"""命令行：对一份病例跑完整个小样，打印中文报告。

用法示例（在仓库根目录）：
  python -m research.liver_slice.run_case distillations/cases/v5_case_ACUTE_HEPATITIS_A_ACALCULOUS_CHOLECYSTITIS_PMC3784234.json
  python -m research.liver_slice.run_case research/liver_slice/cases/XXX.json --stories dili_acute,dili_slow,obstruction --now 7
  python -m research.liver_slice.run_case some_case.json --exposure isoniazid:-42:0 --cost-stop 3
"""
from __future__ import annotations

import argparse
import math

import numpy as np

from .adapter import load_case, parse_exposure_args
from .decide import decide_treatment, rank_next_tests
from .posterior import PosteriorResult, posterior
from .schema import Patient
from .stories import ALL_STORIES, LABS, stories_by_ids


def format_report(patient: Patient, stories, post: PosteriorResult, decision, tests) -> str:
    lines = []
    lines.append(f"病例 {patient.case_id}   信息截止：第 {patient.now():g} 天   观察点 {len(patient.observations)} 个")
    if patient.exposures:
        for e in patient.exposures:
            lines.append(f"  暴露：{e.drug}  第 {e.start_day:g} 天起  {'仍在用' if e.stop_day is None else f'第 {e.stop_day:g} 天停'}")
    else:
        lines.append("  暴露：无记录")
    for a in patient.actions:
        lines.append(f"  动作：{a.action_id} @ 第 {a.day:g} 天")
    for c in patient.checks:
        lines.append(f"  检查：{c.check_id} @ 第 {c.day:g} 天 = {'阳性' if c.positive else '阴性'}")
    lines.append("")
    lines.append("【诊断：哪个故事】")
    for sid, p in sorted(post.story_post.items(), key=lambda kv: -kv[1]):
        fit = post.fits[sid]
        ok = "通过" if post.fits_ok.get(sid) else "不过"
        blanks = "，".join(f"{k}={v:g}" for k, v in fit.map_free.items())
        rms = math.sqrt(np.mean([r[3] ** 2 for r in fit.map_residuals])) if fit.map_residuals else float("nan")
        lines.append(f"  {stories[sid].name_cn:<14} 后验 {p:5.2f}   拟合检验 p={fit.ppc_p:.3f} ({ok})   最佳填空：{blanks}   标准化残差 RMS={rms:.2f}")
    lines.append(f"  判决：{post.verdict}  —— {post.reason_cn}")
    lines.append("")
    lines.append("【治疗：停药还是继续】")
    lines.append(f"  状态：{decision.status}   —— {decision.reason_cn}")
    if decision.expected_days_to_normal:
        lines.append(f"  预期 ALT 回到 <2×ULN 所需天数：停药 {decision.expected_days_to_normal.get('stop_now', float('nan')):.1f}  继续 {decision.expected_days_to_normal.get('natural', float('nan')):.1f}   P(停药更好)={decision.p_stop_better:.2f}")
        for sid, b in decision.benefit_by_story.items():
            lines.append(f"    若是「{stories[sid].name_cn}」：停药提前 {b:.1f} 天")
    lines.append("")
    lines.append("【下一项查什么】（按后验能收紧多少排序，单位 nats）")
    for tv in tests:
        lines.append(f"  {tv.check_id:<16} 收紧 {tv.voi_nats:6.3f}   {tv.detail_cn}")
    if tests and tests[0].voi_nats < 0.02:
        lines.append("  （任何检查都收紧不了多少：要么已经分清，要么名单本身不对）")
    return "\n".join(lines)


def format_residuals(stories, post: PosteriorResult, labs, top_n: int = 2) -> str:
    """每个观察点离最佳曲线多远（标准化残差，正 = 观察值高于曲线）。只列后验最高的几个故事。"""
    lines = ["", "【残差明细】（观察值 / 曲线预测，单位 ULN 倍数；z = 标准化残差）"]
    for sid, _ in sorted(post.story_post.items(), key=lambda kv: -kv[1])[:top_n]:
        fit = post.fits[sid]
        lines.append(f"  {stories[sid].name_cn}  最佳填空 {fit.map_free}")
        for lab, day, z_obs, r in sorted(fit.map_residuals, key=lambda x: (x[0], x[1])):
            sigma = math.hypot(labs[lab].obs_sigma_log, stories[sid].responses[lab].model_sigma_log(stories[sid].model_sigma_log))
            pred = math.exp(z_obs - r * sigma)
            lines.append(f"    {lab:<5} 第 {day:>5g} 天  观察 {math.exp(z_obs):7.2f}×  曲线 {pred:7.2f}×  z={r:+5.2f}")
    return "\n".join(lines)


def run(path: str, story_ids=None, now_day=None, exposures=(), cost_stop=0.0, use_imaging=False, seed=0):
    stories = stories_by_ids(story_ids) if story_ids else dict(ALL_STORIES)
    patient = load_case(path, exposures=exposures, now_day=now_day, use_imaging=use_imaging)
    if now_day is not None:
        patient = patient.upto(now_day)
    rng = np.random.default_rng(seed)
    post = posterior(stories, LABS, patient, rng=rng)
    decision = decide_treatment(stories, LABS, patient, post, cost_of_stopping_days=cost_stop, rng=rng)
    tests = rank_next_tests(stories, LABS, patient, post, rng=rng)
    return patient, stories, post, decision, tests


def main(argv=None):
    ap = argparse.ArgumentParser(description="肝病小样：一份病例，诊断 + 治疗 + 下一项检查")
    ap.add_argument("case")
    ap.add_argument("--stories", default=None, help="逗号分隔，默认全部：dili_acute,dili_slow,obstruction,viral")
    ap.add_argument("--now", type=float, default=None, help="信息截止日（只用这天及之前的观察）")
    ap.add_argument("--exposure", action="append", help="drug:start_day:stop_day（stop 可为 none），可重复")
    ap.add_argument("--cost-stop", type=float, default=0.0, help="停药的代价，折算成天")
    ap.add_argument("--use-imaging", action="store_true", help="把病例里的影像（胆管扩张与否）当作已做的检查")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--residuals", action="store_true", help="打印每个观察点的残差明细")
    args = ap.parse_args(argv)
    ids = tuple(s.strip() for s in args.stories.split(",")) if args.stories else None
    patient, stories, post, decision, tests = run(args.case, ids, args.now, parse_exposure_args(args.exposure), args.cost_stop, args.use_imaging, args.seed)
    print(format_report(patient, stories, post, decision, tests))
    if args.residuals:
        print(format_residuals(stories, post, LABS))


if __name__ == "__main__":
    main()
