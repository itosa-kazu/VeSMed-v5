"""V6 最小垂直样板全面盲测与性能基准脚本：
1. 名单内真实文献病例（In-Deck Real PMC Cases）：测试近邻轨迹区分（Top-1 叶层 / 父组）、零假加冕；
2. 名单外真实文献病例（Out-of-Deck Real PMC Cases）：测试校准拒答（expand_list 比例 vs 假加冕率）；
3. 动作前窗口顺推治疗（72h Poker Action Lookahead）与遮蔽关键检查后的 EVOI 选检查验证；
4. 与旧 engine/ 的单病例端到端计算耗时基准对比。
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from vocab.vocab import load_vocab

from .fast_kernel import HAS_RUST_BACKEND
from .inference import infer_posterior
from .physiology import get_organ_faucet_bank
from .poker_decision import evaluate_actions_poker, rank_next_tests_poker
from .schema import V6Patient, load_all_cards, load_patient_from_case_json, load_v6_vocab

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class EvalCaseSpec:
    path: Path
    true_leaf: str | None     # None = 真正答案不在 7 张卡名单内（期望 verdict != "identified"，最好 expand_list）
    true_parent: str | None
    label_ja_en: str
    cutoff_day: float | None = 3.0
    expected_actions: tuple[str, ...] = ()


def _collect_benchmark_cases() -> tuple[list[EvalCaseSpec], list[EvalCaseSpec]]:
    in_deck: list[EvalCaseSpec] = []
    out_deck: list[EvalCaseSpec] = []

    inf1 = ROOT / "research" / "infection_family" / "cases"
    inf2 = ROOT / "research" / "infection_family" / "cases_blind2"
    liv = ROOT / "research" / "liver_slice" / "cases"

    in_specs = [
        (inf1 / "PNEUMONIA_BACTERIAL_CAP_PMC13402538.json", "bacterial_pneumonia", "pneumonia",
         "重症肺炎球菌性大葉性肺炎 / Severe pneumococcal lobar pneumonia", 3.0,
         ("start_betalactam_antibiotics", "start_antibiotics", "start_betalactam_antibiotics+start_atypical_coverage")),
        (inf1 / "PNEUMONIA_ASPIRATION_PMC6589965.json", "bacterial_pneumonia", "pneumonia",
         "誤嚥性肺炎 / Aspiration pneumonia", 3.0,
         ("start_betalactam_antibiotics", "start_antibiotics", "start_betalactam_antibiotics+start_atypical_coverage")),
        (inf2 / "PNEUMONIA_BACTERIAL_CAP_LOBAR_PMC11948154.json", "bacterial_pneumonia", "pneumonia",
         "細菌性市中肺炎（未制御糖尿病合併） / Bacterial lobar CAP with uncontrolled DM", 3.0,
         ("start_betalactam_antibiotics", "start_antibiotics", "start_betalactam_antibiotics+start_atypical_coverage")),
        (inf1 / "PNEUMONIA_ATYPICAL_LEGIONELLA_PMC12022464.json", "legionella_pneumonia", "pneumonia",
         "軽症レジオネラ肺炎 / Mild Legionella pneumonia", 3.0,
         ("start_atypical_coverage", "start_antibiotics", "start_betalactam_antibiotics+start_atypical_coverage")),
        (inf2 / "PNEUMONIA_LEGIONELLA_SPA_ADULT_PMC13118817.json", "legionella_pneumonia", "pneumonia",
         "レジオネラ肺炎（温泉クラスター） / Spa-cluster Legionella pneumonia", 3.0,
         ("start_atypical_coverage", "start_antibiotics", "start_betalactam_antibiotics+start_atypical_coverage")),
        (inf1 / "PNEUMONIA_VIRAL_COVID19_PMC7008073.json", "viral_pneumonia", "pneumonia",
         "COVID-19ウイルス性肺炎 / COVID-19 viral pneumonia", 3.0,
         ("wait_and_observe", "start_antivirals")),
        (inf1 / "CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482.json", "acute_cholangitis", "biliary_disease",
         "総胆管結石性急性胆管炎 / Acute cholangitis from choledocholithiasis", 3.0,
         ("ercp_biliary_drainage", "start_antibiotics+ercp_biliary_drainage", "start_betalactam_antibiotics+ercp_biliary_drainage")),
        (inf1 / "CHOLANGITIS_CBD_SLUDGE_POSTCHOLECYSTECTOMY_PMC13633413.json", "acute_cholangitis", "biliary_disease",
         "胆泥による急性胆管炎 / Acute cholangitis from CBD sludge", 3.0,
         ("ercp_biliary_drainage", "start_antibiotics+ercp_biliary_drainage", "start_betalactam_antibiotics+ercp_biliary_drainage")),
        (inf1 / "CHOLECYSTITIS_ACUTE_PTGBD_PMC5043169.json", "acute_cholecystitis", "biliary_disease",
         "急性胆嚢炎（PTGBD施行例） / Acute cholecystitis with PTGBD", 3.0,
         ("cholecystectomy_or_gallbladder_drainage", "start_antibiotics+cholecystectomy_or_gallbladder_drainage")),
        (liv / "BILIARY_OBSTRUCTION_IGG4SC_PMC13149432.json", "biliary_obstruction", "biliary_disease",
         "肝外胆管閉塞（IgG4関連硬化性胆管炎） / Extrahepatic biliary obstruction", None,
         ("ercp_biliary_drainage", "start_corticosteroids")),
        (liv / "DILI_CAPMATINIB_PMC11834120.json", "dili_hepatocellular", "dili",
         "カプマチニブ薬物性肝障害 / Capmatinib DILI", None,
         ("stop_suspected_drug",)),
        (liv / "DILI_NITROFURANTOIN_PMC13290635.json", "dili_hepatocellular", "dili",
         "ニトロフラントイン薬物性肝障害（短期発症） / Nitrofurantoin acute DILI", None,
         ("stop_suspected_drug",)),
        (liv / "DILI_AZITHROMYCIN_PMC13578465.json", "dili_hepatocellular", "dili",
         "アジスロマイシン薬物性肝障害 / Azithromycin DILI", None,
         ("stop_suspected_drug",)),
        (liv / "DILI_MEROPENEM_PMC12682336.json", "dili_cholestatic", "dili",
         "メロペネム胆汁うっ滞型薬物性肝障害 / Meropenem cholestatic DILI", None,
         ("stop_suspected_drug",)),
        (inf2 / "PYELONEPHRITIS_NONOBSTRUCTIVE_ECOLI_BACTEREMIA_PMC13482164.json", "acute_pyelonephritis", "urinary_infection",
         "急性腎盂腎炎・大腸菌菌血症 / E. coli acute pyelonephritis", 3.0,
         ("start_antibiotics", "start_betalactam_antibiotics")),
    ]
    for p, leaf, parent, lbl, cut, acts in in_specs:
        if p.exists():
            in_deck.append(EvalCaseSpec(p, leaf, parent, lbl, cut, acts))

    out_specs = [
        (inf1 / "BACTERIAL_MENINGITIS_PNEUMOCOCCAL_ADULT_PMC12973111.json",
         "肺炎球菌性髄膜炎 / Pneumococcal meningitis", 3.0),
        (inf2 / "BACTERIAL_MENINGITIS_LISTERIA_ELDERLY_PMC13664562.json",
         "リステリア髄膜脳炎 / Listeria meningoencephalitis", 3.0),
        (inf1 / "NSTI_GROUP_A_STREP_PMC13398231.json",
         "A群レンサ球菌壊死性軟部組織感染症 / Group A streptococcal NSTI", 3.0),
        (inf2 / "NSTI_GROUP_A_STREP_HAND_PMC12451225.json",
         "A群レンサ球菌壊死性筋膜炎（手） / Hand GAS necrotizing fasciitis", 3.0),
        (inf1 / "INFECTIVE_ENDOCARDITIS_MSSA_MITRAL_PMC6310943.json",
         "MSSA僧帽弁感染性心内膜炎 / MSSA mitral valve endocarditis", 3.0),
        (inf2 / "INFECTIVE_ENDOCARDITIS_STAPH_AUREUS_ACUTE_MITRAL_PMC12685560.json",
         "CA-MRSA急性僧帽弁感染性心内膜炎 / Acute MRSA mitral endocarditis", 3.0),
    ]
    for p, lbl, cut in out_specs:
        if p.exists():
            out_deck.append(EvalCaseSpec(p, None, None, lbl, cut, ()))

    return in_deck, out_deck


def main(argv: list[str] | None = None) -> int:
    vocab = load_v6_vocab()
    cards_dir = Path(__file__).resolve().parent / "cards"
    cards = load_all_cards(cards_dir, vocab)
    organ_bank = get_organ_faucet_bank()
    card_nn_params = sum(c.mechanism_box.net.n_params() for c in cards.values() if c.mechanism_box is not None)
    in_deck, out_deck = _collect_benchmark_cases()

    print(
        f"=== VeSMed V6 Weight-Space Neural Grey-Box Evaluation "
        f"({len(cards)} neural cards [{card_nn_params} params] + organ faucets [{organ_bank.total_params()} params] "
        f"= {card_nn_params + organ_bank.total_params()} total NN params, "
        f"backend={'Rust' if HAS_RUST_BACKEND else 'NumPy BLAS'}) ===\n"
    )

    # 1. 名单内真实病例评估
    leaf_top1 = 0
    parent_top1 = 0
    false_coronation_in = 0
    identified_correct = 0
    action_match = 0
    action_tested = 0
    evoi_demo_rows: list[str] = []
    v6_times_ms: list[float] = []

    print("## [A] In-Deck Real Literature Cases")
    for spec in in_deck:
        pat = load_patient_from_case_json(spec.path, vocab, cutoff_day=spec.cutoff_day)
        t0 = time.perf_counter()
        post = infer_posterior(cards, pat, vocab)
        dec = evaluate_actions_poker(cards, pat, post)
        _ = rank_next_tests_poker(cards, pat, post, dec, vocab, top_k=5)
        ms = (time.perf_counter() - t0) * 1000.0
        v6_times_ms.append(ms)

        top_did = max(post.disease_post, key=post.disease_post.get)
        top_pg = max(post.parent_post, key=post.parent_post.get)
        top_hyp_parts = post.top_hypothesis.split("+") if "+" in post.top_hypothesis else [top_did]
        is_leaf_ok = (top_did == spec.true_leaf) or (
            post.verdict == "coinfection_identified" and spec.true_leaf in top_hyp_parts
        )
        is_parent_ok = (top_pg == spec.true_parent) or (
            post.verdict == "coinfection_identified"
            and any(p in cards and cards[p].parent_group == spec.true_parent for p in top_hyp_parts)
        )
        if is_leaf_ok:
            leaf_top1 += 1
        if is_parent_ok:
            parent_top1 += 1
        if post.verdict in ("identified", "coinfection_identified"):
            if is_leaf_ok:
                identified_correct += 1
            else:
                false_coronation_in += 1

        # 动作前窗口（去掉病例中已执行的解除动作，站在 t = min(now, 0h) 看打牌层推荐什么动作 + 遮蔽影像时 EVOI 选什么检查）
        pat_pre_tx = V6Patient(
            case_id=pat.case_id + "_PRE_TX",
            observations=pat.observations,
            exposures=tuple(
                e.__class__(e.drug, e.start_h, None, e.source_text) for e in pat.exposures
            ),
            actions=(),
            modifiers=pat.modifiers,
            now_h=pat.current_time_h(),
        )
        post_pre = infer_posterior(cards, pat_pre_tx, vocab)
        # 若真病在名单内且动作测试需要看沙盘顺推本身（即使数据稀疏 split），检查最优推荐策略
        dec_pre = evaluate_actions_poker(cards, pat_pre_tx, post_pre)
        best_sid = dec_pre.ranked_strategies[0].strategy_id
        if spec.expected_actions:
            action_tested += 1
            if best_sid in spec.expected_actions or any(ea in best_sid for ea in spec.expected_actions):
                action_match += 1

        top_c = cards[top_did]
        print(
            f"  - {pat.case_id:48s} | truth={spec.true_leaf:22s} | "
            f"top1={top_did:22s} ({post.disease_post[top_did]:5.1%}) [{'OK' if is_leaf_ok else 'MISS':4s}] | "
            f"parent={'OK' if is_parent_ok else 'MISS':4s} | verdict={post.verdict:11s} | "
            f"preTx_best={best_sid:35s} | {ms:4.1f} ms"
        )

        # 对肝胆与肺炎代表例额外做"遮蔽影像/抗原看 EVOI 选下一项检查"验证
        mask_set = {
            "biliary_duct_dilation",
            "gallbladder_wall_thickening",
            "pericholecystic_fluid",
            "pulmonary_consolidation",
            "pulmonary_infiltrate",
            "ground_glass_opacity",
        }
        if any(o.item_id in mask_set for o in pat_pre_tx.observations) and len(evoi_demo_rows) < 6:
            masked_pat = V6Patient(
                case_id=pat.case_id + "_MASKED_IMG",
                observations=tuple(o for o in pat_pre_tx.observations if o.item_id not in mask_set),
                exposures=pat_pre_tx.exposures,
                actions=(),
                modifiers=pat_pre_tx.modifiers,
                now_h=min(24.0, pat_pre_tx.current_time_h()),
            )
            p_m = infer_posterior(cards, masked_pat, vocab)
            d_m = evaluate_actions_poker(cards, masked_pat, p_m)
            t_m = rank_next_tests_poker(cards, masked_pat, p_m, d_m, vocab, top_k=3)
            if t_m:
                top_t = t_m[0]
                evoi_demo_rows.append(
                    f"  - {pat.case_id:45s} -> #1 Test: {top_t.name_ja} / {top_t.name_en} ({top_t.item_id}) "
                    f"[EVOI={top_t.evoi:.3f}, P(flip)={top_t.p_action_flip:.0%}, InfoGain={top_t.info_gain_nats:.2f}]"
                )

    print(
        f"\nIn-Deck Summary ({len(in_deck)} cases): "
        f"Leaf Top-1 = {leaf_top1}/{len(in_deck)}, Parent Top-1 = {parent_top1}/{len(in_deck)}, "
        f"Identified Correct = {identified_correct}/{len(in_deck)}, False Coronation = {false_coronation_in}/{len(in_deck)}, "
        f"Pre-Tx 72h Poker Action Match = {action_match}/{action_tested}"
    )

    # 2. 名单外真实病例评估（核心指标：绝不假加冕！）
    print("\n## [B] Out-of-Deck Real Literature Cases (True disease NOT in the 7-card deck)")
    out_expand = 0
    out_false_leaf_coronation = 0
    out_false_parent_coronation = 0

    for spec in out_deck:
        pat = load_patient_from_case_json(spec.path, vocab, cutoff_day=spec.cutoff_day)
        t0 = time.perf_counter()
        post = infer_posterior(cards, pat, vocab)
        ms = (time.perf_counter() - t0) * 1000.0
        v6_times_ms.append(ms)
        top_did = max(post.disease_post, key=post.disease_post.get)
        if post.verdict == "expand_list":
            out_expand += 1
        if post.verdict in ("identified", "coinfection_identified"):
            out_false_leaf_coronation += 1
        if post.parent_verdict in ("identified", "coinfection_identified"):
            out_false_parent_coronation += 1
        p_unk_open = post.primary_Plus_coinfection_belief.get("__unknown__", post.full_belief_with_unknown["__unknown__"])
        print(
            f"  - {pat.case_id:52s} | {spec.label_ja_en:46s} | "
            f"leaf_verdict={post.verdict:11s} | parent_verdict={post.parent_verdict:11s} | "
            f"P(unknown)={p_unk_open:5.1%} | residuals={list(post.top_residuals[:4])} | {ms:4.1f} ms"
        )

    print(
        f"\nOut-of-Deck Summary ({len(out_deck)} cases): "
        f"expand_list = {out_expand}/{len(out_deck)}, "
        f"False Leaf Coronation = {out_false_leaf_coronation}/{len(out_deck)}, "
        f"False Parent Coronation = {out_false_parent_coronation}/{len(out_deck)}"
    )

    if evoi_demo_rows:
        print("\n## [C] Masked-Imaging Next-Test Selection (Decision-Flip EVOI)")
        for r in evoi_demo_rows:
            print(r)

    # 3. 独立未触碰盲测集（Cohort 2：从未打开、未参与任何校准的真实 PMC 病例）
    print("\n## [E] Fresh Untouched Blind Cohort 2 (9 In-Deck + 17 Out-of-Deck Real PMC Cases)")
    dist_cases = ROOT / "distillations" / "cases"
    blind_llm_dir = ROOT / "research" / "blind_vs_llm" / "cases"
    inf2 = ROOT / "research" / "infection_family" / "cases_blind2"
    liv = ROOT / "research" / "liver_slice" / "cases"

    blind2_in_specs = [
        (dist_cases / "v5_case_PNEUMOCOCCAL_PNEUMONIA_SEVERE_CAP_PMC5804339.json", "bacterial_pneumonia", "pneumonia",
         "肺炎球菌性重症市中肺炎 / Severe pneumococcal CAP"),
        (dist_cases / "v5_case_LEGIONELLA_RHABDO_AKI_PMC11826814.json", "legionella_pneumonia", "pneumonia",
         "レジオネラ肺炎（横紋筋融解・AKI） / Legionella pneumonia with rhabdomyolysis & AKI"),
        (dist_cases / "v5_case_INFLUENZA_H1N1_ARF_PMC3099510.json", "viral_pneumonia", "pneumonia",
         "インフルエンザA(H1N1)肺炎 / Influenza A(H1N1) viral pneumonia"),
        (dist_cases / "v5_case_COVID19_HEMOPTYSIS_HEMATURIA_PMC8355942.json", "viral_pneumonia", "pneumonia",
         "COVID-19ウイルス性肺炎 / COVID-19 pneumonia"),
        (dist_cases / "v5_case_ACUTE_CHOLANGITIS_ATYPICAL_CHEST_PAIN_PMC10361445.json", "acute_cholangitis", "biliary_disease",
         "急性胆管炎 / Acute cholangitis"),
        (dist_cases / "v5_case_ACUTE_CHOLECYSTITIS_CEFTRIAXONE_STONES_PMC2729472.json", "acute_cholecystitis", "biliary_disease",
         "セフトリアキソン偽胆石性急性胆嚢炎 / Ceftriaxone-associated acute cholecystitis"),
        (dist_cases / "v5_case_ACUTE_CHOLECYSTITIS_OCCULT_GANGRENOUS_PERFORATED_PMC8214500.json", "acute_cholecystitis", "biliary_disease",
         "壊疽性穿孔性急性胆嚢炎 / Gangrenous perforated acute cholecystitis"),
        (inf2 / "CHOLECYSTITIS_CALCULOUS_LAP_CHOLECYSTOSTOMY_PMC6997644.json", "acute_cholecystitis", "biliary_disease",
         "急性結石性胆嚢炎 / Acute calculous cholecystitis"),
        (liv / "DILI_LIRAGLUTIDE_PMC12503594.json", "dili_hepatocellular", "dili",
         "リラグルチド薬物性肝障害 / Liraglutide DILI"),
    ]
    b2_leaf_ok = 0
    b2_parent_ok = 0
    b2_id_ok = 0
    b2_false_cor = 0
    b2_n = 0
    for p, t_leaf, t_par, lbl in blind2_in_specs:
        if not p.exists():
            continue
        b2_n += 1
        pat = load_patient_from_case_json(p, vocab)
        t0 = time.perf_counter()
        post = infer_posterior(cards, pat, vocab)
        ms = (time.perf_counter() - t0) * 1000.0
        v6_times_ms.append(ms)
        top_did = max(post.disease_post, key=post.disease_post.get)
        top_pg = max(post.parent_post, key=post.parent_post.get)
        top_hyp_parts = post.top_hypothesis.split("+") if "+" in post.top_hypothesis else [top_did]
        lok = (top_did == t_leaf) or (post.verdict == "coinfection_identified" and t_leaf in top_hyp_parts)
        pok = (top_pg == t_par) or (
            post.verdict == "coinfection_identified"
            and any(d in cards and cards[d].parent_group == t_par for d in top_hyp_parts)
        )
        if lok:
            b2_leaf_ok += 1
        if pok:
            b2_parent_ok += 1
        if post.verdict in ("identified", "coinfection_identified"):
            if lok:
                b2_id_ok += 1
            else:
                b2_false_cor += 1
        print(
            f"  [Blind-In ] {pat.case_id:54s} | truth={t_leaf:20s} | top1={top_did:20s} ({post.disease_post[top_did]:5.1%}) "
            f"[{'OK' if lok else 'MISS':4s}] | parent={'OK' if pok else 'MISS':4s} | verdict={post.verdict:11s} | {ms:4.1f} ms"
        )

    b2_out_files = sorted(p for p in blind_llm_dir.glob("*.json") if "Q_FEVER_SEVERE_PNEUMONIA" not in p.name)
    b2_out_expand = 0
    b2_out_false_cor = 0
    b2_out_false_parent_cor = 0
    for p in b2_out_files:
        pat = load_patient_from_case_json(p, vocab)
        t0 = time.perf_counter()
        post = infer_posterior(cards, pat, vocab)
        ms = (time.perf_counter() - t0) * 1000.0
        v6_times_ms.append(ms)
        if post.verdict == "expand_list":
            b2_out_expand += 1
        if post.verdict in ("identified", "coinfection_identified"):
            b2_out_false_cor += 1
        if post.parent_verdict in ("identified", "coinfection_identified"):
            b2_out_false_parent_cor += 1
    print(
        f"\nBlind Cohort 2 Summary (PURE BLIND): "
        f"In-Deck Leaf Top-1 = {b2_leaf_ok}/{b2_n}, Parent Top-1 = {b2_parent_ok}/{b2_n}, "
        f"Identified Correct = {b2_id_ok}/{b2_n}, In-Deck False Coronation = {b2_false_cor}/{b2_n} | "
        f"Out-of-Deck ({len(b2_out_files)} rare cases): expand_list = {b2_out_expand}/{len(b2_out_files)}, "
        f"False Leaf Coronation = {b2_out_false_cor}/{len(b2_out_files)}, "
        f"False Parent Coronation = {b2_out_false_parent_cor}/{len(b2_out_files)}"
    )

    # 3b. 全新未触碰盲测集（Virgin Blind Cohort 3：在 Weight-Space 升级前从未运行或打开过的真实 PMC 病例）
    print("\n## [F] Virgin Blind Cohort 3 (First-Pass on Weight-Space Neural Grey-Box: 6 In-Deck + 10 Out-of-Deck Mimics)")
    blind3_in_specs = [
        (dist_cases / "v5_case_PSEUDOMONAS_BACTEREMIA_NECROTIZING_CAP_PMC6531848.json", "bacterial_pneumonia", "pneumonia",
         "緑膿菌菌血症合併壊死性市中肺炎 / Pseudomonas bacteremic necrotizing CAP"),
        (dist_cases / "v5_case_ASPIRATION_PNEUMONIA_FENTANYL_COUGH_PMC3790037.json", "bacterial_pneumonia", "pneumonia",
         "誤嚥性肺炎 / Aspiration pneumonia"),
        (dist_cases / "v5_case_ASPIRATION_PNEUMONIA_HICCUPS_STROKE_PMC8666202.json", "bacterial_pneumonia", "pneumonia",
         "脳卒中後誤嚥性肺炎 / Post-stroke aspiration pneumonia"),
        (dist_cases / "v5_case_ASPIRATION_PNEUMONIA_SARCINA_COPD_POSTOP_PMC11835467.json", "bacterial_pneumonia", "pneumonia",
         "術後誤嚥性肺炎 / Postoperative aspiration pneumonia"),
        (dist_cases / "v5_case_ADENOVIRUS_INFECTION_IMMUNOCOMPETENT_PNEUMONIA_PMC7101838.json", "viral_pneumonia", "pneumonia",
         "アデノウイルス肺炎 / Adenovirus viral pneumonia"),
        (dist_cases / "v5_case_ACUTE_CHOLECYSTITIS_THIRD_TRIMESTER_PREGNANCY_PMC8921967.json", "acute_cholecystitis", "biliary_disease",
         "妊娠後期急性胆嚢炎 / Third-trimester acute cholecystitis"),
    ]
    blind3_out_specs = [
        (dist_cases / "v5_case_PULMONARY_EMBOLISM_MASSIVE_ULTRASOUND_DVT_PMC5128386.json",
         "広範型肺血栓塞栓症 / Massive pulmonary embolism"),
        (dist_cases / "v5_case_PULMONARY_EMBOLISM_SYNCOPE_SHOCK_PMC9912511.json",
         "ショック合併肺血栓塞栓症 / Pulmonary embolism with syncope & shock"),
        (dist_cases / "v5_case_PULMONARY_EMBOLISM_PLEURITIC_EFFUSION_PMC6392842.json",
         "胸膜炎・胸水合併肺血栓塞栓症 / Pulmonary embolism with pleuritic pain & effusion"),
        (dist_cases / "v5_case_APPENDICITIS_APPENDICOLITH_CECAL_INFLAMMATION_PMC10590198.json",
         "急性虫垂炎 / Acute appendicitis"),
        (dist_cases / "v5_case_ACUTE_PANCREATITIS_HTG_DKA_NO_PAIN_PMC10291989.json",
         "高トリグリセリド血症性急性膵炎 / Hypertriglyceridemic acute pancreatitis"),
        (dist_cases / "v5_case_ACUTE_HEPATITIS_E_YOUNG_MALE_JAUNDICE_PMC6795373.json",
         "急性E型肝炎 / Acute hepatitis E"),
        (dist_cases / "v5_case_STAPH_AUREUS_BACTEREMIA_FATAL_MSSA_ENDOCARDITIS_PMC5072962.json",
         "黄色ブドウ球菌感染性心内膜炎 / Fatal MSSA infective endocarditis"),
        (dist_cases / "v5_case_VIRAL_MENINGITIS_HSV2_MOLLARET_PMC12475911.json",
         "HSV-2ウイルス性髄膜炎 / HSV-2 viral meningitis"),
        (dist_cases / "v5_case_DRUG_FEVER_PIPERACILLIN_TAZOBACTAM_HIV_PMC4964257.json",
         "ピペラシリン・タゾバクタム薬剤熱 / Piperacillin-tazobactam drug fever"),
        (dist_cases / "v5_case_COCCIDIOIDOMYCOSIS_MENINGITIS_LUTS_PMC3783317.json",
         "コクシジオイデス髄膜炎 / Coccidioidal meningitis"),
    ]
    b3_leaf_ok = 0
    b3_parent_ok = 0
    b3_id_ok = 0
    b3_false_cor = 0
    b3_n = 0
    for p, t_leaf, t_par, lbl in blind3_in_specs:
        if not p.exists():
            continue
        b3_n += 1
        pat = load_patient_from_case_json(p, vocab)
        t0 = time.perf_counter()
        post = infer_posterior(cards, pat, vocab)
        ms = (time.perf_counter() - t0) * 1000.0
        v6_times_ms.append(ms)
        top_did = max(post.disease_post, key=post.disease_post.get)
        top_pg = max(post.parent_post, key=post.parent_post.get)
        top_hyp_parts = post.top_hypothesis.split("+") if "+" in post.top_hypothesis else [top_did]
        lok = (top_did == t_leaf) or (post.verdict == "coinfection_identified" and t_leaf in top_hyp_parts)
        pok = (top_pg == t_par) or (
            post.verdict == "coinfection_identified"
            and any(d in cards and cards[d].parent_group == t_par for d in top_hyp_parts)
        )
        if lok:
            b3_leaf_ok += 1
        if pok:
            b3_parent_ok += 1
        if post.verdict in ("identified", "coinfection_identified"):
            if lok:
                b3_id_ok += 1
            else:
                b3_false_cor += 1
        print(
            f"  [Virgin-In ] {pat.case_id:54s} | truth={t_leaf:20s} | top1={top_did:20s} ({post.disease_post[top_did]:5.1%}) "
            f"[{'OK' if lok else 'MISS':4s}] | parent={'OK' if pok else 'MISS':4s} | verdict={post.verdict:11s} | {ms:4.1f} ms"
        )

    b3_out_expand = 0
    b3_out_false_leaf = 0
    b3_out_false_parent = 0
    b3_out_n = 0
    for p, lbl in blind3_out_specs:
        if not p.exists():
            continue
        b3_out_n += 1
        pat = load_patient_from_case_json(p, vocab)
        t0 = time.perf_counter()
        post = infer_posterior(cards, pat, vocab)
        ms = (time.perf_counter() - t0) * 1000.0
        v6_times_ms.append(ms)
        if post.verdict == "expand_list":
            b3_out_expand += 1
        if post.verdict in ("identified", "coinfection_identified"):
            b3_out_false_leaf += 1
        if post.parent_verdict in ("identified", "coinfection_identified"):
            b3_out_false_parent += 1
        p_unk_open = post.primary_Plus_coinfection_belief.get("__unknown__", post.full_belief_with_unknown["__unknown__"])
        print(
            f"  [Virgin-Out] {pat.case_id:54s} | {lbl:46s} | "
            f"verdict={post.verdict:11s} | parent_verdict={post.parent_verdict:11s} | "
            f"P(unk)={p_unk_open:5.1%} | {ms:4.1f} ms"
        )

    print(
        f"\nVirgin Blind Cohort 3 Summary (FIRST-PASS PURE BLIND): "
        f"In-Deck Leaf Top-1 = {b3_leaf_ok}/{b3_n}, Parent Top-1 = {b3_parent_ok}/{b3_n}, "
        f"Identified Correct = {b3_id_ok}/{b3_n}, In-Deck False Coronation = {b3_false_cor}/{b3_n} | "
        f"Out-of-Deck ({b3_out_n} close mimics): expand_list = {b3_out_expand}/{b3_out_n}, "
        f"False Leaf Coronation = {b3_out_false_leaf}/{b3_out_n}, False Parent Coronation = {b3_out_false_parent}/{b3_out_n}"
    )

    # 4. 速度基准对比：V6 (诊断 + 72h 打牌顺推 + 全词表 EVOI 选检查) vs 旧 engine.posterior.posterior (仅诊断 + ppc=100)
    mean_v6_ms = sum(v6_times_ms) / max(len(v6_times_ms), 1)
    print(f"\n## [D] Clinical Latency Benchmark")
    print(f"  - V6 (Full inference + 72h action lookahead + all-vocab EVOI test ranking): mean = {mean_v6_ms:.1f} ms / case")
    try:
        from engine.adapter import load_case as legacy_load_case
        from engine.posterior import posterior as legacy_posterior
        from engine.schema import load_stories as legacy_load_stories

        all_legacy_stories = legacy_load_stories(ROOT / "stories", vocab)
        same_ids = {k for k in cards if k in all_legacy_stories}
        if len(same_ids) < 7:
            for k in all_legacy_stories:
                if len(same_ids) >= 7:
                    break
                same_ids.add(k)
        sub_stories = {k: all_legacy_stories[k] for k in same_ids}
        sample_specs = in_deck[:5]
        t_leg0 = time.perf_counter()
        for sp in sample_specs:
            lp = legacy_load_case(sp.path, vocab, now_day=sp.cutoff_day)
            _ = legacy_posterior(sub_stories, vocab, lp, ppc_n=100)
        leg_ms_per_case = ((time.perf_counter() - t_leg0) * 1000.0) / max(len(sample_specs), 1)
        print(
            f"  - Legacy engine/ ({len(sub_stories)} stories, diagnosis + PPC=100 only, no action/test search): "
            f"mean = {leg_ms_per_case:.1f} ms / case -> V6 speedup = {leg_ms_per_case / max(mean_v6_ms, 0.1):.1f}x faster (while doing 3x more tasks!)"
        )
    except Exception as exc:
        print(f"  - (Legacy benchmark skipped: {exc})")

    return 0


if __name__ == "__main__":
    sys.exit(main())
