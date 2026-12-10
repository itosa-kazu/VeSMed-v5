"""V6 机制卡上岗前自检（不碰任何真实病例）：
1. 全部卡片通过报名表答全卷与 schema 校验；
2. 器官浴缸硬约束 U1-U10 全过；
3. 合成轨迹互认（每张卡生成典型轨迹，检验能否认回自己及父组）；
4. 删掉真父组后的扩名单自检（检验不存在假加冕）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from vocab.vocab import load_vocab

from .fast_kernel import LatentGridSpec, simulate_card_batch
from .inference import infer_posterior
from .physiology import verify_organ_hard_constraints
from .schema import V6Exposure, V6Observation, V6Patient, load_all_cards, load_v6_vocab


def run_selfcheck(cards_dir: str | Path | None = None) -> int:
    cdir = Path(cards_dir) if cards_dir else (Path(__file__).resolve().parent / "cards")
    vocab = load_v6_vocab()
    violations = verify_organ_hard_constraints()
    if violations:
        print(f"Organ constraint FAIL: {violations}")
        return 1

    cards = load_all_cards(cdir, vocab)
    print(f"Loaded and validated {len(cards)} V6 disease mechanism cards from {cdir}:")
    for did, c in cards.items():
        print(f"  - {c.name_ja} / {c.name_en} ({did}, parent={c.parent_group}, driver={c.driver_mode})")

    rng = np.random.default_rng(20261209)
    t_h = np.arange(-120.0, 98.0, 2.0, dtype=np.float64)

    top1_hits = 0
    parent_hits = 0
    false_coronations_when_deleted = 0
    expand_when_deleted = 0

    for did, card in cards.items():
        # 生成一名典型住院中等严重度合成病人在 Day 0, Day 1, Day 2, Day 3 的面板
        exps = (V6Exposure("suspected_drug", -96.0, None),) if card.driver_mode == "exposure" else ()
        dummy_pat = V6Patient(case_id=f"SYNTH_{did}", observations=(), exposures=exps, now_h=72.0)
        onset_val = 24.0 if card.driver_mode == "exposure" else -48.0
        third_val = card.plateau_h.mid(log=True) if (card.driver_mode == "self_limited" and card.plateau_h) else card.fire_decay_hl_h.mid(log=True)
        single_grid = LatentGridSpec(
            onset_h=np.asarray([onset_val]),
            severity=np.asarray([1.15]),
            decay_or_plateau_h=np.asarray([third_val]),
            action_mask=np.zeros((1, 0), dtype=bool),
            relevant_actions=(),
            prior_weights=np.asarray([1.0]),
        )
        panel_items = (
            "body_temperature",
            "serum_crp",
            "serum_procalcitonin",
            "white_blood_cell_count",
            "serum_alt",
            "serum_ast",
            "serum_alkaline_phosphatase",
            "serum_bilirubin_total",
            "oxygen_saturation",
            "respiratory_rate",
        ) + tuple(card.focal_readouts.keys())
        trajs, _ = simulate_card_batch(card, dummy_pat, single_grid, t_h, vocab, only_items=panel_items)

        obs_list: list[V6Observation] = []
        sample_hours = (0.0, 24.0, 48.0, 72.0)
        for sh in sample_hours:
            k_idx = int(round((sh - float(t_h[0])) / 2.0))
            for item_id in panel_items[:10]:
                val = float(trajs[item_id][0, k_idx])
                obs_list.append(V6Observation(item_id, sh, val))

        # 采样该卡的高概率局灶所见与其余卡的高概率局灶阴性对照
        all_focal_binaries = {
            fid
            for c in cards.values()
            for fid, fr in c.focal_readouts.items()
            if fr.kind == "binary" and (fr.p_present or 0.0) >= 0.55
        }
        k0 = int(round((0.0 - float(t_h[0])) / 2.0))
        for fid in sorted(all_focal_binaries):
            fr = card.focal_readouts.get(fid)
            p_true = float(fr.p_present) if (fr is not None and fr.p_present is not None) else float(vocab.items[fid].healthy_prevalence or 0.01)
            drawn = 1.0 if p_true >= 0.55 else (0.0 if p_true <= 0.15 else float(rng.random() < p_true))
            obs_list.append(V6Observation(fid, 0.0, drawn))

        synth_pat = V6Patient(case_id=f"SYNTH_{did}", observations=tuple(obs_list), exposures=exps, now_h=72.0)
        post = infer_posterior(cards, synth_pat, vocab)
        pred_top = max(post.disease_post, key=post.disease_post.get)
        if pred_top == did:
            top1_hits += 1
        if cards[pred_top].parent_group == card.parent_group:
            parent_hits += 1

        # 删掉整个父组后检验：不能假加冕别组
        reduced = {k: v for k, v in cards.items() if v.parent_group != card.parent_group}
        if reduced:
            post_del = infer_posterior(reduced, synth_pat, vocab)
            if post_del.verdict == "identified":
                false_coronations_when_deleted += 1
                bad_top = max(post_del.disease_post, key=post_del.disease_post.get)
                print(f"  [!] False coronation when {card.parent_group} deleted on {did} -> {bad_top} (post={post_del.disease_post[bad_top]:.2f})")
            elif post_del.verdict == "expand_list":
                expand_when_deleted += 1

        print(
            f"  [{did:22s}] top1={pred_top:22s} ({post.disease_post[pred_top]:5.1%}) | "
            f"verdict={post.verdict:11s} | parent_verdict={post.parent_verdict:11s}"
        )

    n = len(cards)
    print(
        f"\nSummary: leaf top-1 = {top1_hits}/{n}, parent top-1 = {parent_hits}/{n}, "
        f"when true parent deleted: expand_list = {expand_when_deleted}/{n}, false coronation = {false_coronations_when_deleted}/{n}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(run_selfcheck())
