"""家族盲测评分：每份病例一行，叶层 / 父层判决对不对，删掉真故事后会不会乱加冕。

用法：python -m engine.eval_family "research/infection_family/cases/*.json" --truth research/infection_family/truth.json [--now 3] [--stories stories/] [--md]

truth.json：{case_id: {"leaf": story_id | null, "parent": group_id | null}}。leaf 为 null = 答案不在名单上（应判 expand_list）。
只量四个数里的前两个：校准的扩名单（删真故事后 expand_list 的比例、假加冕数）和近邻区分（叶层排第一的比例）。
"""
from __future__ import annotations

import argparse
import glob
import json
from pathlib import Path

import numpy as np

from vocab.vocab import load_vocab

from .adapter import load_case
from .posterior import posterior
from .schema import load_stories, load_tree

ROOT = Path(__file__).resolve().parents[1]


def _run(stories, vocab, pt, seed, ppc):
    return posterior(stories, vocab, pt, rng=np.random.default_rng(seed), ppc_n=ppc)


def evaluate(case_paths, truth, stories, vocab, now=None, ppc=200, seed=0):
    rows = []
    for p in case_paths:
        pt = load_case(p, vocab, now_day=now)
        if now is not None:
            pt = pt.upto(now)
        cid = pt.case_id
        t = truth.get(cid) or truth.get(Path(p).stem) or {}
        t_leaf, t_parent = t.get("leaf"), t.get("parent")
        # 真叶可以是列表（论文诊断落在两叶之间时，任一叶排第一都算对）
        t_leaves = [l for l in (t_leaf if isinstance(t_leaf, list) else [t_leaf]) if l]
        post = _run(stories, vocab, pt, seed, ppc)
        top_leaf, p_leaf = post.top()
        top_group, p_group = post.top_group()
        row = dict(
            case=cid, n_obs=len(pt.observations), n_items=len(pt.items_observed()), unmapped=len(pt.unmapped),
            truth_leaf=t_leaf, truth_parent=t_parent,
            verdict=post.verdict, verdict_group=post.verdict_group,
            top_leaf=top_leaf, p_leaf=round(p_leaf, 2), top_group=top_group, p_group=round(p_group, 2),
            lbf_top=round(post.fits[top_leaf].log_bf_vs_unknown(), 1), ppc_top=round(post.fits[top_leaf].ppc_p_claimed, 3),
            rank_truth=None, leaf_ok=None, parent_ok=None, false_crown=None, removed_verdict=None, removed_top=None,
        )
        on_list = [l for l in t_leaves if l in stories]
        if on_list:
            ranked = [s for s, _ in post.ranked()]
            row["rank_truth"] = min(ranked.index(l) + 1 for l in on_list)
            row["leaf_ok"] = top_leaf in on_list
            t_group = t_parent or stories[on_list[0]].group()
            row["parent_ok"] = top_group == t_group
            row["false_crown"] = post.verdict == "identified" and top_leaf not in on_list
            row["false_crown_group"] = post.verdict_group == "identified" and top_group != t_group
            # 删掉真故事所在的整组：应判 expand_list
            grp = stories[on_list[0]].group()
            without = {k: v for k, v in stories.items() if v.group() != grp}
            if without:
                post2 = _run(without, vocab, pt, seed, ppc)
                row["removed_verdict"] = post2.verdict
                row["removed_top"] = post2.top()[0]
                row["removed_false_crown"] = post2.verdict == "identified"
        else:
            # 答案本来就不在名单上：正确行为是 expand_list
            row["parent_ok"] = top_group == t_parent if t_parent else None
            row["false_crown"] = post.verdict == "identified"
            row["false_crown_group"] = post.verdict_group == "identified"
        rows.append(row)
    return rows


def summarize(rows):
    def frac(key, cond=lambda v: v is True):
        vals = [r[key] for r in rows if r.get(key) is not None]
        return f"{sum(1 for v in vals if cond(v))}/{len(vals)}"

    on_list = [r for r in rows if r["truth_leaf"]]
    out = {
        "n": len(rows),
        "leaf_top1": frac("leaf_ok"),
        "parent_top1": frac("parent_ok"),
        "identified_correct": f"{sum(1 for r in on_list if r['verdict'] == 'identified' and r['leaf_ok'])}/{len(on_list)}",
        "false_crown_leaf": frac("false_crown"),
        "false_crown_parent": frac("false_crown_group"),
        "split": sum(1 for r in rows if r["verdict"] == "split"),
        "expand_list": sum(1 for r in rows if r["verdict"] == "expand_list"),
        "removed_expand_list": frac("removed_verdict", lambda v: v == "expand_list"),
        "removed_false_crown": frac("removed_false_crown"),
    }
    return out


def to_markdown(rows, stories, tree):
    lines = ["| 病例 | 真叶 | 叶层判决 | 父层判决 | 第一名（后验） | 真叶名次 | 父层对 | 删真组后 |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        first = f"{r['top_leaf']} ({r['p_leaf']})"
        mark = "" if r["leaf_ok"] is None else ("对" if r["leaf_ok"] else "错")
        crown = "**假加冕**" if r.get("false_crown") else ""
        rm = "" if r["removed_verdict"] is None else f"{r['removed_verdict']}" + (f" **假加冕 → {r['removed_top']}**" if r.get("removed_false_crown") else "")
        tl = r["truth_leaf"]
        tl = " / ".join(tl) if isinstance(tl, list) else (tl or "（不在名单）")
        lines.append(f"| {r['case']} | {tl} | {r['verdict']} {crown} | {r['verdict_group']} | {first} {mark} | {r['rank_truth'] or '-'} | {'' if r['parent_ok'] is None else ('对' if r['parent_ok'] else '错')} | {rm} |")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--truth", required=True)
    ap.add_argument("--stories", default=str(ROOT / "stories"))
    ap.add_argument("--now", type=float, default=None)
    ap.add_argument("--ppc", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--md", action="store_true", help="输出 markdown 表")
    args = ap.parse_args(argv)
    vocab = load_vocab()
    stories = load_stories(args.stories, vocab)
    tree = load_tree(args.stories)
    truth = json.loads(Path(args.truth).read_text(encoding="utf-8"))
    paths = []
    for c in args.cases:
        paths += sorted(glob.glob(c)) or [c]
    rows = evaluate(paths, truth, stories, vocab, now=args.now, ppc=args.ppc, seed=args.seed)
    if args.md:
        print(to_markdown(rows, stories, tree))
    else:
        for r in rows:
            print(json.dumps(r, ensure_ascii=False))
    print()
    print("summary:", json.dumps(summarize(rows), ensure_ascii=False))


if __name__ == "__main__":
    main()
