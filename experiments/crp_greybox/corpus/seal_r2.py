"""封存 r2（只跑一次）：暂存 r2 的病例 → 练习例进仓库 corpus/practice_r2/，保留集与无盒保留进仓库外的封存目录 r2，
再建 r1 ∪ r2 保留集的并集目录 r1r2（复制件，带自己的 manifest 与两份来源 manifest 的哈希）。

    python experiments/crp_greybox/corpus/seal_r2.py --staging-cases <暂存 r2\\cases> --sealed-root-r1 <封存目录 r1>
        --sealed-root-r2 <封存目录 r2> --r1r2-root <封存目录 r1r2>

分法、哈希、匿名 id 全部用 split_check.py 里的定义（SPLIT_RULE_R2：同 r1，J-STAGE 例取 case_id，无盒诊断另放）。
盐复用 r1 的 salt.txt（原样复制进 r2，写进 manifest）。r1 的分配一例不动。
任一目标已存在（封存目录、并集目录、仓库里同名练习文件、sealed_manifest 已有 r2 段）就报错停下，不覆盖。
暂存目录只读不写。仓库里只写 r2 练习例文件和 sealed_manifest.json 的 r2 / r1r2 段（不含保留集的 PMCID、DOI、文件名或原文）。

2026-11-10 00:10 实跑时练习例写进的是 corpus/practice/；工头 01:4x 裁定"三臂评估前练习集冻结为 r1 26 例"，
那 1 例随后 git mv 到 corpus/practice_r2/，这里的目标目录同步改成 practice_r2（脚本不重跑，代码与产物一致）。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import split_check as S  # noqa: E402

JST = timezone(timedelta(hours=9))
SALT_NOTE = "salt.txt is the round-1 salt, copied byte for byte (anonymous ids of r1 and r2 share one salt)"
FORMAT_FIXES_HEADER = ("# 封存 r2 格式修正日志（case_id\t字段\t改前\t改后\t为什么）。只许改格式（键名、类型、单位字符串写法），"
                       "不许改数值、时刻、严重度、诊断。\n")


def _copy(names, src, dst):
    os.makedirs(dst)
    for n in names:
        shutil.copyfile(os.path.join(src, n + ".json"), os.path.join(dst, n + ".json"))


def _entry(c, salt, directory):
    return {
        "case_id": c.case_id,
        "source_pmcid": c.source_pmcid,
        "source_doi": c.source_doi,
        "split_key": c.split_key,
        "anon_id": S.anon_id(salt, c.split_key),
        "sha256": S.file_sha256(os.path.join(directory, c.case_id + ".json")),
        "diagnosis_key": c.diagnosis_key,
        "modifiers": S.modifier_summary(c),
        "n_crp_points": len(c.crp),
        "n_post_onset_times": S.fixture.n_post_onset_times(c.crp),
    }


def seal(staging_cases: str, sealed_root_r1: str, sealed_root_r2: str, r1r2_root: str) -> dict:
    man = S._read_manifest()
    if "r2" in man or "r1r2" in man:
        raise FileExistsError("sealed_manifest.json already has an r2 / r1r2 section, refusing to overwrite")
    targets = [sealed_root_r2, r1r2_root]
    existing = [p for p in targets if os.path.exists(p)]
    cases = S.load_dir(staging_cases)  # 任何一例加载失败就整体停下
    split = S.split_cases(cases)
    existing += [os.path.join(S.PRACTICE_R2_DIR, c.case_id + ".json") for c in cases
                 if os.path.exists(os.path.join(S.PRACTICE_R2_DIR, c.case_id + ".json"))]
    if existing:
        raise FileExistsError(f"already sealed, refusing to overwrite: {existing}")

    r1_cases = S.load_dir(os.path.join(sealed_root_r1, S.ALL_DIR))
    clash = {c.case_id for c in r1_cases} & {c.case_id for c in cases}
    clash |= {c.split_key for c in r1_cases} & {c.split_key for c in cases}
    if clash:
        raise ValueError(f"{len(clash)} r2 cases duplicate an r1 case id or split key")
    r1_split = S.split_cases(r1_cases)

    by_id = {c.case_id: c for c in cases}
    practice = sorted(cid for cid, s in split.items() if s == S.PRACTICE)
    holdout = sorted(cid for cid, s in split.items() if s == S.HOLDOUT)
    nobox = sorted(cid for cid, s in split.items() if s == S.NOBOX_SET)
    sealed_at = datetime.now(JST).isoformat(timespec="seconds")
    salt = S.read_salt(sealed_root_r1)

    os.makedirs(sealed_root_r2)
    all_dir = os.path.join(sealed_root_r2, S.ALL_DIR)
    _copy(sorted(by_id), staging_cases, all_dir)
    _copy(holdout, all_dir, os.path.join(sealed_root_r2, S.HOLDOUT_DIR))
    _copy(nobox, all_dir, os.path.join(sealed_root_r2, S.HOLDOUT_NOBOX_DIR))
    os.makedirs(S.PRACTICE_R2_DIR, exist_ok=True)  # 同名文件已在上面拒绝过
    for cid in practice:
        shutil.copyfile(os.path.join(all_dir, cid + ".json"), os.path.join(S.PRACTICE_R2_DIR, cid + ".json"))
    shutil.copyfile(os.path.join(sealed_root_r1, S.SALT_FILE), os.path.join(sealed_root_r2, S.SALT_FILE))
    with open(os.path.join(sealed_root_r2, "format_fixes.log"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(FORMAT_FIXES_HEADER)
        fh.write(f"# {sealed_at}: {len(cases)} 例全部用改后的 greybox/fixture.py 真加载通过，格式修正 0 处，没有改任何文件。\n")

    hman = {
        "round": 2,
        "sealed_at": sealed_at,
        "split_rule": S.SPLIT_RULE_R2,
        "file_sha256_rule": S.FILE_SHA256_RULE,
        "anon_id_rule": S.ANON_ID_RULE_R2,
        "salt_note": SALT_NOTE,
        "cases": [_entry(by_id[c], salt, all_dir) for c in holdout],
        "nobox_cases": [_entry(by_id[c], salt, all_dir) for c in nobox],
    }
    hman_path = os.path.join(sealed_root_r2, S.HOLDOUT_MANIFEST)
    S.write_json(hman_path, hman)

    # r1 ∪ r2 保留集（复制件）
    r1_hdir = os.path.join(sealed_root_r1, S.HOLDOUT_DIR)
    r2_hdir = os.path.join(sealed_root_r2, S.HOLDOUT_DIR)
    r1_holdout = sorted(cid for cid, s in r1_split.items() if s == S.HOLDOUT)
    u_dir = os.path.join(r1r2_root, S.HOLDOUT_DIR)
    os.makedirs(r1r2_root)
    _copy(r1_holdout, r1_hdir, u_dir)
    for cid in holdout:
        shutil.copyfile(os.path.join(r2_hdir, cid + ".json"), os.path.join(u_dir, cid + ".json"))
    union_cases = S.load_dir(u_dir)
    uman = {
        "built_at": sealed_at,
        "note": "union of the r1 and r2 holdout sets (copies), for one --holdout-dir run (side report 1); "
                "the primary result is the r1 holdout alone",
        "source_manifest_sha256": {"r1": S.file_sha256(os.path.join(sealed_root_r1, S.HOLDOUT_MANIFEST)),
                                   "r2": S.file_sha256(hman_path)},
        "cases": [{"case_id": c.case_id, "round": 1 if c.case_id in r1_split else 2,
                   "sha256": S.file_sha256(os.path.join(u_dir, c.case_id + ".json"))} for c in union_cases],
    }
    uman_path = os.path.join(r1r2_root, S.HOLDOUT_MANIFEST)
    S.write_json(uman_path, uman)

    man["r2"] = {
        "round": 2,
        "sealed_at": sealed_at,
        "split_rule": S.SPLIT_RULE_R2,
        "file_sha256_rule": S.FILE_SHA256_RULE,
        "anon_id_rule": S.ANON_ID_RULE_R2,
        "salt_note": SALT_NOTE,
        "practice": [{"case_id": c, "sha256": S.file_sha256(os.path.join(all_dir, c + ".json"))} for c in practice],
        "practice_location": S.PRACTICE_R2_LOCATION,
        "practice_note": S.PRACTICE_R2_NOTE,
        "holdout_counts": S.counts_by_diagnosis([by_id[c] for c in holdout]),
        "holdout": S.anon_entries([by_id[c] for c in holdout], salt, all_dir),
        "nobox_counts": S.counts_by_diagnosis([by_id[c] for c in nobox]),
        "nobox": S.anon_entries([by_id[c] for c in nobox], salt, all_dir),
        "holdout_manifest_sha256": S.file_sha256(hman_path),
    }
    man["r1r2"] = {
        "built_at": sealed_at,
        "n_holdout": len(union_cases),
        "holdout_counts": S.counts_by_diagnosis(union_cases),
        "holdout_manifest_sha256": S.file_sha256(uman_path),
    }
    S.write_json(S.SEALED_MANIFEST, man)
    return {"n_r2": len(cases), "practice": len(practice), "holdout": len(holdout), "holdout_nobox": len(nobox),
            "r1r2_holdout": len(union_cases), "sealed_at": sealed_at}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="seal CRP grey-box corpus r2")
    ap.add_argument("--staging-cases", required=True)
    ap.add_argument("--sealed-root-r1", required=True)
    ap.add_argument("--sealed-root-r2", required=True)
    ap.add_argument("--r1r2-root", required=True)
    args = ap.parse_args(argv)
    print(json.dumps(seal(args.staging_cases, args.sealed_root_r1, args.sealed_root_r2, args.r1r2_root), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
