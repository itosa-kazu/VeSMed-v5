"""``model/model_config.yaml``: the model's global numbers and the inference's numbers (写法约定 t6r 0.1).

0.1, literally: the file has two top-level sections; 「缺段、缺键、多出未识别键、类型错误或超出下方定义域均在加载时按
`文件:行号: 键名: 哪里不对` 报错停下」.  ``model_config``: five keys, each 「必写有限正实数（> 0）」.  ``inference_config``:
section 9/12's 61 scalar numbers (and 2.4's two step limits and three ODE tolerance keys; no list items), each key's
type and range as 0.1 lists them: 28 「正整数类（int >= 1，严格须为 YAML 整数类型，不收 `2.0` 这类浮点数及布尔值）」, three of
them also min <= max; 1 「非负整数类（int >= 0，严格须为 YAML 整数类型）」 (``refine_plateau_max_extra_cells``); 32 reals
(``ax_refine_mass_cover`` in (0, 1.0]; ``dual_prop_prior_mix`` in (0, 1.0); ``series_corr_floor`` and ``surprise_eps``
in [0.0, 1.0); ``refine_plateau_gap_nats`` and ``dual_skip_high_residual_item_nats`` >= 0; the other 26 strictly > 0).
0.1 writes no order relation between the two step limits or among the three ODE tolerances, so none is checked.

``KEYS`` below is the one place in the program where these names, types and ranges are written: copied from 0.1
key by key, nothing added.  A key added to 0.1 later is added there and nowhere else.  No key has a default: a key
the file does not write is a problem, the model is not read (the old search as much as the new one: 0.1 says the
loading stops), and nothing in the program stands in for it.  t6j's 19 removed keys (and t6g's 17 ``absent_*`` keys)
are not in 0.1 any more: written in the file they are keys 0.1 does not know, and t6j's 44-key file is not read.

Types follow 0.3 and the loader (``yaml_load``: YAML 1.2 core schema): a real is an int or a float written as a
number (``105`` and ``1e-3`` both), never a boolean; ``.inf`` / ``.nan`` are not finite and fail every range; an
integer is an int as written (``2.0`` and ``2.5`` are reals, not integers).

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
# 现行约定版本，凡印「现行约定」的地方都读它，换约定只改这一处。
CONVENTION = "t6r"

# The kinds 0.1 gives (the words are 0.1's).
POS_REAL = "有限正实数（> 0）"
NONNEG_REAL = "有限实数（>= 0）"
OPEN_ONE = "实数，0 < p < 1.0"
# 临时读法：约定 0.1 第 38 行写「满足 0.0 <= p < 1.0」，照已有 OPEN_ONE = "实数，0 < p < 1.0" 的写法定报错类型名为 "实数，0.0 <= p < 1.0"。
CLOSED_ZERO_OPEN_ONE = "实数，0.0 <= p < 1.0"
OPEN_ONE_CLOSED = "实数，0 < p <= 1.0"
POS_INT = "正整数（int >= 1）"
NONNEG_INT = "非负整数（int >= 0）"

# 写法约定 t6r 0.1, section by section, key by key, in 0.1's order (5 + 61 keys).
KEYS: dict[str, dict[str, str]] = {
    MODEL: {
        "presentation_window_h": POS_REAL,
        "pack_years_min_span_years": POS_REAL,
        "pack_years_end_age_floor_years": POS_REAL,
        "young_pretreatment_lookback_h": POS_REAL,
        "adult_chronic_med_lookback_years": POS_REAL,
    },
    INFERENCE: {
        # 正整数类（int >= 1，共 28 项）
        "ode_max_steps_acute": POS_INT,
        "ode_max_steps_chronic": POS_INT,
        "coarse_u_points": POS_INT,
        "coarse_xi_points": POS_INT,
        "coarse_fallback_u_points": POS_INT,
        "coarse_fallback_xi_points": POS_INT,
        "refine_single_cells": POS_INT,
        "refine_sub_u": POS_INT,
        "refine_sub_xi": POS_INT,
        "refine_zoom_sub_u": POS_INT,
        "refine_zoom_sub_xi": POS_INT,
        "refine_chronic_tail_cells": POS_INT,
        "ax_gn_steps": POS_INT,
        "ax_gn_backtrack_max": POS_INT,
        "ax_refine_max_nodes": POS_INT,
        "dual_is_samples": POS_INT,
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
        "post_rollout_samples": POS_INT,
        # 非负整数类（int >= 0，1 项）
        "refine_plateau_max_extra_cells": NONNEG_INT,
        # 实数类（共 32 项）
        "ax_refine_mass_cover": OPEN_ONE_CLOSED,
        "dual_prop_prior_mix": OPEN_ONE,
        "series_corr_floor": CLOSED_ZERO_OPEN_ONE,
        "surprise_eps": CLOSED_ZERO_OPEN_ONE,
        "refine_plateau_gap_nats": NONNEG_REAL,
        "dual_skip_high_residual_item_nats": NONNEG_REAL,
        "ode_rtol_chronic": POS_REAL,
        "ode_rtol_acute": POS_REAL,
        "ode_atol_zero": POS_REAL,
        "series_corr_tau_h": POS_REAL,
        "surprise_wide_log_sd": POS_REAL,
        "surprise_wide_lin_mult": POS_REAL,
        "quad_u_half_width": POS_REAL,
        "quad_xi_half_width": POS_REAL,
        "coarse_max_lag_h": POS_REAL,
        "active_axis_min_info": POS_REAL,
        "active_axis_min_grad": POS_REAL,
        "ax_gn_switch_q_nats": POS_REAL,
        "ax_gn_tol_nats": POS_REAL,
        "dual_prop_scale": POS_REAL,
        "dual_prop_min_sd": POS_REAL,
        "dual_path_b_prop_sd": POS_REAL,
        "dual_is_min_ess": POS_REAL,
        "dual_is_adapt_gap_nats": POS_REAL,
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
    """The two sections as read (numbers as written: an int stays an int)."""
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
    if kind == OPEN_ONE:
        return 0 < x < 1.0
    if kind == CLOSED_ZERO_OPEN_ONE:
        return 0.0 <= x < 1.0
    if kind == OPEN_ONE_CLOSED:
        return 0 < x <= 1.0
    raise KeyError(kind)


def _one(kind: str, v: Any, line: int | None) -> list[tuple[int | None, str]]:
    """What is wrong with one value of this kind: (line, words) each; empty when it is right."""
    if kind in (POS_INT, NONNEG_INT):
        low = 1 if kind == POS_INT else 0
        if not (isinstance(v, int) and not isinstance(v, bool)):
            return [(line, f"要写{kind}，读到的是{_shown(v)}")]
        return [] if v >= low else [(line, f"要写{kind}，读到的是整数 {v}，不 >= {low}")]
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
                values[key] = v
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
            out.append(f"  {cfg.file}:{cfg.lines[where_join(section, key)]}: {key} = {values[key]!r}（{KEYS[section][key]}）")
    return out
