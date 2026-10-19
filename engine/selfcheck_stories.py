"""故事互认自检：每个故事按自己的曲线生成一个合成病人，看名单里能不能认回自己、父层对不对。

不是盲测（合成数据来自故事本身），只用来提前发现：写坏的叶、互相太像的叶、父层分组是否起作用。
用法：python -m engine.selfcheck_stories [--stories stories/] [--only a,b] [--ppc 0] [--seeds 2] [--md]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from vocab.vocab import load_vocab

from .generator import sample_observations
from .posterior import posterior
from .schema import STOP_DRUG, Action, Exposure, Patient, load_stories, load_tree

ROOT = Path(__file__).resolve().parents[1]

# 一个"典型住院工作"的观察面板：所有故事都量这些（量了就计分，不管故事声不声称）
PANEL_CONT = ("body_temperature", "heart_rate", "white_blood_cell_count", "serum_crp", "serum_procalcitonin", "serum_creatinine", "serum_sodium", "platelet_count", "serum_alt", "serum_bilirubin_total", "serum_alkaline_phosphatase", "oxygen_saturation")
PANEL_BIN = ("fever_history", "chills_rigors", "cough", "purulent_sputum", "dyspnea", "headache", "altered_mental_status", "neck_stiffness", "flank_pain", "cva_tenderness", "dysuria", "right_upper_quadrant_pain", "right_upper_quadrant_tenderness", "jaundice", "skin_soft_tissue_infection_signs", "pain_out_of_proportion", "pulmonary_consolidation", "ground_glass_opacity", "pleural_effusion", "biliary_duct_dilation", "gallbladder_wall_thickening", "hydronephrosis_urinary_obstruction", "soft_tissue_gas", "cardiac_murmur", "cardiac_vegetation", "blood_culture_positivity")
PANEL_DAYS = np.array([0.0, 1.0, 2.0, 3.0, 5.0, 7.0])


def mid_free(story) -> dict[str, float]:
    og, rg = story.onset_grid(), story.recovery_grid()
    free = {story.onset_name(): og[len(og) // 2], "recovery_half_life_days": rg[len(rg) // 2], "severity": 1.0}
    if story.driver == "self_limited":
        pg = story.plateau_grid()
        free["plateau_days"] = pg[len(pg) // 2]
    return free


def synth_patient(story, vocab, rng, now=7.0, extra_claimed=True):
    free = mid_free(story)
    exps, acts = (), ()
    if story.driver == "exposure":
        exps = (Exposure("synthetic_drug", -(free["onset_lag_days"] + 10.0), None),)
        if STOP_DRUG in story.relieving_actions:
            acts = (Action(STOP_DRUG, 0.0),)
    elif story.driver == "persistent_lesion" and story.relieving_actions:
        acts = (Action(story.relieving_actions[0], 0.0),)
    p0 = Patient(f"synthetic_{story.story_id}", (), exps, acts, now_day=now)
    item_days = {i: PANEL_DAYS for i in PANEL_CONT if i in vocab.items}
    item_days.update({i: np.array([0.0]) for i in PANEL_BIN if i in vocab.items})
    if extra_claimed:
        # 故事自己声称的、面板外的连续项（CSF、尿沉渣、LDH …）：第 0、3 天各一次。
        # 这模拟"因为怀疑才去查"，对认回自己有利，所以本自检的数字偏乐观。
        for item, ro in story.readouts.items():
            if item in item_days or vocab.items[item].kind == "binary":
                continue
            if ro.effect in ("up", "down") and ro.fraction_affected >= 0.7:
                item_days[item] = np.array([0.0, 3.0])
    obs = sample_observations(story, vocab, p0, free, item_days, rng)
    return Patient(p0.case_id, obs, exps, acts, now_day=now), free


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stories", default=str(ROOT / "stories"))
    ap.add_argument("--only", default=None)
    ap.add_argument("--ppc", type=int, default=0)
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--md", action="store_true")
    ap.add_argument("--no-extra", action="store_true", help="不加故事声称的面板外项（更保守）")
    args = ap.parse_args(argv)
    vocab = load_vocab()
    stories = load_stories(args.stories, vocab)
    if args.only:
        keep = [s.strip() for s in args.only.split(",")]
        stories = {k: stories[k] for k in keep}
    tree = load_tree(args.stories)
    rows = []
    for sid, s in stories.items():
        for seed in range(args.seeds):
            pt, free = synth_patient(s, vocab, np.random.default_rng(1000 + 17 * seed + hash(sid) % 1000), extra_claimed=not args.no_extra)
            post = posterior(stories, vocab, pt, rng=np.random.default_rng(seed), ppc_n=args.ppc)
            ranked = [x for x, _ in post.ranked()]
            top, p_top = post.top()
            g, pg = post.top_group()
            rows.append(dict(truth=sid, seed=seed, n_obs=len(pt.observations), top=top, p_top=round(p_top, 2), rank=ranked.index(sid) + 1, p_truth=round(post.story_post[sid], 2), second=ranked[1] if len(ranked) > 1 else None, group=g, p_group=round(pg, 2), group_ok=g == s.group(), verdict=post.verdict, verdict_group=post.verdict_group, lbf_truth=round(post.fits[sid].log_bf_vs_unknown(), 1)))
    if args.md:
        print("| 真故事 | seed | 观察数 | 第一名（后验） | 真故事名次（后验） | 第二名 | 父层对 | 叶层判决 | 父层判决 | 真故事 log BF |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        for r in rows:
            print(f"| {r['truth']} | {r['seed']} | {r['n_obs']} | {r['top']} ({r['p_top']}) | {r['rank']} ({r['p_truth']}) | {r['second']} | {'对' if r['group_ok'] else '错'} | {r['verdict']} | {r['verdict_group']} | {r['lbf_truth']} |")
    else:
        for r in rows:
            print(json.dumps(r, ensure_ascii=False))
    n = len(rows)
    print()
    print(f"summary: leaf top-1 {sum(r['rank'] == 1 for r in rows)}/{n}   parent top-1 {sum(r['group_ok'] for r in rows)}/{n}   leaf identified-wrong {sum(r['verdict'] == 'identified' and r['rank'] != 1 for r in rows)}   parent identified-wrong {sum(r['verdict_group'] == 'identified' and not r['group_ok'] for r in rows)}")


if __name__ == "__main__":
    main()
