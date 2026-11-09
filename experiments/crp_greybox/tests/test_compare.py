"""greybox/compare.py 的自检（不是考题）：合成三份逐例 JSON → 成对差与判定；--exclude-overlap 用假的
split_check 判定剔例；规则原文与 TASK_CEO 文件逐字对得上。考题子进程用假的 run_unit_tests 代替（真跑的那条在 HANDBACK 记了）。
"""
import json
import os
from types import SimpleNamespace

import numpy as np
import pytest

from greybox import compare, metrics

IDS = [f"CRP_BACTERIAL_PNEUMONIA_PMC{900000 + i}" for i in range(12)]  # 假 id，不对应任何真实病例


def _write(tmp_path, name, errs, variant=None, split="holdout", ids=IDS):
    j = {"split": split, "n_cases": len(ids), "main_metric": float(np.mean(errs)), "ci95": [0.0, 0.0],
         "results": [{"case_id": c, "diagnosis_key": "bacterial_pneumonia", "times_h": [], "observed_mg_l": [],
                      "predicted_mg_l": [], "z1": None, "z2": None, "abs_log_error": float(e)} for c, e in zip(ids, errs)]}
    if variant is not None:
        j["variant"] = variant
    p = tmp_path / name
    p.write_text(json.dumps(j), encoding="utf-8")
    return str(p)


@pytest.fixture
def fake_tests(monkeypatch):
    state = {"exit_code": 0}
    monkeypatch.setattr(compare.loop, "run_unit_tests",
                        lambda boxes: {"exit_code": state["exit_code"], "stdout": "", "stderr": "", "soft": []})
    return state


def _arms(tmp_path, a, b, c):
    return (_write(tmp_path, "A.json", a), _write(tmp_path, "B.json", b),
            _write(tmp_path, "C.json", c, variant="weighted_median"))


def _run(tmp_path, a, b, c, **kw):
    pa, pb, pc = _arms(tmp_path, a, b, c)
    return compare.compare(pa, pb, pc, str(tmp_path / "boxes"), kw.get("exclude", False), kw.get("cases_dir"))


rng = np.random.default_rng(7)
BASE = rng.uniform(0.8, 1.6, len(IDS))


def test_rule_text_matches_ceo_task_file():
    compare.check_rule_text(compare.CEO_TASK)


def test_paired_diffs_use_metrics_with_fixed_seed(tmp_path, fake_tests):
    a, b, c = BASE - 0.5, BASE - 0.45, BASE
    out = _run(tmp_path, a, b, c)
    for (x, y), (ex, ey) in {("A", "B"): (a, b), ("A", "C"): (a, c), ("B", "C"): (b, c)}.items():
        m, lo, hi = metrics.paired_bootstrap_diff(ex, ey, 2000, 20261109)
        got = out["main"]["paired"][f"{x}-{y}"]
        assert got["mean"] == pytest.approx(m) and got["ci95"] == pytest.approx([lo, hi])
    assert out["main"]["arms"]["A"]["mean"] == pytest.approx(a.mean())
    assert out["bootstrap"] == {"n_boot": 2000, "seed": 20261109, "ci_level": 0.95}


def test_verdict_pass(tmp_path, fake_tests):
    out = _run(tmp_path, BASE - 0.5, BASE - 0.45, BASE)
    assert out["main"]["verdict"]["label"] == "PASS"
    assert [r["line"] for r in out["main"]["verdict"]["rules"]] == [136, 132]


def test_verdict_fail_when_hard_tests_fail(tmp_path, fake_tests):
    fake_tests["exit_code"] = 1
    out = _run(tmp_path, BASE - 0.5, BASE - 0.45, BASE)
    assert out["main"]["verdict"]["label"] == "FAIL" and out["main"]["verdict"]["rules"][0]["line"] == 138


def test_verdict_fail_when_a_worse_than_c(tmp_path, fake_tests):
    out = _run(tmp_path, BASE + 0.5, BASE + 0.5, BASE)
    assert out["main"]["verdict"]["label"] == "FAIL"
    assert [r["line"] for r in out["main"]["verdict"]["rules"]] == [138, 132]


def test_verdict_unsupported_when_a_minus_c_crosses_zero(tmp_path, fake_tests):
    noise = np.where(np.arange(len(IDS)) % 2 == 0, 0.3, -0.3)
    out = _run(tmp_path, BASE + noise, BASE, BASE)
    lo, hi = out["main"]["paired"]["A-C"]["ci95"]
    assert lo < 0 < hi
    assert out["main"]["verdict"]["label"] == "HONEST_UNSUPPORTED" and not out["main"]["verdict"]["rule_gap"]


def test_verdict_rule_gap_when_a_beats_c_but_loses_to_b(tmp_path, fake_tests):
    out = _run(tmp_path, BASE - 0.3, BASE - 0.6, BASE)
    vd = out["main"]["verdict"]
    assert vd["label"] == "HONEST_UNSUPPORTED" and vd["rule_gap"]
    assert [r["line"] for r in vd["rules"]] == [136, 137, 138]


def test_pairs_by_case_id_not_by_order(tmp_path, fake_tests):
    a, c = BASE - 0.5, BASE
    pa = _write(tmp_path, "A.json", a)
    pb = _write(tmp_path, "B.json", a[::-1], ids=IDS[::-1])  # 同样的逐例误差，倒序写
    pc = _write(tmp_path, "C.json", c, variant="weighted_median")
    out = compare.compare(pa, pb, pc, str(tmp_path / "boxes"), False, None)
    assert out["main"]["paired"]["A-B"]["mean"] == pytest.approx(0.0)


def test_mismatched_case_sets_and_wrong_c_variant_raise(tmp_path, fake_tests):
    pa = _write(tmp_path, "A.json", BASE)
    pb = _write(tmp_path, "B.json", BASE[:-1], ids=IDS[:-1])
    pc = _write(tmp_path, "C.json", BASE, variant="weighted_median")
    with pytest.raises(compare.CompareError):
        compare.compare(pa, pb, pc, str(tmp_path / "boxes"), False, None)
    pb = _write(tmp_path, "B.json", BASE)
    pc = _write(tmp_path, "C.json", BASE, variant="midpoint")
    with pytest.raises(compare.CompareError):
        compare.compare(pa, pb, pc, str(tmp_path / "boxes"), False, None)
    pc = _write(tmp_path, "C.json", BASE, variant="weighted_median", split="practice")
    with pytest.raises(compare.CompareError):
        compare.compare(pa, pb, pc, str(tmp_path / "boxes"), False, None)


def test_main_metric_must_match_per_case_errors(tmp_path, fake_tests):
    pa, pb, pc = _arms(tmp_path, BASE, BASE, BASE)
    j = json.loads(open(pa, encoding="utf-8").read())
    j["main_metric"] += 0.01
    open(pa, "w", encoding="utf-8").write(json.dumps(j))
    with pytest.raises(compare.CompareError):
        compare.compare(pa, pb, pc, str(tmp_path / "boxes"), False, None)


def test_exclude_overlap_needs_cases_dir(tmp_path, fake_tests):
    pa, pb, pc = _arms(tmp_path, BASE, BASE, BASE)
    with pytest.raises(compare.CompareError):
        compare.compare(pa, pb, pc, str(tmp_path / "boxes"), True, None)


def test_exclude_overlap_drops_the_flagged_cases_with_fake_judgement(tmp_path, fake_tests, monkeypatch):
    a, b, c = BASE - 0.5, BASE - 0.45, BASE
    pa, pb, pc = _arms(tmp_path, a, b, c)
    cases = [SimpleNamespace(case_id=cid, source_pmcid="PMC" + cid.rsplit("PMC", 1)[1], source_pmid=None) for cid in IDS]
    monkeypatch.setattr(compare.fixture, "load_cases", lambda d: cases)
    elsewhere = os.path.join(compare.split_check.REPO_ROOT, "cases", "x.json")
    own_output = os.path.join(compare.RESULTS_ROOT, "holdout_20261110", "A.json")
    seen = {}

    def fake_leaks(ids, root):
        seen["ids"], seen["root"] = ids, root
        return {IDS[0]: [elsewhere], IDS[3]: [elsewhere, own_output],  # 这两例别处能查到
                IDS[5]: [own_output], IDS[7]: [pa]}  # 只在本次评估自己的输出里：不算

    monkeypatch.setattr(compare.split_check, "repo_leaks", fake_leaks)
    out = compare.compare(pa, pb, pc, str(tmp_path / "boxes"), True, "unused-because-load_cases-is-faked")
    side = out["exclude_overlap"]
    assert seen["root"] == compare.split_check.REPO_ROOT and set(seen["ids"]) == set(IDS)
    assert side["n_excluded"] == 2 and side["n_cases"] == len(IDS) - 2
    keep = [i for i, cid in enumerate(sorted(IDS)) if cid not in (IDS[0], IDS[3])]
    order = np.argsort(IDS)
    m, lo, hi = metrics.paired_bootstrap_diff(a[order][keep], c[order][keep], 2000, 20261109)
    assert side["paired"]["A-C"]["mean"] == pytest.approx(m) and side["paired"]["A-C"]["ci95"] == pytest.approx([lo, hi])
    assert out["main"]["n_cases"] == len(IDS)  # 主结论仍是全部病例
    text = json.dumps(side) + out["table_md"]
    assert IDS[0] not in text and IDS[3] not in text and "PMC900000" not in text  # 只报计数


def test_a_boxes_guard(tmp_path, fake_tests):  # 用例名里不带守卫标记词，免得 tmp_path 本身就命中
    pa, pb, pc = _arms(tmp_path, BASE, BASE, BASE)
    with pytest.raises(compare.CompareError):
        compare.compare(pa, pb, pc, str(tmp_path / "vesmed_crp_sealed" / "boxes"), False, None)
