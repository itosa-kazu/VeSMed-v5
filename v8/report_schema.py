"""Three plain-text reports for Gemini after one read of its model files:

1. 读核结果: every problem, one line each (file:line: where: what), plus what this
   batch does not check yet;
2. 名字表: per file how many cells, how many of each scale / category / domain,
   the constitution axes, and every cell with its 日本語 / English names;
3. 抽样的人: a few people drawn from the population start exactly as written,
   each cell in its own unit.

    python -m v8.report_schema <model dir> --out <dir> [--tag 第一趟] [--people 8] [--seed 0]

Nothing in the model files is changed.  The number of people and the seed are
display choices, not medical numbers; both are printed in the report.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

from .population import People, chance_outside, draw, outside, physical
from .problems import render
from .schema import CATEGORY_DOMAIN, DOMAIN_WORDS, SCALES, Schema, check_tree
from .yaml_load import Tree, load_tree


def fmt(v: float) -> str:
    return f"{v:.4g}"


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    return [" | ".join(header), " | ".join("---" for _ in header)] + [" | ".join(r) for r in rows]


# ---------------------------------------------------------------- 读核结果 ---

# Display only: a rough label per problem so the counts show which kind is common.
KIND_PATTERNS = (
    (r"^读不了", "读不了（YAML 语法）"), (r"^文件里没有内容", "空文件"), (r"^不是 \.yaml", "不是 YAML 的文件"),
    (r"人群起点里却没有它", "人群起点漏写的格"), (r"不在 population 里列", "absent 的格写进了人群起点"),
    (r"^键 .* 重复", "同一映射里重复的键"), (r"^名字 .* 重复", "名字重复"), (r"^名字 .* 不存在", "名字不存在"),
    (r"^名字 .* 是.*这里要的是", "名字种类不对"), (r"^名字 .* 不合约定", "名字写法不合约定 0.2"),
    (r"^缺 ", "缺必带的字段"), (r"^认不出的字段", "认不出的字段"), (r"^要一个", "该是数的不是数"),
    (r"^要写文字", "该是文字的不是文字"), (r"^要写 true", "该是 true/false 的不是"), (r"^要写成", "形状不对（映射/列表）"),
    (r"^不在约定", "不在约定的名单里"), (r"^scale ", "尺度与类别对不上"), (r"absent_by_default|extinction_log", "absent 相关"),
    (r"人群起点|population|reference_age_years|logit_normal|mean |^sd ", "人群起点相关"),
)


def kind_of(message: str) -> str:
    for pattern, label in KIND_PATTERNS:
        if re.search(pattern, message):
            return label
    return "其他"


def check_report(tree: Tree, s: Schema, tag: str) -> str:
    problems = tree.problems + s.problems
    kinds = Counter(kind_of(p.message) for p in problems)
    out = [f"读核结果（{tag}）", "",
           f"读了 {len(tree.docs)} 个 YAML 文件；问题 {len(problems)} 条。每条一行：文件:行号: 位置: 哪里不对。", ""]
    out.append(render(problems).rstrip("\n") if problems else "没有问题。")
    if s.not_checked:
        out += ["", "下面这些文件里的段落属于后面几趟（通路、代数量、背景、治疗、检查、病），这一次只核了格和人群起点，没有核它们："]
        out += [f"  {line}" for line in s.not_checked]
    if problems:
        out += ["", "问题按开头的字粗分的条数（只为一眼看出哪类多）："]
        out += [f"  {k}: {n}" for k, n in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ 名字表 ---

def name_report(s: Schema, tag: str) -> str:
    cells = [s.cells[n] for n in sorted(s.cells)]
    ages = sorted({a for a, _ in s.reference_ages})
    where_age = "、".join(p.text() for _, p in s.reference_ages)
    out = [f"名字表（{tag}）", "",
           f"格 {len(cells)} 个（其中 absent_by_default: true 的 {sum(c.absent_by_default for c in cells)} 个）；"
           f"体质主轴 {len(s.axes)} 条；人群起点写了 {len(s.pop)} 格；"
           f"reference_age_years = {', '.join(repr(a) for a in ages) or '没写'}（{where_age or '—'}）", ""]
    out += ["一、每个文件", ""] + per_file(cells) + [""]
    out += ["二、尺度 × 类别（全部文件合计；类别后面是它在约定 1.2 里的定义域）", ""] + scale_by_category(cells) + [""]
    out += ["三、体质主轴", ""]
    out += table(["axis_id", "日本語", "English", "位置"],
                 [[a.name, a.name_ja or "", a.name_en or "", a.place.text()] for a in
                  (s.axes[n] for n in sorted(s.axes))]) + [""]
    out += ["四、每一格（按名字排序）", ""]
    out += table(["名字", "日本語", "English", "单位", "尺度", "类别", "定义域", "absent", "位置"],
                 [[c.name, c.name_ja or "", c.name_en or "", c.unit or "", c.scale or "", c.category or "",
                   DOMAIN_WORDS.get(c.domain, ""), "是" if c.absent_by_default else "", c.place.text()]
                  for c in cells])
    return "\n".join(out) + "\n"


def per_file(cells: list) -> list[str]:
    files = sorted({c.place.file for c in cells})
    head = ["文件", "格数"] + list(SCALES) + [DOMAIN_WORDS[d] for d in ("nonneg", "unit", "free")] + ["absent"]
    rows = []
    for f in files:
        mine = [c for c in cells if c.place.file == f]
        sc, dm = Counter(c.scale for c in mine), Counter(c.domain for c in mine)
        rows.append([f, str(len(mine))] + [str(sc[x]) for x in SCALES]
                    + [str(dm[d]) for d in ("nonneg", "unit", "free")] + [str(sum(c.absent_by_default for c in mine))])
    return table(head, rows)


def scale_by_category(cells: list) -> list[str]:
    count = Counter((c.category, c.scale) for c in cells)
    cats = [k for k in CATEGORY_DOMAIN if any(cat == k for cat, _ in count)]
    rows = [[f"{k}（{DOMAIN_WORDS[CATEGORY_DOMAIN[k]]}）"] + [str(count[(k, x)]) for x in SCALES] for k in cats]
    return table(["类别"] + list(SCALES), rows)


# ---------------------------------------------------------------- 抽样的人 ---

def people_report(s: Schema, people: People, tag: str) -> str:
    n = people.z.shape[0]
    who = [f"人{i + 1}" for i in range(n)]
    out = [f"抽样的人（{tag}）", "",
           f"照你写的 population 抽 {n} 个人，随机种子 {people.seed}（同样的文件、同样的种子抽出同样的人）。",
           "每个人：每条体质主轴取一个标准正态数；每一格 = mean + Σ(loadings × 主轴) + sd × 这一格自己的标准正态数，"
           "都在这一格自己的存储尺度上（约定 5）。",
           "表里列的是这一格在它自己单位上的值：log 尺度列 e^值、log_capacity 列 e^η（倍率）、linear / signed 列原值。",
           "distribution: logit_normal 的格：mean、sd、loadings 按 logit 空间里那个正态的参数读，列 1/(1+e^-值)；"
           "这是程序对约定 5「在 logit 空间正态」的读法，不对请指出。",
           "值后面标「界外」的，是 linear / signed 格落在类别定义域（约定 1.2）之外的。", ""]
    out += ["一、每个人的体质主轴", ""]
    out += table(["axis_id", "日本語"] + who,
                 [[a, s.axes[a].name_ja or ""] + [fmt(people.z[i, j]) for i in range(n)]
                  for j, a in enumerate(people.axes)]) + [""]
    out += ["二、每个人各格的值", ""]
    rows = []
    for j, name in enumerate(people.cells):
        c = s.cells[name]
        vals = []
        for i in range(n):
            u = people.stored[i, j]
            mark = "（界外）" if outside(c.domain, c.scale, u) else ""
            vals.append(fmt(physical(c.scale, u)) + mark)
        rows.append([name, c.name_ja or "", c.unit or "", c.scale or ""] + vals)
    out += table(["名字", "日本語", "单位", "尺度"] + who, rows) + [""]
    out += chance_section(s) + [""]
    absent = [s.cells[k] for k in sorted(s.cells) if s.cells[k].absent_by_default]
    out += ["四、absent_by_default: true 的格（约定 1.3、5 第 4 条：linear 初值 0，log 初态 absent），不抽", ""]
    out += [f"  {c.name}（{c.name_ja or ''}，{c.scale}）" for c in absent] or ["  没有"]
    if people.skipped:
        out += ["", "五、人群起点里写法有错（缺 mean 或 sd、或不是数）、没法抽的格，见读核结果：", ""]
        out += [f"  {name}" for name in people.skipped]
    return "\n".join(out) + "\n"


def chance_section(s: Schema) -> list[str]:
    rows = []
    for name in sorted(s.pop):
        p = chance_outside(s, name)
        if p is not None:
            rows.append((-p, name, p))
    out = ["三、照你写的分布直接算（不靠抽样），每格落到定义域外的概率", "",
           "只列 linear / signed、定义域有界（不为负或 0 到 1）、distribution 是 normal 的格；"
           "散布 = √(sd² + Σ loadings²)。按概率从大到小。", ""]
    if not rows:
        return out + ["  没有这样的格"]
    return out + table(["名字", "日本語", "mean", "定义域", "概率"],
                       [[name, s.cells[name].name_ja or "", fmt(s.pop[name].mean),
                         DOMAIN_WORDS[s.cells[name].domain], f"{p:.3g}"] for _, name, p in sorted(rows)])


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m v8.report_schema")
    ap.add_argument("model_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tag", default="第一趟")
    ap.add_argument("--people", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)
    tree = load_tree(args.model_root)
    s = check_tree(tree)
    people = draw(s, args.people, args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    files = {f"读核结果_{args.tag}.txt": check_report(tree, s, args.tag),
             f"名字表_{args.tag}.txt": name_report(s, args.tag),
             f"抽样的人_{args.tag}.txt": people_report(s, people, args.tag)}
    for fname, text in files.items():
        (args.out / fname).write_bytes(text.encode("utf-8"))
    print(f"{len(tree.docs)} 个文件，{len(s.cells)} 格，{len(s.axes)} 条主轴，"
          f"{len(tree.problems) + len(s.problems)} 条问题；种子 {args.seed}，{args.people} 人 → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
