"""B 臂 fit.py 的自检：pack / unpack 往返、边界内、非负增量、目标在 v000 上 = evaluate 的练习指标 + λ × 软偏差、小预算拟合跑通。

    python -m pytest experiments/crp_greybox/arm_b/tests -q   （PYTHONPATH 带 staging pylib）
"""
import math
import os
import sys
import time

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ARM_B = os.path.dirname(HERE)
EXPERIMENT_ROOT = os.path.dirname(ARM_B)
for p in (EXPERIMENT_ROOT, ARM_B):
    if p not in sys.path:
        sys.path.insert(0, p)

import fit  # noqa: E402
from arm_a.loop import run_unit_tests  # noqa: E402
from greybox import constraints, evaluate  # noqa: E402
from greybox.boxes import DISEASE_BOX_KEYS, load_box_set  # noqa: E402
from greybox.errors import BoxFormatError  # noqa: E402
from greybox.sealed import load_practice_cases  # noqa: E402

V000 = os.path.join(EXPERIMENT_ROOT, "arm_a", "A1_control_points", "weights", "v000")
PRACTICE = os.path.join(EXPERIMENT_ROOT, "corpus", "practice")


@pytest.fixture(scope="module")
def v000():
    return load_box_set(V000)


@pytest.fixture(scope="module")
def cases():
    return load_practice_cases(PRACTICE)


def test_pack_unpack_roundtrip(v000):
    x, bounds, names = fit.pack(v000)
    assert len(x) == len(bounds) == len(names) == 132
    raw = fit.unpack(x, names, v000, "roundtrip test")
    bs = fit.box_set_from_raw(raw)
    x2, _, names2 = fit.pack(bs)
    assert names2 == names
    np.testing.assert_allclose(x2, x, rtol=0, atol=1e-12)
    for key in DISEASE_BOX_KEYS:
        a, b = v000.diseases[key].to_params(), bs.diseases[key].to_params()
        assert a.keys() == b.keys()
        for n in a:
            assert math.isclose(a[n], b[n], rel_tol=1e-12, abs_tol=1e-12), (key, n)
    np.testing.assert_allclose(bs.liver.production_points, v000.liver.production_points, atol=1e-12)
    np.testing.assert_array_equal(bs.liver.push_points, v000.liver.push_points)


def test_run_unit_tests_output_is_text_whatever_the_parent_locale(monkeypatch):
    # 2026-11-10 起点 1：编排器环境 PYTHONIOENCODING=utf-8 → 考题子进程写 UTF-8，父进程按 locale（cp936）解码，
    # 解码错误发生在 subprocess 的读线程里，CPython 于是把 stdout 置 None。起点 1 的终点有挂掉的考题，输出带非 GBK 字节。
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    tests = run_unit_tests(os.path.join(ARM_B, "weights", "start_1"))
    assert isinstance(tests["stdout"], str) and isinstance(tests["stderr"], str)
    # 和 text=True 一样的换行：只有 \n（否则写进文本模式的报告在 Windows 上变成 \r\r\n）
    assert "\r" not in tests["stdout"] and "\r" not in tests["stderr"]
    assert tests["exit_code"] != 0
    assert any(ln.startswith("FAILED ") for ln in tests["stdout"].splitlines())


def test_every_fitted_value_is_one_the_loader_accepts(v000):
    # 2026-11-10 起点 2：log gain 没有界，L-BFGS-B 试探步把它推到 < -745，exp 下溢成 0.0，加载器拒（> 0）、worker 崩。
    # 拟合的范围必须是加载器接受范围的真子集：每个分量都有界（产量增量的 ≥ 0 无上限除外，加载器本身就无上限），
    # 两端写回盒子都能加载。
    x, bounds, names = fit.pack(v000)
    for j, (n, (lo, hi)) in enumerate(zip(names, bounds)):
        if n.startswith("liver.production_"):
            assert lo == 0.0, n
            continue
        assert lo is not None and hi is not None, n
        for edge in (lo, hi):
            xx = x.copy()
            xx[j] = edge
            fit.box_set_from_raw(fit.unpack(xx, names, v000, "edge test"))
    gains = [b for n, b in zip(names, bounds) if n.endswith(".log_severity_peak_gain")]
    assert len(gains) == len(DISEASE_BOX_KEYS)
    assert all(math.exp(lo) > 0.0 and math.isfinite(math.exp(hi)) for lo, hi in gains)


def test_bounds_come_from_loader_and_hold(v000):
    x, bounds, names = fit.pack(v000)
    for v, (lo, hi), n in zip(x, bounds, names):
        assert lo is None or v >= lo, n
        assert hi is None or v <= hi, n
    # 疾病盒的推 / 刹 0 到 1，阻断残余到 U8 阈值：与加载器一致（越界一点就被加载器拒）
    b = dict(zip(names, bounds))
    assert b["bacterial_pneumonia.push_h36"] == (0.0, 1.0)
    assert b["liver.block_residual_at_full"] == (0.0, 0.1)
    for j, (lo, hi) in enumerate(bounds):
        if hi is None or names[j].endswith(".log_severity_peak_gain"):
            continue  # gain：加载器没有上限，界是浮点数的界，见 test_every_fitted_value_is_one_the_loader_accepts
        xx = x.copy()
        xx[j] = hi
        fit.box_set_from_raw(fit.unpack(xx, names, v000, "edge test"))  # 端点本身合法
        xx[j] = hi + 1e-6
        with pytest.raises(BoxFormatError):
            fit.box_set_from_raw(fit.unpack(xx, names, v000, "edge test"))


@pytest.mark.parametrize("seed", fit.RANDOM_START_SEEDS)
def test_random_starts_inside_bounds_and_load(v000, seed):
    _, bounds, names = fit.pack(v000)
    x = fit.random_start(v000, seed)
    for v, (lo, hi), n in zip(x, bounds, names):
        assert lo is None or v >= lo, n
        assert hi is None or v <= hi, n
    bs = fit.box_set_from_raw(fit.unpack(x, names, v000, "random start test"))
    constraints.check_box_set(bs)


def test_production_increments_nonnegative_give_monotone_curve(v000):
    x, bounds, names = fit.pack(v000)
    idx = [j for j, n in enumerate(names) if n.startswith("liver.production_")]
    assert names[idx[0]] == "liver.production_at_push_0"
    assert all(bounds[j] == (0.0, None) for j in idx)
    rng = np.random.default_rng(1)
    for _ in range(20):
        xx = x.copy()
        xx[idx] = rng.uniform(0.0, 5.0, size=len(idx))
        xx[idx[rng.integers(len(idx))]] = 0.0  # 零增量（平段）也合法
        bs = fit.box_set_from_raw(fit.unpack(xx, names, v000, "monotone test"))
        assert np.all(np.diff(bs.liver.production_points) >= 0)
        assert bs.liver.production_points[0] >= 0


def test_soft_deviation_reads_the_frozen_definitions():
    assert fit.soft_deviation({"test": "U4[x].peak_mg_l", "expected": [40.0, 200.0], "observed": 100.0,
                               "within_expectation": True}) == 0.0
    d = fit.soft_deviation({"test": "U4[x].peak_mg_l", "expected": [40.0, 200.0], "observed": 400.0,
                            "within_expectation": False})
    assert math.isclose(d, math.log(2.0))
    d = fit.soft_deviation({"test": "U3[x].rise_start_h", "expected": 6.0, "observed": 12.0, "within_expectation": False})
    assert math.isclose(d, math.log(12.0 / 9.0))
    assert fit.soft_deviation({"test": "U3[x].doubling_h", "expected": [5.0, 8.0], "observed": None,
                               "within_expectation": False}) == fit.SOFT_MISSING_DEVIATION
    with pytest.raises(ValueError):  # 读法与考题自己的判定不一致 → 报错
        fit.soft_deviation({"test": "U6[x].max_mg_l", "expected": "< 10.0", "observed": 20.0, "within_expectation": True})


def test_objective_on_v000_equals_evaluate_plus_lambda_soft(v000, cases, tmp_path):
    x, _, names = fit.pack(v000)
    f = fit.objective(x, names, v000, cases)
    main = evaluate.evaluate_cases(v000, cases)["main_metric"]
    # 软偏差从真跑冻结考题（pytest 子进程，arm_a/loop.py 的跑法）写出的记录算，核对本模块在进程内接住的记录
    box_dir = tmp_path / "v000_copy"
    fit.write_box_dir(fit.unpack(x, names, v000, "objective test"), str(box_dir))
    tests = run_unit_tests(str(box_dir))
    assert tests["exit_code"] == 0, tests["stdout"][-2000:]
    soft_sum = sum(fit.soft_deviation(r) for r in tests["soft"])
    assert len(tests["soft"]) == len(fit.run_soft_tests(v000))
    assert math.isclose(f, main + fit.SOFT_PENALTY_WEIGHT * soft_sum, rel_tol=1e-12, abs_tol=1e-12)


def test_small_budget_fit_runs(v000, cases):
    sub = [c for c in cases if c.diagnosis_key == "acute_pyelonephritis"][:2] + [
        c for c in cases if c.diagnosis_key == "influenza_covid19"][:2]
    problem = fit.PracticeProblem.from_cases(sub)
    x0, bounds, names = fit.pack(v000)
    lines = []
    r = fit.fit_one_start(x0, names, bounds, v000, problem, maxiter=1, deadline_epoch=time.time() + 600,
                          log=lines.append, start=0, label="test")
    assert r.n_iter >= 1 and r.n_fun >= 1
    assert r.f <= r.f0 + 1e-12
    for v, (lo, hi) in zip(r.x, bounds):
        assert (lo is None or v >= lo) and (hi is None or v <= hi)
    bs = fit.box_set_from_raw(fit.unpack(r.x, names, v000, "small fit test"))
    constraints.check_box_set(bs)
    assert any("iter 1" in ln for ln in lines)


def test_examine_only_reads_existing_fits_and_writes_final(tmp_path, monkeypatch):
    # 只查评选：不起 worker、不拟合；有 record 的起点照查，没 record 的起点 FAIL 带 worker 日志末行的原因；
    # 报告第 1 节原样带上，拟合前写死的预测原样带上。
    import shutil

    import run_fit

    out = tmp_path / "out"
    (out / "fit_records").mkdir(parents=True)
    shutil.copyfile(os.path.join(ARM_B, "fit_records", "start_0.json"), out / "fit_records" / "start_0.json")
    shutil.copytree(os.path.join(V000), out / "weights" / "start_0")
    (out / "fit_worker_2.log").write_text("Traceback ...\nBoxFormatError: gain must be > 0\n", encoding="utf-8")
    section1 = "# B 臂报告\n\n## 1. λ 与理由（拟合前写定）\n\n- λ = 1/26，原文一字不改。\n"
    (out / "REPORT_practice.md").write_text(section1, encoding="utf-8")
    header = ("2026-11-10 00:14:07 JST === arm B run: starts [0, 2], maxiter 200, "
              "deadline 2026-11-10T06:30:00+09:00, lambda 0.038462, orchestrator pid 1\n"
              "2026-11-10 05:28:56 JST worker 0 exited with code 0\n"
              "2026-11-10 05:28:56 JST worker 2 exited with code 1\n")
    (out / "fit_log.txt").write_text(header, encoding="utf-8")

    def no_workers(*a, **k):
        raise AssertionError("examine-only must not start a worker")

    monkeypatch.setattr(run_fit, "fit_all", no_workers)  # 起 worker 的只有 fit_all
    monkeypatch.setattr(run_fit, "worker", no_workers)
    monkeypatch.setattr(fit, "fit_one_start", no_workers)
    argv = ["--maxiter", "200", "--deadline", "2026-11-10T06:30:00+09:00", "--out-root", str(out),
            "--starts", "0,2", "--examine-only"]
    assert run_fit.main(argv) == 0
    final = out / "weights" / "final"
    assert sorted(os.listdir(final)) == sorted(run_fit.BOX_FILES)
    load_box_set(str(final))
    log = (out / "fit_log.txt").read_text(encoding="utf-8")
    assert "start 0 examined: PASS" in log
    assert "start 2 examined: FAIL" in log and "BoxFormatError: gain must be > 0" in log
    report = (out / "REPORT_practice.md").read_text(encoding="utf-8")
    assert report.startswith(section1.rstrip("\n") + "\n\n## 2.")
    assert run_fit.PREREGISTERED_PREDICTION in report
    assert "BoxFormatError: gain must be > 0" in report

    # 拟合日志的设定对不上命令行：报错，不拿别的运行的拟合充数
    bad = argv.copy()
    bad[1] = "100"
    assert run_fit.main(bad) == 2
