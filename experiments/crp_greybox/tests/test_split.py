"""封存 r1 的分法与仓库内 manifest 的自检（不是考题）。

分法定义在 corpus/split_check.py（一处）；这里用假的 PMCID 字符串查规则本身，再查仓库里的
corpus/sealed_manifest.json 与 corpus/practice/ 对得上、且没有保留集的 PMCID。
"""
import hashlib
import importlib.util
import json
import math
import os
import random
import re

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(os.path.dirname(HERE), "corpus")


def _load_split_check():
    spec = importlib.util.spec_from_file_location("split_check", os.path.join(CORPUS, "split_check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def sc():
    return _load_split_check()


def _fake(n, dx):
    base = 9000000 + 1000 * (sum(map(ord, dx)) % 997)  # 每个诊断一段，假 PMCID 不重
    return [(f"CRP_{dx.upper()}_PMC{base + i}", f"PMC{base + i}", dx) for i in range(n)]


def test_assign_follows_rule(sc):
    items = (_fake(13, "bacterial_pneumonia") + _fake(7, "acute_pyelonephritis") + _fake(3, "sle_active_no_infection")
             + _fake(2, "sle_with_bacterial_infection"))
    out = sc.assign(items)
    for dx, n in (("bacterial_pneumonia", 13), ("acute_pyelonephritis", 7)):
        group = [it for it in items if it[2] == dx]
        ranked = sorted(group, key=lambda it: hashlib.sha256(it[1].encode("utf-8")).hexdigest())
        k = math.floor(0.6 * n)
        assert [out[it[0]] for it in ranked] == ["practice"] * k + ["holdout"] * (n - k)
    assert all(out[it[0]] == "holdout" for it in items if it[2].startswith("sle_"))


def test_assign_is_order_independent(sc):
    items = _fake(14, "adult_onset_still") + _fake(12, "influenza_covid19")
    shuffled = list(items)
    random.Random(1).shuffle(shuffled)
    assert sc.assign(items) == sc.assign(shuffled)


def test_assign_rejects_unknown_diagnosis_and_duplicates(sc):
    with pytest.raises(ValueError):
        sc.assign(_fake(3, "sepsis"))
    with pytest.raises(ValueError):
        sc.assign(_fake(3, "bacterial_pneumonia") * 2)


def test_file_hash_ignores_line_endings(sc, tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_bytes(b'{\n "x": 1\n}\n')
    b.write_bytes(b'{\r\n "x": 1\r\n}\r\n')
    assert sc.file_sha256(str(a)) == sc.file_sha256(str(b))


def test_repo_leak_scan_finds_pmcids_anywhere(sc, tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.md").write_text("see PMC123 and pmc 456", encoding="utf-8")
    (tmp_path / "CASE_PMC789.json").write_text("{}", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "y").write_text("PMC999", encoding="utf-8")
    (tmp_path / "b.json").write_text('{"rationale_pmid": "11112222;33334444", "n": 1234567890}', encoding="utf-8")  # 假数字
    ids = {"c1": ("PMC123", None), "c2": ("PMC456", None), "c3": ("PMC789", None), "c4": ("PMC999", None),
           "c5": ("PMC000", "33334444"), "c6": ("PMC001", "4567890"), "c7": ("PMC002", 1111222)}
    hits = sc.repo_leaks(ids, str(tmp_path))
    assert set(hits) == {"c1", "c2", "c3", "c5"}  # c6 只是长数字的一段，c7 少一位，都不算
    assert hits["c3"] == [os.path.join(str(tmp_path), "CASE_PMC789.json")]
    assert hits["c5"] == [os.path.join(str(tmp_path), "b.json")]


def _manifest():
    with open(os.path.join(CORPUS, "sealed_manifest.json"), encoding="utf-8") as fh:
        return json.load(fh)


def test_sealed_manifest_shape_and_no_holdout_pmcid(sc):
    man = _manifest()
    assert set(man) == {"round", "split_rule", "practice", "holdout_counts", "holdout", "holdout_manifest_sha256",
                        "file_sha256_rule", "anon_id_rule", "sealed_at"}
    assert man["split_rule"] == sc.SPLIT_RULE
    practice_ids = {p["case_id"] for p in man["practice"]}
    allowed = {re.search(r"PMC\d+", cid).group(0) for cid in practice_ids}
    with open(os.path.join(CORPUS, "sealed_manifest.json"), encoding="utf-8") as fh:
        text = fh.read()
    assert set(re.findall(r"PMC\d+", text)) <= allowed
    for h in man["holdout"]:
        assert set(h) == {"anon_id", "file_sha256"} and re.fullmatch(r"[0-9a-f]{12}", h["anon_id"])


def test_practice_dir_matches_manifest(sc):
    man = _manifest()
    pdir = os.path.join(CORPUS, "practice")
    on_disk = sorted(n[:-5] for n in os.listdir(pdir) if n.endswith(".json"))
    assert on_disk == sorted(p["case_id"] for p in man["practice"])
    for p in man["practice"]:
        assert sc.file_sha256(os.path.join(pdir, p["case_id"] + ".json")) == p["sha256"]
