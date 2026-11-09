"""三臂比较：读 A、B、C 三份 evaluate 的 JSON，按 case_id 配对，报各臂主指标与区间、成对差，跑 A 终版的冻结考题，
按 CEO 任务书（TASK_CEO_20261109.md）的规则打判定 PASS / HONEST_UNSUPPORTED / FAIL。

命令行（工作目录 experiments/crp_greybox）：

    python -m greybox.compare --a <A.json> --b <B.json> --c <C.json> --a-boxes <A 终版盒子目录>
                              [--exclude-overlap --cases-dir <这三份 JSON 评的那批病例的目录>]

输出：stdout 一个 JSON（全部 ASCII 转义，重定向到文件不受控制台编码影响；人读的表也在里面的 table_md 字段），
stderr 打同一张人读的表（UTF-8）。本脚本自己不写任何文件；唯一的写入是复用的 arm_a/loop.run_unit_tests 在
--a-boxes 目录里重写 _soft_report.jsonl（与 A 臂练习循环每轮写的是同一个文件）。--a-boxes 指到保留集路径会报错。

## 评法（评保留集之前写死，评完不许改）

- 配对：三份 JSON 的 split 必须相同、case_id 集合必须完全相同（不同就报错，不悄悄取交集）；按 case_id 排序后对齐。
- 每臂主指标与 95% 区间：metrics.bootstrap_ci（按病例重抽）。每份 JSON 里的 main_metric 必须等于逐例误差的平均，
  对不上就报错。C 臂必须是 variant = weighted_median（README.md 第 1 节第 2 条：基线 C 取加权中位数，中点曲线只旁报）。
- 成对差 A−B、A−C、B−C：metrics.paired_bootstrap_diff，负 = 前一臂误差小。
- 重抽次数 N_BOOT = 2000、种子 BOOT_SEED = 20261109：与 metrics.py 里各臂区间用的同一对数（metrics.N_BOOT、
  metrics.BOOT_SEED，第一批骨架写定，种子取实验开工日期），在任何保留集结果出来之前写定；这里显式传入、不靠默认值。
- 区间水平 95%：CEO 任务书第 132 行"给95%区间"。
- 判定（规则原文与行号见 RULES；每条判定带出触发它的规则）：
    1. A 臂冻结考题（tests/test_units.py，复用 arm_a/loop.run_unit_tests 的子进程跑法，env CRP_GREYBOX_BOXES）
       pytest 退出码 ≠ 0 → FAIL（第 138 行"硬测试不过"）。
    2. A−C 的 95% 区间整段 > 0（A 误差确定地大于 C）→ FAIL（第 138 行"保留集不如C"；"确定地"按第 132 行：跨 0 = 分不出）。
    3. A−C 区间整段 < 0（A 确定地优于 C）且 A−B 区间不是整段 > 0（A 没有确定地劣于 B）→ PASS（第 136 行 + 第 132 行）。
    4. A−C 区间跨 0（含端点碰 0）→ HONEST_UNSUPPORTED（第 137 行"区间太宽，下不了结论" + 第 132 行）。
    5. A 确定地优于 C、但 A−B 区间整段 > 0（A 确定地劣于 B）：第 136 行不满足、第 138 行也不满足，三条规则没有直接写
       这种情形 → 记 HONEST_UNSUPPORTED，并标 rule_gap = true，把三条原文都列出来，交工头 / CEO 定，不自作主张。
   "病例不够"没有写定的例数门槛，这里不发明一个；病例少的后果就体现在区间宽上（第 4 条）。
- 敏感性分析 --exclude-overlap（旁报，主结论仍用全部病例）：用 corpus/split_check.repo_leaks（split_check 退出码 2
  的同一份判定，import 它，不另写）在整个仓库里找这批病例的 PMCID / PMID；找到的例从三臂一起剔掉，剩下的按同一套评法
  另报一组。本次评估自己的输出（experiments/crp_greybox/results/ 下的文件、以及 --a/--b/--c 三份 JSON）必然带 case_id，
  这些位置的命中不算"在仓库别处能查到"。只报剔掉几例，不报例名、不报 PMCID；剔后那组也不列逐例结果。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EXPERIMENT_ROOT = os.path.dirname(HERE)
if EXPERIMENT_ROOT not in sys.path:
    sys.path.insert(0, EXPERIMENT_ROOT)

from arm_a import loop  # noqa: E402  考题跑法只在 arm_a/loop.run_unit_tests 一处
from corpus import split_check  # noqa: E402  "在仓库别处能查到"只在 split_check.repo_leaks 一处
from greybox import fixture, metrics  # noqa: E402
from greybox.errors import GreyboxError  # noqa: E402
from greybox.sealed import is_sealed_path  # noqa: E402

N_BOOT = metrics.N_BOOT
BOOT_SEED = metrics.BOOT_SEED
CI_LEVEL = 0.95  # CEO 任务书第 132 行；metrics.bootstrap_ci 取 2.5% 与 97.5% 分位
MAIN_C_VARIANT = "weighted_median"
RESULTS_ROOT = os.path.join(EXPERIMENT_ROOT, "results")
CEO_TASK = os.path.join(EXPERIMENT_ROOT, "TASK_CEO_20261109.md")
METRIC_TOL = 1e-9

# CEO 任务书原文（行号 → 原文）。运行时逐字核对文件，对不上就报错。
RULES = {
    132: "比较用按病例的bootstrap（反复重抽病例算差值）给95%区间；区间跨0就算“分不出”，不算赢。",
    136: "- PASS：A臂硬测试全过，保留集主指标优于C，且不劣于B。",
    137: "- HONEST\\_UNSUPPORTED：病例不够或区间太宽，下不了结论，照实写。",
    138: "- FAIL：硬测试不过，或保留集不如C。",
}
REQUIRED_KEYS = ("split", "n_cases", "main_metric", "ci95", "results")
PAIRS = (("A", "B"), ("A", "C"), ("B", "C"))


class CompareError(GreyboxError):
    """三份 JSON 对不上（split、病例集合、主指标），或参数不合法。"""


def check_rule_text(path: str) -> None:
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    for no, text in RULES.items():
        if lines[no - 1].strip() != text:
            raise CompareError(f"{os.path.basename(path)} line {no} is not the rule quoted in compare.RULES")


def load_arm(path: str, arm: str) -> dict:
    with open(path, encoding="utf-8-sig") as fh:
        j = json.load(fh)
    missing = [k for k in REQUIRED_KEYS if k not in j]
    if missing:
        raise CompareError(f"arm {arm} ({path}): missing keys {missing}")
    ids = [r["case_id"] for r in j["results"]]
    if len(ids) != len(set(ids)) or len(ids) != j["n_cases"]:
        raise CompareError(f"arm {arm}: duplicate case ids or n_cases != len(results)")
    errs = np.array([r["abs_log_error"] for r in j["results"]], dtype=float)
    if abs(float(errs.mean()) - j["main_metric"]) > METRIC_TOL:
        raise CompareError(f"arm {arm}: main_metric {j['main_metric']} != mean of per-case errors {errs.mean()}")
    if arm == "C" and j.get("variant") != MAIN_C_VARIANT:
        raise CompareError(f"arm C must be variant {MAIN_C_VARIANT!r} (README.md section 1 item 2), got {j.get('variant')!r}")
    return {"path": path, "split": j["split"], "errors": dict(zip(ids, errs.tolist())), "variant": j.get("variant")}


def align(arms: dict) -> list:
    splits = {a["split"] for a in arms.values()}
    if len(splits) != 1:
        raise CompareError(f"arms were evaluated on different splits: {sorted(splits)}")
    sets = {k: set(a["errors"]) for k, a in arms.items()}
    ref = sets["A"]
    for k, s in sets.items():
        if s != ref:
            raise CompareError(f"arm {k} has a different case set from arm A ({len(s ^ ref)} ids differ)")
    return sorted(ref)


def _ci(mean_lo_hi) -> dict:
    m, lo, hi = mean_lo_hi
    return {"mean": m, "ci95": [lo, hi]}


def summarise(arms: dict, case_ids: list) -> dict:
    if not case_ids:
        raise CompareError("no cases left to compare")
    errs = {k: np.array([a["errors"][c] for c in case_ids]) for k, a in arms.items()}
    per_arm = {k: dict(_ci(metrics.bootstrap_ci(e, N_BOOT, BOOT_SEED)), n_cases=len(e)) for k, e in errs.items()}
    paired = {f"{x}-{y}": _ci(metrics.paired_bootstrap_diff(errs[x], errs[y], N_BOOT, BOOT_SEED)) for x, y in PAIRS}
    return {"n_cases": len(case_ids), "arms": per_arm, "paired": paired}


def _rules(*nos) -> list:
    return [{"line": n, "text": RULES[n]} for n in nos]


def verdict(hard_exit_code: int, paired: dict) -> dict:
    """规则见模块说明"判定"一节。paired 里 A-C、A-B 的 ci95 = [lo, hi]，负 = A 误差小。"""
    ac_lo, ac_hi = paired["A-C"]["ci95"]
    ab_lo, _ = paired["A-B"]["ci95"]
    if hard_exit_code != 0:
        return {"label": "FAIL", "rule_gap": False, "rules": _rules(138),
                "why": f"A 终版冻结考题 pytest 退出码 {hard_exit_code}（0 = 硬测试全过）"}
    if ac_lo > 0:
        return {"label": "FAIL", "rule_gap": False, "rules": _rules(138, 132),
                "why": f"A−C 的 95% 区间 [{ac_lo:.3f}, {ac_hi:.3f}] 整段 > 0：A 误差确定地大于 C"}
    if ac_hi < 0 and not ab_lo > 0:
        return {"label": "PASS", "rule_gap": False, "rules": _rules(136, 132),
                "why": f"硬测试全过；A−C 区间 [{ac_lo:.3f}, {ac_hi:.3f}] 整段 < 0；A−B 区间下端 {ab_lo:.3f} 不 > 0"}
    if not ac_hi < 0:
        return {"label": "HONEST_UNSUPPORTED", "rule_gap": False, "rules": _rules(137, 132),
                "why": f"A−C 区间 [{ac_lo:.3f}, {ac_hi:.3f}] 跨 0：分不出 A 与 C"}
    return {"label": "HONEST_UNSUPPORTED", "rule_gap": True, "rules": _rules(136, 137, 138),
            "why": f"A 确定地优于 C（A−C 区间 [{ac_lo:.3f}, {ac_hi:.3f}]），但确定地劣于 B（A−B 区间下端 {ab_lo:.3f} > 0）；"
                   "第 136、138 行都不命中，规则没写这种情形，交工头 / CEO 定"}


def overlap_case_ids(cases, ignore_paths) -> set:
    """split_check.repo_leaks 的判定；本次评估自己的输出（results/ 与三份输入 JSON）里的命中不算。"""
    ids = {c.case_id: (c.source_pmcid, c.source_pmid) for c in cases}
    hits = split_check.repo_leaks(ids, split_check.REPO_ROOT)
    ignore = {os.path.normcase(os.path.abspath(p)) for p in ignore_paths}
    results_root = os.path.normcase(os.path.abspath(RESULTS_ROOT)) + os.sep

    def counts(p):
        q = os.path.normcase(os.path.abspath(p))
        return q not in ignore and not q.startswith(results_root)

    return {cid for cid, paths in hits.items() if any(counts(p) for p in paths)}


def hard_tests(a_boxes: str) -> dict:
    if is_sealed_path(a_boxes):
        raise CompareError(f"--a-boxes {a_boxes} looks like a sealed path; compare writes nothing there")
    r = loop.run_unit_tests(a_boxes)
    return {"boxes": a_boxes, "pytest_exit_code": r["exit_code"], "passed": r["exit_code"] == 0,
            "soft_deviations": len(r["soft"]), "stdout_tail": r["stdout"][-2000:]}


def table(block: dict, title: str, variant_c: str) -> list:
    rows = [f"### {title}（{block['n_cases']} 例）", "", "| 臂 | 主指标 | 95% 区间 |", "| --- | --- | --- |"]
    for k, v in block["arms"].items():
        name = f"C（{variant_c}）" if k == "C" else k
        rows.append(f"| {name} | {v['mean']:.3f} | {v['ci95'][0]:.3f}–{v['ci95'][1]:.3f} |")
    rows += ["", "| 成对差（负 = 前者误差小） | 平均 | 95% 区间 | 跨 0 |", "| --- | --- | --- | --- |"]
    for k, v in block["paired"].items():
        lo, hi = v["ci95"]
        rows.append(f"| {k.replace('-', '−')} | {v['mean']:+.3f} | {lo:+.3f} – {hi:+.3f} | {'是' if lo <= 0 <= hi else '否'} |")
    vd = block["verdict"]
    rows += ["", f"**判定：{vd['label']}**" + ("（规则没写这种情形）" if vd["rule_gap"] else ""), f"- 为什么：{vd['why']}"]
    rows += [f"- 触发规则（TASK_CEO_20261109.md 第 {r['line']} 行）：{r['text']}" for r in vd["rules"]]
    return rows + [""]


def compare(a_path, b_path, c_path, a_boxes, exclude_overlap: bool, cases_dir) -> dict:
    if exclude_overlap and cases_dir is None:
        raise CompareError("--exclude-overlap needs --cases-dir (PMCID / PMID come from the fixtures)")
    if not exclude_overlap and cases_dir is not None:
        raise CompareError("--cases-dir is only used with --exclude-overlap")
    check_rule_text(CEO_TASK)
    arms = {"A": load_arm(a_path, "A"), "B": load_arm(b_path, "B"), "C": load_arm(c_path, "C")}
    case_ids = align(arms)
    hard = hard_tests(a_boxes)
    main = summarise(arms, case_ids)
    main["verdict"] = verdict(hard["pytest_exit_code"], main["paired"])
    out = {"split": arms["A"]["split"], "n_cases": len(case_ids),
           "inputs": {k: a["path"] for k, a in arms.items()}, "c_variant": arms["C"]["variant"],
           "bootstrap": {"n_boot": N_BOOT, "seed": BOOT_SEED, "ci_level": CI_LEVEL},
           "a_hard_tests": hard, "main": main, "exclude_overlap": None}
    lines = ["## 三臂比较", "", f"- 病例集：{out['split']}，配对 {len(case_ids)} 例；bootstrap {N_BOOT} 次、种子 {BOOT_SEED}",
             f"- A 终版冻结考题：pytest 退出码 {hard['pytest_exit_code']}（{'硬测试全过' if hard['passed'] else '有硬测试不过'}）", ""]
    lines += table(main, "主结论：全部病例", arms["C"]["variant"])
    if exclude_overlap:
        cases = fixture.load_cases(cases_dir)
        if sorted(c.case_id for c in cases) != case_ids:
            raise CompareError("--cases-dir does not hold exactly the compared cases")
        overlap = overlap_case_ids(cases, [a_path, b_path, c_path])
        kept = [c for c in case_ids if c not in overlap]
        side = summarise(arms, kept)
        side["verdict"] = verdict(hard["pytest_exit_code"], side["paired"])
        side["n_excluded"] = len(overlap)
        out["exclude_overlap"] = side
        lines += [f"- 敏感性（旁报）：剔掉在仓库别处能查到的 {len(overlap)} 例（split_check.repo_leaks 同一判定）", ""]
        lines += table(side, "旁报：剔除重叠后", arms["C"]["variant"])
    out["table_md"] = "\n".join(lines)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="three-arm comparison and PASS / HONEST_UNSUPPORTED / FAIL verdict")
    ap.add_argument("--a", required=True, help="A 臂 greybox.evaluate 的 JSON")
    ap.add_argument("--b", required=True, help="B 臂 greybox.evaluate 的 JSON")
    ap.add_argument("--c", required=True, help="C 臂 arm_c.evaluate --variant weighted_median 的 JSON")
    ap.add_argument("--a-boxes", required=True, help="A 臂终版盒子目录（跑冻结考题）")
    ap.add_argument("--exclude-overlap", action="store_true", help="另报剔除'在仓库别处能查到'的例之后的一组")
    ap.add_argument("--cases-dir", help="与 --exclude-overlap 同用：三份 JSON 评的那批病例的目录（读 PMCID / PMID）")
    args = ap.parse_args(argv)
    out = compare(args.a, args.b, args.c, args.a_boxes, args.exclude_overlap, args.cases_dir)
    print(json.dumps(out, ensure_ascii=True))
    sys.stderr.reconfigure(encoding="utf-8")
    print(out["table_md"], file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
