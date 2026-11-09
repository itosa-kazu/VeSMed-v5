"""封存 r1 / r2：练习 / 保留的分法（唯一定义处）与复算核对。

谁都可以跑：

    python experiments/crp_greybox/corpus/split_check.py --sealed-root <封存目录 r1> [--sealed-root-r2 <封存目录 r2>] [--r1r2-root <封存目录 r1r2>]

它从封存目录的 all/ 读全部病例（用 greybox/fixture.py 的读取器真加载），按分法重新分一遍，再逐项核对：
仓库 corpus/practice/（r1 的 26 例，三臂评估前冻结）与 corpus/practice_r2/（r2 的练习例）的文件与哈希、仓库 corpus/sealed_manifest.json（练习集、保留集计数、匿名 id、文件哈希、
holdout_manifest.json 的哈希；r1 另核 v1 哈希 = 去掉入院时严重度两行后的文件）、封存目录 holdout/（r2 另有
holdout_nobox/）的文件、r1r2 并集目录。任何一项对不上就以退出码 1 结束。
分配全对之后再扫整个仓库（路径与内容），看保留集的 PMCID / PMID / J-STAGE 编号 / DOI 有没有出现在任何地方：
r1 保留集里在封存前就能查到的那几例，工头 2026-11-09 20:4x 已裁 (a)+(c)（写手读取范围限定在 experiments/crp_greybox/、
结果里单列），按 sealed_manifest.json 的 known_overlap_r1 认作"已裁、已知重叠"；r2 保留集新发现的那 1 例，工头
2026-11-10 01:4x 照同一裁定处理，登记在 known_overlap_r2（按轮认：r1 的登记只认 r1 保留集的例，r2 同理）。退出码 0；
除此之外再找到任何一例（没登记的新重叠）以退出码 2 结束，等工头裁。
输出只有计数和"对得上 / 对不上"，不打印保留集的 PMCID、DOI 或文件名。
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

from greybox import combine, fixture  # noqa: E402

PRACTICE_FRACTION = 0.6
STRATIFIED = ("bacterial_pneumonia", "acute_pyelonephritis", "influenza_covid19", "adult_onset_still")
HOLDOUT_ONLY = ("sle_active_no_infection", "sle_with_bacterial_infection")
# 读取器认、但模型没有盒子（combine.COMPOSITIONS 里没有组合）的诊断：另放 holdout_nobox/，不进任何评估集。
NOBOX = tuple(k for k in fixture.DIAGNOSIS_KEYS if k not in combine.COMPOSITIONS)
# r1 的分法原文（2026-11-09 19:28 封存时写进 sealed_manifest.json，之后不改）
SPLIT_RULE = (
    "Stratify by diagnosis.key. For each case compute sha256 of the UTF-8 bytes of its source_pmcid string exactly as "
    "written in the fixture (upper-case prefix followed by the digits), as a lowercase hex string. Within one diagnosis sort the cases by that "
    "hex string ascending; the first floor(0.6 * n) cases are practice, the rest holdout. Diagnoses "
    "bacterial_pneumonia, acute_pyelonephritis, influenza_covid19, adult_onset_still are split this way; "
    "sle_active_no_infection and sle_with_bacterial_infection go entirely to holdout. Modifiers (tocilizumab, liver) "
    "are not stratified. The 2 thin cases (3 CRP points after onset) are not sealed. Implemented in "
    "corpus/split_check.py assign()."
)
# r2 的分法：r1 原样，只补 r2 才有的两件事（J-STAGE 例没有 PMCID；没有盒子的诊断）
SPLIT_RULE_R2 = (
    "Same rule as round 1, applied to the round-2 cases on their own (round-1 assignment is never revisited): "
    "Stratify by diagnosis.key. For each case compute sha256 of the UTF-8 bytes of its split key as a lowercase hex "
    "string; the split key is the source_pmcid string exactly as written in the fixture (upper-case prefix followed "
    "by the digits), or, for J-STAGE cases that have no PMCID (source_pmcid null, case_id CRP_<KEY>_JSTAGE<DOI "
    "digits>), the case_id string. Within one diagnosis sort the cases by that hex string ascending; the first "
    "floor(0.6 * n) cases are practice, the rest holdout. Diagnoses bacterial_pneumonia, acute_pyelonephritis, "
    "influenza_covid19, adult_onset_still are split this way; sle_active_no_infection and "
    "sle_with_bacterial_infection go entirely to holdout. Diagnoses the reader accepts but that have no disease-box "
    "composition in greybox/combine.py (other_bacterial_infection) go to holdout_nobox, which is in no evaluation "
    "set and is only counted. Modifiers (tocilizumab, liver) are not stratified. Thin cases (fewer than 4 distinct "
    "post-onset CRP times) are not sealed. The anonymous id uses the same split key and reuses the round-1 salt. "
    "Implemented in corpus/split_check.py assign()."
)
FILE_SHA256_RULE = "sha256 of the file bytes after normalising CRLF to LF (git may rewrite line endings on Windows)"
ANON_ID_RULE = "first 12 hex chars of sha256(UTF-8 bytes of salt + source_pmcid); the salt exists only outside the repo"
ANON_ID_RULE_R2 = ("first 12 hex chars of sha256(UTF-8 bytes of salt + split key); split key = source_pmcid, or case_id "
                   "for J-STAGE cases; salt = the round-1 salt.txt (reused, copied into the r2 sealed dir)")
OVERLAP_RULING = ("工头 2026-11-09 20:4x 裁 (a)+(c)：写手读取范围在任务书里限定在 experiments/crp_greybox/（事后 grep 会话记录，"
                  "碰到即整批作废）；这几例留在保留集，最终评估里单列（compare --exclude-overlap）。不重新分。")
OVERLAP_RULING_R2 = ("工头 2026-11-10 01:4x 裁：r2 保留集新发现的 1 例重叠（PMCID 只出现在主线一份 SOURCES 候选清单里、一行、"
                     "不含 CRP 值）照 20:4x 对 r1 6 例的同一裁定 (a)+(c)：写手读取范围已限定，结果里单列。不重新分。")
OVERLAP_RULINGS = {"r1": "known_overlap_r1", "r2": "known_overlap_r2"}  # 轮 → sealed_manifest 里的键（已知重叠按轮分段）

# 封存目录内的布局（目录本身只经命令行传入，代码里不写死路径）
ALL_DIR, HOLDOUT_DIR, HOLDOUT_MANIFEST, SALT_FILE = "all", "holdout", "holdout_manifest.json", "salt.txt"
HOLDOUT_NOBOX_DIR, HOLDOUT_MANIFEST_V1 = "holdout_nobox", "holdout_manifest_v1.json"
PRACTICE_DIR = os.path.join(HERE, "practice")  # r1 的 26 例；三臂评估前冻结
# r2 的练习例（工头 2026-11-10 01:4x 裁定：A1 写手与 B 臂都是对 r1 26 例练习的，三臂评估前练习集不许变）
PRACTICE_R2_DIR = os.path.join(HERE, "practice_r2")
PRACTICE_R2_LOCATION = "corpus/practice_r2/"
PRACTICE_R2_NOTE = "三臂评估前练习集冻结为 r1 26 例，r2 练习例从下一轮写手起用"
SEALED_MANIFEST = os.path.join(HERE, "sealed_manifest.json")
PRACTICE, HOLDOUT, NOBOX_SET = "practice", "holdout", "holdout_nobox"


def pmcid_hash(pmcid: str) -> str:
    return hashlib.sha256(pmcid.encode("utf-8")).hexdigest()


def assign(items) -> dict:
    """items = [(case_id, split_key, diagnosis_key)] → {case_id: "practice" | "holdout" | "holdout_nobox"}。
    split_key = source_pmcid（J-STAGE 例为 case_id，见 fixture.Case.split_key）。"""
    groups = collections.defaultdict(list)
    seen_ids, seen_keys = set(), set()
    for case_id, key, dx in items:
        if dx not in STRATIFIED + HOLDOUT_ONLY + NOBOX:
            raise ValueError(f"{case_id}: diagnosis {dx!r} has no split rule")
        if case_id in seen_ids or key in seen_keys:
            raise ValueError(f"{case_id}: duplicate case_id or split key")
        seen_ids.add(case_id)
        seen_keys.add(key)
        groups[dx].append((case_id, key))
    out = {}
    for dx, group in groups.items():
        ranked = sorted(group, key=lambda cp: pmcid_hash(cp[1]))
        k = math.floor(PRACTICE_FRACTION * len(ranked)) if dx in STRATIFIED else 0
        for i, (case_id, _) in enumerate(ranked):
            out[case_id] = NOBOX_SET if dx in NOBOX else (PRACTICE if i < k else HOLDOUT)
    return out


def file_sha256(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def file_sha256_without_admission(path: str) -> str:
    """r1 文件去掉封存 r2 时插入的入院时严重度两行后的哈希（= 封存 r1 时的 v1 哈希）。"""
    with open(path, "rb") as fh:
        lines = fh.read().replace(b"\r\n", b"\n").split(b"\n")
    keep = [ln for ln in lines if not any(ln.startswith(f'  "{f}": '.encode()) for f in fixture.ADMISSION_FIELDS)]
    return hashlib.sha256(b"\n".join(keep)).hexdigest()


def anon_id(salt: str, pmcid: str) -> str:
    return hashlib.sha256((salt + pmcid).encode("utf-8")).hexdigest()[:12]


def read_salt(sealed_root: str) -> str:
    with open(os.path.join(sealed_root, SALT_FILE), encoding="utf-8") as fh:
        return fh.read().strip()


def write_json(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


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


def anon_entries(cases, salt: str, directory: str, with_v1: bool = False) -> list:
    out = []
    for c in cases:
        p = os.path.join(directory, c.case_id + ".json")
        e = {"anon_id": anon_id(salt, c.split_key), "file_sha256": file_sha256(p)}
        if with_v1:
            e["file_sha256_v1"] = file_sha256_without_admission(p)
        out.append(e)
    return sorted(out, key=lambda h: h["anon_id"])


def load_dir(directory: str) -> list:
    return fixture.load_cases(directory)


def split_cases(cases) -> dict:
    return assign([(c.case_id, c.split_key, c.diagnosis_key) for c in cases])


def table(cases, split) -> list:
    rows = ["| 诊断 | 练习 | 保留 | 无盒保留 | 合计 |", "| --- | --- | --- | --- | --- |"]
    by = collections.defaultdict(collections.Counter)
    for c in cases:
        by[c.diagnosis_key][split[c.case_id]] += 1
    for dx in STRATIFIED + HOLDOUT_ONLY + NOBOX:
        rows.append(f"| {dx} | {by[dx][PRACTICE]} | {by[dx][HOLDOUT]} | {by[dx][NOBOX_SET]} | {sum(by[dx].values())} |")
    tot = collections.Counter(split.values())
    rows.append(f"| 合计 | {tot[PRACTICE]} | {tot[HOLDOUT]} | {tot[NOBOX_SET]} | {len(split)} |")
    return rows


REPO_ROOT = os.path.dirname(os.path.dirname(EXPERIMENT_ROOT))
SCAN_SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules"}
PMCID_RE = re.compile(rb"pmc\s?(\d+)", re.IGNORECASE)
NUMBER_RE = re.compile(rb"(?<!\d)(\d+)(?!\d)")  # PMID 是裸数字：整段数字相等才算，不认长数字里的一截
# J-STAGE 编号形（SCHEMA_ADDENDUM 第 2 节：case_id = CRP_<KEY>_JSTAGE<DOI 去掉非数字字符后的串>）。唯一定义处：
# 从 case_id 取编号、在仓库里找编号都用它；只认 "JSTAGE" 紧跟整段数字这一形，DOI 的数字串单独出现不算。
JSTAGE_ID_PATTERN = r"JSTAGE(\d+)(?!\d)"
JSTAGE_CASE_ID_RE = re.compile(r"^CRP_[A-Z0-9_]+_" + JSTAGE_ID_PATTERN + r"$")
JSTAGE_SCAN_RE = re.compile(JSTAGE_ID_PATTERN.encode("ascii"), re.IGNORECASE)


def repo_leaks(ids: dict, root: str = REPO_ROOT) -> dict:
    """ids = {case_id: (source_pmcid 或 None, source_pmid 或 None)}。在 root 下（跳过 .git 等）所有文件的路径与内容里
    找 PMCID（带 PMC 前缀）、PMID（整段数字）与 J-STAGE 例的编号（JSTAGE<数字> 原样，不分大小写；不认单独的数字串）。
    返回 {case_id: [文件路径]}，只含找到的。DOI 原文写法（带点和斜杠）另由 repo_doi_leaks 按字符串找。"""
    by_pmc = {str(pmc).upper().removeprefix("PMC"): cid for cid, (pmc, _) in ids.items() if pmc not in (None, "")}
    by_num = {str(pmid): cid for cid, (_, pmid) in ids.items() if pmid not in (None, "")}
    by_jstage = {}
    for cid in ids:
        m = JSTAGE_CASE_ID_RE.match(cid)
        if m:
            by_jstage[m.group(1)] = cid
    hits = collections.defaultdict(list)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SCAN_SKIP_DIRS)
        for n in sorted(filenames):
            path = os.path.join(dirpath, n)
            with open(path, "rb") as fh:
                data = os.path.relpath(path, root).encode("utf-8") + b"\n" + fh.read()
            found = {by_pmc[m.group(1).decode()] for m in PMCID_RE.finditer(data) if m.group(1).decode() in by_pmc}
            found |= {by_num[m.group(1).decode()] for m in NUMBER_RE.finditer(data) if m.group(1).decode() in by_num}
            found |= {by_jstage[m.group(1).decode()] for m in JSTAGE_SCAN_RE.finditer(data)
                      if m.group(1).decode() in by_jstage}
            for cid in sorted(found):
                hits[cid].append(path)
    return dict(hits)


def repo_doi_leaks(dois: dict, root: str = REPO_ROOT) -> dict:
    """dois = {case_id: DOI 字符串}。在 root 下所有文件的路径与内容里找 DOI 原文（不分大小写）。返回 {case_id: [文件路径]}。"""
    want = {d.lower().encode("utf-8"): cid for cid, d in dois.items() if d}
    hits = collections.defaultdict(list)
    if not want:
        return {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SCAN_SKIP_DIRS)
        for n in sorted(filenames):
            path = os.path.join(dirpath, n)
            with open(path, "rb") as fh:
                data = (os.path.relpath(path, root).encode("utf-8") + b"\n" + fh.read()).lower()
            for d, cid in want.items():
                if d in data:
                    hits[cid].append(path)
    return dict(hits)


def _read_manifest() -> dict:
    with open(SEALED_MANIFEST, encoding="utf-8") as fh:
        return json.load(fh)


def _practice_on_disk(practice_dir: str) -> list:
    return sorted(n[:-5] if n.endswith(".json") else n for n in os.listdir(practice_dir))


def _check_round(sealed_root: str, part: dict, salt: str, r1_v1: bool, practice_dir: str) -> tuple:
    """一轮的核对（r1 用 manifest 顶层、练习例在 practice/；r2 用 manifest["r2"]、练习例在 practice_r2/）。
    返回 (problems, cases, split)。"""
    problems = []
    all_dir = os.path.join(sealed_root, ALL_DIR)
    cases = load_dir(all_dir)
    split = split_cases(cases)
    by_id = {c.case_id: c for c in cases}
    practice = sorted(cid for cid, s in split.items() if s == PRACTICE)
    holdout = sorted(cid for cid, s in split.items() if s == HOLDOUT)
    nobox = sorted(cid for cid, s in split.items() if s == NOBOX_SET)

    man_practice = {p["case_id"]: p for p in part["practice"]}
    if sorted(man_practice) != practice:
        problems.append("practice case list in sealed_manifest differs from recomputed split")
    for cid in practice:
        h_all = file_sha256(os.path.join(all_dir, cid + ".json"))
        p_path = os.path.join(practice_dir, cid + ".json")
        entry = man_practice.get(cid, {})
        if not os.path.exists(p_path) or file_sha256(p_path) != h_all or entry.get("sha256") != h_all:
            problems.append(f"practice file hash mismatch: {cid}")
        if r1_v1 and entry.get("sha256_v1") != file_sha256_without_admission(os.path.join(all_dir, cid + ".json")):
            problems.append(f"practice v1 hash does not equal the file without the admission fields: {cid}")

    hdir = os.path.join(sealed_root, HOLDOUT_DIR)
    if sorted(n[:-5] for n in os.listdir(hdir) if n.endswith(".json")) != holdout:
        problems.append("holdout/ file list differs from recomputed split")
    if part["holdout"] != anon_entries([by_id[c] for c in holdout], salt, all_dir, with_v1=r1_v1):
        problems.append("holdout anon ids / file hashes in sealed_manifest differ from recomputation")
    for cid in holdout:
        if file_sha256(os.path.join(hdir, cid + ".json")) != file_sha256(os.path.join(all_dir, cid + ".json")):
            problems.append("a holdout file differs from its all/ copy")
    if part["holdout_counts"] != counts_by_diagnosis([by_id[c] for c in holdout]):
        problems.append("holdout_counts in sealed_manifest differ from recomputation")

    if "nobox" in part or nobox:
        ndir = os.path.join(sealed_root, HOLDOUT_NOBOX_DIR)
        on_disk = sorted(n[:-5] for n in os.listdir(ndir) if n.endswith(".json")) if os.path.isdir(ndir) else []
        if on_disk != nobox:
            problems.append("holdout_nobox/ file list differs from recomputed split")
        if part.get("nobox") != anon_entries([by_id[c] for c in nobox], salt, all_dir):
            problems.append("nobox anon ids / file hashes in sealed_manifest differ from recomputation")
        if part.get("nobox_counts") != counts_by_diagnosis([by_id[c] for c in nobox]):
            problems.append("nobox_counts in sealed_manifest differ from recomputation")

    hman_path = os.path.join(sealed_root, HOLDOUT_MANIFEST)
    if part["holdout_manifest_sha256"] != file_sha256(hman_path):
        problems.append("holdout_manifest.json hash differs from sealed_manifest")
    with open(hman_path, encoding="utf-8") as fh:
        hman = json.load(fh)
    if sorted(e["case_id"] for e in hman["cases"]) != holdout:
        problems.append("holdout_manifest.json case list differs from recomputed split")
    if sorted(e["case_id"] for e in hman.get("nobox_cases", [])) != nobox:
        problems.append("holdout_manifest.json nobox case list differs from recomputed split")
    for e in hman["cases"] + hman.get("nobox_cases", []):
        if e["case_id"] in by_id and e["sha256"] != file_sha256(os.path.join(all_dir, e["case_id"] + ".json")):
            problems.append("holdout_manifest.json file hash differs from all/")
    if r1_v1:
        v1_path = os.path.join(sealed_root, HOLDOUT_MANIFEST_V1)
        if part.get("holdout_manifest_v1_sha256") != file_sha256(v1_path):
            problems.append("holdout_manifest_v1.json hash differs from sealed_manifest")
        for e in hman["cases"]:
            if e.get("sha256_v1") != file_sha256_without_admission(os.path.join(all_dir, e["case_id"] + ".json")):
                problems.append("holdout_manifest.json v1 hash does not equal the file without the admission fields")
    return problems, cases, split


def check(sealed_root: str, staging_cases: str | None = None) -> tuple:
    """r1 的核对。返回 (对不上的条目列表（空 = 全对）, 加载的病例, 分配)。"""
    man = _read_manifest()
    problems = []
    if man["split_rule"] != SPLIT_RULE:
        problems.append("sealed_manifest split_rule differs from split_check.SPLIT_RULE")
    p, cases, split = _check_round(sealed_root, man, read_salt(sealed_root), r1_v1=man.get("manifest_version") == 2,
                                   practice_dir=PRACTICE_DIR)
    problems += p
    r1_practice = sorted(cid for cid, s in split.items() if s == PRACTICE)
    if _practice_on_disk(PRACTICE_DIR) != r1_practice:
        problems.append("corpus/practice/ file list differs from the r1 practice (frozen at r1 until the three-arm evaluation)")
    if staging_cases is not None:
        all_dir = os.path.join(sealed_root, ALL_DIR)
        st = sorted(n for n in os.listdir(staging_cases) if n.endswith(".json"))
        al = sorted(n for n in os.listdir(all_dir) if n.endswith(".json"))
        if st != al:
            problems.append("all/ file list differs from the staging cases directory")
        for n in st:  # 暂存 r1 没有入院时严重度两行：去掉这两行后必须逐字节相同
            if n in al and file_sha256(os.path.join(staging_cases, n)) != file_sha256_without_admission(os.path.join(all_dir, n)):
                problems.append("an all/ file (without the admission fields) differs from its staging copy")
    return problems, cases, split


def check_r2(sealed_root_r2: str, sealed_root_r1: str) -> tuple:
    man = _read_manifest()
    part = man.get("r2")
    if part is None:
        return ["sealed_manifest.json has no r2 section"], [], {}
    problems = []
    if part["split_rule"] != SPLIT_RULE_R2:
        problems.append("sealed_manifest r2 split_rule differs from split_check.SPLIT_RULE_R2")
    salt = read_salt(sealed_root_r2)
    if salt != read_salt(sealed_root_r1):
        problems.append("r2 salt.txt differs from the r1 salt (r2 reuses it)")
    p, cases, split = _check_round(sealed_root_r2, part, salt, r1_v1=False, practice_dir=PRACTICE_R2_DIR)
    r2_practice = sorted(cid for cid, s in split.items() if s == PRACTICE)
    if _practice_on_disk(PRACTICE_R2_DIR) != r2_practice:
        problems.append("corpus/practice_r2/ file list differs from the r2 practice")
    if part.get("practice_location") != PRACTICE_R2_LOCATION or part.get("practice_note") != PRACTICE_R2_NOTE:
        problems.append("sealed_manifest r2 practice_location / practice_note differ from split_check")
    r1_ids = {n[:-5] for n in os.listdir(os.path.join(sealed_root_r1, ALL_DIR)) if n.endswith(".json")}
    if r1_ids & set(split):
        problems.append("a case id appears in both r1 and r2")
    problems += _known_overlap_r2_problems(man, os.path.join(sealed_root_r2, HOLDOUT_MANIFEST), "r2")
    if not set(man.get(OVERLAP_RULINGS["r2"], {}).get("anon_ids", [])) <= {h["anon_id"] for h in part["holdout"]}:
        problems.append("known_overlap_r2 lists an anon id that is not in the r2 holdout")
    return problems + p, cases, split


def _known_overlap_r2_problems(man: dict, hman_path: str, label: str) -> list:
    """r2 与 r1r2 的 holdout_manifest.json 带的 known_overlap_r2 必须与 sealed_manifest 的逐字相同（都没有也算相同）。"""
    with open(hman_path, encoding="utf-8") as fh:
        hman = json.load(fh)
    key = OVERLAP_RULINGS["r2"]
    if hman.get(key) != man.get(key):
        return [f"{label} holdout_manifest.json {key} differs from sealed_manifest"]
    return []


def check_r1r2(r1r2_root: str, sealed_root_r1: str, sealed_root_r2: str) -> list:
    man = _read_manifest()
    problems = []
    expect = {}
    for root in (sealed_root_r1, sealed_root_r2):
        hdir = os.path.join(root, HOLDOUT_DIR)
        for n in os.listdir(hdir):
            if n.endswith(".json"):
                expect[n] = file_sha256(os.path.join(hdir, n))
    hdir = os.path.join(r1r2_root, HOLDOUT_DIR)
    got = {n: file_sha256(os.path.join(hdir, n)) for n in os.listdir(hdir) if n.endswith(".json")}
    if got != expect:
        problems.append("r1r2/holdout/ is not exactly the union of r1 and r2 holdout/")
    load_dir(hdir)  # 并集也要能真加载
    part = man.get("r1r2", {})
    hman_path = os.path.join(r1r2_root, HOLDOUT_MANIFEST)
    if part.get("holdout_manifest_sha256") != file_sha256(hman_path):
        problems.append("r1r2 holdout_manifest.json hash differs from sealed_manifest")
    with open(hman_path, encoding="utf-8") as fh:
        hman = json.load(fh)
    srcs = hman.get("source_manifest_sha256", {})
    if srcs.get("r1") != file_sha256(os.path.join(sealed_root_r1, HOLDOUT_MANIFEST)) or \
            srcs.get("r2") != file_sha256(os.path.join(sealed_root_r2, HOLDOUT_MANIFEST)):
        problems.append("r1r2 holdout_manifest.json source hashes differ from the r1 / r2 holdout manifests")
    if sorted(e["case_id"] + ".json" for e in hman["cases"]) != sorted(got):
        problems.append("r1r2 holdout_manifest.json case list differs from r1r2/holdout/")
    return problems + _known_overlap_r2_problems(man, hman_path, "r1r2")


def _holdout_leaks(cases, root: str) -> dict:
    leaks = repo_leaks({c.case_id: (c.source_pmcid, c.source_pmid) for c in cases}, root)
    for cid, paths in repo_doi_leaks({c.case_id: c.source_doi for c in cases if c.source_doi}, root).items():
        leaks.setdefault(cid, []).extend(paths)
    return leaks


def record_known_overlap_r1(sealed_root: str) -> dict:
    """只跑一次（封存 r2）：按工头 20:4x 的裁定，把 r1 保留集里现在能在仓库别处查到的例的匿名 id 登记进
    sealed_manifest.json 的 known_overlap_r1。已有就报错，不覆盖。"""
    man = _read_manifest()
    if "known_overlap_r1" in man:
        raise FileExistsError("known_overlap_r1 already recorded")
    cases = load_dir(os.path.join(sealed_root, ALL_DIR))
    split = split_cases(cases)
    holdout = [c for c in cases if split[c.case_id] == HOLDOUT]
    leaks = _holdout_leaks(holdout, REPO_ROOT)
    salt = read_salt(sealed_root)
    ids = sorted(anon_id(salt, c.split_key) for c in holdout if c.case_id in leaks)
    man["known_overlap_r1"] = {"ruling": OVERLAP_RULING, "ruled_at": "2026-11-09 20:4x JST (foreman)",
                               "recorded_at": "2026-11-10 (sealing r2)", "n": len(ids), "anon_ids": ids}
    write_json(SEALED_MANIFEST, man)
    return man["known_overlap_r1"]


KNOWN_OVERLAP_NOTE_R2 = ("2026-11-10 (sealing r2 close): r2/holdout_manifest.json and r1r2/holdout_manifest.json gained the "
                         "same known_overlap_r2 field; r2.holdout_manifest_sha256, r1r2.holdout_manifest_sha256 and the r1r2 "
                         "manifest's source_manifest_sha256.r2 were updated accordingly. No case file changed.")


def record_known_overlap_r2(sealed_root_r1: str, sealed_root_r2: str, r1r2_root: str) -> dict:
    """只跑一次（封存 r2 收口）：按工头 11-10 01:4x 的裁定，把 r2 保留集里能在仓库别处查到的例的匿名 id 登记进
    sealed_manifest.json 的 known_overlap_r2，r2 与 r1r2 两份 holdout_manifest.json 加同一字段，并更新受影响的 manifest 哈希。
    动手前 r1 / r2 / r1r2 的核对必须全对（病例哈希一个不变）；已有就报错，不覆盖。"""
    man = _read_manifest()
    if OVERLAP_RULINGS["r2"] in man:
        raise FileExistsError("known_overlap_r2 already recorded")
    p1, _, _ = check(sealed_root_r1)
    p2, cases, split = check_r2(sealed_root_r2, sealed_root_r1)
    p3 = check_r1r2(r1r2_root, sealed_root_r1, sealed_root_r2)
    if p1 + p2 + p3:
        raise ValueError(f"sealed sets do not check out before recording known_overlap_r2: {p1 + p2 + p3}")
    holdout = [c for c in cases if split[c.case_id] == HOLDOUT]
    leaks = _holdout_leaks(holdout, REPO_ROOT)
    salt = read_salt(sealed_root_r2)
    ids = sorted(anon_id(salt, c.split_key) for c in holdout if c.case_id in leaks)
    entry = {"ruling": OVERLAP_RULING_R2, "ruled_at": "2026-11-10 01:4x JST (foreman)",
             "recorded_at": "2026-11-10 (sealing r2 close)", "n": len(ids), "anon_ids": ids, "note": KNOWN_OVERLAP_NOTE_R2}
    paths = {}
    for root in (sealed_root_r2, r1r2_root):
        paths[root] = os.path.join(root, HOLDOUT_MANIFEST)
        with open(paths[root], encoding="utf-8") as fh:
            h = json.load(fh)
        if OVERLAP_RULINGS["r2"] in h:
            raise FileExistsError(f"{OVERLAP_RULINGS['r2']} already in {paths[root]}")
        h[OVERLAP_RULINGS["r2"]] = entry
        if root == r1r2_root:
            h["source_manifest_sha256"]["r2"] = file_sha256(paths[sealed_root_r2])
        write_json(paths[root], h)
    man["r2"]["holdout_manifest_sha256"] = file_sha256(paths[sealed_root_r2])
    man["r1r2"]["holdout_manifest_sha256"] = file_sha256(paths[r1r2_root])
    man[OVERLAP_RULINGS["r2"]] = entry
    write_json(SEALED_MANIFEST, man)
    return entry


def known_overlap_ids(man: dict) -> dict:
    """{"r1": 匿名 id 集合, "r2": 匿名 id 集合}，读 sealed_manifest 的 known_overlap_r1 / known_overlap_r2。"""
    return {r: set(man.get(key, {}).get("anon_ids", [])) for r, key in OVERLAP_RULINGS.items()}


def overlap_status(r1_holdout_cases, salt: str, r2_holdout_cases=(), root: str = REPO_ROOT, known=None) -> tuple:
    """返回 (退出码, 说明行)。只打计数。已裁的已知重叠按轮认（known = {"r1": 匿名 id, "r2": 匿名 id}，
    默认读 sealed_manifest 的 known_overlap_r1 / known_overlap_r2）：r1 的登记只认 r1 保留集的例，r2 同理；不算违规。"""
    if known is None:
        known = known_overlap_ids(_read_manifest())
    known = {r: set(known.get(r, ())) for r in OVERLAP_RULINGS}
    cases = list(r1_holdout_cases) + list(r2_holdout_cases)
    leaks = _holdout_leaks(cases, root)
    by_id = {c.case_id: c for c in cases}
    ids_by_round = {"r1": {c.case_id for c in r1_holdout_cases}, "r2": {c.case_id for c in r2_holdout_cases}}
    r1_ids = ids_by_round["r1"]
    known_hit = {r: {cid for cid in leaks if cid in ids_by_round[r] and anon_id(salt, by_id[cid].split_key) in known[r]}
                 for r in OVERLAP_RULINGS}
    new = set(leaks) - known_hit["r1"] - known_hit["r2"]
    lines = []
    if any(known_hit.values()) or any(known.values()):
        shown = ["r1"] + (["r2"] if r2_holdout_cases else [])
        hit = " + ".join(f"{r} {len(known_hit[r])} 例" for r in shown)
        reg = " / ".join(f"{r} {len(known[r])}" for r in OVERLAP_RULINGS)
        lines.append(f"已裁 (a)+(c)，已知重叠 {hit}（manifest 登记 {reg} 例），写手读取范围已限定，结果里单列；不算泄漏")
    if new:
        files = {p for cid in new for p in leaks[cid]}
        inside = {p for p in files if os.path.abspath(p).startswith(EXPERIMENT_ROOT + os.sep)}
        n_r2 = len(new - r1_ids)
        lines.append(f"LEAK (待裁): {len(new)} holdout cases not covered by the ruling ({len(new) - n_r2} r1, {n_r2} r2) have "
                     f"their PMCID / PMID / J-STAGE id / DOI somewhere in the repo ({len(files)} files: {len(inside)} inside "
                     f"experiments/crp_greybox, {len(files) - len(inside)} outside)")
        return 2, lines
    lines.append(f"no other holdout PMCID / PMID / J-STAGE id / DOI found anywhere in the repo ({len(cases)} checked)")
    return 0, lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sealed-root", required=True, help="封存目录 r1（含 all/、holdout/、holdout_manifest.json、salt.txt）")
    ap.add_argument("--staging-cases", help="可选：暂存的 r1 cases 目录，核对 all/ 去掉入院时严重度两行后与它逐字节相同")
    ap.add_argument("--sealed-root-r2", help="可选：封存目录 r2（另有 holdout_nobox/）")
    ap.add_argument("--r1r2-root", help="可选：r1 ∪ r2 保留集的并集目录（需要 --sealed-root-r2）")
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 控制台默认编码打不出表头的中文
    problems, cases, split = check(args.sealed_root, args.staging_cases)
    print(f"r1: loaded {len(cases)} cases from all/ with greybox.fixture.load_case")
    print("\n".join(table(cases, split)))
    r2_holdout = []
    if args.sealed_root_r2:
        p2, cases2, split2 = check_r2(args.sealed_root_r2, args.sealed_root)
        problems += [f"r2: {p}" for p in p2]
        print(f"r2: loaded {len(cases2)} cases from all/ with greybox.fixture.load_case")
        print("\n".join(table(cases2, split2)))
        r2_holdout = [c for c in cases2 if split2[c.case_id] == HOLDOUT]
        if args.r1r2_root:
            problems += [f"r1r2: {p}" for p in check_r1r2(args.r1r2_root, args.sealed_root, args.sealed_root_r2)]
    elif args.r1r2_root:
        ap.error("--r1r2-root needs --sealed-root-r2")
    if problems:
        print("MISMATCH:")
        print("\n".join(f"- {p}" for p in problems))
        return 1
    print("OK: practice/, holdout/, sealed_manifest.json and the holdout manifests all match the split rule")
    code, lines = overlap_status([c for c in cases if split[c.case_id] == HOLDOUT], read_salt(args.sealed_root), r2_holdout)
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
