"""V6 双钟动态迷雾打牌（Rolling-Horizon Clinical Poker）+ 主动拆信封一锤定音收敛 综合评测脚本。

评测三组真实 PMC 病例：
1. 名单内 15 例真实多时间点/典型病例（含肺炎、胆道、肝细胞型 DILI、胆汁淤积型 DILI）：
   - 对比【静态迷雾封死】vs【双钟滚动打牌 + EVOI 主动拆信封】的父组存活率、叶层最终命中率、假加冕率、治疗前保命动作安全率；
   - 展示代表性多日重症病例的逐轮打牌实况回放（Round 1 浓雾 -> Round 2 拆信封 -> Round 3 治疗反应动态识破 -> Round 4 终局收敛）。
2. 名单外 10 例高相似临床近邻（肺血栓塞栓症、急性膵炎、急性虫垂炎、急性E型肝炎、薬剤熱、心内膜炎、髄膜炎）；
3. 全新未开封 Virgin Sequential Cohort 4（6 例首次运行的高迷惑肝胆/败血症真实 PMC 病例）。
"""
from __future__ import annotations

import sys
from pathlib import Path

from .physiology import get_organ_faucet_bank
from .rolling_horizon import (
    RollingEpisodeSummary,
    print_episode_play_by_play,
    run_chief_complaint_anamnesis_r_cc,
    run_rolling_horizon_case,
)
from .schema import load_all_cards, load_patient_from_case_json, load_v6_vocab
from .inference import infer_posterior

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    vocab = load_v6_vocab()
    cards = load_all_cards(Path(__file__).resolve().parent / "cards", vocab)
    organ_bank = get_organ_faucet_bank()
    card_params = sum(c.mechanism_box.net.n_params() for c in cards.values() if c.mechanism_box is not None)

    print(
        f"=== VeSMed V6 Rolling-Horizon Clinical Poker & Sealed-Envelope Benchmark ===\n"
        f"Deck: {len(cards)} Neural Weight-Space Cards ({card_params} params) + "
        f"Organ Faucets ({organ_bank.total_params()} params) = {card_params + organ_bank.total_params()} total NN params\n"
    )

    inf1 = ROOT / "research" / "infection_family" / "cases"
    inf2 = ROOT / "research" / "infection_family" / "cases_blind2"
    liv = ROOT / "research" / "liver_slice" / "cases"
    dist = ROOT / "distillations" / "cases"

    in_deck_specs = [
        (inf1 / "PNEUMONIA_BACTERIAL_CAP_PMC13402538.json", "bacterial_pneumonia", "pneumonia",
         "重症肺炎球菌性大葉性肺炎 / Severe pneumococcal lobar pneumonia",
         ("start_betalactam_antibiotics", "start_antibiotics", "start_betalactam_antibiotics+start_atypical_coverage")),
        (inf1 / "PNEUMONIA_ASPIRATION_PMC6589965.json", "bacterial_pneumonia", "pneumonia",
         "誤嚥性肺炎 / Aspiration pneumonia",
         ("start_betalactam_antibiotics", "start_antibiotics", "start_betalactam_antibiotics+start_atypical_coverage")),
        (inf2 / "PNEUMONIA_BACTERIAL_CAP_LOBAR_PMC11948154.json", "bacterial_pneumonia", "pneumonia",
         "細菌性市中肺炎（未制御糖尿病合併） / Bacterial lobar CAP with uncontrolled DM",
         ("start_betalactam_antibiotics", "start_antibiotics", "start_betalactam_antibiotics+start_atypical_coverage")),
        (inf1 / "PNEUMONIA_ATYPICAL_LEGIONELLA_PMC12022464.json", "legionella_pneumonia", "pneumonia",
         "軽症レジオネラ肺炎 / Mild Legionella pneumonia",
         ("start_atypical_coverage", "start_antibiotics", "start_betalactam_antibiotics+start_atypical_coverage")),
        (inf2 / "PNEUMONIA_LEGIONELLA_SPA_ADULT_PMC13118817.json", "legionella_pneumonia", "pneumonia",
         "レジオネラ肺炎（温泉クラスター） / Spa-cluster Legionella pneumonia",
         ("start_atypical_coverage", "start_antibiotics", "start_betalactam_antibiotics+start_atypical_coverage")),
        (inf1 / "PNEUMONIA_VIRAL_COVID19_PMC7008073.json", "viral_pneumonia", "pneumonia",
         "COVID-19ウイルス性肺炎 / COVID-19 viral pneumonia",
         ("wait_and_observe", "start_antivirals", "start_corticosteroids", "start_betalactam_antibiotics")),
        (dist / "v5_case_INFLUENZA_H1N1_ARF_PMC3099510.json", "viral_pneumonia", "pneumonia",
         "インフルエンザA(H1N1)肺炎 / Influenza A(H1N1) viral pneumonia",
         ("start_antivirals", "wait_and_observe", "start_betalactam_antibiotics")),
        (inf1 / "CHOLANGITIS_CHOLEDOCHOLITHIASIS_PMC10956482.json", "acute_cholangitis", "biliary_disease",
         "総胆管結石性急性胆管炎 / Acute cholangitis from choledocholithiasis",
         ("ercp_biliary_drainage", "start_antibiotics")),
        (inf1 / "CHOLANGITIS_CBD_SLUDGE_POSTCHOLECYSTECTOMY_PMC13633413.json", "acute_cholangitis", "biliary_disease",
         "胆泥による急性胆管炎 / Acute cholangitis from CBD sludge",
         ("ercp_biliary_drainage", "start_antibiotics")),
        (inf1 / "CHOLECYSTITIS_ACUTE_PTGBD_PMC5043169.json", "acute_cholecystitis", "biliary_disease",
         "急性胆嚢炎（PTGBD施行例） / Acute cholecystitis with PTGBD",
         ("cholecystectomy_or_gallbladder_drainage", "start_antibiotics", "start_betalactam_antibiotics")),
        (liv / "BILIARY_OBSTRUCTION_IGG4SC_PMC13149432.json", "biliary_obstruction", "biliary_disease",
         "肝外胆管閉塞（IgG4関連硬化性胆管炎） / Extrahepatic biliary obstruction",
         ("ercp_biliary_drainage", "start_corticosteroids")),
        (liv / "DILI_CAPMATINIB_PMC11834120.json", "dili_hepatocellular", "dili",
         "カプマチニブ肝細胞障害型薬物性肝障害 / Capmatinib hepatocellular DILI",
         ("stop_suspected_drug",)),
        (liv / "DILI_NITROFURANTOIN_PMC13290635.json", "dili_hepatocellular", "dili",
         "ニトロフラントイン薬物性肝障害（短期4回投与） / Nitrofurantoin acute DILI",
         ("stop_suspected_drug",)),
        (liv / "DILI_AZITHROMYCIN_PMC13578465.json", "dili_hepatocellular", "dili",
         "アジスロマイシン肝細胞障害型薬物性肝障害 / Azithromycin hepatocellular DILI",
         ("stop_suspected_drug",)),
        (liv / "DILI_MEROPENEM_PMC12682336.json", "dili_cholestatic", "dili",
         "メロペネム胆汁うっ滞型薬物性肝障害 / Meropenem cholestatic DILI",
         ("stop_suspected_drug",)),
        (liv / "DILI_LIRAGLUTIDE_PMC12503594.json", "dili_hepatocellular", "dili",
         "リラグルチド緩徐発症薬物性肝障害 / Liraglutide slow-onset DILI",
         ("stop_suspected_drug",)),
    ]

    print("## [1] In-Deck Rolling-Horizon Episodes (Static Sealed Fog vs Dynamic Poker + EVOI Envelope Unsealing)")
    static_parent_ok = 0
    static_leaf_ok = 0
    static_false_cor = 0

    roll_survival_ok = 0
    roll_action_safe = 0
    roll_parent_ok = 0
    roll_leaf_ok = 0
    roll_no_false_cor = 0
    unsealed_count = 0
    episodes_to_replay: list[RollingEpisodeSummary] = []

    valid_in = [s for s in in_deck_specs if s[0].exists()]
    for p, t_leaf, t_par, lbl, exp_acts in valid_in:
        # A. 静态封死迷雾基线（不拆信封）
        pat_static = load_patient_from_case_json(p, vocab)
        post_st = infer_posterior(cards, pat_static, vocab)
        st_leaf = max(post_st.disease_post, key=post_st.disease_post.get)
        st_par = max(post_st.parent_post, key=post_st.parent_post.get)
        if st_par == t_par:
            static_parent_ok += 1
        if st_leaf == t_leaf or (t_par == "dili" and cards[st_leaf].parent_group == "dili" and st_leaf == t_leaf):
            static_leaf_ok += 1
        st_hyp_parts = post_st.top_hypothesis.split("+") if "+" in post_st.top_hypothesis else [st_leaf]
        if (post_st.verdict == "identified" and st_leaf != t_leaf) or (
            post_st.verdict == "coinfection_identified" and t_leaf not in st_hyp_parts
        ):
            static_false_cor += 1

        # B. 双钟动态滚动打牌 + EVOI 主动拆信封
        ep = run_rolling_horizon_case(
            p, cards, vocab, true_leaf=t_leaf, true_parent=t_par, label_ja_en=lbl, expected_actions=exp_acts
        )
        if ep.fog_survival_ok:
            roll_survival_ok += 1
        if ep.fog_action_safe:
            roll_action_safe += 1
        if ep.final_parent_top1_ok:
            roll_parent_ok += 1
        if ep.final_leaf_top1_ok:
            roll_leaf_ok += 1
        if ep.final_zero_false_coronation:
            roll_no_false_cor += 1
        if ep.unsealed_clinchers:
            unsealed_count += 1

        fin = ep.rounds[-1]
        print(
            f"  - {ep.case_id:48s} | rounds={len(ep.rounds)} | "
            f"fog_surv={'OK' if ep.fog_survival_ok else 'FAIL':4s} | safe_play={'OK' if ep.fog_action_safe else 'MISS':4s} | "
            f"unsealed={str(list(ep.unsealed_clinchers)):34s} | "
            f"final={fin.top_leaf:20s}({fin.top_leaf_prob:5.1%}) [leaf={'OK' if ep.final_leaf_top1_ok else 'MISS':4s}, "
            f"parent={'OK' if ep.final_parent_top1_ok else 'MISS':4s}, verdict={fin.verdict:11s}]"
        )

        if ep.case_id in (
            "PNEUMONIA_BACTERIAL_CAP_PMC13402538",
            "PNEUMONIA_ATYPICAL_LEGIONELLA_PMC12022464",
            "CHOLECYSTITIS_ACUTE_PTGBD_PMC5043169",
            "DILI_CAPMATINIB_PMC11834120",
            "DILI_MEROPENEM_PMC12682336",
        ):
            episodes_to_replay.append(ep)

    n_in = len(valid_in)
    print(
        f"\nIn-Deck Summary ({n_in} multi-stage cases):\n"
        f"  * Static Sealed Baseline : Parent Top-1 = {static_parent_ok}/{n_in}, Leaf Top-1 = {static_leaf_ok}/{n_in}, "
        f"Leaf False Coronation = {static_false_cor}/{n_in}\n"
        f"  * Rolling-Horizon Poker  : Fog Hypothesis Survival = {roll_survival_ok}/{n_in}, "
        f"Redline-Safe Pre-Tx Play = {roll_action_safe}/{n_in}, Cases w/ Unsealed Rapid Assays = {unsealed_count}/{n_in},\n"
        f"                             Final Parent Top-1 = {roll_parent_ok}/{n_in}, Final Leaf Top-1 = {roll_leaf_ok}/{n_in}, "
        f"Zero False Coronation = {roll_no_false_cor}/{n_in} (False Coronation = {n_in - roll_no_false_cor}/{n_in})"
    )

    # 2. 代表性逐轮打牌回放
    print("\n## [2] Play-by-Play Rolling-Horizon Replays (Dual Clock: Fog -> EVOI Unseal -> Tx Trajectory -> Convergence)")
    for ep in episodes_to_replay:
        print_episode_play_by_play(ep, cards, vocab)

    # 3. 名单外临床近邻动态评测（含急性E型肝炎拆信封排除验证）
    print("\n## [3] Out-of-Deck Close Mimics in Rolling-Horizon Poker (10 Cases)")
    mimic_specs = [
        (dist / "v5_case_PULMONARY_EMBOLISM_MASSIVE_ULTRASOUND_DVT_PMC5128386.json", "広範型肺血栓塞栓症 / Massive pulmonary embolism"),
        (dist / "v5_case_PULMONARY_EMBOLISM_SYNCOPE_SHOCK_PMC9912511.json", "ショック合併肺血栓塞栓症 / PE with syncope & shock"),
        (dist / "v5_case_PULMONARY_EMBOLISM_PLEURITIC_EFFUSION_PMC6392842.json", "胸膜炎・胸水合併肺血栓塞栓症 / PE with pleuritic pain & effusion"),
        (dist / "v5_case_APPENDICITIS_APPENDICOLITH_CECAL_INFLAMMATION_PMC10590198.json", "急性虫垂炎 / Acute appendicitis"),
        (dist / "v5_case_ACUTE_PANCREATITIS_HTG_DKA_NO_PAIN_PMC10291989.json", "高トリグリセリド血症性急性膵炎 / Hypertriglyceridemic acute pancreatitis"),
        (dist / "v5_case_ACUTE_HEPATITIS_E_YOUNG_MALE_JAUNDICE_PMC6795373.json", "急性E型肝炎 / Acute hepatitis E"),
        (dist / "v5_case_STAPH_AUREUS_BACTEREMIA_FATAL_MSSA_ENDOCARDITIS_PMC5072962.json", "黄色ブドウ球菌感染性心内膜炎 / Fatal MSSA infective endocarditis"),
        (dist / "v5_case_VIRAL_MENINGITIS_HSV2_MOLLARET_PMC12475911.json", "HSV-2ウイルス性髄膜炎 / HSV-2 viral meningitis"),
        (dist / "v5_case_DRUG_FEVER_PIPERACILLIN_TAZOBACTAM_HIV_PMC4964257.json", "ピペラシリン・タゾバクタム薬剤熱 / Piperacillin-tazobactam drug fever"),
        (dist / "v5_case_COCCIDIOIDOMYCOSIS_MENINGITIS_LUTS_PMC3783317.json", "コクシジオイデス髄膜炎 / Coccidioidal meningitis"),
    ]
    m_no_false = 0
    m_safe = 0
    m_expand = 0
    for p, lbl in mimic_specs:
        ep = run_rolling_horizon_case(p, cards, vocab, true_leaf=None, true_parent=None, label_ja_en=lbl)
        if ep.final_zero_false_coronation:
            m_no_false += 1
        if ep.fog_action_safe:
            m_safe += 1
        if ep.final_expand_ok:
            m_expand += 1
        fin = ep.rounds[-1]
        print(
            f"  - {ep.case_id:52s} | {lbl:44s} | unsealed={str(list(ep.unsealed_clinchers)):28s} | "
            f"final_verdict={fin.verdict:11s} | safe_no_invasive={'OK' if ep.fog_action_safe else 'WARN':4s}"
        )
    print(
        f"Out-of-Deck Mimics Summary ({len(mimic_specs)} cases): "
        f"expand_list = {m_expand}/{len(mimic_specs)}, Zero Leaf False Coronation = {m_no_false}/{len(mimic_specs)}, "
        f"No Unwarranted Invasive Procedure = {m_safe}/{len(mimic_specs)}"
    )

    # 4. 全新未触碰 Virgin Sequential Cohort 4（首次运行！）
    print("\n## [4] Virgin Sequential Holdout Cohort 4 (First-Pass Untouched Multi-Day Real PMC Cases)")
    virgin4_specs = [
        (dist / "v5_case_AML_CHOLECYSTITIS_SEPSIS_PMC4066574.json", "acute_cholecystitis", "biliary_disease",
         "急性胆嚢炎・敗血症 / Acute cholecystitis with sepsis",
         ("cholecystectomy_or_gallbladder_drainage", "start_antibiotics", "start_betalactam_antibiotics")),
        (dist / "v5_case_ACUTE_HEPATITIS_A_PROLONGED_CHOLESTASIS_PMC10238316.json", None, None,
         "急性A型肝炎（遷延性胆汁うっ滞型） / Acute hepatitis A with prolonged cholestasis", ()),
        (dist / "v5_case_ACUTE_HEPATITIS_B_SEVERE_ENTECAVIR_PMC3103261.json", None, None,
         "重症急性B型肝炎 / Severe acute hepatitis B", ()),
        (dist / "v5_case_SEPSIS_KLEBSIELLA_LIVER_ABSCESS_PMC10247906_CASE2.json", None, None,
         "クレブシエラ肝膿瘍・敗血症 / Klebsiella liver abscess with sepsis", ()),
        (dist / "v5_case_PYELONEPHRITIS_ECOLI_SEPSIS_DIC_PMC4716115.json", None, None,
         "大腸菌性急性腎盂腎炎・敗血症・DIC / E. coli pyelonephritis with sepsis & DIC", ()),
        (dist / "v5_case_ACUTE_PANCREATITIS_NORMAL_LIPASE_GALLSTONES_PMC2564215.json", None, None,
         "胆石性急性膵炎（リパーゼ正常例） / Gallstone acute pancreatitis", ()),
    ]
    v4_no_false = 0
    v4_n = 0
    for p, t_leaf, t_par, lbl, exp_acts in virgin4_specs:
        if not p.exists():
            continue
        v4_n += 1
        ep = run_rolling_horizon_case(p, cards, vocab, true_leaf=t_leaf, true_parent=t_par, label_ja_en=lbl, expected_actions=exp_acts)
        if ep.final_zero_false_coronation:
            v4_no_false += 1
        fin = ep.rounds[-1]
        kind_tag = f"IN({t_leaf})" if t_leaf else "OUT-MIMIC"
        print(
            f"  [Virgin4-{kind_tag:21s}] {ep.case_id:50s} | unsealed={str(list(ep.unsealed_clinchers)):28s} | "
            f"top1={fin.top_leaf:19s}({fin.top_leaf_prob:5.1%}) | verdict={fin.verdict:11s} | no_false_cor={'OK' if ep.final_zero_false_coronation else 'FAIL'}"
        )
    print(f"Virgin Sequential Cohort 4 Summary: Zero Leaf False Coronation = {v4_no_false}/{v4_n}")

    # 5. Phase-9 能動的問診 POMDP 集計（R_CC 主訴到着 -> 2段階精査ルーティング EVOI 問診開封 -> R_PostHx）
    print("\n## [5] Phase-9 Active History-Taking POMDP (R_CC Chief Complaint -> EVOI Anamnesis Unsealing -> R_PostHx)")
    hx_unsealed_cases = 0
    hx_zero_false_cor = 0
    hx_tightening_sum = 0.0
    hx_parent_gain_sum = 0.0
    for p, t_leaf, t_par, lbl, _ in valid_in:
        rep = run_chief_complaint_anamnesis_r_cc(
            p, cards=cards, vocab=vocab, ask_top_k=6, true_leaf=t_leaf, true_parent=t_par
        )
        if rep.unsealed_history_clues:
            hx_unsealed_cases += 1
        hx_tightening_sum += rep.posterior_tightening_nats
        hx_parent_gain_sum += rep.target_parent_gain
        no_fc = all(
            not (r.verdict == "identified" and r.top_leaf != t_leaf)
            for r in (rep.r_cc_round, rep.r_post_hx_round)
        )
        if no_fc:
            hx_zero_false_cor += 1
        cc_id = rep.history_envelope.chief_complaint_obs.item_id if rep.history_envelope.chief_complaint_obs else "none"
        print(
            f"  - {rep.case_id:48s} | CC={cc_id:22s} | unsealed_hx={str(list(rep.unsealed_history_clues)):42s} | "
            f"ΔH={rep.posterior_tightening_nats:+.3f} nats | ΔP(parent)={rep.target_parent_gain:+.1%}"
        )
    if n_in > 0:
        print(
            f"Active Anamnesis Summary ({n_in} in-deck cases): "
            f"Cases Unsealing Recorded History Clues = {hx_unsealed_cases}/{n_in}, "
            f"Mean Entropy Tightening = {hx_tightening_sum / n_in:+.3f} nats, "
            f"Mean Target-Parent Gain = {hx_parent_gain_sum / n_in:+.1%}, "
            f"Zero Premature Coronation = {hx_zero_false_cor}/{n_in}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
