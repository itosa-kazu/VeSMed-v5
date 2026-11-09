"""封存 r1（只跑一次）：暂存的 51 例 → 练习集进仓库 corpus/practice/，保留集进仓库外的封存目录。

    python experiments/crp_greybox/corpus/seal_r1.py --staging-cases <暂存 r1\\cases> --sealed-root <封存目录 r1>

分法、哈希、匿名 id 全部用 split_check.py 里的定义。封存目录或仓库里已有封存产物就报错停下，不覆盖。
暂存目录只读不写。仓库里只写练习集文件和 sealed_manifest.json（不含保留集的 PMCID、文件名或原文）。
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import split_check as S  # noqa: E402

JST = timezone(timedelta(hours=9))


def _copy(names, src, dst):
    os.makedirs(dst)
    for n in names:
        shutil.copyfile(os.path.join(src, n + ".json"), os.path.join(dst, n + ".json"))


def seal(staging_cases: str, sealed_root: str) -> dict:
    targets = [os.path.join(sealed_root, p) for p in (S.ALL_DIR, S.HOLDOUT_DIR, S.HOLDOUT_MANIFEST, S.SALT_FILE)]
    targets += [S.PRACTICE_DIR, S.SEALED_MANIFEST]
    existing = [p for p in targets if os.path.exists(p)]
    if existing:
        raise FileExistsError(f"already sealed, refusing to overwrite: {existing}")

    cases = S.load_dir(staging_cases)  # 任何一例加载失败就整体停下
    split = S.split_cases(cases)
    by_id = {c.case_id: c for c in cases}
    practice = sorted(cid for cid, s in split.items() if s == "practice")
    holdout = sorted(cid for cid, s in split.items() if s == "holdout")
    sealed_at = datetime.now(JST).isoformat(timespec="seconds")

    os.makedirs(sealed_root, exist_ok=True)
    _copy(sorted(by_id), staging_cases, os.path.join(sealed_root, S.ALL_DIR))
    all_dir = os.path.join(sealed_root, S.ALL_DIR)
    _copy(holdout, all_dir, os.path.join(sealed_root, S.HOLDOUT_DIR))
    _copy(practice, all_dir, S.PRACTICE_DIR)

    salt = secrets.token_hex(32)
    with open(os.path.join(sealed_root, S.SALT_FILE), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(salt + "\n")

    hman = {
        "round": 1,
        "sealed_at": sealed_at,
        "split_rule": S.SPLIT_RULE,
        "file_sha256_rule": S.FILE_SHA256_RULE,
        "cases": [
            {
                "case_id": cid,
                "source_pmcid": by_id[cid].source_pmcid,
                "anon_id": S.anon_id(salt, by_id[cid].source_pmcid),
                "sha256": S.file_sha256(os.path.join(all_dir, cid + ".json")),
                "diagnosis_key": by_id[cid].diagnosis_key,
                "modifiers": S.modifier_summary(by_id[cid]),
                "n_crp_points": len(by_id[cid].crp),
            }
            for cid in holdout
        ],
    }
    hman_path = os.path.join(sealed_root, S.HOLDOUT_MANIFEST)
    with open(hman_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(hman, fh, ensure_ascii=False, indent=1)
        fh.write("\n")

    man = {
        "round": 1,
        "sealed_at": sealed_at,
        "split_rule": S.SPLIT_RULE,
        "file_sha256_rule": S.FILE_SHA256_RULE,
        "anon_id_rule": S.ANON_ID_RULE,
        "practice": [{"case_id": cid, "sha256": S.file_sha256(os.path.join(all_dir, cid + ".json"))} for cid in practice],
        "holdout_counts": S.counts_by_diagnosis([by_id[c] for c in holdout]),
        "holdout": sorted(({"anon_id": S.anon_id(salt, by_id[cid].source_pmcid),
                            "file_sha256": S.file_sha256(os.path.join(all_dir, cid + ".json"))} for cid in holdout),
                          key=lambda h: h["anon_id"]),
        "holdout_manifest_sha256": S.file_sha256(hman_path),
    }
    with open(S.SEALED_MANIFEST, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    return {"n_all": len(cases), "n_practice": len(practice), "n_holdout": len(holdout), "sealed_at": sealed_at}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="seal CRP grey-box corpus r1")
    ap.add_argument("--staging-cases", required=True)
    ap.add_argument("--sealed-root", required=True)
    args = ap.parse_args(argv)
    print(json.dumps(seal(args.staging_cases, args.sealed_root), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
