"""r1 的 51 例并入入院时严重度（只跑一次；封存 r2 代理 2026-11-10）。

    python experiments/crp_greybox/corpus/merge_admission_r1.py --admission-json <暂存 r2\\severity_admission_r1.json> --sealed-root <封存目录 r1>

做的事（值一个不改、不加别的）：
1. 每例文件在 "crp_series" 那一行之前插入 severity_at_admission 与 severity_at_admission_evidence 两行，
   值原样取自 json（其余键如 full_course_v1_1、admission_hour_since_onset 不写进病例）。文件其余字节不动；
   插完核对：JSON 解析结果 = 原来的 + 这两个键，删掉这两行 = 原文件逐字节。
   改的是：仓库 corpus/practice/ 里的 r1 练习例、封存目录 r1 的 holdout/ 与 all/。暂存 r1\\cases\\ 不动。
2. 封存目录的 holdout_manifest.json 先原样复制成 holdout_manifest_v1.json，再按新文件哈希重写
   （manifest_version 2，每例保留 sha256_v1）。
3. 仓库 corpus/sealed_manifest.json 的 r1 部分改成 manifest_version 2：新哈希 + v1 哈希一栏。
4. 用改后的 all/ 按同一分法复算分配，逐例与 v1 manifest 对照，必须完全一致，否则什么都不写。
任一产物已是 v2（holdout_manifest_v1.json 已在、或病例已带这两个字段）就报错停下，不覆盖。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import split_check as S  # noqa: E402

FIELDS = S.fixture.ADMISSION_FIELDS
ANCHOR = '  "crp_series": ['
V2_CHANGE = ("2026-11-10 (sealing r2): every r1 case file gained the two top-level fields severity_at_admission and "
             "severity_at_admission_evidence, copied verbatim from staging r2 severity_admission_r1.json (no other key, "
             "no value changed); file hashes therefore changed. *_v1 columns keep the hashes sealed at 19:28. The "
             "practice / holdout assignment was recomputed from the new files and matches v1 case by case.")


def insert_admission(text: str, score: float, evidence: str) -> str:
    """在顶层 "crp_series" 那一行前插两行；换行风格跟原文件走。"""
    nl = "\r\n" if 2 * text.count("\r\n") > text.count("\n") else "\n"  # 按多数：r1 有一份 LF 文件里混了一个 CRLF
    lines = text.split(nl)
    idx = [i for i, ln in enumerate(lines) if ln.startswith(ANCHOR)]
    if len(idx) != 1:
        raise ValueError(f"expected exactly one top-level crp_series line, found {len(idx)}")
    if any(f'"{f}"' in text for f in FIELDS):
        raise ValueError("admission fields already present")
    new = [f'  "{FIELDS[0]}": {json.dumps(score)},', f'  "{FIELDS[1]}": {json.dumps(evidence, ensure_ascii=False)},']
    out = nl.join(lines[:idx[0]] + new + lines[idx[0]:])
    before, after = json.loads(text), json.loads(out)
    expect = dict(before)
    expect.update({FIELDS[0]: score, FIELDS[1]: evidence})
    if after != expect:
        raise ValueError("JSON after insertion differs from original + the two fields")
    if nl.join(ln for i, ln in enumerate(out.split(nl)) if i not in (idx[0], idx[0] + 1)) != text:
        raise ValueError("removing the two inserted lines does not give back the original bytes")
    return out


def _rewrite(path: str, adm: dict) -> None:
    cid = os.path.basename(path)[:-5]
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    a = adm[cid]
    out = insert_admission(text, a[FIELDS[0]], a[FIELDS[1]])
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(out)


def merge(admission_json: str, sealed_root: str) -> dict:
    with open(admission_json, encoding="utf-8") as fh:
        adm = json.load(fh)
    all_dir = os.path.join(sealed_root, S.ALL_DIR)
    hdir = os.path.join(sealed_root, S.HOLDOUT_DIR)
    hman_path = os.path.join(sealed_root, S.HOLDOUT_MANIFEST)
    hman_v1_path = os.path.join(sealed_root, S.HOLDOUT_MANIFEST_V1)
    if os.path.exists(hman_v1_path):
        raise FileExistsError(f"already merged, refusing to overwrite: {hman_v1_path}")
    with open(S.SEALED_MANIFEST, encoding="utf-8") as fh:
        man = json.load(fh)
    if man.get("manifest_version", 1) != 1:
        raise ValueError("sealed_manifest.json is already manifest_version 2")
    with open(hman_path, encoding="utf-8") as fh:
        hman = json.load(fh)

    all_ids = sorted(n[:-5] for n in os.listdir(all_dir) if n.endswith(".json"))
    if sorted(adm) != all_ids:
        raise ValueError("admission json case ids differ from sealed r1 all/")
    v1_practice = {p["case_id"]: p["sha256"] for p in man["practice"]}
    v1_holdout = {e["case_id"]: e["sha256"] for e in hman["cases"]}
    if sorted(set(v1_practice) | set(v1_holdout)) != all_ids or set(v1_practice) & set(v1_holdout):
        raise ValueError("v1 manifests do not partition all/")

    paths = [os.path.join(all_dir, c + ".json") for c in all_ids]
    paths += [os.path.join(hdir, c + ".json") for c in sorted(v1_holdout)]
    paths += [os.path.join(S.PRACTICE_DIR, c + ".json") for c in sorted(v1_practice)]
    for p in paths:  # 先全部在内存里试插，一个失败就什么都不写
        with open(p, encoding="utf-8", newline="") as fh:
            insert_admission(fh.read(), adm[os.path.basename(p)[:-5]][FIELDS[0]], adm[os.path.basename(p)[:-5]][FIELDS[1]])
    for c in all_ids:  # 改之前：v1 manifest 的哈希必须就是现在 all/ 的文件
        if (v1_practice.get(c) or v1_holdout[c]) != S.file_sha256(os.path.join(all_dir, c + ".json")):
            raise RuntimeError(f"v1 manifest hash for {c} does not match the current all/ file")
    for p in paths:
        _rewrite(p, adm)

    cases = S.load_dir(all_dir)
    split = S.split_cases(cases)
    v1_split = {c: "practice" for c in v1_practice} | {c: "holdout" for c in v1_holdout}
    if split != v1_split:
        raise RuntimeError("recomputed assignment differs from v1 (files already rewritten; restore from staging)")
    by_id = {c.case_id: c for c in cases}
    new_hash = {c: S.file_sha256(os.path.join(all_dir, c + ".json")) for c in all_ids}

    shutil.copyfile(hman_path, hman_v1_path)
    hman_v1_sha = S.file_sha256(hman_v1_path)
    for e in hman["cases"]:
        e["sha256_v1"] = e["sha256"]
        e["sha256"] = new_hash[e["case_id"]]
    hman = {"manifest_version": 2, **hman, "v2_change": V2_CHANGE, "holdout_manifest_v1_sha256": hman_v1_sha}
    S.write_json(hman_path, hman)

    salt = S.read_salt(sealed_root)
    man["practice"] = [{"case_id": c, "sha256": new_hash[c], "sha256_v1": v1_practice[c]} for c in sorted(v1_practice)]
    old_h = {h["anon_id"]: h["file_sha256"] for h in man["holdout"]}
    man["holdout"] = sorted(({"anon_id": S.anon_id(salt, by_id[c].split_key), "file_sha256": new_hash[c],
                              "file_sha256_v1": old_h[S.anon_id(salt, by_id[c].split_key)]} for c in v1_holdout),
                            key=lambda h: h["anon_id"])
    man["holdout_manifest_v1_sha256"] = man["holdout_manifest_sha256"]
    man["holdout_manifest_sha256"] = S.file_sha256(hman_path)
    man = {"manifest_version": 2, **man, "v2_change": V2_CHANGE}
    S.write_json(S.SEALED_MANIFEST, man)
    return {"n_files_rewritten": len(paths), "n_cases": len(all_ids), "assignment_identical_to_v1": True,
            "n_practice": len(v1_practice), "n_holdout": len(v1_holdout)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="merge r1 admission severity into the sealed r1 case files")
    ap.add_argument("--admission-json", required=True)
    ap.add_argument("--sealed-root", required=True)
    args = ap.parse_args(argv)
    print(json.dumps(merge(args.admission_json, args.sealed_root), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
