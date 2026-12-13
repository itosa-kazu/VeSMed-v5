"""VeSMed Step 2 第三段：装配三张互相隔离编写的试水病块、跑四张体检表并冻结块包指纹。

三张病块各自独立编写在：
  - v7/build_disease_bacterial_pneumonia.py   (細菌性肺炎（定型肺炎） / Bacterial pneumonia (typical))
  - v7/build_disease_legionella_pneumonia.py  (レジオネラ肺炎 / Legionella pneumonia)
  - v7/build_disease_acute_cholangitis.py     (急性胆管炎 / Acute cholangitis)

本脚本仅负责装配三张病块与已落盘的共享块（v7/blocks/{state_manual,patient_block,mechanism_block,readout_block}.json），
运行 SPEC 8.1 四张体检表 + 专项药理对照（レジオネラ肺炎 β-ラクタム vs 非定型抗菌薬；急性胆管炎 抗菌薬単独 vs ERCP併用），
并生成/校验完整块包指纹清单 v7/blocks/manifest.json。

用法:
  python -m v7.build_and_validate_diseases --blocks-dir v7/blocks --out-dir v7/step3_fill_run --round-tag diseases_round1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from v6.schema import load_v6_vocab

from .vocab_overlay import load_v7_vocab
from .block_io import (
    DEFAULT_BLOCKS_DIR,
    load_v7_system,
    save_disease_block,
    sha256_file,
    verify_v7_blocks_manifest,
)
from .build_disease_acute_cholangitis import build_acute_cholangitis_block
from .build_disease_bacterial_pneumonia import build_bacterial_pneumonia_block
from .build_disease_legionella_pneumonia import build_legionella_pneumonia_block
from .engine_blocks import TreatmentEvent, V7System
from .engine_forward import forward_simulate
from .validate_block import run_four_health_tables, save_health_tables

ROOT = Path(__file__).resolve().parents[1]


def run_disease_pharmacology_checks(system: V7System, vocab) -> list[dict[str, Any]]:
    """三张试水卡专属第一性原理药理/解剖解除对照核查（纯生理校验，不碰病例）。"""
    checks: list[dict[str, Any]] = []
    dt_h = system.manual.dt_h
    t_h = np.arange(-48.0, 7.0 * 24.0 + 1e-6, dt_h, dtype=np.float64)
    idx_d5 = int(np.argmin(np.abs(t_h - 120.0)))
    pat_feat = np.zeros((1, system.patient_block.s0_net.n_in), dtype=np.float64)
    on_arr = np.asarray([-48.0], dtype=np.float64)
    sv_arr = np.asarray([1.0], dtype=np.float64)

    # 1. レジオネラ肺炎：β-ラクタム単独 (ch 0) 无效，非定型抗菌薬 (ch 2) 清除
    if "legionella_pneumonia" in system.disease_blocks:
        db_leg = system.disease_blocks["legionella_pneumonia"]
        fw_bl = forward_simulate(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            diseases=(db_leg,),
            vocab=vocab,
            t_h=t_h,
            patient_features=pat_feat,
            onset_h_per_disease=(on_arr,),
            severity_per_disease=(sv_arr,),
            treatments=(TreatmentEvent("betalactam", 24.0, None, "step", 1.0, "etio", 0),),
            only_readout_items=("serum_crp", "body_temperature", "serum_sodium"),
            enable_feedback=True,
        )
        fw_atyp = forward_simulate(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            diseases=(db_leg,),
            vocab=vocab,
            t_h=t_h,
            patient_features=pat_feat,
            onset_h_per_disease=(on_arr,),
            severity_per_disease=(sv_arr,),
            treatments=(TreatmentEvent("atypical", 24.0, None, "step", 1.0, "etio", 2),),
            only_readout_items=("serum_crp", "body_temperature", "serum_sodium"),
            enable_feedback=True,
        )
        crp_bl = float(fw_bl.readout_expected["serum_crp"][0, idx_d5])
        crp_atyp = float(fw_atyp.readout_expected["serum_crp"][0, idx_d5])
        z0_bl = float(fw_bl.lesion_states["legionella_pneumonia"][0, 0, idx_d5])
        z0_atyp = float(fw_atyp.lesion_states["legionella_pneumonia"][0, 0, idx_d5])
        na_bl = float(fw_bl.readout_expected["serum_sodium"][0, idx_d5])
        na_atyp = float(fw_atyp.readout_expected["serum_sodium"][0, idx_d5])
        checks.append({
            "check": "legionella_betalactam_failure_vs_atypical_cure",
            "passed": bool(z0_bl > 0.8 and z0_atyp < 0.05 and crp_atyp < 0.25 * crp_bl and na_atyp > na_bl + 2.0),
            "detail": (
                f"d5 beta-lactam: z0={z0_bl:.2f}, CRP={crp_bl:.1f}, Na={na_bl:.1f} vs "
                f"atypical: z0={z0_atyp:.2f}, CRP={crp_atyp:.1f}, Na={na_atyp:.1f}"
            ),
        })

    # 2. 急性胆管炎：抗菌薬単独 (ch 0) 仅部分压抑感染、胆道閉塞 z1 与胆汁うっ滞持续；ERCP (ch 1) + 抗菌薬完全解除
    if "acute_cholangitis" in system.disease_blocks:
        db_cho = system.disease_blocks["acute_cholangitis"]
        fw_abx = forward_simulate(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            diseases=(db_cho,),
            vocab=vocab,
            t_h=t_h,
            patient_features=pat_feat,
            onset_h_per_disease=(on_arr,),
            severity_per_disease=(sv_arr,),
            treatments=(TreatmentEvent("abx", 24.0, None, "step", 1.0, "etio", 0),),
            only_readout_items=("serum_bilirubin_total", "serum_crp", "serum_alkaline_phosphatase"),
            enable_feedback=True,
        )
        fw_ercp = forward_simulate(
            manual=system.manual,
            patient_block=system.patient_block,
            mechanism_block=system.mechanism_block,
            readout_block=system.readout_block,
            diseases=(db_cho,),
            vocab=vocab,
            t_h=t_h,
            patient_features=pat_feat,
            onset_h_per_disease=(on_arr,),
            severity_per_disease=(sv_arr,),
            treatments=(
                TreatmentEvent("abx", 24.0, None, "step", 1.0, "etio", 0),
                TreatmentEvent("ercp", 24.0, None, "step", 1.0, "etio", 1),
            ),
            only_readout_items=("serum_bilirubin_total", "serum_crp", "serum_alkaline_phosphatase"),
            enable_feedback=True,
        )
        z1_abx = float(fw_abx.lesion_states["acute_cholangitis"][0, 1, idx_d5])
        z1_ercp = float(fw_ercp.lesion_states["acute_cholangitis"][0, 1, idx_d5])
        bil_abx = float(fw_abx.readout_expected["serum_bilirubin_total"][0, idx_d5])
        bil_ercp = float(fw_ercp.readout_expected["serum_bilirubin_total"][0, idx_d5])
        crp_abx = float(fw_abx.readout_expected["serum_crp"][0, idx_d5])
        crp_ercp = float(fw_ercp.readout_expected["serum_crp"][0, idx_d5])
        checks.append({
            "check": "cholangitis_abx_only_obstruction_persists_vs_ercp_resolution",
            "passed": bool(z1_abx > 0.7 and z1_ercp < 0.08 and bil_ercp < 0.55 * bil_abx and crp_ercp < crp_abx),
            "detail": (
                f"d5 abx_only: z1={z1_abx:.2f}, Bil={bil_abx:.2f}, CRP={crp_abx:.1f} vs "
                f"abx+ERCP: z1={z1_ercp:.2f}, Bil={bil_ercp:.2f}, CRP={crp_ercp:.1f}"
            ),
        })

    return checks


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="装配三张试水病块、跑四张体检表并冻结清单指纹")
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--out-dir", type=Path, default=ROOT / "v7" / "step3_fill_run")
    ap.add_argument("--round-tag", type=str, default="diseases_round1")
    ap.add_argument("--validate-only", action="store_true", help="不跑 builder、不改写块 JSON 与 manifest，直接从 --blocks-dir 读块跑体检与药理核查")
    args = ap.parse_args(argv)

    blocks_dir = args.blocks_dir.resolve()
    vocab = load_v7_vocab(blocks_dir)

    if args.validate_only:
        full_sys = load_v7_system(blocks_dir)
        manifest = (
            json.loads((blocks_dir / "manifest.json").read_text(encoding="utf-8"))
            if (blocks_dir / "manifest.json").exists()
            else {"bundle_sha256": "unverified", "shared_blocks": {}, "disease_blocks": {}}
        )
    else:
        base_sys = load_v7_system(blocks_dir)

        d_bp = build_bacterial_pneumonia_block()
        d_leg = build_legionella_pneumonia_block()
        d_cho = build_acute_cholangitis_block()

        full_sys = V7System(
            manual=base_sys.manual,
            patient_block=base_sys.patient_block,
            mechanism_block=base_sys.mechanism_block,
            readout_block=base_sys.readout_block,
            disease_blocks={
                d_bp.disease_id: d_bp,
                d_leg.disease_id: d_leg,
                d_cho.disease_id: d_cho,
            },
        )

        root_res = ROOT.resolve()
        old_manifest = json.loads((blocks_dir / "manifest.json").read_text(encoding="utf-8"))
        shared_blocks_meta = old_manifest["shared_blocks"]

        # 仅写入三张隔离病块，保持已通过四张体检表的共享块文件与 state_manual.json 逐字节不变
        disease_blocks_meta: dict[str, dict[str, Any]] = {}
        for did, db in sorted(full_sys.disease_blocks.items()):
            dp = blocks_dir / "diseases" / f"{did}.json"
            sha_d = save_disease_block(
                db,
                dp,
                notes={
                    "round_tag": args.round_tag,
                    "authoring_mode": "isolated_textbook_physiology_zero_patch",
                },
            )
            disease_blocks_meta[did] = {
                "path": str(dp.relative_to(root_res)).replace("\\", "/"),
                "name_ja": db.name_ja,
                "name_en": db.name_en,
                "parent_group": db.parent_group,
                "n_params": db.n_params(),
                "sha256": sha_d,
            }

        h_all = hashlib.sha256()
        for k in ("state_manual", "patient_block", "mechanism_block", "readout_block"):
            fp = ROOT / shared_blocks_meta[k]["path"]
            actual = sha256_file(fp)
            shared_blocks_meta[k]["sha256"] = actual
            h_all.update(f"{k}:{actual}\n".encode("utf-8"))
        for did in sorted(disease_blocks_meta.keys()):
            h_all.update(f"disease:{did}:{disease_blocks_meta[did]['sha256']}\n".encode("utf-8"))

        manifest = {
            "schema_version": "v7_blocks_manifest_v1",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "bundle_sha256": h_all.hexdigest(),
            "shared_blocks": shared_blocks_meta,
            "disease_blocks": disease_blocks_meta,
        }
        (blocks_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        ok_m, msgs_m, _bundle_check = verify_v7_blocks_manifest(blocks_dir)
        if not ok_m:
            print(f"[ERROR] manifest verification failed: {msgs_m}", file=sys.stderr)
            return 2

    report = run_four_health_tables(full_sys, vocab, tag=args.round_tag, enable_feedback=True)
    pharm_checks = run_disease_pharmacology_checks(full_sys, vocab)
    report["disease_pharmacology_checks"] = pharm_checks
    for pc in pharm_checks:
        entry_c = {
            "table": "table2_pharmacology",
            "check_id": pc["check"],
            "passed": pc["passed"],
            "detail": pc["detail"],
        }
        report["checks"].append(entry_c)
        if not pc["passed"]:
            report["failed_checks"].append(entry_c)
    report["checks_total"] = len(report["checks"])
    report["checks_passed"] = sum(1 for c in report["checks"] if c["passed"])

    save_health_tables(report, args.out_dir, args.round_tag)
    jp = args.out_dir / f"{args.round_tag}.json"
    mp = args.out_dir / f"{args.round_tag}.md"
    print(
        f"[{args.round_tag}] {report['checks_passed']}/{report['checks_total']} passed "
        f"(failed={len(report['failed_checks'])})"
    )
    for c in report["failed_checks"]:
        print(f"  FAIL [{c['table']}] {c['check_id']}: {c['detail']}")
    for pc in pharm_checks:
        st = "PASS" if pc["passed"] else "FAIL"
        print(f"  [{st}] {pc['check']}: {pc['detail']}")
    print(f"  bundle_sha256={manifest['bundle_sha256']}")
    for k, info in manifest["shared_blocks"].items():
        print(f"    shared:{k:24s} params={info.get('n_params', '—')} sha256={info['sha256'][:16]}...")
    for k, info in manifest["disease_blocks"].items():
        print(f"    disease:{k:23s} params={info.get('n_params', '—')} sha256={info['sha256'][:16]}...")
    print(f"  saved: {jp} & {mp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
