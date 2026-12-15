"""``model/model_config.yaml``: the model's global numbers and the inference's numbers (写法约定 t6j 0.1).

0.1, literally: the file has two top-level sections; 「缺段、缺键、多出未识别键、类型错误或超出下方定义域均在加载时按
`文件:行号: 键名: 哪里不对` 报错停下」.  ``model_config``: five keys, each 「必写有限正实数（> 0）」.  ``inference_config``:
section 12's numbers (and 2.4's two step limits of one ODE walk), each key's type and range as 0.1 lists them (two
lists; seventeen 「正整数类（int >= 1，严格须为 YAML 整数类型，不收 `2.0` 这类浮点数及布尔值）」, three of them also
min <= max; two reals in (0, 0.5) and (0, 1]; two reals >= 0; every other real > 0).  t6i added
``ode_max_steps_acute`` and ``ode_max_steps_chronic`` (q11 R9): 44 keys in ``inference_config``; 0.1 writes no relation
between the two, so none is checked.

``KEYS`` below is the one place in the program where these names, types and ranges are written: copied from 0.1
key by key, nothing added.  A key added to 0.1 later is added there and nowhere else.  No key has a default: a key
the file does not write is a problem, the model is not read (the old search as much as the new one: 0.1 says the
loading stops), and nothing in the program stands in for it.  t6g's seventeen ``absent_*`` keys are not in 0.1 any
more (t6h, q10 Q11): written in the file they are keys 0.1 does not know.  t6h's file (42 keys, without the two
step limits) is not read any more.

Types follow 0.3 and the loader (``yaml_load``: YAML 1.2 core schema): a real is an int or a float written as a
number (``105`` and ``1e-3`` both), never a boolean; ``.inf`` / ``.nan`` are not finite and fail every range; an
integer is an int as written (``2.0`` and ``2.5`` are reals, not integers).  A list is a YAML sequence.

The check reads the file from the model tree as it was loaded (the same parser and line numbers as every other
file; a key written twice is the loader's problem with both lines).  ``check(tree)`` gives the ``Config`` (None when
anything is wrong) and every problem at once; ``background_schema.load`` adds the problems to the model's and hangs
the ``Config`` on the ``Model`` it returns.  ``load(model_root)`` reads this one file alone and raises
``ConfigError`` with all its problems.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .names import closest
from .problems import Problem, render
from .yaml_load import Tree, YMap, YSeq, parse_bytes, where_join

FILE = "model_config.yaml"            # 0.1: model/model_config.yaml, at the top of the model directory
RULE = "约定 0.1"
MODEL, INFERENCE = "model_config", "inference_config"

# The kinds 0.1 gives (the words are 0.1's).
POS_REAL = "有限正实数（> 0）"
NONNEG_REAL = "有限实数（>= 0）"
OPEN_HALF = "实数，0 < p < 0.5"
OPEN_ONE_CLOSED = "实数，0 < r <= 1.0"
POS_INT = "正整数（int >= 1）"
REAL_LIST = "非空有限实数列表（允许负值与 0.0）"
QUANTILE_LIST = "非空实数列表，每项 0 < q < 1"

# 写法约定 t6j 0.1 (t6i's keys; t6j only adds the words on the integer type), section by section, key by key, in 0.1's order.
KEYS: dict[str, dict[str, str]] = {
    MODEL: {
        "presentation_window_h": POS_REAL,
        "pack_years_min_span_years": POS_REAL,
        "pack_years_end_age_floor_years": POS_REAL,
        "young_pretreatment_lookback_h": POS_REAL,
        "adult_chronic_med_lookback_years": POS_REAL,
    },
    INFERENCE: {
        # 列表类
        "coarse_intensity_grid": REAL_LIST,
        "coarse_fallback_lag_quantiles": QUANTILE_LIST,
        # 正整数类（int >= 1）
        "ode_max_steps_acute": POS_INT,
        "ode_max_steps_chronic": POS_INT,
        "coarse_lag_grid_points": POS_INT,
        "lm_max_evals": POS_INT,
        "lm_fd_polish_max_evals": POS_INT,
        "refine_max_starts": POS_INT,
        "dual_path_a_top_single": POS_INT,
        "dual_path_a_min_single": POS_INT,
        "dual_path_a_top_partners": POS_INT,
        "dual_path_b_top_per_block": POS_INT,
        "dual_path_b_max_pairs": POS_INT,
        "single_min_refined": POS_INT,
        "single_max_refined": POS_INT,
        "single_stop_consecutive": POS_INT,
        "dual_min_refined": POS_INT,
        "dual_max_refined": POS_INT,
        "dual_stop_consecutive": POS_INT,
        # 实数类
        "coarse_lag_tail_prob": OPEN_HALF,
        "student_t_prior_precision_floor_ratio": OPEN_ONE_CLOSED,
        "refine_secondary_peak_gap_nats": NONNEG_REAL,
        "dual_skip_high_residual_item_nats": NONNEG_REAL,
        "coarse_max_lag_h": POS_REAL,
        "active_axis_min_info": POS_REAL,
        "active_axis_min_grad": POS_REAL,
        "lm_f_tol": POS_REAL,
        "lm_grad_tol": POS_REAL,
        "lm_max_damping": POS_REAL,
        "fd_grad_step": POS_REAL,
        "lm_fd_accept_grad_tol": POS_REAL,
        "refine_peak_min_log_lag_sep": POS_REAL,
        "refine_peak_min_xi_sep": POS_REAL,
        "peak_merge_tol": POS_REAL,
        "saddle_escape_step": POS_REAL,
        "saddle_escape_min_gain_nats": POS_REAL,
        "dual_skip_max_residual_nats": POS_REAL,
        "dual_skip_sum_residual_nats": POS_REAL,
        "dual_path_a_evidence_gap_nats": POS_REAL,
        "dual_path_b_block_residual_nats": POS_REAL,
        "single_stop_evidence_gap_nats": POS_REAL,
        "single_stop_coarse_gap_nats": POS_REAL,
        "dual_stop_evidence_gap_nats": POS_REAL,
        "audit_high_residual_nats": POS_REAL,
    },
}
# 0.1's three order conditions, on the key 0.1 writes them on: (section, key, "<=" or ">=", the other key).
ORDER = (
    (INFERENCE, "dual_path_a_min_single", "<=", "dual_path_a_top_single"),
    (INFERENCE, "single_max_refined", ">=", "single_min_refined"),
    (INFERENCE, "dual_max_refined", ">=", "dual_min_refined"),
)


@dataclass(frozen=True)
class Config:
    """The two sections as read (numbers as written: an int stays an int; a list is a tuple)."""
    model: dict[str, Any]
    inference: dict[str, Any]
    file: str = ""                     # the file as displayed (model/model_config.yaml)
    lines: dict[str, int] = field(default_factory=dict)   # "section.key" -> its line, for reports


class ConfigError(ValueError):
    def __init__(self, problems: list[Problem]):
        super().__init__(render(problems).rstrip("\n"))
        self.problems = problems


def is_real(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _shown(v: Any) -> str:
    if v is None:
        return "空的"
    if isinstance(v, bool):
        return f"真假值 {'true' if v else 'false'}"
    if isinstance(v, str):
        return f"文字 {v!r}"
    if isinstance(v, YMap):
        return "一个映射"
    if isinstance(v, YSeq):
        return "一个列表"
    if isinstance(v, int):
        return f"整数 {v}"
    if isinstance(v, float):
        return f"实数 {v!r}"
    return repr(v)


def _real_in(kind: str, x: float) -> bool:
    if not math.isfinite(x):
        return False
    if kind == POS_REAL:
        return x > 0
    if kind == NONNEG_REAL:
        return x >= 0
    if kind == OPEN_HALF:
        return 0 < x < 0.5
    if kind == OPEN_ONE_CLOSED:
        return 0 < x <= 1.0
    raise KeyError(kind)


def _one(kind: str, v: Any, line: int | None) -> list[tuple[int | None, str]]:
    """What is wrong with one value of this kind: (line, words) each; empty when it is right."""
    if kind == POS_INT:
        if not (isinstance(v, int) and not isinstance(v, bool)):
            return [(line, f"要写{kind}，读到的是{_shown(v)}")]
        return [] if v >= 1 else [(line, f"要写{kind}，读到的是整数 {v}，不 >= 1")]
    if kind in (REAL_LIST, QUANTILE_LIST):
        if not isinstance(v, YSeq):
            return [(line, f"要写{kind}，读到的是{_shown(v)}")]
        if not v:
            return [(line, f"要写{kind}，读到的是空列表")]
        out = []
        for i, (item_line, x) in enumerate(zip(v.item_lines, v)):
            if not is_real(x):
                out.append((item_line, f"第 {i} 项要写实数，读到的是{_shown(x)}"))
            elif not math.isfinite(x):
                out.append((item_line, f"第 {i} 项要写有限数，读到的是 {x!r}"))
            elif kind == QUANTILE_LIST and not 0 < x < 1:
                out.append((item_line, f"第 {i} 项要满足 0 < q < 1，读到的是 {x!r}"))
        return [(ln, f"{words}（{kind}）") for ln, words in out]
    if not is_real(v):
        return [(line, f"要写{kind}，读到的是{_shown(v)}")]
    return [] if _real_in(kind, float(v)) else [(line, f"要写{kind}，读到的是 {v!r}，超出定义域")]


def check_doc(doc: Any, display: str) -> tuple[Config | None, list[Problem]]:
    """The file's document as the loader gave it (None: the file is empty)."""
    problems: list[Problem] = []

    def report(line, where, words):
        problems.append(Problem(display, line, where, f"{words}（{RULE}）"))

    if not isinstance(doc, YMap):
        report(getattr(doc, "line", None), "", f"文件最外层要是有 {MODEL}、{INFERENCE} 两段的映射，读到的是{_shown(doc)}")
        return None, problems
    for key in doc:
        if key not in KEYS:
            hint = closest(str(key), list(KEYS))
            report(doc.key_lines[key], str(key), f"认不出的顶层段 {key!r}（这个文件只写 {MODEL}、{INFERENCE}）"
                   + (f"（最像：{hint}）" if hint else ""))
    got: dict[str, dict[str, Any]] = {}
    lines: dict[str, int] = {}
    for section, spec in KEYS.items():
        if section not in doc:
            report(doc.line, section, f"缺这一段（要写 {len(spec)} 个键）")
            continue
        body, here = doc[section], doc.value_lines[section]
        if not isinstance(body, YMap):
            report(here, section, f"要写成映射，读到的是{_shown(body)}")
            continue
        for key in body:
            if key not in spec:
                hint = closest(str(key), list(spec))
                report(body.key_lines[key], where_join(section, key), f"{section} 里没有这个键"
                       + (f"（最像：{hint}）" if hint else ""))
        values = got.setdefault(section, {})
        for key, kind in spec.items():
            where = where_join(section, key)
            if key not in body:
                report(doc.key_lines[section], where, f"缺这个键（{kind}）")
                continue
            v, line = body[key], body.value_lines[key]
            lines[where] = line
            bad = _one(kind, v, line)
            for ln, words in bad:
                report(ln, where, words)
            if not bad:
                values[key] = tuple(v) if isinstance(v, YSeq) else v
    for section, key, op, other in ORDER:
        vals = got.get(section, {})
        if key in vals and other in vals:
            a, b = vals[key], vals[other]
            if not (a <= b if op == "<=" else a >= b):
                report(lines[where_join(section, key)], where_join(section, key),
                       f"须 {op} {other}，读到 {a} 和 {b}")
    if problems:
        return None, problems
    return Config(dict(got[MODEL]), dict(got[INFERENCE]), display, lines), []


def check(tree: Tree) -> tuple[Config | None, list[Problem]]:
    """The model tree's model_config.yaml (at the top of the model directory)."""
    display = f"{tree.root_display}/{FILE}"
    if display not in tree.docs:
        return None, [Problem(display, None, "", f"没有这个文件：模型目录最上层要有 {FILE}（{RULE}）")]
    if tree.docs[display] is None and any(p.file == display for p in tree.problems):
        return None, []          # unreadable: the loader has said why
    return check_doc(tree.docs[display], display)


def load(model_root: Path, parser: str = "auto") -> Config:
    """``model_root/model_config.yaml`` alone; ``ConfigError`` with every problem when anything is wrong."""
    root = Path(model_root)
    display = f"{root.name}/{FILE}"
    path = root / FILE
    if not path.is_file():
        raise ConfigError([Problem(display, None, "", f"没有这个文件：模型目录最上层要有 {FILE}（{RULE}）")])
    doc, problems = parse_bytes(path.read_bytes(), display, parser)
    if problems and doc is None:
        raise ConfigError(problems)
    cfg, more = check_doc(doc, display)
    if problems or more:
        raise ConfigError(problems + more)
    return cfg


def lines_for_report(cfg: Config) -> list[str]:
    """Both sections, key = value, in 0.1's order (the read-check report)."""
    out = []
    for section, values in ((MODEL, cfg.model), (INFERENCE, cfg.inference)):
        out.append(f"{section}（{len(values)} 个键）：")
        for key in KEYS[section]:
            v = values[key]
            shown = "[" + ", ".join(repr(x) for x in v) + "]" if isinstance(v, tuple) else repr(v)
            out.append(f"  {cfg.file}:{cfg.lines[where_join(section, key)]}: {key} = {shown}（{KEYS[section][key]}）")
    return out
