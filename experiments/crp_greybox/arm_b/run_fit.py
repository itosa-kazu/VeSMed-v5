"""B 臂整晚跑法：每个起点一个子进程并行拟合 → 每个起点写盒子目录 → 网格扫描 + 冻结考题（复用 arm_a/loop.py 的跑法）
→ 练习指标 + bootstrap → 选终版 → 写 REPORT_practice.md 第 2 节起。最后一行打 ARM_B_DONE <练习主指标> 或 ARM_B_FAIL <原因>。

    python arm_b/run_fit.py --maxiter N --deadline 2026-11-10T06:30:00+09:00 [--out-root DIR] [--starts 0,1,...]
    python arm_b/run_fit.py --worker K --maxiter N --deadline ... --out-root DIR   （由上面那条自己起，不手动跑）
    python arm_b/run_fit.py <同上第一条的参数> --examine-only   （不拟合：只把已有的拟合产物查评、选终版、写报告）

out-root 下：weights/start_<k>/（六个盒子文件 + 考题的 _soft_report.jsonl）、weights/final/（只六个盒子文件）、
fit_records/start_<k>.json、fit_log.txt、fit_worker_<k>.log、REPORT_practice.md。
练习病例只经 greybox/sealed.py 的 load_practice_cases 读（保留集守卫）；本脚本没有读保留集的入口。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
EXPERIMENT_ROOT = os.path.dirname(HERE)
if EXPERIMENT_ROOT not in sys.path:
    sys.path.insert(0, EXPERIMENT_ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import fit  # noqa: E402
from arm_a.loop import run_unit_tests  # noqa: E402  冻结考题的子进程跑法只在 arm_a/loop.py 定义
from greybox import constraints, evaluate, metrics  # noqa: E402
from greybox.boxes import load_box_set  # noqa: E402
from greybox.sealed import load_practice_cases  # noqa: E402

JST = timezone(timedelta(hours=9))
V000_DIR = os.path.join(EXPERIMENT_ROOT, "arm_a", "A1_control_points", "weights", "v000")
PRACTICE_DIR = os.path.join(EXPERIMENT_ROOT, "corpus", "practice")
BOX_FILES = ("liver.json",) + tuple(f"disease_{k}.json" for k in fit.DISEASE_BOX_KEYS)
WORST_N = 5
# 实现者拟合开始前写死的保留集预测：2026-11-10 00:1x JST 交回的 HANDBACK 第 7 条原文，一字不改（报告第 7 节原样带上）。
PREDICTION_SOURCE = r"C:\Users\wangw\.yakuai\briefs\vesmed_crp_greybox_arm_b_20261109_HANDBACK.md"
PREREGISTERED_PREDICTION = (
    "我的保留集预测（现在写死，之后不改）：B 终版保留集主指标 1.30（80% 区间 1.00–1.65）；终版大概率是 v000 起点。"
    "B 相对 A1：B − A1 = +0.05，成对区间跨 0（分不出，即 A≈B）；B 相对 C：B − C = −0.15，区间大概率也跨 0。"
)


def now_jst() -> str:
    return datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S JST")


def append_log(path: str, line: str) -> None:
    """几个进程往同一个 fit_log.txt 追加：用旁边的 .lock 文件的字节锁排队，一行一行写。"""
    lock_path = path + ".lock"
    with open(lock_path, "a+b") as lk:
        if os.name == "nt":
            import msvcrt

            lk.seek(0)
            msvcrt.locking(lk.fileno(), msvcrt.LK_LOCK, 1)
            try:
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write(f"{now_jst()} {line}\n")
            finally:
                lk.seek(0)
                msvcrt.locking(lk.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lk.fileno(), fcntl.LOCK_EX)
            try:
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write(f"{now_jst()} {line}\n")
            finally:
                fcntl.flock(lk.fileno(), fcntl.LOCK_UN)


def start_label(k: int) -> str:
    return "A1 v000" if k == 0 else f"random seed {fit.RANDOM_START_SEEDS[k - 1]}"


def start_vector(template, k: int):
    if k == 0:
        x, _, _ = fit.pack(template)
        return x
    if not (1 <= k <= fit.N_RANDOM_STARTS):
        raise ValueError(f"start {k} not in 0..{fit.N_RANDOM_STARTS}")
    return fit.random_start(template, fit.RANDOM_START_SEEDS[k - 1])


# ------------------------------------------------------------------ worker


def worker(k: int, maxiter: int, deadline_epoch: float, out_root: str) -> int:
    log_path = os.path.join(out_root, "fit_log.txt")

    def log(line):
        append_log(log_path, line)
        print(line, flush=True)

    template = load_box_set(V000_DIR)
    cases = load_practice_cases(PRACTICE_DIR)
    problem = fit.PracticeProblem.from_cases(cases)
    x0 = start_vector(template, k)
    _, bounds, names = fit.pack(template)
    label = start_label(k)
    log(f"start {k} ({label}) begin: {len(names)} parameters, maxiter {maxiter}, pid {os.getpid()}")
    r = fit.fit_one_start(x0, names, bounds, template, problem, maxiter=maxiter, deadline_epoch=deadline_epoch,
                          log=log, start=k, label=label)
    prov = f"Start {k} ({label}); stop: {r.stop_reason}; fitted {now_jst()}."
    box_dir = os.path.join(out_root, "weights", f"start_{k}")
    fit.write_box_dir(fit.unpack(r.x, names, template, prov), box_dir)
    rec_dir = os.path.join(out_root, "fit_records")
    os.makedirs(rec_dir, exist_ok=True)
    with open(os.path.join(rec_dir, f"start_{k}.json"), "w", encoding="utf-8") as fh:
        json.dump({"start": k, "label": label, "f0": r.f0, "f": r.f, "main_metric": r.main_metric,
                   "soft_sum": r.soft_sum, "n_iter": r.n_iter, "n_fun": r.n_fun, "n_restarts": r.n_restarts,
                   "stop_reason": r.stop_reason, "seconds": r.seconds, "names": names, "x0": r.x0.tolist(),
                   "x": r.x.tolist(), "history": r.history}, fh, ensure_ascii=False, indent=1)
    log(f"start {k} ({label}) end: f {r.f0:.5f} -> {r.f:.5f}, main {r.main_metric:.5f}, iters {r.n_iter}, "
        f"objective calls {r.n_fun}, restarts {r.n_restarts}, {r.seconds:.0f}s; {r.stop_reason}")
    return 0


# ------------------------------------------------------------------ 拟合后：查、评、选、写报告


def failed_tests(stdout: str) -> list:
    return [ln.split(" ", 1)[1].split(" - ")[0] for ln in stdout.splitlines() if ln.startswith("FAILED ")]


def worker_log_last_line(out_root: str, k: int) -> str:
    """worker 崩了时 fit_worker_<k>.log 的最后一行（Python 回溯的最后一行就是异常与消息），写进 FAIL 的原因。"""
    path = os.path.join(out_root, f"fit_worker_{k}.log")
    if not os.path.isfile(path):
        return f"fit_worker_{k}.log missing"
    with open(path, encoding="utf-8") as fh:
        lines = [ln.strip() for ln in fh if ln.strip()]
    return f"fit_worker_{k}.log last line: {lines[-1]}" if lines else f"fit_worker_{k}.log empty"


def examine_start(k: int, out_root: str, cases) -> dict:
    """一个起点的终点：网格扫描、冻结考题（子进程）、练习指标。任何异常都记进结果（带原因），不丢。"""
    box_dir = os.path.join(out_root, "weights", f"start_{k}")
    rec_path = os.path.join(out_root, "fit_records", f"start_{k}.json")
    out = {"start": k, "label": start_label(k), "box_dir": box_dir}
    if not os.path.isfile(rec_path):
        out["status"] = "FAIL"
        out["reason"] = f"worker wrote no fit record; {worker_log_last_line(out_root, k)}"
        return out
    with open(rec_path, encoding="utf-8") as fh:
        out["record"] = json.load(fh)
    boxes = load_box_set(box_dir)
    try:
        out["scan"] = constraints.check_box_set(boxes)
    except constraints.HardConstraintViolation as exc:
        out["scan"] = None
        out["scan_error"] = str(exc)
    try:
        tests = run_unit_tests(box_dir)
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError) as exc:
        # 考题子进程起不来或输出读不出：这个起点记 FAIL 带原因（不当 PASS、不丢），其余起点照查。
        out["status"] = "FAIL"
        out["reason"] = f"frozen tests could not be run: {type(exc).__name__}: {exc}".replace("\n", " ")
        return out
    out["pytest_exit"] = tests["exit_code"]
    out["failed_tests"] = failed_tests(tests["stdout"])
    out["soft"] = tests["soft"]
    out["pytest_tail"] = tests["stdout"][-3000:]
    ev = evaluate.evaluate_cases(boxes, cases)
    out["eval"] = ev
    hard_ok = out["scan"] is not None and tests["exit_code"] == 0
    out["status"] = "PASS" if hard_ok else "FAIL"
    if not hard_ok:
        why = []
        if out["scan"] is None:
            why.append(f"grid scan: {out['scan_error']}")
        if tests["exit_code"] != 0:
            why.append(f"pytest exit {tests['exit_code']}: {', '.join(out['failed_tests']) or 'see output'}")
        out["reason"] = "; ".join(why)
    return out


def per_diagnosis(results) -> dict:
    d = defaultdict(list)
    for r in results:
        d[r.diagnosis_key].append(r.abs_log_error)
    return {k: (float(np.mean(v)), len(v)) for k, v in sorted(d.items())}


def write_report(out_root: str, meta: dict, starts: list, final, v000_eval) -> str:
    path = os.path.join(out_root, "REPORT_practice.md")
    head = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        cut = text.find("\n## 2.")
        head = text if cut < 0 else text[:cut]
    else:
        head = ("# B 臂（梯度拟合）练习报告\n\n## 1. λ 与理由（拟合前写定）\n\n"
                f"- λ = SOFT_PENALTY_WEIGHT = {fit.SOFT_PENALTY_WEIGHT:.6f}\n- {fit.SOFT_PENALTY_WEIGHT_REASON}\n")
    L = [head.rstrip("\n"), ""]
    L += ["## 2. 起点、种子、预算", "",
          f"- 起点 {len(meta['starts'])} 个：0 = A1 v000；1–{fit.N_RANDOM_STARTS} = 随机，种子 {list(fit.RANDOM_START_SEEDS)}"
          "（抽法与每条理由见 arm_b/fit.py 顶部）。",
          f"- 每起点 maxiter {meta['maxiter']}，硬截止 {meta['deadline']}；L-BFGS-B，梯度 = z 固定处前向差分（步长 {fit.FD_STEP}）。",
          f"- 拟合开始 {meta['began']}，全部起点结束 {meta['fits_done']}（报告写出的时刻记在 fit_log.txt，"
          "不进报告：同一份拟合产物查评两次，报告逐字节相同）。",
          f"- 解释器 {sys.executable}；PYTHONPATH {os.environ.get('PYTHONPATH', '')}。", ""]
    L += ["## 3. 每个起点", "",
          "| 起点 | 来历 | 目标 起→终 | 练习主指标 | 软偏差和 | 迭代 | 目标调用 | 重启 | 秒 | 停因 | 硬考题 |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    total_calls = 0
    total_sec = 0.0
    for s in starts:
        rec = s.get("record")
        if rec is None:
            L.append(f"| {s['start']} | {s['label']} | — | — | — | — | — | — | — | {s.get('reason', '')} | FAIL |")
            continue
        total_calls += rec["n_fun"]
        total_sec += rec["seconds"]
        ev = s["eval"]
        hard = "PASS" if s["status"] == "PASS" else f"FAIL（{s.get('reason', '')}）"
        L.append(f"| {s['start']} | {s['label']} | {rec['f0']:.4f} → {rec['f']:.4f} | {ev['main_metric']:.4f} "
                 f"（{ev['ci95'][0]:.3f}–{ev['ci95'][1]:.3f}） | {rec['soft_sum']:.3f} | {rec['n_iter']} | {rec['n_fun']} | "
                 f"{rec['n_restarts']} | {rec['seconds']:.0f} | {rec['stop_reason']} | {hard} |")
    L += ["", f"- 目标函数调用合计 {total_calls} 次（每次 = 一次完整目标 + 一次 z 固定的有限差分梯度），"
          f"各起点拟合时长合计 {total_sec / 3600:.2f} 小时（并行，墙钟见第 2 节）。", ""]
    L += ["## 4. 终版取哪个、为什么", ""]
    if final is None:
        L += ["- **FAIL**：没有一个起点的终点通过全部硬考题与网格扫描，weights/final/ 不写。各起点挂在哪条见第 3、5 节。", ""]
    else:
        L += [f"- 终版 = 起点 {final['start']}（{final['label']}）：硬考题全过的起点里练习主指标最低"
              f"（{final['eval']['main_metric']:.4f}）。六个盒子文件复制到 weights/final/。", ""]
    L += ["## 5. 硬考题与网格扫描", ""]
    for s in starts:
        if s.get("record") is None:
            continue
        scan = s["scan"]
        scan_txt = (f"通过，阻断 = 1 时推的响应最多剩 {scan['liver']['max_block_residual_fraction']:.4f}" if scan
                    else f"违反：{s['scan_error']}")
        L.append(f"- 起点 {s['start']}：网格扫描 {scan_txt}；pytest 退出码 {s['pytest_exit']}"
                 f"{'；挂了 ' + ', '.join(s['failed_tests']) if s['failed_tests'] else ''}。")
    L += [""]
    if final is not None:
        L += ["终版的 pytest 输出末尾：", "", "```", final["pytest_tail"].strip()[-2500:], "```", ""]
    L += ["## 6. 软题偏差（终版；偏差 = 对数单位，区间内 = 0，见 fit.soft_deviation）", ""]
    if final is not None:
        L += ["| 题 | 期望 | 观测 | 在范围内 | 偏差 |", "| --- | --- | --- | --- | --- |"]
        for r in final["soft"]:
            obs = r["observed"]
            obs_txt = f"{obs:.3f}" if isinstance(obs, (int, float)) else str(obs)
            L.append(f"| {r['test']} | {r['expected']} | {obs_txt} | {r['within_expectation']} | {fit.soft_deviation(r):.3f} |")
        L += [""]
    L += ["## 7. 保留集预测（模板；保留集只由工头在三臂同时评时跑一次，本脚本不碰）", ""]
    v_errs = [r.abs_log_error for r in v000_eval["results"]]
    L.append(f"- A1 v000 练习主指标 {v000_eval['main_metric']:.4f}（{v000_eval['ci95'][0]:.3f}–{v000_eval['ci95'][1]:.3f}）。")
    if final is not None:
        f_errs = [r.abs_log_error for r in final["eval"]["results"]]
        d, lo, hi = metrics.paired_bootstrap_diff(f_errs, v_errs)
        L.append(f"- B 终版练习主指标 {final['eval']['main_metric']:.4f}（{final['eval']['ci95'][0]:.3f}–"
                 f"{final['eval']['ci95'][1]:.3f}）；与 v000 的成对差（B − v000）{d:+.4f}，95% 区间 {lo:+.4f} 到 {hi:+.4f}。")
    L += [f"- 实现者拟合开始前写死的保留集预测（{PREDICTION_SOURCE} 第 7 条原文，此处不改）：", "",
          f"  > {PREREGISTERED_PREDICTION}", ""]
    if final is not None:
        res = final["eval"]["results"]
        L += ["## 8. 按诊断分（终版，练习集）", "", "| 诊断 | 例数 | 平均误差 | v000 |", "| --- | --- | --- | --- |"]
        pd_f = per_diagnosis(res)
        pd_v = per_diagnosis(v000_eval["results"])
        for key, (m, n) in pd_f.items():
            L.append(f"| {fit.DISEASE_NAMES.get(key, key)} | {n} | {m:.3f} | {pd_v[key][0]:.3f} |")
        L += ["", "| case_id | 诊断 | z1 | z2 | 误差 |", "| --- | --- | --- | --- | --- |"]
        L += [f"| {r.case_id} | {r.diagnosis_key} | {r.z1:.2f} | {r.z2:.2f} | {r.abs_log_error:.3f} |" for r in res]
        L += ["", f"## 9. 最差 {WORST_N} 例（终版）：预测与实测并排", ""]
        for r in sorted(res, key=lambda r: -r.abs_log_error)[:WORST_N]:
            L += [f"### {r.case_id}（{r.diagnosis_key}，误差 {r.abs_log_error:.3f}）", "", "| 小时 | 实测 mg/L | 预测 mg/L |",
                  "| --- | --- | --- |"]
            L += [f"| {t:g} | {o:g} | {p:.1f} |" for t, o, p in zip(r.times_h, r.observed_mg_l, r.predicted_mg_l)]
            L.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    return path


RUN_HEADER = "=== arm B run: "
_STAMP_LEN = len("2026-11-10 00:14:07 JST")


def run_settings(starts: list, maxiter: int, deadline: str) -> str:
    """拟合运行的设定在 fit_log.txt 头行里的写法（写与读都用这一处）。"""
    return f"starts {starts}, maxiter {maxiter}, deadline {deadline}, lambda {fit.SOFT_PENALTY_WEIGHT:.6f}"


def fit_times_from_log(log_path: str, starts: list, maxiter: int, deadline: str):
    """只查评选用：在 fit_log.txt 里找最后一次拟合运行的头行，核它的设定与命令行一致、每个起点的 worker 都退出了；
    返回（拟合开始时刻, 最后一个 worker 退出时刻）。对不上就报错，不拿别的运行的拟合充数。"""
    if not os.path.isfile(log_path):
        raise FileNotFoundError(f"{log_path}: no fit log, nothing to examine")
    with open(log_path, encoding="utf-8") as fh:
        lines = [ln.rstrip("\n") for ln in fh]
    heads = [i for i, ln in enumerate(lines) if ln[_STAMP_LEN + 1:].startswith(RUN_HEADER)]
    if not heads:
        raise ValueError(f"{log_path}: no '{RUN_HEADER.strip()}' line")
    i0 = heads[-1]
    want = RUN_HEADER + run_settings(starts, maxiter, deadline) + ","
    if not lines[i0][_STAMP_LEN + 1:].startswith(want):
        raise ValueError(f"{log_path}: last fit run was '{lines[i0][_STAMP_LEN + 1:]}', command line says '{want}'")
    exited = {}
    for ln in lines[i0 + 1:]:
        body = ln[_STAMP_LEN + 1:]
        for k in starts:
            if body.startswith(f"worker {k} exited with code "):
                exited[k] = ln[:_STAMP_LEN]
    missing = [k for k in starts if k not in exited]
    if missing:
        raise ValueError(f"{log_path}: workers {missing} of the last fit run never exited; fits not finished")
    return lines[i0][:_STAMP_LEN], max(exited.values())


def orchestrate(args) -> int:
    out_root = os.path.abspath(args.out_root)
    os.makedirs(out_root, exist_ok=True)
    log_path = os.path.join(out_root, "fit_log.txt")
    starts = [int(s) for s in args.starts.split(",")]
    if args.examine_only:
        began, fits_done = fit_times_from_log(log_path, starts, args.maxiter, args.deadline)
        append_log(log_path, f"=== arm B examine-only (no fitting; fits of the run that began {began}): starts {starts}, "
                             f"orchestrator pid {os.getpid()}")
    else:
        began, fits_done = fit_all(args, out_root, log_path, starts)
    return examine_and_select(args, out_root, log_path, starts, began, fits_done)


def fit_all(args, out_root: str, log_path: str, starts: list):
    """每个起点一个 worker 子进程并行拟合，等全部退出；返回（开始时刻, 全部结束时刻）。"""
    deadline_epoch = datetime.fromisoformat(args.deadline).timestamp()
    began = now_jst()
    append_log(log_path, f"{RUN_HEADER}{run_settings(starts, args.maxiter, args.deadline)}, orchestrator pid {os.getpid()}")
    procs = {}
    for k in starts:
        wlog = open(os.path.join(out_root, f"fit_worker_{k}.log"), "w", encoding="utf-8")
        cmd = [sys.executable, os.path.abspath(__file__), "--worker", str(k), "--maxiter", str(args.maxiter),
               "--deadline", args.deadline, "--out-root", out_root, "--starts", args.starts]
        procs[k] = (subprocess.Popen(cmd, stdout=wlog, stderr=subprocess.STDOUT, cwd=EXPERIMENT_ROOT,
                                     env=dict(os.environ, PYTHONIOENCODING="utf-8")), wlog)
        print(f"started worker {k} pid {procs[k][0].pid}", flush=True)
    for k, (p, wlog) in procs.items():
        code = p.wait()
        wlog.close()
        append_log(log_path, f"worker {k} exited with code {code}")
        print(f"worker {k} exited {code}", flush=True)
    return began, now_jst()


def examine_and_select(args, out_root: str, log_path: str, starts: list, began: str, fits_done: str) -> int:
    """逐起点查评（网格扫描、冻结考题、练习指标），选硬考题全过里练习最好的写 weights/final，写报告，打末行。"""
    cases = load_practice_cases(PRACTICE_DIR)
    examined = []
    for k in starts:
        s = examine_start(k, out_root, cases)
        examined.append(s)
        append_log(log_path, f"start {k} examined: {s['status']} {s.get('reason', '')} "
                             f"practice {s['eval']['main_metric']:.4f}" if "eval" in s else
                   f"start {k} examined: {s['status']} {s.get('reason', '')}")
    passing = [s for s in examined if s["status"] == "PASS"]
    final = min(passing, key=lambda s: s["eval"]["main_metric"]) if passing else None
    final_dir = os.path.join(out_root, "weights", "final")
    if final is not None:
        if os.path.isdir(final_dir):
            shutil.rmtree(final_dir)
        os.makedirs(final_dir)
        for name in BOX_FILES:
            shutil.copyfile(os.path.join(final["box_dir"], name), os.path.join(final_dir, name))
        load_box_set(final_dir)  # 终版目录 load_box_set 能直接读
    v000_eval = evaluate.evaluate_cases(load_box_set(V000_DIR), cases)
    meta = {"starts": starts, "maxiter": args.maxiter, "deadline": args.deadline, "began": began, "fits_done": fits_done}
    report = write_report(out_root, meta, examined, final, v000_eval)
    append_log(log_path, f"report written: {report}")
    if final is None:
        fails = "; ".join(f"start {s['start']}: {s.get('reason', '')}" for s in examined)
        print(f"ARM_B_FAIL no start passed all hard tests ({fails})", flush=True)
        return 1
    print(f"ARM_B_DONE {final['eval']['main_metric']:.4f}", flush=True)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="arm B: multi-start L-BFGS-B fit of the control-point boxes")
    ap.add_argument("--maxiter", type=int, required=True)
    ap.add_argument("--deadline", required=True, help="ISO time with offset, e.g. 2026-11-10T06:30:00+09:00")
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--starts", required=True, help="comma list of start numbers (0 = v000, 1.. = random seeds)")
    ap.add_argument("--worker", type=int)
    ap.add_argument("--examine-only", action="store_true",
                    help="no workers, no fitting: examine the fit_records / weights/start_<k> already in --out-root "
                         "(the fit_log.txt header of the last run must match --starts/--maxiter/--deadline), "
                         "select, write weights/final and the report")
    args = ap.parse_args(argv)
    if args.examine_only and args.worker is not None:
        ap.error("--examine-only and --worker exclude each other")
    sys.stdout.reconfigure(encoding="utf-8")
    if args.worker is not None:
        deadline_epoch = datetime.fromisoformat(args.deadline).timestamp()
        return worker(args.worker, args.maxiter, deadline_epoch, os.path.abspath(args.out_root))
    try:
        return orchestrate(args)
    except Exception as exc:
        # 不吞：完整回溯打进日志、退出码 2；最后一行仍是 ARM_B_FAIL（工头按最后一行判）。
        print(fit.format_exception(exc), flush=True)
        print(f"ARM_B_FAIL orchestrator error: {type(exc).__name__}: {exc}".replace("\n", " "), flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
