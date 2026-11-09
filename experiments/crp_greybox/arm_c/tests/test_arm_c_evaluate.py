"""C 臂 evaluate 的自检（不是考题）：练习集上两种 variant 都能跑；JSON 与 greybox.evaluate 同键；
工头定的两处选择；守卫拦住保留集路径。
"""
import json
import os
import sys
from dataclasses import fields

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
EXPERIMENT_ROOT = os.path.dirname(os.path.dirname(HERE))
if EXPERIMENT_ROOT not in sys.path:
    sys.path.insert(0, EXPERIMENT_ROOT)

from arm_c import baseline_v5  # noqa: E402
from arm_c import evaluate as c_eval  # noqa: E402
from greybox import evaluate as g_eval  # noqa: E402
from greybox.errors import SealedPathError  # noqa: E402

PRACTICE = os.path.join(EXPERIMENT_ROOT, "corpus", "practice")
A_FINAL = os.path.join(EXPERIMENT_ROOT, "arm_a", "A1_control_points", "weights", "v013")
N_PRACTICE = 26


def _run(main, argv, capsys):
    assert main(argv) == 0
    return json.loads(capsys.readouterr().out)


@pytest.fixture(scope="module")
def greybox_shape():
    """greybox.evaluate 在练习集上的真实输出（A 终版盒子），只取键。"""
    out = g_eval.evaluate_cases(g_eval.load_box_set(A_FINAL), g_eval.load_practice_cases(PRACTICE))
    top = {"split", "n_cases", "main_metric", "ci95", "results"}
    per_case = {f.name for f in fields(g_eval.CaseResult)}
    return top, per_case, out["n_cases"]


@pytest.mark.parametrize("variant", c_eval.VARIANTS)
def test_c_runs_on_practice_with_same_keys_as_greybox_evaluate(variant, capsys, greybox_shape):
    top, per_case, n = greybox_shape
    j = _run(c_eval.main, ["--variant", variant, "--practice-dir", PRACTICE], capsys)
    assert set(j) == top | {"variant", "v5_files"}
    assert j["split"] == "practice" and j["variant"] == variant and j["n_cases"] == n == N_PRACTICE
    for r in j["results"]:
        assert set(r) == per_case
        assert len(r["predicted_mg_l"]) == len(r["observed_mg_l"]) == len(r["times_h"])
        assert r["z1"] is None and r["z2"] is None
    assert j["main_metric"] == pytest.approx(sum(r["abs_log_error"] for r in j["results"]) / n)
    assert set(j["v5_files"]) == {r["case_id"] for r in j["results"]}


def test_greybox_evaluate_cli_keys(capsys):
    j = _run(g_eval.main, ["--boxes", A_FINAL, "--practice-dir", PRACTICE], capsys)
    assert set(j) == {"split", "n_cases", "main_metric", "ci95", "results"}


def test_foreman_choices():
    assert baseline_v5.v5_key("influenza_covid19", "COVID-19") == "covid19"
    assert baseline_v5.v5_key("influenza_covid19", "SARS-CoV-2 pneumonia") == "covid19"
    assert baseline_v5.v5_key("influenza_covid19", "Influenza A (H1N1)") == "influenza"
    assert baseline_v5.V5_FILES["bacterial_pneumonia"] == ("v5_D-PNEUMOCOCCAL-PNEUMONIA.json",)


def test_variant_must_be_given_and_known():
    with pytest.raises(SystemExit):
        c_eval.main(["--practice-dir", PRACTICE])
    with pytest.raises(ValueError):
        c_eval.evaluate_case(None, "mean")


def test_practice_dir_guard(tmp_path):
    d = tmp_path / "vesmed_crp_sealed"
    d.mkdir()
    with pytest.raises(SealedPathError):
        c_eval.main(["--variant", "weighted_median", "--practice-dir", str(d)])
