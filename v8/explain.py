"""The explanation for the doctor (DESIGN_v8 §7, nine sections), plain text from ``ask``'s raw result.

Every number says what it is; probabilities as computed (no rounding to nicer numbers beyond the printed digits);
a section that has nothing says why; a step's stop and the records' own words are carried as they are.
"""
from __future__ import annotations

import math
from typing import Any

LOG_SCALES = ("log", "log_capacity")


def num(x) -> str:
    return "（无）" if x is None else f"{x:.4g}"


def prob(p) -> str:
    return "（无）" if p is None else f"{p:.6g}"


class Words:
    def __init__(self, res: dict):
        self.res = res
        self.dis = res.get("diseases", {})
        self.obs = res.get("observations", {})
        self.cells = res.get("cells", {})

    def disease(self, did: str) -> str:
        d = self.dis.get(did.split("#")[0])
        return did if d is None else f"{d['ja']}（{d['en']}，{did}）"

    def key(self, key: str) -> str:
        if key in ("()", ""):
            return "急性病都没有（只有背景）"
        return " + ".join(self.disease(k) for k in key.split("+"))

    def finding(self, lab: str) -> str:
        oid, _, when = lab.partition(" @ ")
        o = self.obs.get(oid)
        name = oid if o is None else o["ja"]
        return f"{name}（{when}）" if when else name

    def cell(self, name: str) -> tuple[str, str, bool]:
        cl = self.cells.get(name) or {}
        return cl.get("ja") or name, cl.get("unit") or "", cl.get("scale") in LOG_SCALES

    def value(self, name: str, stored: float | None) -> str:
        if stored is None:
            return "（无）"
        _, unit, log = self.cell(name)
        v = math.exp(stored) if log else stored
        return f"{v:.4g}{(' ' + unit) if unit else ''}"


def stops_of(res: dict) -> list[str]:
    out = []
    for row in res.get("steps", []):
        out += [f"「{row['step']}」这一步停了：{w}" for w in row.get("stops", [])]
    if res.get("crash"):
        out.append(f"程序在运行中出错停下：{res['crash']}")
    return out


def missing(res: dict, what: str) -> str:
    stops = stops_of(res)
    if stops:
        return f"{what}没有算出来：程序在前面的步骤停下了。\n" + "\n".join("  " + s for s in stops)
    return f"{what}没有算出来：这一次的结果里没有这一项。"


def s1(res, w):
    return res.get("section1") or missing(res, "读到的内容")


def s2(res, w):
    return ("没有做。这一段要按病例的时间顺序，只用到第 1 天、第 2 天……的所见各做一遍完整的倒推；"
            "这一次的运行只对全部所见做了一遍（每多一天就多一遍完整搜索，用时按天数成倍增加），"
            "所以没有「先想到什么、被什么推翻」的逐日记录。")


def s3(res, w):
    post = res.get("posterior")
    if not post:
        return missing(res, "各病的后验")
    lines = ["下面每个数是：在已有的所见下，这个假设（一个病、两个病同时有，或急性病都没有）是真实情况的后验概率，"
             "全部评估过的假设加起来是 1。"]
    ranked = post["ranked"]
    for k, p in ranked[:10]:
        lines.append(f"  {prob(p)}  {w.key(k)}")
    if len(ranked) > 10:
        rest = sum(p for _, p in ranked[10:])
        lines.append(f"  其余 {len(ranked) - 10} 个假设合计 {prob(rest)}")
    lines.append("按单个病合并（这个病出现在其中的假设的概率之和；两病组合会同时算进两个病）：")
    for did, p in list(post["by_disease"].items())[:10]:
        lines.append(f"  {prob(p)}  {w.disease(did)}")
    cat = post.get("catchall")
    lines.append("「名单以外的病」（都不像）占：" + (prob(cat) if cat is not None else
                                            "算不出（模型里没有名单以外的病这一假设）"))
    s = res.get("search", {})
    lines.append(f"搜索一共建了 {s.get('records')} 个假设，前推 {s.get('walks')} 次，用时 {num(s.get('seconds'))} 秒，"
                 f"停下的原因：{s.get('stop')}。")
    if s.get("omitted"):
        lines.append(f"搜索停下时估计还有 {num(s.get('omitted'))} 的概率质量没细算，不在上面的数里。")
    rows = {r["key"]: r for r in s.get("rows", [])}
    un = s.get("unassessed", [])
    if un:
        lines.append(f"没有评出来的假设 {len(un)} 个（没有证据，概率不知道，不是 0；不在上面的数里）。各自的原话：")
        for k in un:
            why = rows.get(k, {}).get("why", [])
            lines.append(f"  {w.key(k)}：" + ("；".join(why) if why else "（没有记录原话）"))
    for n in post.get("notes", []):
        lines.append("注：" + n)
    return "\n".join(lines)


def odds_word(x: float) -> str:
    r = math.exp(abs(x))
    return f"×{r:.3g}" if x >= 0 else f"÷{r:.3g}"


def s4(res, w):
    od, fit = res.get("odds"), res.get("fit")
    if not od and not fit:
        return missing(res, "逐条所见的赔率")
    lines = []
    if od:
        lines.append(f"第一名 {w.key(od['first'])} 对第二名 {w.key(od['second'])}：每条所见在两者各自最像的那一点上"
                     "出现的可能性之比。×N = 这条所见让第一名比第二名更像 N 倍，÷N = 让第二名更像 N 倍（只列相差最大的 15 条）。")
        for lab, a, b, x in od["rows"][:15]:
            lines.append(f"  {odds_word(x)}  {w.finding(lab)}")
    else:
        lines.append("出了证据的假设只有一个，没有第二名可比，所以没有赔率。")
    if fit:
        lines.append(f"第一名 {w.key(fit['key'])} 最像的那一点上最难解释的 5 条所见（对数似然，越小越难解释）：")
        for lab, x in fit["rows"][:5]:
            lines.append(f"  {num(x)}  {w.finding(lab)}")
    return "\n".join(lines)


def s5(res, w):
    base = res.get("baseline")
    if base is None:
        return missing(res, "发病前的底子")
    lines = [f"和只知道已报告的背景时的同年龄的那一团人（{res.get('group', {}).get('n')} 人）相比，这个人发病前（不带急性病时）"
             "挪得最多的格。「挪了几个标准差」= 后验中位数减去团的中位数，再除以团里人与人之间的标准差。"]
    for b in base[:10]:
        name, _, _ = w.cell(b["cell"])
        q = b["quantiles"]
        lines.append(f"  {name}：团 {w.value(b['cell'], b['prior_median'])} → 后验中位数 {w.value(b['cell'], q[1])}"
                     f"（10% {w.value(b['cell'], q[0])}，90% {w.value(b['cell'], q[2])}），挪了 {num(b['shift_sd'])} 个标准差")
    if not base:
        lines.append("  团里的人沿这些方向没有差别，没有可比的格。")
    hid = res.get("hidden")
    if hid:
        lines.append(f"病例里没写、团里按人群比例抽的背景（这 {hid['n']} 人里有这个背景的比例 → 看了所见以后的把握；"
                     f"重要性权重的有效样本数 {num(hid['ess'])}）：")
        for n, p in hid["means"].items():
            lines.append(f"  {n}：{prob(hid['prior_means'].get(n))} → {prob(p)}")
    else:
        lines.append("没有病例里没写、却在团里按人群比例抽出来的背景。")
    return "\n".join(lines)


def s6(res, w):
    now = res.get("now")
    if now is None:
        return missing(res, "身体此刻")
    t = res.get("window", {}).get("t_last")
    lines = [f"最后一条所见的时刻（病例时钟 {num(t)} h）身体各格的后验，和发病前（就诊时不带急性病的团中心）相比变得最多的格。"
             "「变了几个标准差」= 后验中位数减去发病前的值，再除以团里人与人之间的标准差。"]
    moved = sorted([r for r in now if r["shift_sd"] is not None], key=lambda r: -abs(r["shift_sd"]))
    for r in moved[:12]:
        name, _, _ = w.cell(r["cell"])
        q = r["quantiles"]
        lines.append(f"  {name}：发病前 {w.value(r['cell'], r['before'])} → 此刻中位数 {w.value(r['cell'], q[1])}"
                     f"（10% {w.value(r['cell'], q[0])}，90% {w.value(r['cell'], q[2])}），变了 {num(r['shift_sd'])} 个标准差")
    flat = [r for r in now if r["shift_sd"] is None]
    if flat:
        lines.append(f"另有 {len(flat)} 个格在团里人与人之间没有差别，没有标准差可比，不排在上面。")
    return "\n".join(lines)


def s7(res, w):
    ahead = res.get("ahead")
    if ahead is None:
        return missing(res, "往后怎么走")
    lines = [f"按后验的各假设混合往后推（只算病例里写了的治疗；没写的当没做），病例里做过的检查在最后一条所见之后 "
             f"{'、'.join(f'{a:g}' for a in res.get('ahead_h', []))} 小时的预测值：中位数（10% 到 90%）。"
             "有无的所见给的是阳性的概率，有序的所见给的是潜在分。"]
    by: dict[str, list] = {}
    for r in ahead:
        by.setdefault(r["id"], []).append(r)
    for oid, rows in by.items():
        o = w.obs.get(oid, {})
        unit = o.get("unit") or ""
        parts = [f"{r['t']:g} h：{num(r['quantiles'][1])}（{num(r['quantiles'][0])} 到 {num(r['quantiles'][2])}）"
                 if r["quantiles"] else f"{r['t']:g} h：（算不出）" for r in rows]
        lines.append(f"  {o.get('ja', oid)}{('（' + unit + '）') if unit else ''}：" + "；".join(parts))
    for k, v in (res.get("ahead_failed") or {}).items():
        lines.append(f"  算不出：{w.finding(k)}：{v}")
    return "\n".join(lines)


def s8(res, w):
    info = res.get("information")
    if info is None:
        return missing(res, "最想补的检查")
    lines = [f"在前两名 {' 和 '.join(w.key(k) for k in info['among'])} 之间（各算一半），病例时钟 {num(info['time'])} h "
             "做这项检查能分开两者多少：比特，1 比特 = 能把两者完全分开，0 = 一点分不开。只列最大的 8 项。"]
    for name, bits, notes in info["rows"][:8]:
        lines.append(f"  {num(bits)} 比特  {w.finding(name)}" + (f"（{'；'.join(notes)}）" if notes else ""))
    return "\n".join(lines)


def s9(res, w):
    lines = [f"从读进来到出说明一共 {num(res.get('seconds_total'))} 秒。各步："]
    for row in res.get("steps", []):
        lines.append(f"  {row['step']}：{num(row.get('seconds'))} 秒" + ("（停了）" if row.get("stops") else ""))
        for n in row.get("notes", []):
            lines.append(f"    记：{n}")
    lines.append(f"模型指纹：{res.get('fingerprint')}")
    g = res.get("group", {})
    lines.append(f"样本人数 S = {g.get('n')}（种子 {res.get('seed')}，走不到就诊的 {g.get('stopped')} 人），"
                 f"人与人之间的方向数 {res.get('d')}（= 走到就诊的人数减 1）；人与人的差别只用这些人估，人数少时估得粗。")
    a = res.get("audit")
    if a:
        lines.append(f"抽查（重要性采样，{a['n']} 个样本，种子 {a['seed']}）第一名 {w.key(a['key'])} 的证据："
                     f"近似 {num(a['log_laplace'])}，抽样 {num(a['log_is'])}，抽样的标准误 {num(a['se'])}，"
                     f"有效样本数 {num(a['ess'])}，走不通的样本 {a['failed']} 个；判断：{a['verdict']}"
                     + ("；" + "；".join(a["notes"]) if a.get("notes") else ""))
    else:
        lines.append("抽查没有做：" + ("；".join(stops_of(res)) or "这一次的结果里没有这一项"))
    if res.get("inputs_averaged"):
        lines.append("团里人与人不同、取平均的输入：" + "、".join(res["inputs_averaged"]))
    return "\n".join(lines)


TITLES = ("1. 读到了什么、没用上什么", "2. 它先想到什么、被什么推翻、停在哪", "3. 最后停在哪", "4. 凭什么",
          "5. 这个人发病前的底子", "6. 身体此刻", "7. 往后怎么走", "8. 最想补的检查", "9. 用时、模型指纹、样本人数")
SECTIONS = (s1, s2, s3, s4, s5, s6, s7, s8, s9)


def text(res: dict[str, Any]) -> str:
    w = Words(res)
    out = []
    stops = stops_of(res)
    if stops:
        out.append("这一例没有走完：\n" + "\n".join("  " + s for s in stops) + "\n")
    for title, f in zip(TITLES, SECTIONS):
        try:
            body = f(res, w)
        except Exception as exc:   # a section that cannot be written says so by name
            body = f"这一段写不出来：{type(exc).__name__}: {exc}"
        out.append(f"【{title}】\n{body}\n")
    return "\n".join(out)
