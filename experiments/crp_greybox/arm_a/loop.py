"""A 臂"跑练习病例 → 失败报告 → 读改"循环的骨架（第一批只搭接口，不跑）。

A1（control_points）与 A2（nn）共用这份代码，各放各的 weights/ 与 edit_log.md。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
EXPERIMENT_ROOT = os.path.dirname(HERE)
if EXPERIMENT_ROOT not in sys.path:
    sys.path.insert(0, EXPERIMENT_ROOT)

from greybox import constraints, evaluate, fixture, sealed  # noqa: E402,F401
from greybox.boxes import load_box_set  # noqa: E402
from greybox.sealed import assert_not_sealed, load_practice_cases  # noqa: E402  守卫只在 greybox/sealed.py 定义

BRANCHES = {"A1": ("A1_control_points", "control_points"), "A2": ("A2_nn", "nn")}
FORMS = ("control_points", "nn")
EDIT_LOG_FIELDS = ("round", "form", "box", "target", "before", "after", "reason")
WORST_N = 5


def branch_dir(branch: str) -> str:
    if branch not in BRANCHES:
        raise KeyError(f"branch must be one of {list(BRANCHES)}")
    return os.path.join(HERE, BRANCHES[branch][0])


def weights_dir(branch: str, version: int) -> str:
    return os.path.join(branch_dir(branch), "weights", f"v{version:03d}")


def run_unit_tests(boxes_dir: str) -> dict:
    """在子进程里跑冻结考题，返回退出码与输出（软测试偏差在 CRP_GREYBOX_SOFT_REPORT 指定的文件里）。"""
    report = os.path.join(boxes_dir, "_soft_report.jsonl")
    if os.path.exists(report):
        os.remove(report)
    # 子进程输出的编码在这里钉死为 UTF-8，父进程按字节收、在本线程里严格解码：
    # 不能用 text=True（按父进程 locale 解码，Windows 中文系统是 cp936；子进程若写 UTF-8，解码错误发生在
    # subprocess 的读线程里，CPython 只打印回溯、把 stdout 置 None，调用方拿到 None，2026-11-10 B 臂编排器因此崩）。
    # 严格解码失败就在这里抛 UnicodeDecodeError，不吞。返回值的形只在这里定义：stdout / stderr 总是 str。
    env = dict(os.environ, CRP_GREYBOX_BOXES=boxes_dir, CRP_GREYBOX_SOFT_REPORT=report, PYTHONIOENCODING="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", os.path.join(EXPERIMENT_ROOT, "tests", "test_units.py"), "-q", "-rA", "-p", "no:cacheprovider"],
        env=env, capture_output=True,
    )
    # 换行与 text=True 相同（通用换行：\r\n 与 \r 都成 \n），否则 Windows 上写进文本模式的文件会变成 \r\r\n。
    stdout = proc.stdout.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    stderr = proc.stderr.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    soft = []
    if os.path.exists(report):
        with open(report, encoding="utf-8") as fh:
            soft = [json.loads(line) for line in fh if line.strip()]
    return {"exit_code": proc.returncode, "stdout": stdout, "stderr": stderr, "soft": soft}


def run_practice(branch: str, version: int, practice_dir: str) -> str:
    """跑一版盒子：硬约束扫描、考题、练习病例；写失败报告，返回报告路径。硬约束违反直接抛错。"""
    assert_not_sealed(practice_dir)
    wdir = weights_dir(branch, version)
    boxes = load_box_set(wdir)
    expected_form = BRANCHES[branch][1]
    forms = {boxes.liver.form} | {b.form for b in boxes.diseases.values()}
    if forms != {expected_form}:
        raise ValueError(f"{wdir}: branch {branch} must use form {expected_form} only, found {sorted(forms)}")
    scan = constraints.check_box_set(boxes)
    tests = run_unit_tests(wdir)
    cases = load_practice_cases(practice_dir)
    ev = evaluate.evaluate_cases(boxes, cases)
    worst = sorted(ev["results"], key=lambda r: -r.abs_log_error)[:WORST_N]

    lines = [f"# {branch} v{version:03d} 练习报告", "", f"- 硬约束扫描：通过（{json.dumps(scan, ensure_ascii=False)}）",
             f"- 考题：pytest 退出码 {tests['exit_code']}（0 = 硬测试全过）",
             f"- 练习病例 {ev['n_cases']} 例，主指标 {ev['main_metric']:.3f}，95% 区间 {ev['ci95'][0]:.3f}–{ev['ci95'][1]:.3f}", "",
             "## 软测试偏差", ""]
    lines += [f"- {json.dumps(s, ensure_ascii=False)}" for s in tests["soft"]] or ["- （无记录）"]
    lines += ["", "## 每例误差", "", "| case_id | 诊断 | z1 | z2 | 误差 |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| {r.case_id} | {r.diagnosis_key} | {r.z1:.2f} | {r.z2:.2f} | {r.abs_log_error:.3f} |" for r in ev["results"]]
    lines += ["", f"## 最差 {WORST_N} 例：预测与实测并排", ""]
    for r in worst:
        lines.append(f"### {r.case_id}（{r.diagnosis_key}）")
        lines.append("| 小时 | 实测 mg/L | 预测 mg/L |")
        lines.append("| --- | --- | --- |")
        lines += [f"| {t:g} | {o:g} | {p:.1f} |" for t, o, p in zip(r.times_h, r.observed_mg_l, r.predicted_mg_l)]
        lines.append("")
    lines += ["## 考题输出", "", "```", tests["stdout"][-6000:], "```"]
    out_dir = os.path.join(branch_dir(branch), "reports")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"v{version:03d}.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def append_edit_log(branch: str, entry: dict) -> None:
    """记一条改动。必填 EDIT_LOG_FIELDS；form 必须是 control_points 或 nn；
    form 与本支默认不同时（换形）必须带 form_change_reason。"""
    missing = [k for k in EDIT_LOG_FIELDS if k not in entry]
    if missing:
        raise ValueError(f"edit log entry missing {missing}")
    if entry["form"] not in FORMS:
        raise ValueError(f"form must be one of {FORMS}")
    if entry["form"] != BRANCHES[branch][1] and not str(entry.get("form_change_reason", "")).strip():
        raise ValueError("switching form requires form_change_reason (see arm_a/README.md escalation rule)")
    if not str(entry["reason"]).strip():
        raise ValueError("reason must be a sentence")
    record = dict(entry, logged_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    path = os.path.join(branch_dir(branch), "edit_log.md")
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n```json\n" + json.dumps(record, ensure_ascii=False, indent=1) + "\n```\n")
