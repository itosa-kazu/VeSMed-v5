"""One case in, one explanation out (DESIGN_v8 §8 batch 8; the steps of INTERFACES_s2 0-11 in their order).

    python -m v8.ask <structured case.json> <model root> --out <folder> [--people N] [--seed S] ...

Every step calls the existing function; this file only joins them, times them and keeps what stopped each by name.
New here: the person's coordinates from the group and the earlier starts (``ask_start``), the checks as probes and
readouts (``ask_probes``).  The output folder gets ``result.json`` (raw), ``说明.txt`` (``explain``) and the times.
A step that cannot go on stops by name; its words go into the result and the explanation as they are.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

from . import (ask_pool, ask_probes, ask_start, audit_is, case_io, case_names, disease, ensemble, hypotheses, laplace_glue,
               model_config, observe, posterior, report_case, s12, treatment)

QUANTILES = (0.1, 0.5, 0.9)     # the posterior ranges printed: 10 % / median / 90 % (display only)


class OverLimit(Exception):
    """The caller's time limit for one case (``--limit-s``), checked each time the search builds a hypothesis."""


def label(key) -> str:
    return "+".join(key) if key else "()"


class Steps:
    def __init__(self, progress: Path | None = None):
        self.rows: list[dict] = []
        self.clock = time.perf_counter()
        self.progress = progress

    def __call__(self, name: str):
        row = {"step": name, "seconds": None, "stops": [], "notes": []}
        self.rows.append(row)
        if self.progress is not None:
            with open(self.progress, "a", encoding="utf-8") as f:
                f.write(f"{time.perf_counter() - self.clock:.1f} s 开始：{name}\n")
        row["_t"] = time.perf_counter()
        return row

    def mark(self, text: str) -> None:
        if self.progress is not None:
            with open(self.progress, "a", encoding="utf-8") as f:
                f.write(f"{time.perf_counter() - self.clock:.1f} s {text}\n")

    def done(self, row: dict) -> None:
        row["seconds"] = time.perf_counter() - row.pop("_t")

    def stop(self, row: dict, why) -> None:
        row["stops"] += [str(w) for w in (why if isinstance(why, (list, tuple)) else [why])]
        self.done(row)


def jsonable(x: Any):
    if isinstance(x, dict):
        return {(label(k) if isinstance(k, tuple) else str(k)): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return jsonable(x.tolist())
    if isinstance(x, (np.floating, float)):
        return None if not math.isfinite(float(x)) else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return x


def record_row(r: hypotheses.Record) -> dict:
    return {"key": label(r.key), "level": r.level, "catchall": r.catchall, "log_evidence": r.log_evidence,
            "approx": r.approx, "bound": r.bound, "why": list(r.why), "walks": dict(r.walks),
            "seconds": dict(r.seconds), "peaks": len(r.peaks), "clamped": dict(r.clamped),
            "rejected": {k: dict(v) for k, v in r.rejected.items()}}


def run(case_path: Path, root: Path, people: int = 8, seed: int = 0, ahead=(24.0, 72.0, 168.0),
        audit_budget: int = 64, cache: Path | None = None, res: dict | None = None,
        progress: Path | None = None, limit_s: float | None = None, workers: int = 1, hold: dict | None = None,
        given: dict | None = None, search: str = "old") -> dict:
    if search not in ("old", "s12"):
        raise ValueError(f"--search 只认 old / s12，读到 {search!r}")
    pool = None
    if workers > 1 and given is None:
        pool = ask_pool.Pool(workers, (case_path, root, people, seed, ahead, audit_budget, cache, None, None, None))
    try:
        return _run(case_path, root, people, seed, ahead, audit_budget, cache, res, progress, limit_s, workers, hold,
                    given, pool, search)
    finally:
        if pool is not None:
            pool.close()


run.__doc__ = (
    "``workers`` > 1: the people's walks of steps 2 and 4/6, the search's passes and steps 8-11's walks run on that\n"
    "    many processes (``ask_pool``; same numbers); the pool is opened first, so its workers start and load the model\n"
    "    while this process reads.  ``hold``: stop before the search and leave the problem there (``hold[\"problem\"]``;\n"
    "    what a worker of the pool builds).  ``given`` (a worker of the pool): the model (\"dm\"), the group (\"group\") and\n"
    "    the starts (\"starts\": states, input notes, seconds) the entry already has; steps 0, 2 and 4/6 take them as they\n"
    "    are instead of loading and walking.  ``search``: \"old\" (the search of hypotheses.search, as before) or \"s12\" (写法约定\n"
    f"    {model_config.CONVENTION} section 12, ``s12``: after step 0 it stops by name at the first step not built)."
)


def _run(case_path, root, people, seed, ahead, audit_budget, cache, res, progress, limit_s, workers, hold, given,
         pool, search="old") -> dict:
    steps = Steps(progress)
    res = {} if res is None else res
    res.update({"case": str(case_path), "model": str(root), "people": people, "seed": seed,
                "ahead_h": list(ahead), "audit_budget": audit_budget, "steps": steps.rows})

    def finish():
        res["seconds_total"] = time.perf_counter() - steps.clock
        return res

    # 0. the model
    row = steps("0 读模型")
    dm = given["dm"] if given is not None else disease.load(root)
    m, c = dm.model, dm.model.compiled
    if c is None or m.problems:
        steps.stop(row, [str(p) for p in m.problems] or ["没有编译结果"])
        return finish()
    os_ = observe.check_observations(m.loaded.tree, m.loaded.schema, m.loaded.fluxes)
    names = case_names.load(root)
    from . import manifest
    res["fingerprint"] = manifest.build(root).get("model_combined")
    res["diseases"] = {did: {"ja": d.name_ja, "en": d.name_en, "catchall": bool(d.catchall)}
                       for did, d in dm.diseases.items()}
    res["cells"] = {name: {"ja": cl.name_ja, "en": cl.name_en, "unit": cl.unit, "scale": cl.scale}
                    for name, cl in m.loaded.schema.cells.items()}
    res["observations"] = {oid: {"ja": o.name_ja, "en": o.name_en, "unit": o.unit, "kind": o.kind}
                           for oid, o in os_.entries.items()}
    steps.done(row)
    if search == "s12":   # 写法约定 section 12: built only as far as s12.BUILT says
        row = steps(f"s12 新路（约定 {model_config.CONVENTION} 第 12 节）")
        steps.stop(row, s12.run(dm, res, case_path, names, os_.entries))
        return finish()

    # 1. the case
    row = steps("1 读病例")
    ci, err = case_io.read_file(Path(case_path), names)
    if err is not None:
        steps.stop(row, err)
        return finish()
    res["section1"] = report_case.text(ci, names)
    res["counts"] = ci.counts()
    if ci.age_years is None:     # 写法约定 6.4 第 1 条（555 行，t6d）：缺就诊年龄或 <= 0 停下报错
        bad = [w for r in ci.refused if r.section == "top" and r.name == "age_years" for w in r.why]
        steps.stop(row, "年龄读不到：" + ("；".join(bad) if bad else "病例里没有就诊时的年龄") +
                   "，背景的团走不到就诊（entry1 交回第 25 行；约定 t6d 6.4 第 1 条）")
        return finish()
    cs = case_io.case_stop(ci)
    if cs is not None:
        steps.stop(row, cs.words)
        res["case_stop"] = {**cs.to_dict(), "exit_code": case_io.EXIT_CASE_REFUSED}
        return finish()
    try:
        # 临时读法（卡 2b）：旧路（--search old）不支持时刻不明所见的混合打分，在跑第 2 步背景团前先按名停（退出码 7），不跳过、不丢弃。
        laplace_glue.check_known_finding_times(ci.findings)
        readings = ci.readings(os_.entries)
    except laplace_glue.UnknownFindingTimeNotBuilt as e:
        steps.stop(row, str(e))
        res["unknown_time_stop"] = {
            **e.to_dict(),
            "exit_code": laplace_glue.EXIT_FINDING_TIME_UNKNOWN_NOT_BUILT,
        }
        return finish()
    entries = ci.treatment_entries()
    plan, found = treatment.read(m.treatments, entries, ci.age_years, case_io.reference_age(names))
    res["readings_used"] = len(readings)
    if found:
        steps.stop(row, [str(p) for p in found])
        return finish()
    if not readings:
        steps.stop(row, "没有一条能用的所见")
        return finish()
    steps.done(row)

    # 2. the group walked to presentation
    row = steps("2 背景的团走到就诊")
    if given is not None:   # a worker of the pool: the entry's own group
        g, found = given["group"], []
    else:
        g, found = ensemble.walk(root, ci.age_years, ci.reported(), people, seed, cache_dir=cache, model=m,
                                 treatments=entries, each=pool.group_people if pool is not None else None)
    if g is None:
        steps.stop(row, [str(p) for p in found])
        return finish()
    row["notes"] += [f"第 {k} 人：" + "；".join(w) for k, w in sorted(g.stopped.items())]
    res["group"] = {"n": g.n, "stopped": len(g.stopped), "seconds": g.seconds, "from_cache": g.from_cache}
    steps.done(row)

    # 3. the group -> the person's coordinates
    row = steps("3 团 → 人的坐标")
    co, why = ask_start.coordinates(g)
    if co is None:
        steps.stop(row, why)
        return finish()
    row["notes"] += co.notes
    res["d"] = int(co.basis.shape[1])
    steps.done(row)

    # 5. the findings (their times decide the window and the starts)
    row = steps("5 所见")
    reported = ci.reported()
    t_holder: dict = {}
    st_obj = ask_start.Starts(m, g, co, reported, plan, (), 0.0)
    schedules, why = st_obj.schedules()
    if why:
        steps.stop(row, why)
        return finish()
    cache_in: dict[float, dict] = {}

    hold_t = ask_start.traj_start(schedules)     # t6d 6.2: a finding before it reads the inputs held there

    def inputs_at(t: float) -> dict:
        if t not in cache_in:
            cache_in[t], differ = st_obj.inputs(schedules, hold_t if (hold_t is not None and t < hold_t) else t)
            if differ:
                t_holder.setdefault("differ", set()).update(differ)
        return cache_in[t]

    try:
        lik = laplace_glue.Findings(c, readings, inputs_at=inputs_at, weight_mode=laplace_glue.WEIGHT_MODE_OLD)
    except laplace_glue.UnknownFindingTimeNotBuilt as e:
        steps.stop(row, str(e))
        res["unknown_time_stop"] = {
            **e.to_dict(),
            "exit_code": laplace_glue.EXIT_FINDING_TIME_UNKNOWN_NOT_BUILT,
        }
        return finish()
    t0 = min(0.0, min(lik.times))
    t_last = max(lik.times)
    ahead_t = [t_last + a for a in ahead]
    t_end = max([t_last] + ahead_t)
    res["window"] = {"t0": t0, "t_last": t_last, "t_end": t_end, "times": list(lik.times)}
    steps.done(row)

    # 4 + 6. the starts and the onset priors
    row = steps("4/6 更早的起点、起病时刻的先验")
    ids = list(dm.diseases)
    reach = {did: hypotheses.lag_reach(dm.diseases[did], presented_at=0.0, age_years=ci.age_years) for did in ids}
    starts = ask_start.Starts(m, g, co, reported, plan, list(reach.values()) + [t0], t_end)
    if given is not None:   # a worker of the pool: the entry's own starts
        starts.states, starts.input_notes, starts.seconds = given["starts"]
    else:
        starts.walk_all(each=pool.start_people if pool is not None else None)
    if pool is not None:
        pool.give(g, starts)
        row["notes"].append(f"第 2 步和这一步共 {pool.people} 个人的前推分给 {workers} 个进程")
    hz_inputs = sorted({n for d in dm.diseases.values() for n in disease.Hazard(d, c.cells).input_names()})
    traj, offset = ask_start.pre_trajectory(starts, hz_inputs)
    row["notes"] += [f"起点 {t:.10g} h：" + "；".join(s.problems) for t, s in sorted(starts.states.items()) if s.problems]
    row["notes"] += starts.input_notes
    row["notes"].append(f"病前轨迹取 {len(traj.t)} 个时刻（各起点和就诊）上 {len(co.people)} 人的平均")
    res["starts_seconds"] = starts.seconds

    def time_prior_for(did):
        return laplace_glue.onset_time_prior(disease.Hazard(dm.diseases[did], c.cells), traj, offset=offset)

    onsets = hypotheses.onsets_for(dm, c, time_prior_for, presented_at=0.0)
    masses: dict[str, float] = {}

    def log_mass_for(did):
        """m of the pairs' bound (DESIGN §6): the mass of the disease's own onset prior (the evidence's, 7.1) over the
        window its walk starts from; 0 (= not known, no pruning) when it cannot be built."""
        if did not in masses:
            h, problems = onsets((did,))
            masses[did] = 0.0 if problems else h.log_mass(0, min(t0, reach[did]))
        return masses[did]

    if t0 < 0.0:
        s0 = starts(t0)
        if s0.problems:
            steps.stop(row, [f"所见最早在 {t0:g} h，那里没有状态：" + "；".join(s0.problems)])
            return finish()
        centre, basis, present, inputs0, changes = s0.centre, s0.basis, s0.present, s0.inputs0, s0.changes
        hold_until = s0.hold_until
        if hold_until is not None:
            n_early = sum(1 for t in lik.times if t < hold_until)
            row["notes"].append(f"有 {n_early} 个所见时刻早于病前轨迹起点 {hold_until:.10g} h（最早 {t0:g} h）："
                                "照写法约定 6.2 取轨迹起点那一刻的状态，不停")
    else:
        centre, basis, present = co.centre, co.basis, co.present
        inputs0, changes = inputs_at(t0), plan.changes(c, t0, t_end)
        hold_until = None
    steps.done(row)

    # 7. the search
    row = steps("7 搜索")
    problem = hypotheses.WalkProblem(
        c, centre, basis, present, t0=t0, likelihood=lik, v_mean=co.v_mean, v_cov=co.v_cov,
        hypothesis_for=onsets,
        starts_for=lambda did: hypotheses.lag_starts(dm.diseases[did]), log_mass_for=log_mass_for,
        catchall=[did for did, d in dm.diseases.items() if d.catchall], v_starts=(),
        inputs0=inputs0, changes=changes, earliest_for=lambda did: reach[did], start_at=starts, hold_until=hold_until)
    if hold is not None:
        hold["problem"] = problem
        return res
    built = problem.candidate
    count = [0]

    def candidate(key):   # the progress file says how far the search got (a case over the time limit)
        count[0] += 1
        spent = time.perf_counter() - steps.clock
        if limit_s is not None and spent > limit_s:
            raise OverLimit(f"超过时限 {limit_s:g} 秒（已用 {spent:.1f} 秒）：停在搜索里，第 {count[0]} 次建假设"
                            f" {label(key)} 之前；之前已建 {count[0] - 1} 次")
        steps.mark(f"搜索：第 {count[0]} 次建假设 {label(key)}")
        return built(key)
    if pool is not None:   # opened before step 0
        def check(where: str) -> None:
            spent = time.perf_counter() - steps.clock
            if limit_s is not None and spent > limit_s:
                raise OverLimit(f"超过时限 {limit_s:g} 秒（已用 {spent:.1f} 秒）：停在搜索里，{where}")
        pool.mark, pool.check = steps.mark, check
        steps.mark(f"搜索：{workers} 个进程")
    else:
        problem.candidate = candidate
    try:
        search = hypotheses.search(problem, ids, runner=pool)
    except BaseException:
        if pool is not None:
            pool.close()
        raise
    finally:
        if pool is not None:
            row["notes"].append(f"{workers} 个进程；提前开算的细算用上 {pool.used} 个，记录变了重算 {pool.wasted} 个，"
                                f"没用上 {len(pool.started)} 个")
            pool.forget()
    try:
        res["search"] = {"stop": search.stop, "walks": search.walks, "seconds": search.seconds,
                         "omitted": search.omitted, "tol": search.tol, "records": len(search.records),
                         "unassessed": [label(k) for k in search.unassessed], "late": [label(k) for k in search.late],
                         # run8 1, 2: hypotheses with trial points turned down for non-finite J, S or slopes
                         "nonfinite": {label(k): r.nonfinite for k, r in search.records.items() if r.nonfinite},
                         "rows": [record_row(r) for r in search.records.values()]}
        steps.done(row)

        walker = pool.walks if pool is not None else None   # steps 8-11's walks on the same workers (same numbers)

        # 8. the posterior
        row = steps("8 后验")
        post = posterior.posterior(search)
        res["posterior"] = {"ranked": [[label(k), p] for k, p in post.ranked()], "catchall": post.catchall,
                            "notes": list(post.notes), "by_disease": posterior.by_disease(post)}
        if not post.probs:
            steps.stop(row, "没有一个假设出了证据，后验算不出")
            return finish()
        comps, dropped = posterior.mixture(search, post)
        res["mixture"] = {"components": len(comps), "dropped": dropped}
        res["baseline"] = [{"cell": c.cells[s.cell], "prior_median": s.prior_median, "prior_sd": s.prior_sd,
                            "quantiles": s.quantiles, "shift_sd": s.shift_sd}
                           for s in posterior.baseline(comps, co.basis.shape[1], co.centre, co.basis, co.v_mean,
                                                       co.v_cov, QUANTILES)[:12]]
        hidden = sorted({n for b in g.backgrounds for n in b} - set(reported))
        if hidden:
            values = {n: [1.0 if n in g.backgrounds[k] else 0.0 for k in co.people] for n in hidden}
            lb = posterior.labels(comps, co.basis.shape[1], co.v_people, values, problem.v_prior)
            res["hidden"] = {"means": lb.means, "prior_means": lb.prior_means, "ess": lb.ess, "n": lb.n}
        steps.done(row)
        ranked = [k for k, _ in post.ranked()]

        # 9. per finding
        row = steps("9 逐条所见")
        if len(ranked) >= 2:
            odds = posterior.per_finding(problem, search, lik, ranked[0], ranked[1], walker=walker)
            res["odds"] = {"first": label(ranked[0]), "second": label(ranked[1]),
                           "rows": [[o.label, o.loglik[0], o.loglik[1], o.log_odds] for o in odds]}
        else:
            row["notes"].append("出了证据的假设只有一个，没有第二名可比")
        res["fit"] = {"key": label(ranked[0]), "rows": posterior.fit_per_finding(problem, search, lik, ranked[0])}
        steps.done(row)

        # body now and ahead (sections 6 and 7)
        row = steps("身体此刻与往后")
        now = posterior.marginals(problem, comps, [t_last], QUANTILES, walker=walker)
        res["now"] = now_rows(c, co, now, comps)
        case_obs = [os_.entries[oid] for oid in dict.fromkeys(o.id for o, _, _, _ in readings)]
        read, failed = ask_probes.readout(c, case_obs, inputs_at)
        ahead_m = posterior.marginals(problem, comps, ahead_t, QUANTILES, readout=read, walker=walker)
        res["ahead"] = [{"id": mg.name, "t": mg.time, "quantiles": mg.quantiles} for mg in ahead_m]
        res["ahead_failed"] = failed
        steps.done(row)

        # 10. information
        row = steps("10 信息量")
        if len(ranked) >= 2:
            probes = [ask_probes.probe(c, o, t_last, inputs_at) for o in os_.entries.values()]
            info = posterior.information(problem, search, post, comps, probes, among=ranked[:2], walker=walker)
            res["information"] = {"among": [label(k) for k in ranked[:2]], "time": t_last,
                                  "rows": [[i.name, i.bits, list(i.notes)] for i in info]}
        else:
            row["notes"].append("出了证据的假设只有一个，前两名之间的信息量无从算")
        steps.done(row)

        # 11. the audit
        row = steps("11 抽查")
        a = audit_is.audit_hypothesis(problem, search, ranked[0], audit_budget, pool=pool)
        res["audit"] = {"key": label(a.key), "log_laplace": a.log_laplace, "log_is": a.log_is, "se": a.se, "ess": a.ess,
                        "n": a.n, "failed": a.failed, "verdict": a.verdict, "seed": a.seed, "notes": list(a.notes)}
        if pool is not None:
            row["notes"].append(f"8 到 11 步的 {pool.handed} 次前推分给 {workers} 个进程")
        steps.done(row)
        if t_holder.get("differ"):
            res["inputs_averaged"] = sorted(t_holder["differ"])
        return finish()

    finally:
        if pool is not None:
            pool.close()


def now_rows(c, co, now, comps) -> list[dict]:
    """Each cell's posterior now against the group's centre at presentation (the person before the disease),
    in the group's spread where it varies."""
    B, cov = co.basis, co.v_cov
    sd = np.sqrt(np.maximum(np.einsum("ip,pq,iq->i", B, cov, B), 0.0))
    out = []
    for mg in now:
        i = int(mg.name)
        if not mg.quantiles or not co.present[i]:
            continue
        med = mg.quantiles[len(mg.quantiles) // 2]
        out.append({"cell": c.cells[i], "present": mg.present, "quantiles": mg.quantiles, "before": float(co.centre[i]),
                    "group_sd": float(sd[i]), "shift_sd": (med - float(co.centre[i])) / float(sd[i]) if sd[i] > 0 else None})
    return out


def write(res: dict, out: Path) -> None:
    from . import explain
    done = jsonable(json.loads(json.dumps(jsonable(res), ensure_ascii=False)))
    (out / "result.json").write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "说明.txt").write_text(explain.text(done), encoding="utf-8")


def watchdog(limit_s: float, res: dict, out: Path, progress: Path) -> None:
    """At the time limit: what was done so far is written with the step it was in and the last progress line, then
    the process ends (a single fit can run longer than the limit, so the search's own check may come too late)."""
    import os
    import threading

    def fire():
        lines = progress.read_text(encoding="utf-8").strip().splitlines() if progress.exists() else []
        res["crash"] = (f"超过时限 {limit_s:g} 秒，这一例停下：进度最后一行「{lines[-1] if lines else '（无）'}」；"
                        f"建过的假设 {sum('建假设' in x for x in lines)} 次")
        for _ in range(3):
            try:
                write(dict(res), out)
                break
            except RuntimeError:   # the run changed res while it was being copied: try again
                continue
        os._exit(3)
    t = threading.Timer(limit_s, fire)
    t.daemon = True
    t.start()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.ask")
    ap.add_argument("case", type=Path)
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--people", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--ahead-h", type=float, nargs="*", default=[24.0, 72.0, 168.0])
    ap.add_argument("--audit-budget", type=int, default=64)
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--limit-s", type=float, default=None)
    ap.add_argument("--workers", type=int, default=1, help="processes for the search's passes and steps 8-11's walks (same numbers)")
    ap.add_argument(
        "--search",
        choices=("old", "s12"),
        default="old",
        help=f"old: the search as before; s12: 写法约定 {model_config.CONVENTION} section 12 (stops by name where it is not built)",
    )
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    res: dict = {}
    progress = a.out / "进度.txt"
    progress.write_text("", encoding="utf-8")
    if a.limit_s is not None:
        watchdog(a.limit_s, res, a.out, progress)
    try:
        run(a.case, a.model_root, a.people, a.seed, tuple(a.ahead_h), a.audit_budget, a.cache, res, progress, a.limit_s,
            a.workers, search=a.search)
    except Exception as exc:   # reported by name with where it happened, never hidden
        import traceback
        res["crash"] = f"{type(exc).__name__}: {exc}"
        res["traceback"] = traceback.format_exc()
    write(res, a.out)
    if "crash" in res:
        return 1
    if "case_stop" in res:
        return res["case_stop"]["exit_code"]
    if "unknown_time_stop" in res:
        return res["unknown_time_stop"]["exit_code"]
    return res["s12"]["exit_code"] if "s12" in res else 0


if __name__ == "__main__":
    sys.exit(main())
