"""扫两个引擎常数：幅度空格上限（severity grid 的最大值）和峰值范围的除数（RANGE_DIV）。

在两类数据上同时看：
- 合成自检：每个故事按自己的曲线生成病人（用默认常数生成一次，所有设定共用同一批假病人），
  名单全在时能否认回自己；删掉真故事所在的整组后是否判 expand_list（不乱加冕）。
- 校准病例集：--set name@glob1,glob2@truth.json@now。每组按 engine.eval_family 评分。

输出一张表（markdown），每行一个 (sev_max, range_div) 设定。只报数，不自动选；取舍写进 RESULTS。

用法（PowerShell）：
  python -m engine.sweep --sev-max 1.5,2,2.5,3 --range-div 2,3,4 --jobs 8 --ppc 100 `
      --set "infection@research/infection_family/cases/*.json@research/infection_family/truth.json@3" `
      --set "liver@research/liver_slice/cases/*.json,distillations/cases/v5_case_ACUTE_HEPATITIS_A_*.json@research/liver_slice/truth.json@14" `
      --out stories/sweep_2026-10-19.md
"""
from __future__ import annotations

import argparse
import dataclasses
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]

BASE_GRID = (0.5, 0.75, 1.0, 1.25, 1.5)
EXTRA = (2.0, 2.5, 3.0, 4.0)


def severity_grid(sev_max: float) -> tuple[float, ...]:
    """默认网格 + 往上追加的点（不改动 ≤1.5 的部分，所以 sev_max=1.5 就是现状）。"""
    return tuple(BASE_GRID) + tuple(x for x in EXTRA if x <= sev_max + 1e-9)


def set_range_div(rd: float) -> None:
    from . import generator

    generator.RANGE_DIV = float(rd)
    generator.MODEL_SIGMA_FLOOR_LOG = 0.2 * (4.0 / float(rd))
    generator.clear_cache()


def parse_set(spec: str):
    name, globs, truth, now = spec.split("@")
    paths = []
    for g in globs.split(","):
        paths += sorted(glob.glob(str(ROOT / g))) or sorted(glob.glob(g))
    return dict(name=name, paths=paths, truth=json.loads(Path(truth).read_text(encoding="utf-8")), now=None if now in ("", "none") else float(now))


def build_synth(stories, vocab, seeds: int):
    """用默认常数生成合成病人（每个故事 seeds 个），返回 [(story_id, Patient)]。"""
    import zlib

    from .selfcheck_stories import synth_patient

    out = []
    for sid, s in stories.items():
        for seed in range(seeds):
            # crc32 而不是 hash()：Python 的 str hash 每个进程不同，这里要跨运行可复现
            pt, _ = synth_patient(s, vocab, np.random.default_rng(1000 + 17 * seed + zlib.crc32(sid.encode()) % 1000), extra_claimed=True)
            out.append((sid, pt))
    return out


def run_combo(args):
    """一个子进程跑一个设定。返回 dict。"""
    sev_max, rd, sets, synth, ppc, seed, stories_dir = args
    sys.path.insert(0, str(ROOT))
    from vocab.vocab import load_vocab

    from .eval_family import evaluate, summarize
    from .posterior import posterior
    from .schema import load_stories

    set_range_div(rd)
    vocab = load_vocab()
    grid = severity_grid(sev_max)
    stories = {k: dataclasses.replace(v, severity_grid=grid) for k, v in load_stories(stories_dir, vocab).items()}
    out = dict(sev_max=sev_max, range_div=rd, n_sev=len(grid))
    # 合成自检
    top1 = ident_ok = ident_wrong = 0
    rm_expand = rm_crown = 0
    for sid, pt in synth:
        post = posterior(stories, vocab, pt, rng=np.random.default_rng(seed), ppc_n=ppc)
        top, _ = post.top()
        top1 += top == sid
        ident_ok += post.verdict == "identified" and top == sid
        ident_wrong += post.verdict == "identified" and top != sid
        grp = stories[sid].group()
        without = {k: v for k, v in stories.items() if v.group() != grp}
        post2 = posterior(without, vocab, pt, rng=np.random.default_rng(seed), ppc_n=ppc)
        rm_expand += post2.verdict == "expand_list"
        rm_crown += post2.verdict == "identified"
    n = len(synth)
    out["synth"] = dict(n=n, top1=top1, identified_correct=ident_ok, identified_wrong=ident_wrong, removed_expand=rm_expand, removed_crown=rm_crown)
    # 校准病例
    for st in sets:
        rows = evaluate(st["paths"], st["truth"], stories, vocab, now=st["now"], ppc=ppc, seed=seed)
        out[st["name"]] = summarize(rows)
        out[st["name"] + "_rows"] = [dict(case=r["case"], verdict=r["verdict"], top=r["top_leaf"], p=r["p_leaf"], rank=r["rank_truth"], ppc=r["ppc_top"], lbf=r["lbf_top"], removed=r["removed_verdict"], removed_top=r["removed_top"]) for r in rows]
    return out


def to_markdown(results, set_names):
    hdr = ["sev_max", "n_sev", "range_div", "合成 top1", "合成 加冕对/错", "合成 删真组→expand", "合成 删真组假加冕"]
    for nm in set_names:
        hdr += [f"{nm} 叶top1", f"{nm} 父top1", f"{nm} 加冕对", f"{nm} 假加冕(叶/父)", f"{nm} split/expand", f"{nm} 删真组→expand", f"{nm} 删真组假加冕"]
    lines = ["| " + " | ".join(hdr) + " |", "|" + "---|" * len(hdr)]
    for r in results:
        s = r["synth"]
        row = [f"{r['sev_max']:g}", str(r["n_sev"]), f"{r['range_div']:g}", f"{s['top1']}/{s['n']}", f"{s['identified_correct']}/{s['identified_wrong']}", f"{s['removed_expand']}/{s['n']}", str(s["removed_crown"])]
        for nm in set_names:
            c = r[nm]
            row += [c["leaf_top1"], c["parent_top1"], c["identified_correct"], f"{c['false_crown_leaf']} / {c['false_crown_parent']}", f"{c['split']}/{c['expand_list']}", c["removed_expand_list"], c["removed_false_crown"]]
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sev-max", default="1.5,2,2.5,3")
    ap.add_argument("--range-div", default="2,3,4")
    ap.add_argument("--set", action="append", default=[], help="name@glob1,glob2@truth.json@now")
    ap.add_argument("--stories", default=str(ROOT / "stories"))
    ap.add_argument("--ppc", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--synth-seeds", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    sys.path.insert(0, str(ROOT))
    from vocab.vocab import load_vocab

    from .schema import load_stories

    vocab = load_vocab()
    stories = load_stories(args.stories, vocab)
    sets = [parse_set(s) for s in args.set]
    synth = build_synth(stories, vocab, args.synth_seeds)  # 默认常数下生成一次
    combos = [(float(a), float(b), sets, synth, args.ppc, args.seed, args.stories) for a in args.sev_max.split(",") for b in args.range_div.split(",")]
    print(f"{len(combos)} combos × ({len(synth)} synth + {sum(len(s['paths']) for s in sets)} cases), jobs={args.jobs}", flush=True)
    results = []
    with ProcessPoolExecutor(max_workers=args.jobs) as ex:
        for r in ex.map(run_combo, combos):
            results.append(r)
            print(json.dumps({k: v for k, v in r.items() if not k.endswith("_rows")}, ensure_ascii=False), flush=True)
    md = to_markdown(results, [s["name"] for s in sets])
    print()
    print(md)
    if args.out:
        p = Path(args.out)
        p.write_text(md + "\n\n```json\n" + json.dumps(results, ensure_ascii=False, indent=1) + "\n```\n", encoding="utf-8")
        print("wrote", p)


if __name__ == "__main__":
    main()
