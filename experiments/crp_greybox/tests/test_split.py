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


def test_repo_leaks_jstage_matches_the_id_form_not_bare_doi_digits(sc, tmp_path):
    """J-STAGE 例只按 SCHEMA_ADDENDUM 第 2 节的编号形 JSTAGE<DOI 数字> 匹配；DOI 的数字串单独出现不算（DOI 原文另由
    repo_doi_leaks 按字符串找）。"""
    cid = "CRP_BACTERIAL_PNEUMONIA_JSTAGE1012345678"
    (tmp_path / "doi.md").write_text("doi 10.12345/fmt.67.8; digits 1012345678 alone; JSTAGE10123456789 is longer",
                                     encoding="utf-8")
    assert sc.repo_leaks({cid: (None, None)}, str(tmp_path)) == {}
    (tmp_path / "list.md").write_text(f"候选: {cid}", encoding="utf-8")
    (tmp_path / "x_jstage1012345678.txt").write_text("", encoding="utf-8")
    hits = sc.repo_leaks({cid: (None, None)}, str(tmp_path))
    assert hits == {cid: [os.path.join(str(tmp_path), "list.md"), os.path.join(str(tmp_path), "x_jstage1012345678.txt")]}


def _manifest():
    with open(os.path.join(CORPUS, "sealed_manifest.json"), encoding="utf-8") as fh:
        return json.load(fh)


def test_sealed_manifest_shape_and_no_holdout_pmcid(sc):
    man = _manifest()
    v1_keys = {"round", "split_rule", "practice", "holdout_counts", "holdout", "holdout_manifest_sha256",
               "file_sha256_rule", "anon_id_rule", "sealed_at"}
    v2_keys = {"manifest_version", "v2_change", "holdout_manifest_v1_sha256"}
    later = {"r2", "r1r2", "known_overlap_r1", "known_overlap_r2"}  # 封存 r2 及其收口追加的段
    assert v1_keys | v2_keys <= set(man) <= v1_keys | v2_keys | later
    assert man["manifest_version"] == 2
    assert man["split_rule"] == sc.SPLIT_RULE
    practice_ids = {p["case_id"] for p in man["practice"] + man.get("r2", {}).get("practice", [])}
    allowed = {re.search(r"(PMC|JSTAGE)\d+", cid).group(0) for cid in practice_ids}
    with open(os.path.join(CORPUS, "sealed_manifest.json"), encoding="utf-8") as fh:
        text = fh.read()
    assert set(m.group(0) for m in re.finditer(r"(PMC|JSTAGE)\d+", text)) <= allowed
    assert "10." not in text.replace("0.6", "")  # 没有 DOI
    for h in man["holdout"]:
        assert set(h) == {"anon_id", "file_sha256", "file_sha256_v1"} and re.fullmatch(r"[0-9a-f]{12}", h["anon_id"])


def test_practice_dir_matches_manifest(sc):
    """练习集冻结在 r1 的 26 例（三臂评估前不许变）；r2 的练习例单放 corpus/practice_r2/，从下一轮写手起用。"""
    man = _manifest()
    for dirname, entries in (("practice", man["practice"]), ("practice_r2", man["r2"]["practice"])):
        pdir = os.path.join(CORPUS, dirname)
        on_disk = sorted(n for n in os.listdir(pdir))
        assert on_disk == sorted(p["case_id"] + ".json" for p in entries)
        for p in entries:
            assert sc.file_sha256(os.path.join(pdir, p["case_id"] + ".json")) == p["sha256"]
    assert len(os.listdir(os.path.join(CORPUS, "practice"))) == 26
    assert sc.PRACTICE_R2_DIR == os.path.join(CORPUS, "practice_r2") and sc.PRACTICE_DIR == os.path.join(CORPUS, "practice")


def test_seal_r2_writes_practice_to_practice_r2():
    """seal_r2.py 不重跑，但代码与产物一致：练习例的目标目录是 practice_r2。"""
    with open(os.path.join(CORPUS, "seal_r2.py"), encoding="utf-8") as fh:
        src = fh.read()
    assert "S.PRACTICE_R2_DIR" in src and "S.PRACTICE_DIR" not in src


def test_r1_practice_files_gained_only_the_admission_fields(sc):
    """封存 r2：r1 练习例并入入院时严重度；v1 哈希 = 去掉这两行后的文件，分配不变。"""
    from greybox import fixture
    man = _manifest()
    pdir = os.path.join(CORPUS, "practice")
    assert len(man["practice"]) == 26
    for p in man["practice"]:
        path = os.path.join(pdir, p["case_id"] + ".json")
        assert sc.file_sha256_without_admission(path) == p["sha256_v1"] != p["sha256"]
        c = fixture.load_case(path)
        assert c.severity_at_admission is not None and c.severity_at_admission_evidence


def _merge_mod():
    spec = importlib.util.spec_from_file_location("merge_admission_r1", os.path.join(CORPUS, "merge_admission_r1.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_insert_admission_adds_two_lines_only(sc, nl, tmp_path):
    m = _merge_mod()
    text = nl.join(['{', '  "severity": {', '    "score": 0.5', '  },', '  "crp_series": [', '    1', '  ],',
                    '  "notes": "x"', '}', ''])
    out = m.insert_admission(text, 0.35, "I1: 入院 format test")
    d = json.loads(out)
    assert d["severity_at_admission"] == 0.35 and d["severity_at_admission_evidence"] == "I1: 入院 format test"
    assert out.count(nl) == text.count(nl) + 2 and ("\r\n" in out) == (nl == "\r\n")
    p = tmp_path / "x.json"
    p.write_text(out, encoding="utf-8", newline="")
    q = tmp_path / "y.json"
    q.write_text(text, encoding="utf-8", newline="")
    assert sc.file_sha256_without_admission(str(p)) == sc.file_sha256(str(q))
    with pytest.raises(ValueError):
        m.insert_admission(out, 0.35, "again")


def test_assign_jstage_key_and_nobox(sc):
    items = [("CRP_BACTERIAL_PNEUMONIA_JSTAGE101", "CRP_BACTERIAL_PNEUMONIA_JSTAGE101", "bacterial_pneumonia"),
             ("CRP_BACTERIAL_PNEUMONIA_PMC9000001", "PMC9000001", "bacterial_pneumonia"),
             ("CRP_BACTERIAL_PNEUMONIA_PMC9000002", "PMC9000002", "bacterial_pneumonia"),
             ("CRP_OTHER_BACTERIAL_INFECTION_PMC9000003", "PMC9000003", "other_bacterial_infection")]
    out = sc.assign(items)
    ranked = sorted(items[:3], key=lambda it: hashlib.sha256(it[1].encode("utf-8")).hexdigest())
    assert [out[it[0]] for it in ranked] == ["practice", "holdout", "holdout"]
    assert out["CRP_OTHER_BACTERIAL_INFECTION_PMC9000003"] == "holdout_nobox"


def test_nobox_is_exactly_the_keys_without_a_composition(sc):
    from greybox import combine, fixture
    assert set(sc.STRATIFIED + sc.HOLDOUT_ONLY + sc.NOBOX) == set(fixture.DIAGNOSIS_KEYS)
    assert set(sc.STRATIFIED + sc.HOLDOUT_ONLY) == set(combine.COMPOSITIONS)
    assert sc.NOBOX == ("other_bacterial_infection",)


def test_r2_section_shape_and_counts(sc):
    man = _manifest()
    r2 = man["r2"]
    assert set(r2) == {"round", "sealed_at", "split_rule", "file_sha256_rule", "anon_id_rule", "salt_note", "practice",
                       "practice_location", "practice_note", "holdout_counts", "holdout", "nobox_counts", "nobox",
                       "holdout_manifest_sha256"}
    assert r2["split_rule"] == sc.SPLIT_RULE_R2 and r2["round"] == 2
    assert r2["practice_location"] == "corpus/practice_r2/" and r2["practice_note"] == sc.PRACTICE_R2_NOTE
    for h in r2["holdout"] + r2["nobox"]:
        assert set(h) == {"anon_id", "file_sha256"} and re.fullmatch(r"[0-9a-f]{12}", h["anon_id"])
    assert set(r2["nobox_counts"]) <= set(sc.NOBOX) and not set(r2["holdout_counts"]) & set(sc.NOBOX)
    n = lambda counts: sum(d["n"] for d in counts.values())  # noqa: E731
    assert len(r2["practice"]) + n(r2["holdout_counts"]) + n(r2["nobox_counts"]) == 15
    assert man["r1r2"]["n_holdout"] == n(man["holdout_counts"]) + n(r2["holdout_counts"])
    # SLE 两类在 r2 也一例不进练习
    assert not any(p["case_id"].startswith("CRP_SLE_") for p in r2["practice"])


def test_seal_r2_refuses_to_overwrite(tmp_path):
    spec = importlib.util.spec_from_file_location("seal_r2", os.path.join(CORPUS, "seal_r2.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with pytest.raises(FileExistsError):
        mod.seal(str(tmp_path), str(tmp_path), str(tmp_path), str(tmp_path / "u"))


def test_known_overlap_r1_recorded_per_ruling(sc):
    """工头 20:4x 裁 (a)+(c)：r1 保留集里在仓库别处能查到的 6 例登记为已知重叠（只登记匿名 id）。"""
    man = _manifest()
    k = man["known_overlap_r1"]
    assert k["ruling"] == sc.OVERLAP_RULING and len(k["anon_ids"]) == k["n"] == 6
    assert set(k["anon_ids"]) <= {h["anon_id"] for h in man["holdout"]}


def test_known_overlap_r2_recorded_per_ruling(sc):
    """工头 11-10 01:4x 裁：r2 保留集新发现的 1 例重叠照 r1 的 (a)+(c)，登记为 known_overlap_r2（形同 r1，只登记匿名 id）。"""
    man = _manifest()
    k = man["known_overlap_r2"]
    assert set(k) == set(man["known_overlap_r1"]) | {"note"}
    assert k["ruling"] == sc.OVERLAP_RULING_R2 and len(k["anon_ids"]) == k["n"] == 1
    assert set(k["anon_ids"]) <= {h["anon_id"] for h in man["r2"]["holdout"]}


def test_overlap_status_exit_codes(sc, tmp_path):
    from types import SimpleNamespace as NS
    (tmp_path / "old.md").write_text("PMC111 and PMC222", encoding="utf-8")
    salt = "s"
    c1 = NS(case_id="CRP_X_PMC111", source_pmcid="PMC111", source_pmid=None, source_doi=None, split_key="PMC111")
    c2 = NS(case_id="CRP_X_PMC222", source_pmcid="PMC222", source_pmid=None, source_doi=None, split_key="PMC222")
    c3 = NS(case_id="CRP_X_JSTAGE1012345", source_pmcid=None, source_pmid=None, source_doi="10.12/ab.345",
            split_key="CRP_X_JSTAGE1012345")
    known = {"r1": {sc.anon_id(salt, "PMC111"), sc.anon_id(salt, "PMC222")}, "r2": set()}
    code, lines = sc.overlap_status([c1, c2], salt, root=str(tmp_path), known=known)
    assert code == 0 and "已裁 (a)+(c)，已知重叠 r1 2 例" in lines[0]
    code, lines = sc.overlap_status([c1, c2], salt, root=str(tmp_path), known={"r1": {sc.anon_id(salt, "PMC111")}, "r2": set()})
    assert code == 2 and "1 holdout cases" in lines[-1]
    assert not any(x in ln for ln in lines for x in ("111", "222", "CRP_X"))  # 只打计数，不打例名
    (tmp_path / "new.md").write_text("doi 10.12/AB.345", encoding="utf-8")
    code, lines = sc.overlap_status([c1, c2], salt, [c3], root=str(tmp_path), known=known)
    assert code == 2 and "(0 r1, 1 r2)" in lines[-1]
    # r2 的已知重叠只认 r2 保留集的例：登记进 r2 后退出码 0，计数分轮打
    known_r2 = {"r1": known["r1"], "r2": {sc.anon_id(salt, c3.split_key)}}
    code, lines = sc.overlap_status([c1, c2], salt, [c3], root=str(tmp_path), known=known_r2)
    assert code == 0 and "已裁 (a)+(c)，已知重叠 r1 2 例 + r2 1 例" in lines[0]
    assert not any(x in ln for ln in lines for x in ("111", "222", "345", "CRP_X"))
    # 同一匿名 id 登记在 r2，不能替 r1 的例开脱
    code, _ = sc.overlap_status([c1, c2], salt, root=str(tmp_path),
                                known={"r1": {sc.anon_id(salt, "PMC111")}, "r2": {sc.anon_id(salt, "PMC222")}})
    assert code == 2
