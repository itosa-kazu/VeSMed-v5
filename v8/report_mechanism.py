"""Plain-text reports on the mechanism files for Gemini (写法约定 定稿 §10 items 1 and 4).

- 读核结果: every problem, one line each (file:line: where: what); what is not
  checked in this batch (the background sections, §6, are another batch's);
  how many derived quantities, blocks and fluxes were read.

    python -m v8.report_mechanism <model dir> --out <file> [--tag 第三趟]

Nothing in the model files is changed.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from .flux_compile import Loaded, load
from .problems import render
from .report_schema import kind_of
from .yaml_load import YMap

BACKGROUND_DIR = "background_mechanisms"     # 约定 0.1

KIND_PATTERNS = (
    (r"代数量成环", "代数量成环"), (r"式子读不了", "式子读不了"), (r"形状 \[n_out, n_in\]|每行要一样长|最后一层出来", "小网络的形状"),
    (r"激活名单", "小网络的激活"), (r"variables_written", "variables_written 对不上"), (r"约定 2\.4", "通路的物理边界"),
)


def kind(message: str) -> str:
    for pattern, label in KIND_PATTERNS:
        if re.search(pattern, message):
            return label
    return kind_of(message)


def is_background(file: str) -> bool:
    return f"/{BACKGROUND_DIR}/" in f"/{file}"


def counts(loaded: Loaded) -> list[str]:
    out = []
    alg = loaded.algebra
    if alg is not None:
        out.append(f"代数量 {len(alg.derived.entries)} 个读通（式子 {sum(d.tape is not None for d in alg.derived.entries.values())}、"
                    f"product {sum(d.tape is None for d in alg.derived.entries.values())}）")
        for b in alg.neural.blocks:
            kinds = Counter(o.as_ for o in b.outputs)
            shape = " → ".join([str(len(b.inputs))] + [str(layer.weights.shape[0]) for layer in b.layers])
            out.append(f"小网络 {b.block_id}（{b.place.text()}）：宽 {shape}，激活 "
                       f"{' / '.join(layer.activation + ('+residual' if layer.residual else '') for layer in b.layers)}；"
                       f"输出 " + "、".join(f"{k} {n}" for k, n in sorted(kinds.items())))
    fs = loaded.fluxes
    out.append(f"通路读通 {len(fs.fluxes) + len(fs.later)} 条（其中读代数量的 {len(fs.later)} 条）")
    return out


def check_report(loaded: Loaded, tag: str) -> str:
    """Problems outside the background files, one per line; the background files listed as not checked."""
    mine = [p for p in loaded.problems if not is_background(p.file)]
    skipped = [p for p in loaded.problems if is_background(p.file)]
    out = [f"读核结果（机制，{tag}）", "",
           f"读了 {len(loaded.tree.docs)} 个 YAML 文件；问题 {len(mine)} 条。每条一行：文件:行号: 位置: 哪里不对。", ""]
    out.append(render(mine).rstrip("\n") if mine else "没有问题。")
    out += ["", "这一批没核："]
    for display in sorted(loaded.tree.docs):
        doc = loaded.tree.docs[display]
        if is_background(display) and isinstance(doc, YMap):
            out.append(f"  {display}: {', '.join(str(k) for k in doc)}（背景，约定 6，另一批在做）")
    if skipped:
        out.append(f"  （背景文件里程序现在的读法报了 {len(skipped)} 条，没列；背景那一批会按约定 6 重核）")
    out += [f"  {line}" for line in loaded.not_checked if not is_background(line.split(":")[0])]
    out += ["", "读通的数目："] + [f"  {line}" for line in counts(loaded)]
    if mine:
        out += ["", "问题按开头的字粗分的条数（只为一眼看出哪类多）："]
        out += [f"  {k}: {n}" for k, n in sorted(Counter(kind(p.message) for p in mine).items(),
                                                key=lambda kv: (-kv[1], kv[0]))]
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_mechanism")
    ap.add_argument("model")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", default="")
    args = ap.parse_args(argv)
    loaded = load(Path(args.model))
    text = check_report(loaded, args.tag or Path(args.model).name)
    Path(args.out).write_bytes(text.encode("utf-8"))
    print(f"{args.out}: {sum(not is_background(p.file) for p in loaded.problems)} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
