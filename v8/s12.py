"""The new search of 写法约定 section 12 (``python -m v8.ask ... --search s12``, version ``model_config.CONVENTION``),
as far as it is built.

Section 12's numbers are all in model_config.yaml's ``inference_config`` (0.1, 12 导语: 「本节涉及的全部数值参数统一存放在
model/model_config.yaml 的 inference_config 段，程序直接读取、不硬编码」); the model loader has checked them key by key
(``model_config``) and hung them on the Model.  Built so far:
- 12.1 第 1 条 (``s12_base``: μ_pre, P_H0, J_ax),
- 12.1 第 2 条 (``s12_layer1``: r_m(H0), 10 physiological/compartment blocks, block_sums, B_m = 0 accounting),
- 12.1 第 3 条 (``s12_sweep``: level-1 coarse quadrature),
- 12.2 第 2 条 (``s12_axis``: active-axis GN marginalization & E(H0)),
- 12.2 第 3 条 (``s12_single``: single-disease 2D graded partition quadrature),
- 12.4 第 1、2、4 条 (``s12_search``: mandatory H0 / _unlisted_disease, single-disease refinement order and 3-clause
  stopping, exact-set posterior, onset lag & intensity quantiles + representative node, and 4-item audit).

The new path copies inference_config into the result as read, reads the case, walks the baseline, runs the level-1
coarse sweep, decomposes H0 observation residuals across the 10 blocks, evaluates H0 and refines single diseases until
the stopping rule triggers, writes node-level numbers and all counts into ``res["s12"]`` (without dumping full state
trajectories or large matrices), and stops by name at ``12.3`` (not built yet) with its own exit code.  A baseline or
clock-shift stop (12.2 第 5 条 scenario B / line 997) stops by name with ``EXIT_SCENARIO_B``.  The old search
(``--search old``, the default) does not come here.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np

EXIT_NOT_BUILT = 4          # ask's exit code when the new path stops at a step not built yet (0 done, 1 crash, 3 time)
EXIT_SCENARIO_B = 5         # ask's exit code when 12.1 第 1 条 / 12.2 第 5 条 stops by name
BUILT: tuple[str, ...] = (
    "12.1 第 1 条",
    "12.1 第 2 条",
    "12.1 第 3 条",
    "12.2 第 2 条",
    "12.2 第 3 条",
    "12.4 第 1、2、4 条",
)
NEXT = "12.3"               # the first step not built: where the new path stops


def observed_cells(model, observations) -> tuple[list[str], list[str]]:
    """The state cells the case's observations read, derived quantities opened to the cells under them (12.1 第 2 条's
    rule); names produced by a small network are listed apart (not opened here)."""
    c = model.compiled
    cells = set(c.cells)
    alg = getattr(model.loaded, "algebra", None) or getattr(model.loaded.fluxes, "algebra", None)
    entries = alg.derived.entries if alg is not None else {}
    out, apart, seen = set(), set(), set()
    todo = [n for o in observations for n in o.names()]
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        if n in cells:
            if not n.startswith("rx."):
                out.add(n)
        elif n in entries:
            todo += [m for m, kind in entries[n].kinds if kind in ("cell", "derived")]
        elif not (n.startswith("bg.") or n.startswith("input.")):
            apart.add(n)
    return sorted(out), sorted(apart)


def summary(base, model, observations) -> dict:
    """What the s12 section shows of a PreBase (card 2b 第 3 条)."""
    c = base.c
    J = base.at_t0.J
    nonfinite = int(np.sum(~np.isfinite(J)))
    zero = [c.cells[i] for i in range(c.n) if not np.any(J[i] != 0.0)]
    seen, apart = observed_cells(model, observations)
    rows = [c.index()[n] for n in seen]
    norms = {a: float(np.linalg.norm(J[rows, k])) for k, a in enumerate(base.axes)}
    steps = {}
    for seg, key in (("chronic", "ode_max_steps_chronic"), ("acute", "ode_max_steps_acute")):
        st = base.stats.get(seg)
        if st is None:
            continue
        n = st["steps"] + st["rejected"]
        steps[seg] = {"accepted": st["steps"], "rejected": st["rejected"], "limit_key": key,
                      "limit": base.limits[key], "limit_over_used": (base.limits[key] / n) if n else None,
                      "sens_nonfinite": st.get("sens_nonfinite", 0), "jacobian_nonfinite": st.get("jacobian_nonfinite", 0),
                      "stale_jacobian": st.get("stale_jacobian", 0)}
    return {
        "seconds": dict(base.seconds), "t_obs_max_h": base.t_obs_max, "t_traj_start_h": base.t_traj_start,
        "t_end_walk_h": base.t_end, "axes": list(base.axes), "steps": steps,
        "segments_walked": base.stats.get("segments_walked", 0), "held_6_2": base.stats.get("held", 0),
        "jumps_before_t0": len(base.sch.jumps), "sex_female_prior_probability": base.sex_p,
        "j_ax_t0_nonfinite": nonfinite, "j_ax_t0_zero_rows": len(zero), "j_ax_t0_zero_row_cells": zero,
        "observed_cells": seen, "observed_names_not_opened": apart,
        "axis_norm_on_observed_cells": norms, "present_t0": int(np.sum(base.at_t0.present)),
        "checkpoints_chronic": base.replay.counts, "notes": list(base.notes),
    }


def run(dm, res: dict, case_path=None, names=None, observations=None) -> str:
    """Fill ``res["s12"]`` from the loaded disease model (``disease.DiseaseModel``) and the case; give the words it
    stops with.  ``observations``: the model's observation entries by id (to read the case's findings)."""
    from . import case_io, disease, laplace_glue, model_config, s12_axis, s12_base, s12_layer1, s12_search, s12_sweep
    if not isinstance(dm, disease.DiseaseModel):
        raise TypeError(f"s12.run 第一个参数须为 disease.DiseaseModel，读到 {type(dm).__name__}")
    model = dm.model
    cfg = model.config
    out = res["s12"] = {"inference_config": dict(cfg.inference), "config_file": cfg.file, "built": [],
                        "counts": {}}
    if dm.ds.problems:
        words = "；".join(p.text() for p in dm.ds.problems)
        return stop(out, f"病文件读核没过：{words}", EXIT_SCENARIO_B, {"disease_problems": len(dm.ds.problems)})
    if case_path is None:
        return stop(out, "没给病例", EXIT_NOT_BUILT, {"not_built": 1})
    ci, err = case_io.read_file(Path(case_path), names)
    if err is not None:
        return stop(out, f"病例读不起来：{err}", EXIT_SCENARIO_B, {"case_unreadable": 1})
    if ci.age_years is None:
        # 写法约定 6.4 第 1 条（555 行）：缺就诊年龄或 <= 0 停下报错
        return stop(out, "年龄读不到（约定 6.4 第 1 条）", EXIT_SCENARIO_B, {"no_age": 1})
    cs = case_io.case_stop(ci)
    if cs is not None:
        out["case_stop"] = cs.to_dict()
        stop_counts: dict[str, int] = {f"case_stop_{sn}": cs.stop_counts[sn] for sn in cs.stop_names}
        stop_counts["case_refused_findings"] = sum(1 for r in ci.refused if r.section == "findings")
        stop_counts["case_refused_background"] = sum(1 for r in ci.refused if r.section == "background")
        stop_counts["case_refused_treatments"] = sum(1 for r in ci.refused if r.section == "treatments")
        return stop(out, cs.words, case_io.EXIT_CASE_REFUSED, stop_counts)
    try:
        readings = ci.readings(observations)
        laplace_glue.check_obs_inputs(model.compiled, [o for o, _, _, _ in readings])
    except laplace_glue.UndeclaredObsInput as e:
        out["obs_input_stop"] = {
            "stop_name": e.stop_name,
            "items": [{"observation_id": oid, "input": name} for oid, name in e.items],
        }
        return stop(out, str(e), EXIT_SCENARIO_B, {"obs_input_undeclared": len(e.items)})
    case = s12_base.CaseInputs(
        ci.age_years,
        ci.reported(),
        ci.treatment_entries(),
        [t for _, t, _, _ in readings if t is not None],
    )

    # 1. 12.1 第 1 条：病前基线与基准无病轨迹
    clock = time.perf_counter()
    try:
        base = s12_base.pre_base(model, cfg, case)
    except s12_base.BaseStop as e:
        h = e.halt
        out["base_stop"] = {"segment": e.segment, "problems": [p.text() for p in e.problems],
                            "halt": None if h is None else {"kind": h.kind, "t": h.t, "h": h.h, "accepted": h.accepted,
                                                            "rejected": h.rejected, "limit": h.limit},
                            "seconds": time.perf_counter() - clock}
        kind = "setup" if h is None else h.kind
        return stop(out, f"12.1 第 1 条按名停（场景 B，{e.segment}）：{e}", EXIT_SCENARIO_B, {f"base_stop_{kind}": 1})
    out["pre_base"] = summary(base, model, [o for o, _, _, _ in readings])
    out["pre_base"]["seconds_total"] = time.perf_counter() - clock

    try:
        # 2. 12.1 第 3 条：一级正向粗求积
        clock_sweep = time.perf_counter()
        sw = s12_sweep.sweep(dm, base, readings, cfg)
        out["coarse_sweep"] = s12_sweep.summary(sw)
        out["coarse_sweep"]["seconds_total"] = time.perf_counter() - clock_sweep

        # 3. 12.1 第 2 条：基准无病轨迹 P_H0(t_m)（z = 0）残差、10 块归属、高残差块和与 B_m = 0 清单
        clock_l1 = time.perf_counter()
        findings = s12_axis.make_findings(base, readings, config=cfg)
        out["surprise_mixture"] = {
            "skipped_log_nonpositive_or_nonfinite_mu0_count": int(findings.surprise_wide_skipped_count),
            "skipped_log_nonpositive_or_nonfinite_mu0_observation_ids": list(
                findings.surprise_wide_skipped_observation_ids
            ),
            "skipped_t0_uncomputable_or_linear_nonfinite_mu0_count": int(findings.surprise_wide_uncomputable_count),
            "skipped_t0_uncomputable_or_linear_nonfinite_mu0_observation_ids": list(
                findings.surprise_wide_uncomputable_observation_ids
            ),
            "skipped_t0_uncomputable_or_linear_nonfinite_mu0_items": [
                dict(it) for it in findings.surprise_wide_uncomputable_items
            ],
        }
        p_h0_traj = s12_axis._h0_reference_trajectory(base, findings)
        l1_rep = s12_layer1.analyze_layer1(model, findings, p_h0_traj, cfg)
        out["layer1"] = l1_rep.to_dict()
        out["layer1"]["seconds_total"] = time.perf_counter() - clock_l1
    except laplace_glue.UndeclaredObsInput as e:
        out["obs_input_stop"] = {
            "stop_name": e.stop_name,
            "items": [{"observation_id": oid, "input": name} for oid, name in e.items],
        }
        return stop(out, str(e), EXIT_SCENARIO_B, {"obs_input_undeclared": len(e.items)})

    # 4. 12.2 第 2/3 条 & 12.4 第 1、2、4 条：H0、单病次序与停法、精确集合后验、起病滞后/强度报法与四项审计
    clock_search = time.perf_counter()
    try:
        srch = s12_search.search_singles(dm, base, sw, findings, cfg)
    except s12_axis.AxisStop as e:
        out["axis_stop"] = {"name": e.name, "detail": e.detail, "seconds": time.perf_counter() - clock_search}
        return stop(
            out,
            f"12.2 按名停（{e.name}）：{e.detail}",
            EXIT_SCENARIO_B,
            {
                f"axis_stop_{e.name}": 1,
                "surprise_wide_skipped_log_mu0_count": int(findings.surprise_wide_skipped_count),
                "surprise_wide_skipped_t0_uncomputable_or_linear_nonfinite_count": int(
                    findings.surprise_wide_uncomputable_count
                ),
            },
            "12.2 第 2 条",
        )
    out["h0"] = s12_search.summarize_h0(srch.h0, elapsed_s=srch.h0_seconds)
    out["single_search"] = srch.summary_single_search()
    out["single_search"]["seconds_total"] = time.perf_counter() - clock_search
    out["posterior"] = srch.summary_posterior()
    out["onset_and_intensity"] = srch.summary_onset_and_intensity()
    out["audit"] = srch.audit.to_dict()

    # 5. 汇总全部计数进 res["s12"]["counts"]，按名停在尚未搭建的 12.3
    agg_counts: dict[str, int] = {
        "case_refused_findings": sum(1 for r in ci.refused if r.section == "findings"),
        "case_refused_background": sum(1 for r in ci.refused if r.section == "background"),
        "case_refused_treatments": sum(1 for r in ci.refused if r.section == "treatments"),
        "coarse_all_failed_diseases": len(sw.all_failed),
        "surprise_wide_skipped_log_mu0_count": int(findings.surprise_wide_skipped_count),
        "surprise_wide_skipped_t0_uncomputable_or_linear_nonfinite_count": int(
            findings.surprise_wide_uncomputable_count
        ),
    }
    for rsn, cnt in sw.failures.items():
        agg_counts[f"coarse_fail_{rsn}"] = int(cnt)
    for k, v in l1_rep.counts.items():
        agg_counts[f"layer1_{k}"] = int(v)
    for k, v in srch.counts.items():
        agg_counts[k] = int(v)
    agg_counts["not_built"] = 1

    out["built"] = list(BUILT)
    words = f"新路（约定 {model_config.CONVENTION} 第 12 节）没搭完：已搭的步骤：{'、'.join(BUILT)}；停在：{NEXT}"
    return stop(out, words, EXIT_NOT_BUILT, agg_counts, NEXT)


def stop(out: dict, words: str, code: int, counts: dict, at: str | None = None) -> str:
    out.update({"stopped_at": at or (out["built"][-1] if out["built"] else "12.1 第 1 条"), "stop": words,
                "exit_code": code})
    out["counts"].update(counts)
    return words
