"""命令行：对一份病例跑完整个引擎，打印中文报告。

用法（仓库根目录）：
  python -m engine.run_case <病例.json> [--stories stories/] [--only dili_acute,dili_slow] [--now 7]
                            [--exposure 药名:开始日:停药日] [--cost-stop 3] [--outcome-item serum_alt] [--residuals]
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

from vocab.vocab import Vocab, load_vocab

from .adapter import load_case, parse_exposure_args
from .decide import decide_treatment, rank_next_tests
from .posterior import PosteriorResult, posterior
from .schema import STOP_DRUG, Patient, Story, group_label, load_stories, load_tree

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STORIES = ROOT / "stories"


def story_label(s: Story) -> str:
    return f"{s.name_ja} / {s.name_en} / {s.story_id}"


def format_report(patient: Patient, stories: dict[str, Story], vocab: Vocab, post: PosteriorResult, decision, tests, tree: dict[str, dict] | None = None) -> str:
    tree = tree or {}
    lines = []
    n_items = len(patient.items_observed())
    lines.append(f"病例 {patient.case_id}   信息截止：第 {patient.now():g} 天   观察 {len(patient.observations)} 条 / {n_items} 项")
    if patient.unmapped:
        lines.append(f"  词表外（留给前台）：{len(patient.unmapped)} 项：{', '.join(patient.unmapped[:8])}{' …' if len(patient.unmapped) > 8 else ''}")
    for e in patient.exposures:
        lines.append(f"  暴露：{e.drug}  第 {e.start_day:g} 天起  {'仍在用' if e.stop_day is None else f'第 {e.stop_day:g} 天停'}")
    for a in patient.actions:
        lines.append(f"  动作：{a.action_id} @ 第 {a.day:g} 天")
    lines.append("")
    lines.append("【诊断：哪个故事】")
    for sid, p in post.ranked():
        fit = post.fits[sid]
        ok = "通过" if post.fits_ok.get(sid) else "不过"
        blanks = "，".join(f"{k}={v:g}" for k, v in fit.map_free.items())
        cont = [r[3] for r in fit.residuals if vocab.items[r[0]].kind != "binary"]
        rms = math.sqrt(np.mean(np.square(cont))) if cont else float("nan")
        lines.append(f"  {story_label(stories[sid])}")
        worst = f"，最差项 {fit.worst_claimed_item} p={fit.ppc_p_by_item.get(fit.worst_claimed_item, float('nan')):.3f}" if fit.worst_claimed_item else ""
        lines.append(f"      后验 {p:5.2f}   比'未知'好 log BF={fit.log_bf_vs_unknown():6.1f} ({ok})   拟合检验 声称项 p={fit.ppc_p_claimed:.3f}{worst}，全局 p={fit.ppc_p:.3f}   最佳填空：{blanks}   残差 RMS={rms:.2f}")
        if fit.ppc_p_by_item:
            lines.append("      按项拟合检验 p：" + "  ".join(f"{k}={v:.2f}" for k, v in sorted(fit.ppc_p_by_item.items(), key=lambda kv: kv[1])))
        if fit.unexplained:
            lines.append("      故事外的残余发现：" + ", ".join(f"{u[0]}(z={u[2]:+.1f})" if math.isfinite(u[2]) else u[0] for u in fit.unexplained[:8]))
    lines.append(f"  叶层判决：{post.verdict}  —— {post.reason_cn}")
    if any(stories[s].parent for s in stories):
        groups = "，".join(f"{group_label(g, stories, tree)} {p:.2f}" for g, p in post.ranked_groups()[:3])
        lines.append(f"  父层判决：{post.verdict_group}  —— {post.reason_group_cn}")
        lines.append(f"  父层后验：{groups}")
    lines.append("")
    verb = "停药" if decision.action_id == STOP_DRUG else f"做 {decision.action_id}"
    lines.append(f"【治疗：{verb}还是不做】")
    lines.append(f"  状态：{decision.status}   —— {decision.reason_cn}")
    if decision.expected_days_to_normal:
        d = decision.expected_days_to_normal
        lines.append(f"  预期 {decision.outcome_item} 回到正常线以下所需天数：{verb} {d.get('stop_now', float('nan')):.1f}  不做 {d.get('natural', float('nan')):.1f}   P({verb}更好)={decision.p_stop_better:.2f}")
        for sid, b in decision.benefit_by_story.items():
            lines.append(f"    若是「{stories[sid].name_ja}」：{verb}提前 {b:.1f} 天")
    lines.append("")
    lines.append("【下一项查什么】（按后验能收紧多少排序，单位 nats）")
    for tv in tests[:8]:
        lines.append(f"  {tv.test_id:<34} 收紧 {tv.voi_nats:6.3f}   {tv.detail_cn}")
    if tests and tests[0].voi_nats < 0.02:
        lines.append("  （任何检查都收紧不了多少：要么已经分清，要么名单本身不对）")
    return "\n".join(lines)


def format_residuals(stories: dict[str, Story], vocab: Vocab, post: PosteriorResult, top_n: int = 2) -> str:
    lines = ["", "【残差明细】（continuous：观察 / 曲线，原单位；z = 标准化残差。binary：观察值 / 故事给的概率。ll = 该条观察的对数似然）"]
    for sid, _ in post.ranked()[:top_n]:
        fit = post.fits[sid]
        lines.append(f"  {story_label(stories[sid])}  最佳填空 {fit.map_free}")
        ll_by = {(i, d): l for i, d, l in fit.per_obs_ll}
        for item, day, x, r in sorted(fit.residuals, key=lambda t: (t[0], t[1])):
            it = vocab.items[item]
            ll = ll_by.get((item, day), float("nan"))
            if it.kind == "binary":
                lines.append(f"    {item:<36} 第 {day:>5g} 天  观察 {int(x)}   p={r:.2f}   ll={ll:6.2f}")
            else:
                s = stories[sid].readout(item)
                sigma = __import__('engine.generator', fromlist=['total_sigma_story']).total_sigma_story(it, s)
                pred_z = x - r * sigma
                obs_v = math.exp(x) if it.log_scale else x
                pred_v = math.exp(pred_z) if it.log_scale else pred_z
                lines.append(f"    {item:<36} 第 {day:>5g} 天  观察 {obs_v:9.2f}  曲线 {pred_v:9.2f} {it.unit or '':<8} z={r:+5.2f}  ll={ll:6.2f}")
    return "\n".join(lines)


def run(path: str, stories_dir: str | Path = DEFAULT_STORIES, only: tuple[str, ...] | None = None, now_day=None, exposures=(), cost_stop=0.0, outcome_item="serum_alt", seed=0, vocab: Vocab | None = None, action_id: str = STOP_DRUG):
    vocab = vocab or load_vocab()
    stories = load_stories(stories_dir, vocab)
    tree = load_tree(stories_dir)
    if only:
        missing = [s for s in only if s not in stories]
        if missing:
            raise KeyError(f"unknown stories {missing}; known: {sorted(stories)}")
        stories = {k: stories[k] for k in only}
    patient = load_case(path, vocab, exposures=exposures, now_day=now_day)
    if now_day is not None:
        patient = patient.upto(now_day)
    rng = np.random.default_rng(seed)
    post = posterior(stories, vocab, patient, rng=rng)
    decision = decide_treatment(stories, vocab, patient, post, outcome_item=outcome_item, cost_of_stopping_days=cost_stop, rng=rng, action_id=action_id)
    tests = rank_next_tests(stories, vocab, patient, post, rng=rng)
    return patient, stories, vocab, post, decision, tests, tree


def main(argv=None):
    ap = argparse.ArgumentParser(description="一份病例：诊断 + 治疗 + 下一项检查")
    ap.add_argument("case")
    ap.add_argument("--stories", default=str(DEFAULT_STORIES), help="故事目录")
    ap.add_argument("--only", default=None, help="逗号分隔的 story_id 子集")
    ap.add_argument("--now", type=float, default=None, help="信息截止日")
    ap.add_argument("--exposure", action="append", help="drug:start_day:stop_day（stop 可为 none），可重复")
    ap.add_argument("--cost-stop", type=float, default=0.0, help="做这个动作的代价（折成天）")
    ap.add_argument("--outcome-item", default="serum_alt")
    ap.add_argument("--action", default=STOP_DRUG, help="要评估的医生动作 id（engine.schema.KNOWN_ACTIONS）")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--residuals", action="store_true")
    args = ap.parse_args(argv)
    only = tuple(s.strip() for s in args.only.split(",")) if args.only else None
    patient, stories, vocab, post, decision, tests, tree = run(args.case, args.stories, only, args.now, parse_exposure_args(args.exposure), args.cost_stop, args.outcome_item, args.seed, action_id=args.action)
    print(format_report(patient, stories, vocab, post, decision, tests, tree))
    if args.residuals:
        print(format_residuals(stories, vocab, post))


if __name__ == "__main__":
    main()
