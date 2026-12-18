"""A model_config.yaml for the toy models of the tests (写法约定 t6r 0.1: every model directory has one; without it the
model is not read).  Given numbers: the values of model/model_config.yaml (5 + 61 keys), comments left out.
``write(root)`` puts it at the top of a model directory unless the test wrote its own."""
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
  ode_rtol_chronic: 1.0e-6
  ode_rtol_acute: 1.0e-5
  ode_atol_zero: 1.0e-6
  series_corr_floor: 0.5
  series_corr_tau_h: 72.0
  surprise_eps: 0.05
  surprise_wide_log_sd: 1.0
  surprise_wide_lin_mult: 10.0
  quad_u_half_width: 3.7
  quad_xi_half_width: 3.5
  coarse_u_points: 25
  coarse_xi_points: 7
  coarse_fallback_u_points: 5
  coarse_fallback_xi_points: 5
  coarse_max_lag_h: 8766.0
  refine_single_cells: 6
  refine_sub_u: 3
  refine_sub_xi: 3
  refine_zoom_sub_u: 3
  refine_zoom_sub_xi: 3
  refine_plateau_gap_nats: 8.0
  refine_plateau_max_extra_cells: 16
  refine_chronic_tail_cells: 3
  active_axis_min_info: 0.05
  active_axis_min_grad: 0.25
  ax_gn_steps: 12
  ax_gn_switch_q_nats: 5.0
  ax_gn_tol_nats: 0.05
  ax_gn_backtrack_max: 8
  ax_refine_mass_cover: 0.99
  ax_refine_max_nodes: 8
  dual_is_samples: 64
  dual_prop_scale: 1.25
  dual_prop_min_sd: 0.35
  dual_path_b_prop_sd: 0.75
  dual_prop_prior_mix: 0.15
  dual_is_min_ess: 6.0
  dual_is_adapt_gap_nats: 15.0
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
  post_rollout_samples: 16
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
