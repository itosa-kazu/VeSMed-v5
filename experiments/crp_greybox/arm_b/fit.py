"""B 臂：同一结构（控制点形），用练习病例做梯度拟合（UDE 做法）。约定见 arm_b/README.md，事先定死的数见本文件顶部。

一条链：一套盒子 ⇄ 一条向量（pack / unpack）→ 目标（练习集主指标 + λ × 软考题偏差之和）→ L-BFGS-B。
前向、z 推断、误差、软题全部调 greybox/ 与冻结考题 tests/test_units.py 里现成的函数，这里不复写任何公式。

向量怎么摊（每个带名字的数一个分量）：
- 五个疾病盒：push_h* / brake_h* 原样；severity_peak_gain 摊成它的自然对数（加载器只要求 > 0，开区间；对数的界是浮点 exp 不下溢 / 不上溢的界，见 LOG_GAIN_BOUNDS）；
  severity_peak_shift_h 摊成"天"（除以 SHIFT_UNIT_H，只为让各分量同一量级，L-BFGS-B 的步按向量单位走）。
- 肝脏盒：推→产量曲线摊成"推 = 0 处的产量 + 每段增量"，全部 ≥ 0，所以曲线单调不减由参数化本身保证；
  推轴上控制点的位置当网格不拟（同疾病盒的时间网格；加载器要求严格递增，移动节点会让保形插值的斜率分段跳）。
  五个有名字的数原样；n_patient_knobs = 1 时 z_basal_log_sd 必须是 0，不进向量。
- 上下界一处定义：从加载器（greybox/boxes.py）本身探出来（喂一个越界值，读它报错里写的合法区间），不另抄一份。

梯度（有限差分）为什么在"z 固定"处算：目标里每例的病人旋钮 z 是 61 点网格上的 argmax，参数连续变时 z 一格一格跳，
目标是分段光滑、在分段边界上有跳变的函数。跨过跳变的有限差分 = 跳变高度 / 步长，是假的大梯度；分段内部 z 不动，
真实导数就是"z 固定在当前值时"的导数。所以：函数值照原样算（evaluate_cases：推 z → 预测 → 误差），梯度在每例
当前的 z 上做前向差分（forward.predict + metrics.case_abs_log_error，不重推 z）。跳变只以函数值的形式出现在
线搜索里；线搜索因此失败时从当前最好点重启 L-BFGS-B（记进日志），连续两次零进展就停。
clip（推截在 0 到 1）、对数下限、绝对值造成的是折点不是跳变，前向差分照常。
"""
from __future__ import annotations

import inspect
import json
import math
import os
import re
import sys
import time
import traceback
from dataclasses import dataclass, field

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EXPERIMENT_ROOT = os.path.dirname(HERE)
TESTS_DIR = os.path.join(EXPERIMENT_ROOT, "tests")
for _p in (EXPERIMENT_ROOT, TESTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from greybox import constraints, evaluate, forward, metrics  # noqa: E402
from greybox.boxes import (  # noqa: E402
    DISEASE_BOX_KEYS,
    DISEASE_CP_PARAM_NAMES,
    LIVER_CP_SCALARS,
    BoxSet,
    ControlPointDiseaseBox,
    ControlPointLiverBox,
    disease_box_from_json,
    liver_box_from_json,
)
from greybox.combine import COMPOSITIONS  # noqa: E402
from greybox.errors import BoxFormatError  # noqa: E402

import test_units  # noqa: E402  冻结考题；软题的定义从这里来（只在内存里接住 soft_report，文件不改）

OPTIMIZER = "scipy.optimize.minimize(method='L-BFGS-B')"

# ------------------------------------------------------------------ 事先定死的数（2026-11-09 23:5x JST，拟合前写下，之后不动）

# λ：一条软题记录的偏差（对数单位，见 soft_deviation）按"一个练习病例"的分量算。主指标是 26 个练习病例的
# |ln 预测 − ln 实测| 先例内平均再例间平均，每例权重 1/26；软题偏差也是对数单位，所以每条软题记录权重 1/26。
# 只用到练习集的病例数；保留集与任何别的东西都不参与。
SOFT_PENALTY_WEIGHT = 1.0 / 26.0
SOFT_PENALTY_WEIGHT_REASON = (
    "一条软题记录的对数偏差按一个练习病例的分量算：主指标是 26 例的平均（每例权重 1/26），"
    "软题偏差同为对数单位，所以 λ = 1/26 ≈ 0.0385。只用了练习集的例数。"
)
# 软题观测值不存在（如曲线从未升到 0 点值的 2 倍、量不出翻倍时间）或 ≤ 0 时的偏差：按"差 10 倍"算（ln 10）。
# 比任何正常范围内的偏差都大，免得拟合靠把曲线压平到"量不出来"来逃罚；它是常数，对梯度没有贡献。
SOFT_MISSING_DEVIATION = math.log(10.0)
# U3 "开始升" 的容差：冻结考题 tests/test_units.py:156 写在判断式里的 ±3.0 小时（不是模块常量，只能在这里照写；
# soft_deviation 每次都核对：按本区间算出的"在不在范围内"必须与考题自己记的 within_expectation 一致，不一致报错）。
U3_RISE_START_TOLERANCE_H = 3.0

SHIFT_UNIT_H = 24.0

# 起点：A 臂 v000（只凭机制写的那版）+ 5 个随机起点。5 = 并行上限 6 减去 v000 那一条：
# 每个起点一个进程跑满整晚预算，6 个进程同时跑，不超过工头定的并行上限 6。
N_RANDOM_STARTS = 5
RANDOM_START_SEEDS = (20261110, 20261111, 20261112, 20261113, 20261114)
# 随机起点怎么抽（每条一句为什么）：
# - push_h* / brake_h* / brake_max_suppression / block_residual_at_full / liver_residual_at_zero /
#   z_push_amplitude_log_sd / z_basal_log_sd：在加载器的合法区间里均匀抽（不带任何机制偏好，这正是随机起点要试的）。
# - severity_peak_shift_h：在合法区间 ±240 小时的五分之一里均匀抽（±48 小时）；整段 ±240 会让严重度 0 / 1 的病人
#   读到 0–240 小时网格之外的水平段，起点就落在梯度为 0 的平地上。
# - severity_peak_gain：对数均匀抽在 1/4 到 4 之间（"严重度高反而推低"到"每半格乘 4"，对数对称）。
# - 推 = 0 处的产量：0 到 0.1 mg/L 每小时均匀抽；U2（硬）要求推 0 时健康稳态 < 5 mg/L，即这个数 < 4k ≈ 0.146，
#   起点不该一出生就挂硬题；拟合可以自由挪它。
# - 推→产量每段增量：0 到 4 mg/L 每小时均匀抽；推到 1 的四段平均 8 mg/L 每小时，满推稳态 0–580 mg/L，
#   盖住练习集实测最高值 524 mg/L。
RANDOM_SHIFT_FRACTION = 0.2
RANDOM_LOG_GAIN_RANGE = (math.log(0.25), math.log(4.0))
RANDOM_PRODUCTION_AT_ZERO_RANGE = (0.0, 0.1)
RANDOM_PRODUCTION_INCREMENT_RANGE = (0.0, 4.0)

# 整晚预算（2026-11-10 00:15 JST 按实测定，arm_b/smoke_run/ 是实测那一次）：
# - 单进程一次完整目标 7.2 秒、一次 z 固定的有限差分梯度 37.4 秒；6 个进程并行时一次"目标 + 梯度"约 72 秒。
# - 00:20 起跑、06:30 截止 ≈ 22,000 秒 ≈ 每起点 300 次调用；L-BFGS-B 前几步每次迭代 3–5 次调用、之后约 1–1.5 次，
#   取 maxiter 200 留约两成余量。06:30 是硬截止（到点在下一次调用前停、取见过的最好点），留 30 分钟给 6 个终点跑考题、
#   评练习集、写报告（smoke 实测约 1.5 分钟），保证 07:00 前全部结束。
FULL_RUN_MAXITER = 200
FULL_RUN_DEADLINE = "2026-11-10T06:30:00+09:00"

# 有限差分步长（向量单位）：每个分量都在 O(1) 量级；前向的误差在 1e-13 量级，1e-6 的步截断误差与舍入误差都远小于梯度本身。
FD_STEP = 1e-6
# 线搜索失败后重启，连续这么多次零进展（一步都没接受）就停。
MAX_STALLED_RESTARTS = 2

DISEASE_NAMES = {
    "bacterial_pneumonia": "細菌性肺炎 / bacterial pneumonia",
    "acute_pyelonephritis": "急性腎盂腎炎 / acute pyelonephritis",
    "influenza_covid19": "インフルエンザ・COVID-19 / influenza, COVID-19",
    "sle_active_no_infection": "SLE活動期（感染なし）/ active SLE without infection",
    "adult_onset_still": "成人Still病 / adult-onset Still's disease",
}
_IN_MEMORY_PROVENANCE = "arm B in-memory candidate during fitting (never written to disk)"

# ------------------------------------------------------------------ 上下界：从加载器探出来

_INTERVAL_RE = re.compile(r"not in \[([-+0-9.eE]+), ([-+0-9.eE]+)\]$")
_PROBE_OUT_OF_RANGE = 1e9


def _probe_interval(build, name: str):
    """build(value) 用加载器建盒子；喂一个越界值，读加载器报错里写的 [lo, hi]，再核两端本身能加载。"""
    try:
        build(_PROBE_OUT_OF_RANGE)
    except BoxFormatError as exc:
        m = _INTERVAL_RE.search(str(exc))
        if not m:
            raise BoxFormatError(f"cannot read a legal interval for {name} from the loader message: {exc}") from exc
        lo, hi = float(m.group(1)), float(m.group(2))
    else:
        raise BoxFormatError(f"loader accepted {name} = {_PROBE_OUT_OF_RANGE}; no upper limit to read")
    build(lo)
    build(hi)
    return lo, hi


def _disease_builder(box: ControlPointDiseaseBox, name: str):
    base = box.to_params()

    def build(v):
        p = dict(base)
        p[name] = v
        return ControlPointDiseaseBox.from_params(box.key, box.description, p, f"probe.{box.key}")

    return build


def _liver_raw(liver: ControlPointLiverBox, ys=None, scalars=None, description=None) -> dict:
    ys = liver.production_points if ys is None else ys
    sc = {n: float(getattr(liver, n)) for n in LIVER_CP_SCALARS}
    if scalars:
        sc.update(scalars)
    return {
        "box": "liver",
        "form": "control_points",
        "n_patient_knobs": int(liver.n_patient_knobs),
        "description": liver.description if description is None else description,
        "params": {
            "push_to_production": [
                {"push": float(x), "production_mg_per_L_per_h": float(y)} for x, y in zip(liver.push_points, ys)
            ],
            **sc,
        },
    }


def _liver_scalar_builder(liver: ControlPointLiverBox, name: str):
    def build(v):
        return liver_box_from_json(_liver_raw(liver, scalars={name: v}), "probe.liver")

    return build


def _production_lower_bound(liver: ControlPointLiverBox) -> float:
    """加载器对推→产量曲线的要求是"≥ 0 且单调不减"（报错里不带区间）：核 0 能加载、负数被拒，下界就是 0。"""
    ys = np.zeros_like(liver.production_points)
    liver_box_from_json(_liver_raw(liver, ys=ys), "probe.liver")
    ys_bad = ys.copy()
    ys_bad[0] = -1e-9
    try:
        liver_box_from_json(_liver_raw(liver, ys=ys_bad), "probe.liver")
    except BoxFormatError as exc:
        if ">= 0" not in str(exc):
            raise BoxFormatError(f"unexpected loader message for negative production: {exc}") from exc
        return 0.0
    raise BoxFormatError("loader accepted negative production; the >= 0 rule moved, re-read boxes.py")


# log severity_peak_gain 的界：加载器只要求 gain > 0（开区间、无上限），但向量里存的是对数，写回时取 exp。
# exp 在浮点里会下溢成 0.0（对数 < 约 -745）、上溢报错（> 约 709.78），所以"对数无界"并不等于"加载器都接受"：
# 2026-11-10 起点 2 的 L-BFGS-B 试探步把对数推到下溢区，exp 得 0.0，加载器拒，worker 崩。
# - 下界 = log(最小正规浮点数 sys.float_info.min) ≈ -708.4：在它之上 exp 一定是正的正规数，满足 > 0，且不靠次正规数的舍入。
# - 上界 = log(最大有限浮点数 sys.float_info.max) − 1e-3 ≈ 709.78：在它之下 exp 一定有限；减 1e-3 是因为 log 的结果
#   舍入后再 exp 可能恰好越过最大有限数，1e-3 远大于这点舍入（1e-13 量级）。碰上界时有限差分改后向（fixed_z_gradient），
#   试探点也在界内。
# 这两个数只表达"浮点能表示的 > 0"，不带机制偏好；L-BFGS-B 把每一步投影回界内，所以拟合碰到的值都是加载器接受的值。
LOG_GAIN_BOUNDS = (math.log(sys.float_info.min), math.log(sys.float_info.max) - 1e-3)


def _gain_is_open_positive(box: ControlPointDiseaseBox) -> None:
    """加载器对 severity_peak_gain 只要求 > 0（无上界）：核 0 被拒、对数界两端 exp 回去都能加载。"""
    build = _disease_builder(box, "severity_peak_gain")
    try:
        build(0.0)
    except BoxFormatError as exc:
        if "> 0" not in str(exc):
            raise BoxFormatError(f"unexpected loader message for gain 0: {exc}") from exc
    else:
        raise BoxFormatError("loader accepted severity_peak_gain = 0; the > 0 rule moved, re-read boxes.py")
    build(math.exp(LOG_GAIN_BOUNDS[0]))
    build(math.exp(LOG_GAIN_BOUNDS[1]))


# ------------------------------------------------------------------ pack / unpack


@dataclass(frozen=True)
class ParamSpec:
    name: str  # 向量分量名，如 bacterial_pneumonia.push_h36、liver.production_increment_3
    box: str  # 疾病盒 key 或 "liver"
    lo: float | None
    hi: float | None


def _require_control_points(box_set: BoxSet) -> None:
    if not isinstance(box_set.liver, ControlPointLiverBox):
        raise BoxFormatError("arm B fits the control_points form only; liver box is not control_points")
    missing = [k for k in DISEASE_BOX_KEYS if k not in box_set.diseases]
    if missing:
        raise BoxFormatError(f"arm B needs all five disease boxes; missing {missing}")
    for k in DISEASE_BOX_KEYS:
        if not isinstance(box_set.diseases[k], ControlPointDiseaseBox):
            raise BoxFormatError(f"arm B fits the control_points form only; {k} is not control_points")


def param_specs(box_set: BoxSet) -> list:
    """向量每个分量的名字、属于哪个盒子、上下界（向量单位）。上下界从加载器探出来。"""
    _require_control_points(box_set)
    specs = []
    for key in DISEASE_BOX_KEYS:
        box = box_set.diseases[key]
        for n in DISEASE_CP_PARAM_NAMES:
            if n == "severity_peak_gain":
                _gain_is_open_positive(box)
                specs.append(ParamSpec(f"{key}.log_severity_peak_gain", key, *LOG_GAIN_BOUNDS))
            elif n == "severity_peak_shift_h":
                lo, hi = _probe_interval(_disease_builder(box, n), f"{key}.{n}")
                specs.append(ParamSpec(f"{key}.severity_peak_shift_days", key, lo / SHIFT_UNIT_H, hi / SHIFT_UNIT_H))
            else:
                lo, hi = _probe_interval(_disease_builder(box, n), f"{key}.{n}")
                specs.append(ParamSpec(f"{key}.{n}", key, lo, hi))
    liver = box_set.liver
    lo0 = _production_lower_bound(liver)
    specs.append(ParamSpec("liver.production_at_push_0", "liver", lo0, None))
    for i in range(1, len(liver.production_points)):
        specs.append(ParamSpec(f"liver.production_increment_{i}", "liver", lo0, None))
    for n in LIVER_CP_SCALARS:
        if n == "z_basal_log_sd" and liver.n_patient_knobs == 1:
            continue  # 加载器：一个旋钮时必须是 0，不是自由数
        lo, hi = _probe_interval(_liver_scalar_builder(liver, n), f"liver.{n}")
        specs.append(ParamSpec(f"liver.{n}", "liver", lo, hi))
    return specs


def pack(box_set: BoxSet):
    """控制点形的一套盒子 → (向量, 上下界列表, 名字列表)。推→产量曲线按"起点 + 每段非负增量"摊开。"""
    specs = param_specs(box_set)
    values = []
    for key in DISEASE_BOX_KEYS:
        box = box_set.diseases[key]
        p = box.to_params()
        for n in DISEASE_CP_PARAM_NAMES:
            if n == "severity_peak_gain":
                values.append(math.log(p[n]))
            elif n == "severity_peak_shift_h":
                values.append(p[n] / SHIFT_UNIT_H)
            else:
                values.append(p[n])
    liver = box_set.liver
    ys = np.asarray(liver.production_points, dtype=float)
    values.append(float(ys[0]))
    values.extend(float(d) for d in np.diff(ys))
    for n in LIVER_CP_SCALARS:
        if n == "z_basal_log_sd" and liver.n_patient_knobs == 1:
            continue
        values.append(float(getattr(liver, n)))
    vec = np.asarray(values, dtype=float)
    if len(vec) != len(specs):
        raise AssertionError(f"pack produced {len(vec)} values for {len(specs)} specs")
    return vec, [(s.lo, s.hi) for s in specs], [s.name for s in specs]


def _check_names(names, template_box_set: BoxSet):
    expected = [s.name for s in _cached_specs(template_box_set)]
    if list(names) != expected:
        raise ValueError("names do not match this template's packing order")


_SPEC_CACHE: dict = {}


def _cached_specs(box_set: BoxSet):
    k = id(box_set)
    if k not in _SPEC_CACHE:
        _SPEC_CACHE[k] = (box_set, param_specs(box_set))
    return _SPEC_CACHE[k][1]


def unpack(vector, names, template_box_set: BoxSet, provenance: str) -> dict:
    """向量写回一套盒子（与 A 臂同格式的 JSON 字典）：{文件名: JSON 对象}，六个文件。

    provenance：写进每个盒子 description 的一句来历（哪个起点、哪次拟合）。
    """
    _check_names(names, template_box_set)
    x = np.asarray(vector, dtype=float)
    if x.shape != (len(names),) or not np.all(np.isfinite(x)):
        raise ValueError("vector must be finite and match names")
    pos = {n: i for i, n in enumerate(names)}
    out = {}
    for key in DISEASE_BOX_KEYS:
        params = {}
        for n in DISEASE_CP_PARAM_NAMES:
            if n == "severity_peak_gain":
                params[n] = float(math.exp(x[pos[f"{key}.log_severity_peak_gain"]]))
            elif n == "severity_peak_shift_h":
                params[n] = float(x[pos[f"{key}.severity_peak_shift_days"]] * SHIFT_UNIT_H)
            else:
                params[n] = float(x[pos[f"{key}.{n}"]])
        out[f"disease_{key}.json"] = {
            "box": "disease",
            "form": "control_points",
            "disease_key": key,
            "description": (
                f"Arm B (gradient fit) disease box for {DISEASE_NAMES[key]}. Same control-point form as arm A1: "
                "IL-6-like push and IFN-alpha-like brake (both 0-1) on the fixed grid 0-240 h since onset for the "
                "severity-0.5 patient, joined by shape-preserving monotone interpolation; severity_peak_gain and "
                "severity_peak_shift_h move the push curve with severity as described in greybox/boxes.py. "
                "Every number was chosen by L-BFGS-B on the 26 practice cases plus lambda x soft-test deviations "
                f"(arm_b/fit.py); no hand edits. {provenance}"
            ),
            "params": params,
        }
    liver = template_box_set.liver
    y0 = x[pos["liver.production_at_push_0"]]
    incs = [x[pos[f"liver.production_increment_{i}"]] for i in range(1, len(liver.production_points))]
    ys = np.concatenate([[y0], y0 + np.cumsum(incs)])
    scalars = {}
    for n in LIVER_CP_SCALARS:
        if n == "z_basal_log_sd" and liver.n_patient_knobs == 1:
            scalars[n] = 0.0
        else:
            scalars[n] = float(x[pos[f"liver.{n}"]])
    out["liver.json"] = _liver_raw(
        liver,
        ys=ys,
        scalars=scalars,
        description=(
            "Arm B (gradient fit) liver tap g. Fixed multiplicative wiring of greybox/boxes.py "
            "(ControlPointLiverBox): production = basal x exp(z_basal_log_sd*z2) + f(push) x "
            "exp(z_push_amplitude_log_sd*z1) x (1 - brake_max_suppression*brake) x "
            "(1 - (1 - block_residual_at_full)*block) x (liver_residual_at_zero + (1 - liver_residual_at_zero)*liver). "
            "push_to_production keeps arm A1 v000's push knots; its production values were fitted as "
            "'value at push 0 + non-negative increments', so the curve is non-decreasing by construction. "
            "Every number was chosen by L-BFGS-B on the 26 practice cases plus lambda x soft-test deviations "
            f"(arm_b/fit.py); no hand edits. {provenance}"
        ),
    )
    return out


def box_set_from_raw(raw_files: dict, directory=None) -> BoxSet:
    """{文件名: JSON 对象} → BoxSet，过加载器的全部校验（与 load_box_set 同一套）。"""
    liver = liver_box_from_json(raw_files["liver.json"], "liver.json")
    bs = BoxSet(liver, {}, directory)
    for key in DISEASE_BOX_KEYS:
        name = f"disease_{key}.json"
        bs.diseases[key] = disease_box_from_json(raw_files[name], name)
    return bs


def write_box_dir(raw_files: dict, directory: str) -> None:
    """写一个盒子目录（liver.json + 五个 disease_<key>.json，只这六个文件）。"""
    os.makedirs(directory, exist_ok=True)
    for name, raw in raw_files.items():
        with open(os.path.join(directory, name), "w", encoding="utf-8") as fh:
            json.dump(raw, fh, ensure_ascii=False, indent=1)
            fh.write("\n")


# ------------------------------------------------------------------ 软题：定义从冻结考题来


def soft_test_calls():
    """冻结考题里所有软题（marker soft），parametrize 的按参数展开。返回 [(名字, 可调用(boxes))]。"""
    calls = []
    for fname, fn in inspect.getmembers(test_units, inspect.isfunction):
        if not fname.startswith("test_") or fn.__module__ != test_units.__name__:
            continue
        marks = getattr(fn, "pytestmark", [])
        if not any(m.name == "soft" for m in marks):
            continue
        params = [m for m in marks if m.name == "parametrize"]
        if not params:
            calls.append((fname, lambda bs, fn=fn: fn(bs)))
            continue
        if len(params) != 1:
            raise ValueError(f"{fname}: more than one parametrize mark; extend soft_test_calls")
        argname, values = params[0].args[0], params[0].args[1]
        for v in values:
            calls.append((f"{fname}[{v}]", lambda bs, fn=fn, a=argname, v=v: fn(bs, **{a: v})))
    if not calls:
        raise ValueError("no soft tests found in test_units.py")
    return calls


def run_soft_tests(boxes: BoxSet) -> list:
    """跑全部软题，接住它们各自交给 soft_report 的记录（考题文件不改，只在这次调用里替换模块里的 soft_report）。"""
    recs = []
    original = test_units.soft_report

    def collect(test_id, expected, observed, within, source):
        recs.append({"test": test_id, "expected": expected, "observed": observed, "within_expectation": bool(within),
                     "source": source})

    test_units.soft_report = collect
    try:
        for _name, call in soft_test_calls():
            call(boxes)
    finally:
        test_units.soft_report = original
    return recs


_OP_RE = re.compile(r"^(>=|<=|>|<)\s*([-+0-9.eE]+)$")


def soft_interval(rec: dict):
    """一条软题记录的期望区间 (lo, hi)（None = 无界）。读法全部来自考题自己写进记录的 expected。"""
    e = rec["expected"]
    if isinstance(e, list):
        if len(e) != 2:
            raise ValueError(f"{rec['test']}: expected list must be [lo, hi]")
        return float(e[0]), float(e[1])
    if isinstance(e, (int, float)) and not isinstance(e, bool):
        if not rec["test"].endswith(".rise_start_h"):
            raise ValueError(f"{rec['test']}: bare-number expectation only known for U3 rise_start_h")
        return float(e) - U3_RISE_START_TOLERANCE_H, float(e) + U3_RISE_START_TOLERANCE_H
    if isinstance(e, str):
        m = _OP_RE.match(e.strip())
        if not m:
            raise ValueError(f"{rec['test']}: cannot read expectation {e!r}")
        op, b = m.group(1), float(m.group(2))
        return (b, None) if op in (">", ">=") else (None, b)
    raise ValueError(f"{rec['test']}: cannot read expectation {e!r}")


def soft_deviation(rec: dict) -> float:
    """偏差（对数单位）：在期望区间里 = 0；在外 = |ln(观测 / 最近的区间端点)|；观测不存在或 ≤ 0 = SOFT_MISSING_DEVIATION。

    每次都核对：按区间判的"在不在里面"与考题自己记的 within_expectation 一致（只有观测正好落在严格不等号的端点上可以不一致，
    那时偏差本来就是 0）；不一致说明这里的读法与考题定义分了家，直接报错。
    """
    obs = rec["observed"]
    lo, hi = soft_interval(rec)
    if obs is None or not isinstance(obs, (int, float)) or not math.isfinite(obs) or obs <= 0:
        if rec["within_expectation"]:
            raise ValueError(f"{rec['test']}: test says within but observed is {obs!r}")
        return SOFT_MISSING_DEVIATION
    obs = float(obs)
    if lo is not None and obs < lo:
        dev = math.log(lo / obs)
    elif hi is not None and obs > hi:
        dev = math.log(obs / hi)
    else:
        dev = 0.0
    inside = dev == 0.0
    on_edge = obs == lo or obs == hi
    if inside != rec["within_expectation"] and not on_edge:
        raise ValueError(f"{rec['test']}: interval reading {lo}..{hi} disagrees with the test's own verdict for {obs}")
    return dev


def soft_penalty(boxes: BoxSet):
    recs = run_soft_tests(boxes)
    devs = [soft_deviation(r) for r in recs]
    for r, d in zip(recs, devs):
        r["deviation"] = d
    return float(sum(devs)), recs


# ------------------------------------------------------------------ 目标与梯度


@dataclass
class PracticeProblem:
    cases: list
    scenarios: list = field(default_factory=list)
    times: list = field(default_factory=list)
    values: list = field(default_factory=list)
    boxes_used: list = field(default_factory=list)  # 每例用到哪几个疾病盒（combine.COMPOSITIONS）

    @staticmethod
    def from_cases(cases) -> "PracticeProblem":
        if not cases:
            raise ValueError("no practice cases")
        pr = PracticeProblem(list(cases))
        for c in pr.cases:
            pr.scenarios.append(forward.scenario_from_case(c))
            pr.times.append(np.asarray(c.times_h(), dtype=float))
            pr.values.append(np.asarray(c.values_mg_l(), dtype=float))
            pr.boxes_used.append({k for k, _ in COMPOSITIONS[c.diagnosis_key]})
        return pr


@dataclass
class ObjectiveValue:
    f: float
    main_metric: float
    soft_sum: float
    soft_records: list
    case_errors: np.ndarray
    z: list  # [(z1, z2)] 每例


def evaluate_objective(vector, names, template_box_set: BoxSet, problem: PracticeProblem) -> ObjectiveValue:
    raw = unpack(vector, names, template_box_set, _IN_MEMORY_PROVENANCE)
    boxes = box_set_from_raw(raw)
    ev = evaluate.evaluate_cases(boxes, problem.cases)
    soft_sum, recs = soft_penalty(boxes)
    errs = np.array([r.abs_log_error for r in ev["results"]])
    return ObjectiveValue(
        f=float(ev["main_metric"] + SOFT_PENALTY_WEIGHT * soft_sum),
        main_metric=float(ev["main_metric"]),
        soft_sum=soft_sum,
        soft_records=recs,
        case_errors=errs,
        z=[(r.z1, r.z2) for r in ev["results"]],
    )


def objective(vector, names, template_box_set, practice_cases):
    """练习集主指标（greybox.evaluate.evaluate_cases 的 main_metric，即 metrics.py 口径）+ λ × 软考题偏差之和。"""
    problem = practice_cases if isinstance(practice_cases, PracticeProblem) else PracticeProblem.from_cases(practice_cases)
    return evaluate_objective(vector, names, template_box_set, problem).f


def _fixed_z_case_error(boxes: BoxSet, problem: PracticeProblem, i: int, z) -> float:
    pred = forward.predict(boxes, problem.scenarios[i], problem.times[i], z[0], z[1])
    return metrics.case_abs_log_error(pred, problem.values[i])


def fixed_z_gradient(vector, names, template_box_set: BoxSet, problem: PracticeProblem, base: ObjectiveValue,
                     bounds) -> np.ndarray:
    """每例 z 固定在 base 里推出的值，对每个分量做前向差分（碰上界改后向）。

    一个疾病盒的数只影响用到这个盒子的病例（combine.COMPOSITIONS），其余病例的误差差分精确为 0，不重算；
    肝脏盒的数影响全部病例。软题每次全部重跑（便宜，且不必猜哪条题用到哪个盒子）。
    """
    x = np.asarray(vector, dtype=float)
    n_cases = len(problem.cases)
    g = np.zeros_like(x)
    for j, name in enumerate(names):
        box = name.split(".", 1)[0]
        h = FD_STEP
        hi = bounds[j][1]
        if hi is not None and x[j] + h > hi:
            h = -FD_STEP
        xj = x.copy()
        xj[j] += h
        boxes = box_set_from_raw(unpack(xj, names, template_box_set, _IN_MEMORY_PROVENANCE))
        errs = base.case_errors.copy()
        for i in range(n_cases):
            if box == "liver" or box in problem.boxes_used[i]:
                errs[i] = _fixed_z_case_error(boxes, problem, i, base.z[i])
        soft_sum, _ = soft_penalty(boxes)
        fj = metrics.main_metric(errs) + SOFT_PENALTY_WEIGHT * soft_sum
        g[j] = (fj - base.f) / h
    return g


# ------------------------------------------------------------------ 起点


def random_start(template_box_set: BoxSet, seed: int):
    """按文件顶部写死的规则抽一个随机起点（向量）。"""
    _, bounds, names = pack(template_box_set)
    rng = np.random.default_rng(seed)
    x = np.empty(len(names))
    for j, (name, (lo, hi)) in enumerate(zip(names, bounds)):
        if name.endswith(".log_severity_peak_gain"):
            x[j] = rng.uniform(*RANDOM_LOG_GAIN_RANGE)
        elif name.endswith(".severity_peak_shift_days"):
            x[j] = rng.uniform(lo * RANDOM_SHIFT_FRACTION, hi * RANDOM_SHIFT_FRACTION)
        elif name == "liver.production_at_push_0":
            x[j] = rng.uniform(*RANDOM_PRODUCTION_AT_ZERO_RANGE)
        elif name.startswith("liver.production_increment_"):
            x[j] = rng.uniform(*RANDOM_PRODUCTION_INCREMENT_RANGE)
        else:
            if lo is None or hi is None:
                raise ValueError(f"{name}: no rule for an unbounded parameter")
            x[j] = rng.uniform(lo, hi)
    return x


# ------------------------------------------------------------------ 拟合


@dataclass
class StartResult:
    start: int
    label: str
    x0: np.ndarray
    x: np.ndarray
    f0: float
    f: float
    main_metric: float
    soft_sum: float
    n_iter: int
    n_fun: int
    n_restarts: int
    stop_reason: str
    seconds: float
    history: list


class _Deadline(Exception):
    pass


def fit_one_start(x0, names, bounds, template_box_set: BoxSet, problem: PracticeProblem, *, maxiter: int,
                  deadline_epoch: float, log, start: int = 0, label: str = "") -> StartResult:
    """一个起点的 L-BFGS-B（jac = z 固定处的前向差分）。线搜索失败就从目前最好点重启；连续两次零进展停。"""
    from scipy.optimize import minimize

    t_start = time.time()
    state = {"n_fun": 0, "best": None, "best_x": np.asarray(x0, dtype=float).copy(), "iter": 0}
    history = []

    def fun(x):
        if time.time() > deadline_epoch:
            raise _Deadline()
        ov = evaluate_objective(x, names, template_box_set, problem)
        g = fixed_z_gradient(x, names, template_box_set, problem, ov, bounds)
        state["n_fun"] += 1
        if state["best"] is None or ov.f < state["best"].f:
            state["best"] = ov
            state["best_x"] = np.asarray(x, dtype=float).copy()
        return ov.f, g

    def callback(intermediate_result):
        state["iter"] += 1
        best = state["best"]
        hard = hard_status(box_set_from_raw(unpack(state["best_x"], names, template_box_set, _IN_MEMORY_PROVENANCE)))
        rec = {"iter": state["iter"], "f": best.f, "main": best.main_metric, "soft": best.soft_sum,
               "n_fun": state["n_fun"], "hard": hard, "elapsed_s": round(time.time() - t_start, 1)}
        history.append(rec)
        log(f"start {start} ({label}) iter {rec['iter']} f {rec['f']:.5f} main {rec['main']:.5f} "
            f"soft {rec['soft']:.4f} n_fun {rec['n_fun']} hard {hard} t {rec['elapsed_s']}s")
        if state["iter"] >= maxiter or time.time() > deadline_epoch:
            raise StopIteration

    x = np.asarray(x0, dtype=float).copy()
    stop_reason = ""
    stalled = 0
    restarts = 0
    while True:
        iter_before = state["iter"]
        try:
            res = minimize(fun, x, jac=True, method="L-BFGS-B", bounds=bounds, callback=callback,
                           options={"maxiter": max(1, maxiter - state["iter"]), "maxfun": 10**7})
        except _Deadline:
            stop_reason = "deadline reached inside a line search; kept the best point seen"
            break
        x = state["best_x"].copy()
        if state["iter"] >= maxiter:
            stop_reason = f"maxiter {maxiter} reached"
            break
        if time.time() > deadline_epoch:
            stop_reason = "deadline reached"
            break
        if res.status == 0:
            stop_reason = f"converged: {res.message}"
            break
        # 线搜索失败（目标在 z 跳变处不光滑）等：从最好点重启
        restarts += 1
        if state["iter"] == iter_before:
            stalled += 1
        else:
            stalled = 0
        log(f"start {start} ({label}) L-BFGS-B stopped: status {res.status} {res.message}; restart {restarts} "
            f"from best f {state['best'].f:.5f} (stalled {stalled})")
        if stalled >= MAX_STALLED_RESTARTS:
            stop_reason = f"stalled: {MAX_STALLED_RESTARTS} restarts in a row without an accepted step ({res.message})"
            break
    ov0 = evaluate_objective(x0, names, template_box_set, problem)
    best = state["best"] if state["best"] is not None else ov0
    return StartResult(start, label, np.asarray(x0, dtype=float), state["best_x"], ov0.f, best.f, best.main_metric,
                       best.soft_sum, state["iter"], state["n_fun"], restarts, stop_reason, time.time() - t_start,
                       history)


def hard_status(boxes: BoxSet) -> str:
    """进度日志用的硬约束快查（在本进程里调冻结考题的硬题函数与网格扫描）；终判以 pytest 子进程为准。"""
    fails = []
    try:
        constraints.check_box_set(boxes)
    except constraints.HardConstraintViolation as exc:
        fails.append(f"U10:{exc}")
    for fname, fn in inspect.getmembers(test_units, inspect.isfunction):
        if not fname.startswith("test_") or "_hard_" not in fname or fname.startswith("test_U10"):
            continue
        params = inspect.signature(fn).parameters
        try:
            fn(boxes) if "boxes" in params else fn()
        except AssertionError as exc:
            fails.append(f"{fname.split('_')[1]}:{str(exc).splitlines()[0] if str(exc) else 'assert'}")
    return "ok" if not fails else "FAIL[" + "; ".join(fails) + "]"


def fit(template_box_set, practice_cases, starts, *, maxiter: int, deadline_epoch: float, log):
    """多起点 L-BFGS-B（串行；整晚的并行跑法见 arm_b/run_fit.py），返回 (练习集目标最好的那个起点, 全部起点结果)。

    starts：[(起点编号, 标签, 向量)]。
    """
    problem = practice_cases if isinstance(practice_cases, PracticeProblem) else PracticeProblem.from_cases(practice_cases)
    _, bounds, names = pack(template_box_set)
    results = []
    for k, label, x0 in starts:
        results.append(fit_one_start(x0, names, bounds, template_box_set, problem, maxiter=maxiter,
                                     deadline_epoch=deadline_epoch, log=log, start=k, label=label))
    best = min(results, key=lambda r: r.main_metric)
    return best, results


def format_exception(exc: BaseException) -> str:
    return "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
