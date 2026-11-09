"""封存 r1：练习 / 保留的分法（唯一定义处）与复算核对。

谁都可以跑：

    python experiments/crp_greybox/corpus/split_check.py --sealed-root <封存目录 r1>

它从封存目录的 all/ 读 51 例（用 greybox/fixture.py 的读取器真加载），按 SPLIT_RULE 重新分一遍，再逐项核对：
仓库 corpus/practice/ 的文件与哈希、仓库 corpus/sealed_manifest.json（练习集、保留集计数、匿名 id、文件哈希、
holdout_manifest.json 的哈希）、封存目录 holdout/ 的文件。任何一项对不上就以退出码 1 结束。
分配全对之后再扫整个仓库（路径与内容），看保留集的 PMCID 有没有出现在任何地方；出现了以退出码 2 结束。
输出只有计数和"对得上 / 对不上"，不打印保留集的 PMCID 或文件名。
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXPERIMENT_ROOT = os.path.dirname(HERE)
if EXPERIMENT_ROOT not in sys.path:
    sys.path.insert(0, EXPERIMENT_ROOT)

from greybox import fixture  # noqa: E402

PRACTICE_FRACTION = 0.6
STRATIFIED = ("bacterial_pneumonia", "acute_pyelonephritis", "influenza_covid19", "adult_onset_still")
HOLDOUT_ONLY = ("sle_active_no_infection", "sle_with_bacterial_infection")
SPLIT_RULE = (
    "Stratify by diagnosis.key. For each case compute sha256 of the UTF-8 bytes of its source_pmcid string exactly as "
    "written in the fixture (upper-case prefix followed by the digits), as a lowercase hex string. Within one diagnosis sort the cases by that "
    "hex string ascending; the first floor(0.6 * n) cases are practice, the rest holdout. Diagnoses "
    "bacterial_pneumonia, acute_pyelonephritis, influenza_covid19, adult_onset_still are split this way; "
    "sle_active_no_infection and sle_with_bacterial_infection go entirely to holdout. Modifiers (tocilizumab, liver) "
    "are not stratified. The 2 thin cases (3 CRP points after onset) are not sealed. Implemented in "
    "corpus/split_check.py assign()."
)
FILE_SHA256_RULE = "sha256 of the file bytes after normalising CRLF to LF (git may rewrite line endings on Windows)"
ANON_ID_RULE = "first 12 hex chars of sha256(UTF-8 bytes of salt + source_pmcid); the salt exists only outside the repo"

# 封存目录内的布局（目录本身只经 --sealed-root 传入，代码里不写死路径）
ALL_DIR, HOLDOUT_DIR, HOLDOUT_MANIFEST, SALT_FILE = "all", "holdout", "holdout_manifest.json", "salt.txt"
PRACTICE_DIR = os.path.join(HERE, "practice")
SEALED_MANIFEST = os.path.join(HERE, "sealed_manifest.json")


def pmcid_hash(pmcid: str) -> str:
    return hashlib.sha256(pmcid.encode("utf-8")).hexdigest()


def assign(items) -> dict:
    """items = [(case_id, source_pmcid, diagnosis_key)] → {case_id: "practice" | "holdout"}。"""
    groups = collections.defaultdict(list)
    seen_ids, seen_pmcids = set(), set()
    for case_id, pmcid, dx in items:
        if dx not in STRATIFIED + HOLDOUT_ONLY:
            raise ValueError(f"{case_id}: diagnosis {dx!r} has no split rule")
        if case_id in seen_ids or pmcid in seen_pmcids:
            raise ValueError(f"{case_id}: duplicate case_id or source_pmcid")
        seen_ids.add(case_id)
        seen_pmcids.add(pmcid)
        groups[dx].append((case_id, pmcid))
    out = {}
    for dx, group in groups.items():
        ranked = sorted(group, key=lambda cp: pmcid_hash(cp[1]))
        k = math.floor(PRACTICE_FRACTION * len(ranked)) if dx in STRATIFIED else 0
        for i, (case_id, _) in enumerate(ranked):
            out[case_id] = "practice" if i < k else "holdout"
    return out


def file_sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def anon_id(salt: str, pmcid: str) -> str:
    return hashlib.sha256((salt + pmcid).encode("utf-8")).hexdigest()[:12]


def modifier_summary(case) -> dict:
    return {
        "tocilizumab_on": case.tocilizumab_on,
        "tocilizumab_as_treatment": any(t.kind == "tocilizumab" for t in case.treatments + case.undated_treatments),
        "liver_grade": case.liver_grade,
    }


def counts_by_diagnosis(cases) -> dict:
    """诊断 × 修饰的计数（保留集写进仓库的只有这个）。"""
    out = {}
    for c in sorted(cases, key=lambda c: c.diagnosis_key):
        d = out.setdefault(c.diagnosis_key, {"n": 0, "tocilizumab_on": 0, "tocilizumab_as_treatment": 0, "liver_grade": {}})
        m = modifier_summary(c)
        d["n"] += 1
        d["tocilizumab_on"] += m["tocilizumab_on"] is True
        d["tocilizumab_as_treatment"] += m["tocilizumab_as_treatment"]
        d["liver_grade"][m["liver_grade"]] = d["liver_grade"].get(m["liver_grade"], 0) + 1
    for d in out.values():
        d["liver_grade"] = dict(sorted(d["liver_grade"].items()))
    return out


def load_dir(directory: str) -> list:
    return fixture.load_cases(directory)


def split_cases(cases) -> dict:
    return assign([(c.case_id, c.source_pmcid, c.diagnosis_key) for c in cases])


def table(cases, split) -> list:
    rows = ["| 诊断 | 练习 | 保留 | 合计 |", "| --- | --- | --- | --- |"]
    by = collections.defaultdict(collections.Counter)
    for c in cases:
        by[c.diagnosis_key][split[c.case_id]] += 1
    for dx in STRATIFIED + HOLDOUT_ONLY:
        rows.append(f"| {dx} | {by[dx]['practice']} | {by[dx]['holdout']} | {sum(by[dx].values())} |")
    tot = collections.Counter(split.values())
    rows.append(f"| 合计 | {tot['practice']} | {tot['holdout']} | {len(split)} |")
    return rows


REPO_ROOT = os.path.dirname(os.path.dirname(EXPERIMENT_ROOT))
SCAN_SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules"}
PMCID_RE = re.compile(rb"pmc\s?(\d+)", re.IGNORECASE)
NUMBER_RE = re.compile(rb"(?<!\d)(\d+)(?!\d)")  # PMID 是裸数字：整段数字相等才算，不认长数字里的一截


def repo_leaks(ids: dict, root: str = REPO_ROOT) -> dict:
    """ids = {case_id: (source_pmcid, source_pmid 或 None)}。在 root 下（跳过 .git 等）所有文件的路径与内容里
    找 PMCID（带 PMC 前缀）和 PMID（整段数字）。返回 {case_id: [文件路径]}，只含找到的。"""
    by_pmc = {str(pmc).upper().removeprefix("PMC"): cid for cid, (pmc, _) in ids.items()}
    by_pmid = {str(pmid): cid for cid, (_, pmid) in ids.items() if pmid not in (None, "")}
    hits = collections.defaultdict(list)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SCAN_SKIP_DIRS)
        for n in sorted(filenames):
            path = os.path.join(dirpath, n)
            with open(path, "rb") as fh:
                data = os.path.relpath(path, root).encode("utf-8") + b"\n" + fh.read()
            found = {by_pmc[m.group(1).decode()] for m in PMCID_RE.finditer(data) if m.group(1).decode() in by_pmc}
            found |= {by_pmid[m.group(1).decode()] for m in NUMBER_RE.finditer(data) if m.group(1).decode() in by_pmid}
            for cid in sorted(found):
                hits[cid].append(path)
    return dict(hits)


def check(sealed_root: str, staging_cases: str | None = None) -> tuple:
    """返回 (对不上的条目列表（空 = 全对）, 加载的病例, 分配)。"""
    problems = []
    all_dir = os.path.join(sealed_root, ALL_DIR)
    cases = load_dir(all_dir)
    split = split_cases(cases)
    by_id = {c.case_id: c for c in cases}
    practice = sorted(cid for cid, s in split.items() if s == "practice")
    holdout = sorted(cid for cid, s in split.items() if s == "holdout")

    with open(SEALED_MANIFEST, encoding="utf-8") as fh:
        man = json.load(fh)
    if man["split_rule"] != SPLIT_RULE:
        problems.append("sealed_manifest split_rule differs from split_check.SPLIT_RULE")
    man_practice = {p["case_id"]: p["sha256"] for p in man["practice"]}
    if sorted(man_practice) != practice:
        problems.append("practice case list in sealed_manifest differs from recomputed split")
    on_disk = sorted(n[:-5] for n in os.listdir(PRACTICE_DIR) if n.endswith(".json"))
    if on_disk != practice:
        problems.append("corpus/practice/ file list differs from recomputed split")
    for cid in practice:
        h_all = file_sha256(os.path.join(all_dir, cid + ".json"))
        p_path = os.path.join(PRACTICE_DIR, cid + ".json")
        if not os.path.exists(p_path) or file_sha256(p_path) != h_all or man_practice.get(cid) != h_all:
            problems.append(f"practice file hash mismatch: {cid}")

    hdir = os.path.join(sealed_root, HOLDOUT_DIR)
    h_on_disk = sorted(n[:-5] for n in os.listdir(hdir) if n.endswith(".json"))
    if h_on_disk != holdout:
        problems.append("holdout/ file list differs from recomputed split")
    with open(os.path.join(sealed_root, SALT_FILE), encoding="utf-8") as fh:
        salt = fh.read().strip()
    expect_h = sorted(({"anon_id": anon_id(salt, by_id[cid].source_pmcid),
                        "file_sha256": file_sha256(os.path.join(all_dir, cid + ".json"))} for cid in holdout),
                      key=lambda h: h["anon_id"])
    if man["holdout"] != expect_h:
        problems.append("holdout anon ids / file hashes in sealed_manifest differ from recomputation")
    for cid in holdout:
        if file_sha256(os.path.join(hdir, cid + ".json")) != file_sha256(os.path.join(all_dir, cid + ".json")):
            problems.append("a holdout file differs from its all/ copy")
    if man["holdout_counts"] != counts_by_diagnosis([by_id[c] for c in holdout]):
        problems.append("holdout_counts in sealed_manifest differ from recomputation")
    if man["holdout_manifest_sha256"] != file_sha256(os.path.join(sealed_root, HOLDOUT_MANIFEST)):
        problems.append("holdout_manifest.json hash differs from sealed_manifest")
    with open(os.path.join(sealed_root, HOLDOUT_MANIFEST), encoding="utf-8") as fh:
        hman = json.load(fh)
    if sorted(e["case_id"] for e in hman["cases"]) != holdout:
        problems.append("holdout_manifest.json case list differs from recomputed split")

    if staging_cases is not None:
        st = sorted(n for n in os.listdir(staging_cases) if n.endswith(".json"))
        al = sorted(n for n in os.listdir(all_dir) if n.endswith(".json"))
        if st != al:
            problems.append("all/ file list differs from the staging cases directory")
        for n in st:
            if n in al and file_sha256(os.path.join(staging_cases, n)) != file_sha256(os.path.join(all_dir, n)):
                problems.append("an all/ file differs from its staging copy")
    return problems, cases, split


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sealed-root", required=True, help="封存目录 r1（含 all/、holdout/、holdout_manifest.json、salt.txt）")
    ap.add_argument("--staging-cases", help="可选：暂存的 r1 cases 目录，核对 all/ 与它逐字节相同")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 控制台默认编码打不出表头的中文
    problems, cases, split = check(args.sealed_root, args.staging_cases)
    print(f"loaded {len(cases)} cases from all/ with greybox.fixture.load_case")
    print("\n".join(table(cases, split)))
    if problems:
        print("MISMATCH:")
        print("\n".join(f"- {p}" for p in problems))
        return 1
    print("OK: practice/, holdout/, sealed_manifest.json and holdout_manifest.json all match the split rule")

    holdout_ids = {c.case_id: (c.source_pmcid, c.source_pmid) for c in cases if split[c.case_id] == "holdout"}
    leaks = repo_leaks(holdout_ids)
    files = {p for paths in leaks.values() for p in paths}
    inside = {p for p in files if os.path.abspath(p).startswith(EXPERIMENT_ROOT + os.sep)}
    if leaks:
        # 只报计数，不报 PMCID 或文件名（文件名里就带 PMCID）
        print(f"LEAK: {len(leaks)} of {len(holdout_ids)} holdout cases have their PMCID or PMID somewhere in the repo "
              f"({len(files)} files: {len(inside)} inside experiments/crp_greybox, {len(files) - len(inside)} outside)")
        return 2
    print(f"no holdout PMCID or PMID found anywhere in the repo ({len(holdout_ids)} checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
