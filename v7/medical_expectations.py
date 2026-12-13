"""带医学含义的旧期望：照跑、只记录，不当关卡（第五步，业主 12-13 22:03「别让程序插手语意的事」）。

程序里以前写成断言的那些「医学上该怎样」的条目（CRP 半程窗、AST 先于 ALT、药效多快、宿主背景该怎样改反应、
合成互认、删父组拒答的门槛……）在这里照原来的门槛算一遍，逐条写下「程序里旧的期望」和「现在的块算出来的」，
对不上的单列。门槛的数原样留着，一个不放宽、不删；结果不回给填数的那场 Gemini，不让它为了过这些去改数。

唯一不在这里的是「没病的人放着不动保持正常」：它是机械关卡，归 v7/mechanical_check.py。

用法：python -m v7.medical_expectations [--blocks-dir v7/blocks] --out <报告.md> [--with-selfcheck]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from v6.schema import load_v6_vocab

from .block_io import DEFAULT_BLOCKS_DIR, load_v7_system
from .vocab_overlay import load_v7_vocab
from .build_and_validate_diseases import run_disease_pharmacology_checks
from .validate_block import run_four_health_tables

# 每条旧期望的白话（照 validate_block.py / build_and_validate_diseases.py / selfcheck_v7.py 里的门槛原样转述）
OLD_EXPECTATION_TEXT: tuple[tuple[str, str], ...] = (
    (r":crp_severity_monotonic$", "CRP 峰值 轻 ≤ 中 ≤ 重，且重度比轻度高 5 mg/L 以上"),
    (r":crp_textbook_rise_window$", "中度 CRP 峰值 > 40 时：到半程在 18–56 小时，第 1 天 ≥ 10 mg/L，第 2 天 ≥ 第 14 天的 45%"),
    (r":temp_before_crp$", "体温到半程早于 CRP"),
    (r":wbc_before_crp$", "白血球到半程早于 CRP"),
    (r":ast_before_alt$", "AST、ALT 都升过 60 时，AST 到半程不晚于 ALT"),
    (r":alt_before_alp$", "ALP 升过 200、ALT 升过 60 时，ALT 到半程早于 ALP"),
    (r"^abx_reduces_crp_d5_with_inertial_lag$", "名单第一张卡：第 1 天给抗菌薬，第 5 天 CRP 低于不给时的一半，且第 1.5 天仍 > 15 mg/L"),
    (r"^vasopressor_raises_map_without_clearing_lactate$", "昇圧薬：第 3 天 MAP 比不给高 8 mmHg 以上，乳酸不低于不给时的 80%"),
    (r"^tocilizumab_blunts_crp_while_lesion_and_pct_persist$", "トシリズマブ：第 5 天 CRP 低于不给时的 35%，PCT 不低于 80%，病灶 z0 不低于 85%"),
    (r"^iv_fluids_improves_lactate$", "輸液：第 2 天乳酸比不给低 0.1 mmol/L 以上"),
    (r"^elderly_fever_blunting$", "85 岁体温峰值比 45 岁低 0.35℃ 以上"),
    (r"^cirrhosis_crp_blunting_and_baseline$", "肝硬変：CRP 峰值低于健康人 65%，平时 Alb < 3.4、血小板 < 140"),
    (r"^ckd_elevated_baseline_and_aki$", "慢性腎臓病：平时 Cr > 1.8，峰值比健康人高 1.0 以上"),
    (r"^neutropenia_low_wbc_worse_lactate$", "顆粒球減少：WBC 峰值 < 2.5，乳酸峰值比健康人高 0.3 以上"),
    (r"^cure_return_to_zero:", "第 1 天两路病因治疗加倍，第 16 天状态线各格都 < 0.05"),
    (r"^dual_disease_superposition_stability$", "任意两病叠加（轻/中/重）：不顶死在 4.0，末 48 小时上下摆动 < 0.30（是不是有限数另在机械关卡里查）"),
    (r"^legionella_betalactam_failure_vs_atypical_cure$", "レジオネラ肺炎：只给 β-ラクタム 无效、给非定型抗菌薬才压下去"),
    (r"^cholangitis_abx_only_obstruction_persists_vs_ercp_resolution$", "急性胆管炎：只给抗菌薬胆道阻塞仍在、ERCP 引流后解除"),
)
MECHANICAL_IDS = {"healthy_zero_point_exact"}  # 这一条在机械关卡里查，这里只附带列出


def _old_text(check_id: str) -> str:
    for pat, txt in OLD_EXPECTATION_TEXT:
        if re.search(pat, check_id):
            return txt
    return "（这条旧期望没有白话转述，原条目名见左）"


def build_report(blocks_dir: Path, *, with_selfcheck: bool = True) -> dict[str, Any]:
    vocab = load_v7_vocab(blocks_dir)
    system = load_v7_system(blocks_dir)
    rows: list[dict[str, Any]] = []
    rep = run_four_health_tables(system, vocab, tag="medical_expectations", enable_feedback=True)
    for c in rep["checks"]:
        rows.append({
            "source": f"体检表 {c['table']}",
            "check_id": c["check_id"],
            "kind": "mechanical" if c["check_id"] in MECHANICAL_IDS else "medical",
            "old_expectation": _old_text(c["check_id"]),
            "now": c["detail"],
            "matches_old": bool(c["passed"]),
        })
    for pc in run_disease_pharmacology_checks(system, vocab):
        cid = str(pc.get("check") or pc.get("check_id"))
        rows.append({
            "source": "药理对照",
            "check_id": cid,
            "kind": "medical",
            "old_expectation": _old_text(cid),
            "now": json.dumps({k: v for k, v in pc.items() if k not in ("check", "passed")}, ensure_ascii=False)[:400],
            "matches_old": bool(pc.get("passed")),
        })
    selfcheck: dict[str, Any] | None = None
    if with_selfcheck:
        from .selfcheck_v7 import run_synthetic_selfcheck

        sc = run_synthetic_selfcheck(system, vocab)
        s = sc["summary"]
        selfcheck = s
        n = s["n_synthetic_cases"]
        for cid, old, ok in (
            ("selfcheck_in_deck_top1", f"合成病人（卡自己生成）全名单时：头一位认对 {n}/{n} 且不拒答 {n}/{n}", bool(s["all_in_deck_top1_pass"])),
            ("selfcheck_leave_parent_out", f"删掉真病所在父组后：{n}/{n} 拒答、假加冕 0/{n}", bool(s["all_leave_parent_rejected_pass"])),
            ("selfcheck_leave_leaf_out_false_coronation", f"删掉真病那张卡后：假加冕 0/{n}", s["leave_leaf_out_false_coronation"] == f"0/{n}"),
        ):
            rows.append({
                "source": "合成互认",
                "check_id": cid,
                "kind": "medical",
                "old_expectation": old,
                "now": json.dumps({k: v for k, v in s.items() if not k.startswith("all_")}, ensure_ascii=False),
                "matches_old": ok,
            })
    return {"blocks_dir": str(blocks_dir), "rows": rows, "selfcheck_summary": selfcheck}


def render_markdown(rep: dict[str, Any]) -> str:
    rows = rep["rows"]
    med = [r for r in rows if r["kind"] == "medical"]
    off = [r for r in med if not r["matches_old"]]
    L = [
        "# 带医学含义的旧期望：现在的块和它们对不对得上（只记录，不当关卡）",
        "",
        f"共 {len(med)} 条带医学含义的旧期望；对得上 {len(med) - len(off)} 条，对不上 {len(off)} 条。",
        "对不上不等于块错了，也不等于旧期望对：谁对由业主看。门槛原样保留，没有放宽。",
        "",
        "## 它和程序里旧的期望对不上的地方",
        "",
        "| 来源 | 条目 | 程序里旧的期望 | 现在算出来的 |",
        "|---|---|---|---|",
    ]
    for r in off:
        L.append(f"| {r['source']} | `{r['check_id']}` | {r['old_expectation']} | {str(r['now']).replace('|', '/')} |")
    L += ["", "## 对得上的", "", "| 来源 | 条目 | 程序里旧的期望 |", "|---|---|---|"]
    for r in med:
        if r["matches_old"]:
            L.append(f"| {r['source']} | `{r['check_id']}` | {r['old_expectation']} |")
    mech = [r for r in rows if r["kind"] == "mechanical"]
    if mech:
        L += ["", "## 附：机械条目（在 v7/mechanical_check.py 里当关卡查）", ""]
        for r in mech:
            L.append(f"- `{r['check_id']}`：{'过' if r['matches_old'] else '没过'}（{r['now']}）")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="带医学含义的旧期望对照（只报告）")
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--no-selfcheck", action="store_true")
    args = ap.parse_args(argv)
    rep = build_report(args.blocks_dir, with_selfcheck=not args.no_selfcheck)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_markdown(rep), encoding="utf-8")
    args.out.with_suffix(".json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    med = [r for r in rep["rows"] if r["kind"] == "medical"]
    off = [r for r in med if not r["matches_old"]]
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    print(f"MEDICAL_EXPECTATIONS {len(med)} rows; off_old_expectation {len(off)}")
    return 0  # 只报告：对不上也不算失败


if __name__ == "__main__":
    raise SystemExit(main())
