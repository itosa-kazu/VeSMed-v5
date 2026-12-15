"""A model_config.yaml for the toy models of the tests (写法约定 t6j 0.1: every model directory has one; without it the
model is not read).  Given numbers: the values of t6i's file (t6j's is the same file), comments left out.  ``write(root)`` puts it at the top
of a model directory unless the test wrote its own."""
from __future__ import annotations

from pathlib import Path

CONFIG_YAML = """\
model_config:
  presentation_window_h: 168.0
  pack_years_min_span_years: 0.25
  pack_years_end_age_floor_years: 0.25
  young_pretreatment_lookback_h: 168.0
  adult_chronic_med_lookback_years: 1.0
inference_config:
  ode_max_steps_acute: 50000
  ode_max_steps_chronic: 100000
  coarse_intensity_grid: [-1.0, 0.0, 1.0, 2.0]
  coarse_lag_tail_prob: 0.01
  coarse_max_lag_h: 8766.0
  coarse_lag_grid_points: 25
  coarse_fallback_lag_quantiles: [0.15, 0.50, 0.85]
  active_axis_min_info: 0.05
  active_axis_min_grad: 0.25
  lm_f_tol: 1.0e-6
  lm_grad_tol: 1.0e-6
  lm_max_evals: 200
  lm_max_damping: 1.0e16
  fd_grad_step: 1.0e-4
  lm_fd_polish_max_evals: 40
  lm_fd_accept_grad_tol: 1.0e-3
  refine_max_starts: 3
  refine_secondary_peak_gap_nats: 10.0
  refine_peak_min_log_lag_sep: 0.7
  refine_peak_min_xi_sep: 1.0
  peak_merge_tol: 0.1
  saddle_escape_step: 0.1
  saddle_escape_min_gain_nats: 1.0e-5
  student_t_prior_precision_floor_ratio: 0.1
  dual_skip_max_residual_nats: 3.0
  dual_skip_high_residual_item_nats: 2.0
  dual_skip_sum_residual_nats: 8.0
  dual_path_a_top_single: 8
  dual_path_a_min_single: 4
  dual_path_a_evidence_gap_nats: 25.0
  dual_path_a_top_partners: 4
  dual_path_b_block_residual_nats: 6.0
  dual_path_b_top_per_block: 3
  dual_path_b_max_pairs: 16
  single_min_refined: 12
  single_max_refined: 30
  single_stop_consecutive: 5
  single_stop_evidence_gap_nats: 15.0
  single_stop_coarse_gap_nats: 20.0
  dual_min_refined: 8
  dual_max_refined: 40
  dual_stop_consecutive: 6
  dual_stop_evidence_gap_nats: 15.0
  audit_high_residual_nats: 3.0
"""


def write(root: Path, text: str = CONFIG_YAML) -> None:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    if not (root / "model_config.yaml").exists():
        (root / "model_config.yaml").write_bytes(text.encode("utf-8"))


def config(text: str = CONFIG_YAML):
    """The ``model_config.Config`` of this text (for a test that calls a reader without loading a model)."""
    from v8 import model_config
    from v8.yaml_load import parse_bytes
    doc, problems = parse_bytes(text.encode("utf-8"), "model/model_config.yaml")
    cfg, more = model_config.check_doc(doc, "model/model_config.yaml")
    assert not problems and not more, problems + more
    return cfg
