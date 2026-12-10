"""V6 单病例端到端命令行入口：输出诊断后验（叶层 + 父层 + 鬼牌槽位）、残余所见、72h 打牌式出牌评估、EVOI 下一项检查排序与耗时。

用法：
  python -m v6.run_case <case.json> [--cutoff-day 3.0] [--cards-dir v6/cards]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from vocab.vocab import load_vocab

from .fast_kernel import HAS_RUST_BACKEND
from .inference import infer_posterior
from .poker_decision import evaluate_actions_poker, rank_next_tests_poker
from .schema import load_all_cards, load_patient_from_case_json, load_v6_vocab


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run VeSMed V6 sandbox + poker decision engine on a clinical case.")
    parser.add_argument("case_json", type=str, help="Path to clinical case JSON")
    parser.add_argument("--cutoff-day", type=float, default=None, help="Optional cutoff day relative to presentation")
    parser.add_argument("--cards-dir", type=str, default=str(Path(__file__).resolve().parent / "cards"))
    parser.add_argument("--top-tests", type=int, default=6)
    args = parser.parse_args(argv)

    t0 = time.perf_counter()
    vocab = load_v6_vocab()
    cards = load_all_cards(args.cards_dir, vocab)
    patient = load_patient_from_case_json(args.case_json, vocab, cutoff_day=args.cutoff_day)

    t_infer0 = time.perf_counter()
    post = infer_posterior(cards, patient, vocab)
    decision = evaluate_actions_poker(cards, patient, post)
    next_tests = rank_next_tests_poker(cards, patient, post, decision, vocab, top_k=args.top_tests)
    compute_ms = (time.perf_counter() - t_infer0) * 1000.0
    total_ms = (time.perf_counter() - t0) * 1000.0

    backend_name = "Rust (vesmed_v6_rust + Rayon)" if HAS_RUST_BACKEND else "Vectorized NumPy BLAS"
    print(f"=== VeSMed V6 Case Report: {patient.case_id} ===")
    print(
        f"Time window: up to {patient.current_time_h():.1f} h ({patient.current_time_h()/24.0:.2f} d) | "
        f"Observations: {len(patient.observations)} | Actions: {len(patient.actions)} | "
        f"Backend: {backend_name} | Compute: {compute_ms:.1f} ms (Total w/ IO: {total_ms:.1f} ms)"
    )
    print(
        f"Verdict: leaf={post.verdict} | parent={post.parent_verdict} | "
        f"P(outside-deck / __unknown__)={post.full_belief_with_unknown['__unknown__']:.1%}"
    )

    print("\n[1] Disease Posterior (日本語病名 / English name / disease_id)")
    ranked_dids = sorted(cards.keys(), key=lambda d: -post.disease_post[d])
    for did in ranked_dids:
        c = cards[did]
        fit = post.fits[did]
        p = post.disease_post[did]
        fit_tag = "PASS" if fit.passes_fit else f"FAIL({'; '.join(fit.fit_fail_reasons)})"
        eff_str = ""
        if fit.action_efficacy_post:
            eff_parts = [f"{aid}:p_eff={pv:.0%}" for aid, pv in fit.action_efficacy_post.items()]
            eff_str = f" | prior_tx[{', '.join(eff_parts)}]"
        print(
            f"  - {p:6.1%} | logBF={fit.log_bf_vs_unknown:+6.2f} | {fit_tag:28s} | "
            f"{c.name_ja} / {c.name_en} ({did}, parent={c.parent_group}){eff_str}"
        )

    if post.top_residuals:
        res_labels = [
            f"{vocab.items[r].name_ja} / {vocab.items[r].name_en} ({r})" if r in vocab.items else r
            for r in post.top_residuals
        ]
        print(f"\n[!] Unexplained Abnormal Residuals (for top card): {', '.join(res_labels)}")

    print(f"\n[2] 72h Poker Action Lookahead (status={decision.status})")
    print(f"  Rationale: {decision.rationale_cn}")
    for ev in decision.ranked_strategies[:6]:
        print(
            f"  - loss={ev.total_loss_72h:5.3f} (burden={ev.expected_organ_burden_72h:5.3f}, "
            f"48h_redline={ev.p_redline_danger_48h:5.1%}, harm={ev.harm_cost:4.2f}) | "
            f"{ev.label_ja} / {ev.label_en} [{ev.strategy_id}]"
        )

    print("\n[3] Next Diagnostic Tests by Decision-Flip EVOI (vs Shannon Entropy)")
    if not next_tests:
        print("  (No further discriminative tests needed)")
    for t in next_tests:
        print(
            f"  - EVOI={t.evoi:6.4f} | P(flip)={t.p_action_flip:5.1%} | InfoGain={t.info_gain_nats:5.3f} nats | "
            f"{t.name_ja} / {t.name_en} ({t.item_id}) "
            f"[+ -> {t.action_if_positive_or_high} | - -> {t.action_if_negative_or_low}]"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
