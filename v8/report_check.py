"""The read-check of a whole model directory, for Gemini (cells, population, fluxes, background).

    python -m v8.report_check <model dir> --out <dir> --tag 第三趟末

Writes three plain-text files: 读核结果_<tag>.txt (every problem, one line each,
``file:line: where: what``, sorted by file; warnings apart), 名字表_<tag>.txt
(cells, axes, background inputs, what each file writes) and
这一批没核的段.txt (sections this batch does not check, with item counts).
Nothing in the model files is changed.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from . import domain_warn, model_config
from .background_schema import Model, load
from .flux_schema import block_items
from .problems import render
from .report_schema import kind_of, name_report, table
from .yaml_load import YMap, YSeq

# Display only: rough labels for the kinds of problem this batch adds (the rest as in report_schema).
MORE_KINDS = (
    (r"只用于|专用于|是给 linear 格的", "op 与格的种类对不上"),
    (r"认不出的顶层段", "认不出的顶层段"),
    (r"本文件却没有通路写它|不在本文件的 variables_written 里|却缺 variables_written", "variables_written 对不上"),
    (r"互相读成了环", "背景先验读成了环"), (r"^这里只能读|是格；这里只能读", "背景先验读了格"),
)


def kind(message: str) -> str:
    for pattern, label in MORE_KINDS:
        if re.search(pattern, message):
            return label
    return kind_of(message)


def check_report(m: Model, tag: str) -> str:
    tree = m.loaded.tree
    kinds = Counter(kind(p.message) for p in m.problems)
    out = [f"读核结果（{tag}）", "",
           f"读了 {len(tree.docs)} 个 YAML 文件；问题 {len(m.problems)} 条，告警 {len(m.warnings)} 条。"
           "每条一行：文件:行号: 位置: 哪里不对，按文件、行号排。", "",
           "这一次核了：格、人群起点、通路（fluxes，含背景文件里的）、代数量（derived）、小网络（neural_blocks）、"
           "背景输入与先验（background_inputs）、baseline_shifts、events、variables_written；"
           "treatments/ 的文件（treatments 段、fluxes、variables_written；每种治疗的细表见治疗读核 report_treatment）；"
           "observations/ 的文件只认了顶层段（它们的读核是 python -m v8.observe）；"
           "model_config.yaml 的 model_config、inference_config 两段逐键核了类型和范围（约定 0.1）。"
           "没核的段见「这一批没核的段」。", ""]
    out.append(render(m.problems).rstrip("\n") if m.problems else "没有问题。")
    out += ["", f"model_config.yaml（约定 0.1；程序从这里读这些数，代码里没有别的值）：", ""]
    out += model_config.lines_for_report(m.config) if m.config is not None else ["  读不出来（问题见上）。"]
    if m.warnings:
        out += ["", "告警（不算错，单列；约定 6.4 第 5 条）：", ""] + [render(m.warnings).rstrip("\n")]
    warned = [p for p in domain_warn.warnings(m.loaded) if "/background_mechanisms/" in f"/{p.file}"]
    out += ["", f"告警：背景文件里按写法看可能出定义域（{len(warned)} 处；不算错：约定 2.3 写了定义域的曲线直接读了可以取负的"
                "存储值；机制文件里的见机制读核）：", ""]
    out.append(render(warned).rstrip("\n") if warned else "没有。")
    used = readers(m)
    idle = [i for n, i in sorted(m.background.inputs.items()) if not any(used[k][n] for k in used)]
    if idle:
        out += ["", "供参考（不算错）：下面这些背景输入写了，但没有任何通路、baseline_shifts、events 或别的先验读它，"
                "病人身上有没有它都一样：", ""]
        out += [f"  {i.place.text()}: {i.name}（{i.name_ja or ''}，{i.kind}）" for i in idle]
    if m.problems:
        out += ["", "问题按开头的字粗分的条数（只为一眼看出哪类多）："]
        out += [f"  {k}: {n}" for k, n in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))]
    return "\n".join(out) + "\n"


def background_report(m: Model) -> list[str]:
    bg = m.background
    out = ["五、背景输入（background_inputs，约定 6.1、6.2）", "",
           f"共 {len(bg.inputs)} 个；种类：" + "、".join(f"{k} {n}" for k, n in
                                                 sorted(Counter(i.kind for i in bg.inputs.values()).items())), ""]
    used = readers(m)
    out += ["「谁读它」：读它的通路条数 / baseline_shifts 条数 / 由它触发的 events 条数 / 先验里读它的背景个数。", ""]
    out += table(["名字", "日本語", "English", "kind", "单位", "先验读到的背景", "谁读它", "位置"],
                 [[i.name, i.name_ja or "", i.name_en or "", i.kind, i.unit or "",
                   "、".join(n for n in sorted(set(i.presence.reads()) | set(i.quit.reads() if i.quit else ()))) or "—",
                   " / ".join(str(used[k][i.name]) for k in ("flux", "shift", "event", "prior")), i.place.text()]
                  for i in (bg.inputs[n] for n in sorted(bg.inputs))])
    return out + [""]


def readers(m: Model) -> dict[str, Counter]:
    fs, bg = m.loaded.fluxes, m.background
    used = {k: Counter() for k in ("flux", "shift", "event", "prior")}
    for x in fs.fluxes + fs.later:
        for name in sorted({p.name for p in x.reads() if p.kind == "input"}):
            used["flux"][name] += 1
    for doc in (d for d in m.loaded.tree.docs.values() if isinstance(d, YMap)):   # as written, problems or not
        for _, item in block_items(doc, "baseline_shifts", None):
            if isinstance(item.get("source"), str):
                used["shift"][item["source"]] += 1
        for _, item in block_items(doc, "events", None):
            if isinstance(item.get("trigger"), str):
                used["event"][item["trigger"]] += 1
    for i in bg.inputs.values():
        for name in i.reads():
            used["prior"][name] += 1
    return used


def writes_report(m: Model) -> list[str]:
    tree, fs, bg = m.loaded.tree, m.loaded.fluxes, m.background
    rows = []
    for display in sorted(tree.docs):
        doc = tree.docs[display]
        if not isinstance(doc, YMap) or not any(k in doc for k in ("fluxes", "baseline_shifts", "events")):
            continue
        n_flux = sum(1 for x in fs.fluxes if x.place.file == display)
        n_later = sum(1 for x in fs.later if x.place.file == display)
        shifts = sum(1 for s in bg.shifts if s.place.file == display)
        events = [e for e in bg.events if e.place.file == display]
        rows.append([display, count(doc, "fluxes"), str(n_flux), str(n_later), count(doc, "baseline_shifts"),
                     str(shifts), count(doc, "events"), str(len(events)),
                     str(sum(len(e.actions) for e in events))])
    out = ["六、每个文件写了什么（写了几条 / 其中读核没问题的几条）", "",
           "fluxes 的「没问题」分两列：能编译的，和读了代数量、字段已核但代数量这一批没接上所以不编译的"
           "（见「这一批没核的段」）。events 的「没问题」按整个事件算，一个动作有问题整个事件就不算。", ""]
    return out + table(["文件", "fluxes", "没问题·编译", "没问题·读代数量", "baseline_shifts", "没问题", "events",
                        "没问题", "其中动作"], rows) + [""]


def count(doc: YMap, key: str) -> str:
    v = doc.get(key)
    return str(len(v)) if isinstance(v, YSeq) else ("—" if key not in doc else "不是列表")


def names_report(m: Model, tag: str) -> str:
    text = name_report(m.loaded.schema, tag).rstrip("\n").split("\n")
    return "\n".join(text + [""] + background_report(m) + writes_report(m)) + "\n"


def unchecked_report(m: Model, tag: str) -> str:
    tree, fs = m.loaded.tree, m.loaded.fluxes
    out = [f"这一批没核的段（{tag}）", "",
           "下面这些段属于后面几批（病，以及 probes），这一次没有核它们的内容，也没有编译；不是说它们有错。"
           "检查 observations 的读核是 python -m v8.observe，治疗 treatments 的细表是 python -m v8.report_treatment --readcheck。", ""]
    rows = []
    for line in m.not_checked:
        head, sep, tail = line.partition(": ")
        doc = tree.docs.get(head)
        if not sep or not isinstance(doc, YMap) or not all(k in doc for k in tail.split(", ")):
            continue
        for key in tail.split(", "):
            rows.append([head, key, count(doc, key)])
    out += table(["文件", "段", "项数"], rows) if rows else ["  没有"]
    if m.loaded.algebra is None and fs.later:   # only without derived quantities: then they cannot be compiled
        out += ["", "读了代数量的通路（字段已核；这套文件里没有代数量的定义可接，不编译）：", ""]
        later = sorted(fs.later, key=lambda x: (x.place.file, x.place.line or 0))
        out += table(["位置", "通路", "读到的代数量"],
                     [[x.place.text(), x.place.where, "、".join(sorted({p.name for p in x.reads() if p.kind == "derived"}))]
                      for x in later])
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_check")
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tag", required=True)
    args = ap.parse_args(argv)
    m = load(args.model_root)
    args.out.mkdir(parents=True, exist_ok=True)
    files = {f"读核结果_{args.tag}.txt": check_report(m, args.tag),
             f"名字表_{args.tag}.txt": names_report(m, args.tag),
             "这一批没核的段.txt": unchecked_report(m, args.tag)}
    for fname, text in files.items():
        (args.out / fname).write_bytes(text.encode("utf-8"))
    print(f"{len(m.loaded.tree.docs)} 个文件，{len(m.loaded.schema.cells)} 格，{len(m.background.inputs)} 个背景输入，"
          f"{len(m.problems)} 条问题，{len(m.warnings)} 条告警 → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
