"""批量跑病例：每份病例一行，看前三名、判决、拟合检验。

用法：python -m engine.run_batch <病例或 glob ...> [--stories stories/] [--only a,b] [--now N] [--ppc 200]
"""
from __future__ import annotations

import argparse
import glob
from pathlib import Path

import numpy as np

from vocab.vocab import load_vocab

from .adapter import load_case
from .posterior import posterior
from .schema import load_stories

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", nargs="+")
    ap.add_argument("--stories", default=str(ROOT / "stories"))
    ap.add_argument("--only", default=None)
    ap.add_argument("--now", type=float, default=None)
    ap.add_argument("--ppc", type=int, default=200)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)
    vocab = load_vocab()
    stories = load_stories(args.stories, vocab)
    if args.only:
        keep = [s.strip() for s in args.only.split(",")]
        stories = {k: stories[k] for k in keep}
    paths = []
    for c in args.cases:
        paths += sorted(glob.glob(c)) or [c]
    print(f"stories: {', '.join(stories)}")
    print(f"{'case':<58} {'leaf':<12} {'parent':<12} top-3 (posterior, ppc p)")
    for p in paths:
        try:
            pt = load_case(p, vocab, now_day=args.now)
            if args.now is not None:
                pt = pt.upto(args.now)
            post = posterior(stories, vocab, pt, rng=np.random.default_rng(args.seed), ppc_n=args.ppc)
            top3 = "  ".join(f"{sid}={pr:.2f}(lbf={post.fits[sid].log_bf_vs_unknown():.0f},p={post.fits[sid].ppc_p_claimed:.2f})" for sid, pr in post.ranked()[:3])
            name = Path(p).stem.replace("v5_case_", "")[:56]
            top = post.top()[0]
            g, pg = post.top_group()
            unexp = ",".join(sorted({u[0] for u in post.fits[top].unexplained}))
            print(f"{name:<58} {post.verdict:<12} {post.verdict_group:<12} {top3}   group={g}({pg:.2f}) obs={len(pt.observations)} unmapped={len(pt.unmapped)} unexplained=[{unexp}]")
        except Exception as e:  # noqa: BLE001
            print(f"{Path(p).stem[:56]:<58} ERROR {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
