"""骨架自检（不是考题；考题在 test_units.py，已冻结）。

用 tests/toy_boxes/ 里的玩具盒子跑机器本身：它们的数是随手定的占位，不是模型、不来自文献。
用 make_case() 造的 fixture 只是格式测试用的字典，不是病例，不进任何评价。
"""
import copy
import hashlib
import json
import math
import os

import numpy as np
import pytest

from greybox import bathtub, boxes, combine, constraints, fixture, forward, limits, metrics, monotone, patient_knobs
from greybox.errors import BoxFormatError, FixtureError, HardConstraintViolation

HERE = os.path.dirname(os.path.abspath(__file__))
TOY = os.path.join(HERE, "toy_boxes")


@pytest.fixture(scope="module")
def toy():
    return boxes.load_box_set(TOY)


def _raw(name):
    with open(os.path.join(TOY, name), encoding="utf-8") as fh:
        return json.load(fh)


# ------------------------------------------------------------------ 清除锁死


def test_k_is_locked_to_frozen_half_life():
    import test_units

    assert bathtub.HALF_LIFE_H == test_units.U1_HALF_LIFE_H
    assert bathtub.K_PER_H == pytest.approx(math.log(2.0) / test_units.U1_HALF_LIFE_H, rel=1e-15)
    assert bathtub.BASAL_PRODUCTION_MG_L_PER_H / bathtub.K_PER_H < test_units.U2_HEALTHY_MAX_MG_L


def test_u8_limit_matches_frozen_value():
    import test_units

    assert limits.U8_MAX_RESIDUAL_FRACTION == test_units.U8_MAX_RESIDUAL_FRACTION


def test_frozen_manifest_hashes_match():
    with open(os.path.join(HERE, "FROZEN_MANIFEST.json"), encoding="utf-8") as fh:
        man = json.load(fh)
    for rel, digest in man["sha256_lf_normalized"].items():
        with open(os.path.join(HERE, rel), "rb") as fh:
            data = fh.read().replace(b"\r\n", b"\n")  # git 在 Windows 上可能把换行改成 CRLF
        assert hashlib.sha256(data).hexdigest() == digest, f"{rel} changed after freezing"


def test_bathtub_exact_decay_and_steady_state():
    t = np.arange(0.0, 200.0, 0.25)
    c = bathtub.simulate(t, np.zeros_like(t), 100.0)
    assert np.interp(bathtub.HALF_LIFE_H, t, c) == pytest.approx(50.0, rel=1e-3)
    p = np.full_like(t, 2.0)
    c = bathtub.simulate(t, p, bathtub.steady_state(2.0))
    assert np.allclose(c, 2.0 / bathtub.K_PER_H)
    # 步长不影响精确解：粗步长与细步长同一时刻结果一样（产量恒定时）
    tc = np.arange(0.0, 200.0, 10.0)
    cc = bathtub.simulate(tc, np.full_like(tc, 3.0), 0.0)
    cf = bathtub.simulate(t, np.full_like(t, 3.0), 0.0)
    assert cc[-1] == pytest.approx(np.interp(tc[-1], t, cf), rel=1e-9)


def test_bathtub_rejects_bad_input():
    from greybox.errors import BathtubInputError

    t = np.arange(0.0, 10.0, 1.0)
    with pytest.raises(BathtubInputError):
        bathtub.simulate(t, -np.ones_like(t), 1.0)
    with pytest.raises(BathtubInputError):
        bathtub.simulate(t[::-1], np.ones_like(t), 1.0)


# ------------------------------------------------------------------ 单调插值


def test_pchip_matches_scipy():
    interp = pytest.importorskip("scipy.interpolate")
    xk = np.array([0, 6, 12, 24, 36, 48, 72, 96, 120, 168, 240], dtype=float)
    yk = np.array([0.0, 0.2, 0.6, 0.9, 0.9, 0.7, 0.4, 0.2, 0.1, 0.02, 0.0])
    x = np.linspace(0, 240, 2001)
    assert np.allclose(monotone.pchip(xk, yk, x), interp.PchipInterpolator(xk, yk)(x), atol=1e-12)


def test_pchip_never_overshoots_between_points():
    rng = np.random.default_rng(0)
    xk = np.array([0, 6, 12, 24, 36, 48, 72, 96, 120, 168, 240], dtype=float)
    for _ in range(200):
        yk = rng.uniform(0, 1, len(xk))
        for i in range(len(xk) - 1):
            x = np.linspace(xk[i], xk[i + 1], 50)
            y = monotone.pchip(xk, yk, x)
            lo, hi = min(yk[i], yk[i + 1]), max(yk[i], yk[i + 1])
            assert y.min() >= lo - 1e-12 and y.max() <= hi + 1e-12
            d = np.diff(y)
            assert np.all(d >= -1e-12) or np.all(d <= 1e-12)


# ------------------------------------------------------------------ 盒子加载


def test_toy_set_loads_and_passes_scan(toy):
    assert set(toy.diseases) == set(boxes.DISEASE_BOX_KEYS)
    out = constraints.check_box_set(toy)
    assert out["liver"]["max_block_residual_fraction"] <= limits.U8_MAX_RESIDUAL_FRACTION


def test_disease_box_rejects_missing_extra_and_out_of_range():
    raw = _raw("disease_bacterial_pneumonia.json")
    r = copy.deepcopy(raw)
    del r["params"]["push_h36"]
    with pytest.raises(BoxFormatError):
        boxes.disease_box_from_json(r, "t")
    r = copy.deepcopy(raw)
    r["params"]["push_h500"] = 0.1
    with pytest.raises(BoxFormatError):
        boxes.disease_box_from_json(r, "t")
    r = copy.deepcopy(raw)
    r["params"]["brake_h12"] = 1.2
    with pytest.raises(BoxFormatError):
        boxes.disease_box_from_json(r, "t")
    r = copy.deepcopy(raw)
    r["description"] = ""
    with pytest.raises(BoxFormatError):
        boxes.disease_box_from_json(r, "t")


def test_liver_box_rejects_block_residual_above_u8():
    raw = _raw("liver.json")
    raw["params"]["block_residual_at_full"] = limits.U8_MAX_RESIDUAL_FRACTION + 0.01
    with pytest.raises(BoxFormatError):
        boxes.liver_box_from_json(raw, "t")


def test_liver_box_rejects_too_many_control_points_and_decreasing_curve():
    raw = _raw("liver.json")
    r = copy.deepcopy(raw)
    r["params"]["push_to_production"] = [{"push": i * 0.1, "production_mg_per_L_per_h": i * 0.1} for i in range(21)]
    with pytest.raises(BoxFormatError):
        boxes.liver_box_from_json(r, "t")
    r = copy.deepcopy(raw)
    r["params"]["push_to_production"][2]["production_mg_per_L_per_h"] = 0.5
    with pytest.raises(BoxFormatError):
        boxes.liver_box_from_json(r, "t")


def _nn_layers(rng, sizes):
    return [{"W": rng.normal(0, 0.5, (o, i)).tolist(), "b": rng.normal(0, 0.1, o).tolist()} for i, o in zip(sizes[:-1], sizes[1:])]


def test_nn_forms_load_and_respect_size_limits():
    rng = np.random.default_rng(1)
    desc = "Test network used only to exercise the loader and size limits of the nn form."
    d = {"box": "disease", "form": "nn", "disease_key": "influenza_covid19", "description": desc,
         "activation": "tanh", "t_h_divisor": 240.0, "layers": _nn_layers(rng, [2, 16, 16, 2])}
    box = boxes.disease_box_from_json(d, "t")
    push, brake = box.signals(np.array([-5.0, 0.0, 48.0]), 0.5)
    assert push[0] == 0.0 and brake[0] == 0.0 and 0 < push[2] < 1
    constraints.check_disease_box(box)
    d3 = dict(d, layers=_nn_layers(rng, [2, 8, 8, 8, 2]))
    with pytest.raises(BoxFormatError):
        boxes.disease_box_from_json(d3, "t")
    dw = dict(d, layers=_nn_layers(rng, [2, 33, 2]))
    with pytest.raises(BoxFormatError):
        boxes.disease_box_from_json(dw, "t")
    liver = {"box": "liver", "form": "nn", "description": desc, "n_patient_knobs": 1, "activation": "relu",
             "z_basal_log_sd": 0.0, "layers": _nn_layers(rng, [5, 8, 1])}
    lb = boxes.liver_box_from_json(liver, "t")
    assert np.all(lb.production(np.linspace(0, 2, 5), 0.0, 0.0, 1.0) >= 0)


# ------------------------------------------------------------------ 硬约束检查能抓违规


class _BadLiver(boxes.LiverBox):
    form = "control_points"
    description = "test"
    n_patient_knobs = 1
    z_basal_log_sd = 0.0
    source_path = "bad-liver"

    def __init__(self, kind):
        self.kind = kind

    def production(self, push, brake, block, liver, z1=0.0, z2=0.0):
        push, brake, block, liver = np.broadcast_arrays(*(np.asarray(a, dtype=float) for a in (push, brake, block, liver)))
        base = 0.04 + 5.0 * push
        if self.kind == "negative":
            return base - 1.0
        if self.kind == "push_down":
            return 0.04 + 5.0 * np.sin(3 * push) ** 2
        if self.kind == "brake_up":
            return base * (1 + 0.5 * brake)
        if self.kind == "liver_down":
            return base * (1.5 - 0.5 * liver)
        if self.kind == "block_leaky":
            return 0.04 + 5.0 * push * (1 - 0.5 * block)
        raise ValueError(self.kind)


@pytest.mark.parametrize("kind", ["negative", "push_down", "brake_up", "liver_down", "block_leaky"])
def test_hard_constraint_scan_catches_violation(kind):
    with pytest.raises(HardConstraintViolation):
        constraints.check_liver_box(_BadLiver(kind))


def test_disease_scan_catches_signal_out_of_range():
    class Bad(boxes.DiseaseBox):
        key, form, description, source_path = "bacterial_pneumonia", "nn", "test", "bad-disease"

        def signals(self, t_h, severity):
            t = np.asarray(t_h, dtype=float)
            return np.where(t < 0, 0.0, 1.0 + severity), np.zeros_like(t)

    with pytest.raises(HardConstraintViolation):
        constraints.check_disease_box(Bad())


# ------------------------------------------------------------------ 多病相加


def test_multi_disease_push_and_brake_add(toy):
    t = np.arange(0.0, 300.0, 1.0)
    s = 0.5
    p_sle, b_sle = toy.disease("sle_active_no_infection").signals(t + combine.SLE_BACKGROUND_OFFSET_H, s)
    p_bac, b_bac = toy.disease("bacterial_pneumonia").signals(t, s)
    push, brake = combine.signals_for_diagnosis("sle_with_bacterial_infection", toy, t, s)
    assert np.allclose(push, p_sle + p_bac)
    assert np.allclose(brake, np.minimum(b_sle + b_bac, 1.0))
    p2, b2 = combine.combine_signals([(np.array([0.7]), np.array([0.8])), (np.array([0.6]), np.array([0.5]))])
    assert p2[0] == pytest.approx(1.3) and b2[0] == 1.0


# ------------------------------------------------------------------ z 推断


def test_z_inference_recovers_knob_from_two_points(toy):
    sc = forward.Scenario("bacterial_pneumonia", 0.5)
    t = np.array([24.0, 48.0])
    for z_true in (-1.5, 0.0, 1.5):
        obs = forward.predict(toy, sc, t, z1=z_true, z2=0.0)
        fit = patient_knobs.infer_z(toy, sc, t, obs)
        # 先验把估计往 0 拉一点，所以只要求方向对、离真值不远
        assert abs(fit.z1 - z_true) < 0.6
        assert fit.grid_log_posterior.shape == (len(patient_knobs.Z_GRID), len(patient_knobs.Z_GRID))


def test_forward_block_and_liver_lower_crp(toy):
    t = np.array([48.0])
    base = forward.predict(toy, forward.Scenario("bacterial_pneumonia", 0.8), t)
    blocked = forward.predict(toy, forward.Scenario("bacterial_pneumonia", 0.8, block_constant=1.0), t)
    weak_liver = forward.predict(toy, forward.Scenario("bacterial_pneumonia", 0.8, liver_capacity=0.0), t)
    assert blocked[0] < 0.2 * base[0] and weak_liver[0] < base[0]


# ------------------------------------------------------------------ fixture 加载


def make_case():
    """格式测试用的字典，不是病例。"""
    return {
        "case_id": "CRP_BACTERIAL_PNEUMONIA_PMC1234567",
        "source_pmcid": "PMC1234567",
        "source_pmid": None,
        "source_url": "https://example.invalid/format-test",
        "license": "format test",
        "diagnosis": {"key": "bacterial_pneumonia", "name_ja": "細菌性肺炎", "name_en": "bacterial pneumonia", "source_text": "format test"},
        "modifiers": {
            "tocilizumab": {"on": "not_mentioned", "last_dose_hours_before_onset": None, "source_text": ""},
            "liver": {"grade": "none", "source_text": "format test"},
        },
        "onset": {"hour_zero_definition": "format test", "precision_hours": 24, "source_text": "format test"},
        "severity": {"score": 0.5, "rubric_version": "format-test", "evidence": "format test"},
        "crp_series": [
            {"hours_since_onset": h, "hours_precision": 24, "raw_value": v, "raw_unit": "mg/dL", "mg_per_L": v * 10,
             "location": "format test", "figure_read": False}
            for h, v in ((24, 5.0), (48, 12.0), (72, 9.0), (120, 3.0))
        ],
        "treatments": [],
        "quality_warnings": [],
        "notes": "",
    }


def _write(tmp_path, d, name=None):
    p = tmp_path / (name or (d["case_id"] + ".json"))
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return str(p)


def test_fixture_loads_valid(tmp_path):
    c = fixture.load_case(_write(tmp_path, make_case()))
    assert c.values_mg_l() == [50.0, 120.0, 90.0, 30.0] and c.severity == 0.5


@pytest.mark.parametrize("path", [
    ("severity",), ("severity", "score"), ("modifiers", "liver", "grade"), ("modifiers", "tocilizumab", "on"),
    ("onset", "precision_hours"), ("crp_series", 0, "mg_per_L"), ("crp_series", 2, "figure_read"), ("treatments",),
    ("notes",), ("license",),
])
def test_fixture_rejects_missing_field(tmp_path, path):
    d = make_case()
    node = d
    for k in path[:-1]:
        node = node[k]
    del node[path[-1]]
    with pytest.raises(FixtureError):
        fixture.load_case(_write(tmp_path, d))


@pytest.mark.parametrize("mutate", [
    lambda d: d["crp_series"].pop(),  # 只剩 3 个点
    lambda d: d["crp_series"].reverse(),  # 没按时间排
    lambda d: d["crp_series"][0].__setitem__("mg_per_L", 5.0),  # 换算错
    lambda d: d["severity"].__setitem__("score", 1.2),
    lambda d: d["diagnosis"].__setitem__("key", "sepsis"),
    lambda d: d.__setitem__("case_id", "CRP_BACTERIAL_PNEUMONIA_PMC999"),
    lambda d: d["modifiers"]["tocilizumab"].__setitem__("last_dose_hours_before_onset", 10),
])
def test_fixture_rejects_bad_values(tmp_path, mutate):
    d = make_case()
    mutate(d)
    with pytest.raises(FixtureError):
        fixture.load_case(_write(tmp_path, d, "CRP_BACTERIAL_PNEUMONIA_PMC1234567.json"))


def _tr(kind, start, name_en="format test drug"):
    return {"name_ja": "形式テスト", "name_en": name_en, "kind": kind, "start_hours_since_onset": start, "stop_hours_since_onset": None}


def test_fixture_null_treatment_start_kept_out_of_model_input(tmp_path):
    """工头 2026-11-09：开始时刻为 null 的治疗放行，留在记录里给人看，不进模型的治疗输入，并各加一条 warning。"""
    d = make_case()
    d["treatments"] = [_tr("antibiotic", None, "undated antibiotic"), _tr("tocilizumab", 30, "dated tocilizumab"),
                       _tr("tocilizumab", None, "undated tocilizumab")]
    d["quality_warnings"] = ["from the file"]
    c = fixture.load_case(_write(tmp_path, d))
    assert [t.name_en for t in c.treatments] == ["dated tocilizumab"]
    assert [t.name_en for t in c.undated_treatments] == ["undated antibiotic", "undated tocilizumab"]
    assert all(t.start_hours_since_onset is None for t in c.undated_treatments)
    assert c.quality_warnings[0] == "from the file"
    added = c.quality_warnings[1:]
    assert len(added) == 2
    assert "treatments[0]" in added[0] and "undated antibiotic" in added[0] and "null" in added[0]
    assert "treatments[2]" in added[1] and "undated tocilizumab" in added[1]
    assert c.raw["treatments"][0]["start_hours_since_onset"] is None  # 原记录不动
    sc = forward.scenario_from_case(c)
    assert sc.block_from_h == 30.0  # 只有带时刻的那条进阻断


def test_fixture_dated_treatments_unchanged(tmp_path):
    d = make_case()
    d["treatments"] = [_tr("antibiotic", 12, "dated antibiotic"), _tr("steroid", 0.0, "dated steroid")]
    c = fixture.load_case(_write(tmp_path, d))
    assert [(t.name_en, t.start_hours_since_onset) for t in c.treatments] == [("dated antibiotic", 12.0), ("dated steroid", 0.0)]
    assert c.undated_treatments == () and c.quality_warnings == ()


@pytest.mark.parametrize("bad", ["12", True, float("nan")])
def test_fixture_treatment_start_still_rejects_non_numbers(tmp_path, bad):
    d = make_case()
    d["treatments"] = [_tr("antibiotic", bad)]
    with pytest.raises(FixtureError):
        fixture.load_case(_write(tmp_path, d))


def test_fixture_rejects_bad_file_name(tmp_path):
    with pytest.raises(FixtureError):
        fixture.load_case(_write(tmp_path, make_case(), "case.json"))


# ------------------------------------------------------------------ 防偷看：写手代码拿不到保留集


def _sealed_dir(tmp_path):
    d = tmp_path / "vesmed_crp_sealed" / "r1" / "holdout"
    d.mkdir(parents=True)
    _write(d, make_case())
    return str(d)


def _loop_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("arm_a_loop", os.path.join(os.path.dirname(HERE), "arm_a", "loop.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_path_guard_one_definition(tmp_path):  # 测试名不带守卫标记词：tmp_path 的目录名取自测试名
    from greybox import sealed
    from greybox.errors import SealedPathError

    with pytest.raises(SealedPathError):
        sealed.assert_not_sealed(str(tmp_path / "VESMED_CRP_SEALED" / "r1" / "all" / "x.json"))
    sealed.assert_not_sealed(str(tmp_path / "corpus" / "practice"))
    loop = _loop_module()
    assert loop.assert_not_sealed is sealed.assert_not_sealed
    assert not hasattr(loop, "FORBIDDEN_PATH_PARTS") and not hasattr(loop, "_guard_practice_dir")


def test_writer_loop_cannot_open_holdout(tmp_path, monkeypatch):
    from greybox.errors import SealedPathError

    loop = _loop_module()
    opened = []
    monkeypatch.setattr(loop.fixture, "load_case", lambda p: opened.append(p))
    hdir = _sealed_dir(tmp_path)
    with pytest.raises(SealedPathError):
        loop.load_practice_cases(hdir)
    with pytest.raises(SealedPathError):
        loop.run_practice("A1", 0, hdir)
    assert opened == []


def test_writer_loop_checks_every_file_not_only_the_dir(tmp_path, monkeypatch):
    from greybox.errors import SealedPathError

    loop = _loop_module()
    pdir = tmp_path / "practice"
    pdir.mkdir()
    _write(pdir, make_case())
    real = os.path.realpath
    monkeypatch.setattr(loop.sealed.os.path, "realpath",
                        lambda p: os.path.join(str(tmp_path), "vesmed_crp_sealed", os.path.basename(p)) if p.endswith(".json") else real(p))
    with pytest.raises(SealedPathError):
        loop.load_practice_cases(str(pdir))


def test_evaluate_reads_holdout_only_via_holdout_dir(toy, tmp_path, capsys):
    from greybox import evaluate
    from greybox.errors import SealedPathError

    hdir = _sealed_dir(tmp_path)
    with pytest.raises(SealedPathError):
        evaluate.main(["--boxes", TOY, "--practice-dir", hdir])
    assert evaluate.main(["--boxes", TOY, "--holdout-dir", hdir]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["split"] == "holdout" and out["n_cases"] == 1
    with pytest.raises(SystemExit):
        evaluate.main(["--boxes", TOY])  # 两个都不给
    with pytest.raises(SystemExit):
        evaluate.main(["--boxes", TOY, "--practice-dir", hdir, "--holdout-dir", hdir])  # 两个都给


# ------------------------------------------------------------------ 主指标与 bootstrap


def test_case_error_skips_first_two_points():
    obs = [10.0, 20.0, 40.0, 80.0]
    pred = [1000.0, 0.001, 40.0 * math.e, 80.0]
    assert metrics.case_abs_log_error(pred, obs) == pytest.approx(0.5)


def test_bootstrap_resamples_cases_not_points():
    errs = np.array([0.1, 0.2, 0.3, 0.4, 1.0])
    mean, lo, hi = metrics.bootstrap_ci(errs)
    assert mean == pytest.approx(0.4)
    assert lo < mean < hi and lo >= 0.1 and hi <= 1.0
    assert metrics.bootstrap_ci(errs) == (mean, lo, hi)  # 固定种子可复现
    m, dlo, dhi = metrics.paired_bootstrap_diff(errs, errs + 0.05)
    assert m == pytest.approx(-0.05) and dlo == pytest.approx(-0.05) and dhi == pytest.approx(-0.05)


def test_secondary_metric_is_interface_only():
    with pytest.raises(NotImplementedError):
        metrics.binary_posterior()


def test_evaluate_runs_end_to_end_on_format_fixture(toy, tmp_path):
    from greybox import evaluate

    c = fixture.load_case(_write(tmp_path, make_case()))
    out = evaluate.evaluate_cases(toy, [c])
    r = out["results"][0]
    assert out["n_cases"] == 1 and len(r.predicted_mg_l) == 4 and math.isfinite(r.abs_log_error)


def test_arm_c_reads_v5_entries():
    import importlib.util

    spec = importlib.util.spec_from_file_location("baseline_v5", os.path.join(os.path.dirname(HERE), "arm_c", "baseline_v5.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for names in mod.V5_FILES.values():
        for n in names:
            e = mod.load_v5_crp_entry(n)
            assert e["unit"] == "mg/L"
    cond, mid = mod.predict("bacterial_pneumonia", "bacterial pneumonia", [24, 48, 72, 120], [50, 120, 90, 30])
    assert cond.shape == (4,) and mid.shape == (4,) and np.all(cond > 0)
