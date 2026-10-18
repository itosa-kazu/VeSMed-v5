"""把仓库里的病例 JSON（v5 格式，或 cases/ 下的小样格式）变成 Patient。

只做三件事：轴名对齐、单位换算、把暴露/动作/影像读成结构化字段。不做任何医学推断。
"""
from __future__ import annotations

import json
from pathlib import Path

from .schema import Action, CheckResult, Exposure, Observation, Patient
from .stories import LABS, ULTRASOUND

_ALIAS: dict[str, str] = {}
for _lab, _spec in LABS.items():
    for _a in _spec.aliases:
        _ALIAS[_a] = _lab

_BILI_UMOL_PER_MGDL = 17.1


def _convert(lab: str, value: float, unit: str | None) -> float:
    u = (unit or "").strip().lower().replace("µ", "u")
    if lab == "bili" and u in ("umol/l", "μmol/l", "micromol/l"):
        return value / _BILI_UMOL_PER_MGDL
    return value


def parse_exposure_args(specs: list[str] | None) -> tuple[Exposure, ...]:
    """命令行写法 drug:start:stop，stop 可写 none。"""
    out = []
    for s in specs or []:
        parts = s.split(":")
        if len(parts) != 3:
            raise ValueError(f"exposure spec must be drug:start_day:stop_day, got {s!r}")
        drug, start, stop = parts
        out.append(Exposure(drug, float(start), None if stop.lower() in ("none", "") else float(stop), source_text="cli"))
    return tuple(out)


def load_case(path: str | Path, exposures: tuple[Exposure, ...] = (), now_day: float | None = None, use_imaging: bool = False) -> Patient:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    obs: list[Observation] = []
    for lt in data.get("lab_trajectories", []):
        lab = _ALIAS.get(lt.get("axis_id", ""))
        if lab is None:
            continue
        for o in lt.get("observations", []):
            if o.get("value") is None:
                continue
            obs.append(Observation(lab, float(o["day"]), _convert(lab, float(o["value"]), lt.get("unit") or o.get("unit"))))
    exps = list(exposures)
    for e in data.get("exposures", []):
        exps.append(Exposure(e["drug"], float(e["start_day"]), None if e.get("stop_day") is None else float(e["stop_day"]), e.get("source_text_value", "")))
    acts = [Action(a["action_id"], float(a["day"]), a.get("source_text_value", "")) for a in data.get("actions", []) if a.get("day") is not None]
    checks: list[CheckResult] = []
    if use_imaging:
        imaging = data.get("imaging") or []
        if isinstance(imaging, dict):
            imaging = [imaging]
        for im in imaging:
            if "biliary_duct_dilation" in im:
                checks.append(CheckResult(ULTRASOUND, float(im.get("day", 0.0)), bool(im["biliary_duct_dilation"]), im.get("source_text_value", "")))
            else:
                for m in im.get("mapped_axes", []):
                    if m.get("axis_id") == "biliary_obstruction_activity":
                        checks.append(CheckResult(ULTRASOUND, float(im.get("day", 0.0)), float(m.get("value", 0.0)) >= 0.5, im.get("source_text_value", "")))
    obs.sort(key=lambda o: (o.day, o.lab))
    return Patient(
        case_id=data.get("case_id", Path(path).stem),
        observations=tuple(obs),
        exposures=tuple(exps),
        actions=tuple(acts),
        checks=tuple(checks),
        now_day=now_day,
    )
