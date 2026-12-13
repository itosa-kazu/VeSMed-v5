"""丢一个病例进来，看这套东西自己怎么想（第五步入口）。

用法（仓库根）：
  python -m v7.ask --case-file <病例.txt 或 病例.json> --out <结果.txt> [--cutoff-day D] [--blocks-dir v7/blocks]

- 自由文字病例（.txt / .md，中文、日文、英文都行）：先新开一场 Gemini 对话把所见抽成引擎认的格式（每个病例一场，
  不进填数那场），抽出来的落成 `<结果>_抽取/case.json` 给人看；
- 结构化病例（仓库病例格式的 .json）直接进，不过抽取；
- 除了「抽所见」那一步，结果里每一个字都是引擎自己算出来的东西直接排版，不经任何模型润色、补理由。

结果里的七段：读到了什么 / 没用上什么；最像的几个病和把握、「都不像」的把握；靠前每个病凭哪些所见加分扣分
（拿掉这一条再算一遍的差）；引擎认为病人身体现在的状态；往后几天的走向和范围；最想补哪项检查；用时。
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

from v6.schema import V6ActionEvent, V6Patient, load_patient_from_case_json, load_v6_vocab
from vocab.vocab import Vocab

from . import engine_inference as ei
from .benchmark_progressive import load_early_patient_with_result_delay
from .block_io import DEFAULT_BLOCKS_DIR, load_v7_system, verify_v7_blocks_manifest
from .engine_blocks import V7System, get_v7_continuous_bounds
from .engine_forward import ForwardOutput, forward_simulate
from .vocab_overlay import load_v7_vocab, vocab_splits

ROOT = Path(__file__).resolve().parents[1]
AGY = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\wangw\AppData\Local")) / "agy" / "bin" / "agy.exe"
AGY_MODEL = "gemini-4-neon-high"
# 抽所见那场只读写自己的小目录：网页、下载、终端命令一律拒掉（与填数那场同一张拒绝表）
AGY_DENY = '{"permissions":{"deny":["read_url(*)","download_url(*)","execute_url(*)","command(*)"]}}'

FORECAST_DAYS_AHEAD: tuple[float, ...] = (1.0, 2.0, 3.0, 5.0)
FORECAST_PRIORITY: tuple[str, ...] = (
    "body_temperature", "serum_crp", "white_blood_cell_count", "oxygen_saturation", "respiratory_rate",
    "heart_rate", "systolic_blood_pressure", "serum_procalcitonin", "serum_lactate", "serum_creatinine",
    "brain_natriuretic_peptide", "nt_pro_bnp", "d_dimer", "serum_ldh", "serum_bilirubin_total",
)
MAX_FORECAST_ITEMS = 7
TOP_N_SHOWN = 4          # 「最像」列几个病
TOP_N_EXPLAINED = 3      # 「凭什么」「身体状态」讲几个病
SEVERITY_WORDS = {0.6: "轻", 1.0: "中", 1.6: "重"}
EXAM_CATEGORIES_EXCLUDED = {"symptom", "context"}


# ---------------------------------------------------------------------------
# 白话停话（不报程序错）
# ---------------------------------------------------------------------------


LOG_ODDS_SHOWN = math.log(1.25)  # 赔率变不到 1.25 倍的所见不列


def _log_odds(res: Any, did: str) -> float:
    """某张卡对「其余所有可能（其他卡 + 都不像）」的对数赔率，按引擎自己的边际似然和先验算（不经已饱和的后验百分数）。"""
    lm = res.log_marginal_liks
    cands = [d for d in res.posterior if d != "__unknown__"]
    n = max(len(cands), 1)
    lp_each = math.log((1.0 - ei.PRIOR_UNKNOWN_MASS) / n)
    joints = {d: lm[d] + lp_each for d in cands if d in lm}
    joints["__unknown__"] = res.log_lik_unknown + math.log(ei.PRIOR_UNKNOWN_MASS)
    if did not in joints:
        return -math.inf
    others = np.asarray([v for k, v in joints.items() if k != did], dtype=np.float64)
    m = float(np.max(others))
    return float(joints[did] - (m + math.log(float(np.sum(np.exp(others - m))))))


def _ratio(x: float) -> str:
    r = math.exp(min(x, 700.0))
    if r < 10:
        return f"{r:.1f}"
    if r < 1000:
        return f"{r:.0f}"
    e = int(math.floor(math.log10(r)))
    return f"{r / 10 ** e:.0f}×10^{e}" if e < 300 else "极大"


class PlainStop(Exception):
    """入口该停下时说的一句白话。"""


# ---------------------------------------------------------------------------
# 1. 抽所见（只有这一步用模型；每个病例新开一场）
# ---------------------------------------------------------------------------

EXTRACT_RULES = """# 抽所见的规矩（只做这一件事）

`病例原文.txt` 是一段医生自己写的病例（中文、日文或英文）。请把里面写到的所见抽成 `case.json`，引擎只认 `词表.md` 里的项。

- 只抽原文写了的东西，不补、不猜、不下诊断、不评论病情。
- 日子：第 0 天 = 这次就诊 / 入院那天；之前是负数，之后是正数。原文只说「三天前开始发热」这类，就记在对应的负数天；说不清哪天的，写你最有把握的那天并在 `day_approximate` 写 true。
- 每条所见写 `axis_id`（词表 id）、`value`、`unit`、`day`、`source_text_value`（原文那一句原样抄）。
  - 连续项（continuous）：`value` 写数字，单位用词表里写的单位；原文单位不同就换算过来。只有「>200」「<0.5」这类就照写成字符串。只写了「高」「低」「正常」没有数的，`value` 写 "high" / "low" / "normal"。
  - 有无项（binary）：有 = 1，原文明说没有 = 0。没提到的不写。
- 医生做的处理写进 `actions`：`action_id` 只能用 `动作表.md` 里的名字，写 `day` 和 `source_text_value`。表里没有的处理写进 `unmapped_findings`。
- 年龄、性别写进 `demographics`（{"age": 数字, "sex": "M" / "F"}）。
- 既往歴・生活歴・曝露歴：词表里有对应项的（词表 `context` 一节），照有无项写进 `observations`（有 = 1，原文明说没有 = 0）。
- 背景写进 `host_features`（都可省）：`immunosuppression`（0 = 无，1 = 重度免疫抑制，如 HIV 且 CD4 很低、大剂量免疫抑制剂、移植后）、`neutropenia_severity`（0 = 无，0.9 = 重度粒细胞缺乏）、`cirrhosis_severity`（0 = 无，1 = 失代偿肝硬化）、`ckd_severity`（0 = 无，1 = 透析前后的重度慢性肾病）。
- 原文里有、但词表里找不到对应项的所见（或说不清是哪天的、没法变成数的），一条一条写进 `unmapped_findings`：{"text": 原文那一句, "reason": 一句话说为什么没抽}。宁可多列，别丢。
- `case.json` 的整体样子：
```
{"case_id": "...", "demographics": {...}, "day_convention": "第 0 天 = ...",
 "symptom_onset_day": 起病那天（负数，可省）,
 "observations": [{"axis_id": "...", "value": ..., "unit": "...", "day": 0, "source_text_value": "..."}],
 "actions": [{"action_id": "...", "day": 0, "source_text_value": "..."}],
 "host_features": {...}, "unmapped_findings": [{"text": "...", "reason": "..."}]}
```
- 不跑任何命令，不联网，只读写本目录里的文件。写完 `case.json` 就停，最终回答一句话说抽了几条、几条没抽。
"""


def _render_vocab_md(vocab: Vocab) -> str:
    """给抽所见那场看的词表：按分类分节；被拆开的旧词不列（只列拆出来的新项）。"""
    split_away = set(vocab_splits(vocab))
    lines = ["# 词表（引擎认得的所见；axis_id 只能用这里的 id）", "", "每行：id ｜ 日本語 ｜ English ｜ 种类 ｜ 单位", ""]
    cat = None
    for it in sorted(vocab.items.values(), key=lambda x: (x.category or "", x.id)):
        if it.id in split_away:
            continue
        if (it.category or "") != cat:
            cat = it.category or ""
            lines += ["", f"## {cat}", ""]
        lines.append(f"- `{it.id}` ｜ {it.name_ja} ｜ {it.name_en} ｜ {it.kind} ｜ {it.unit or ''}")
    return "\n".join(lines) + "\n"


def _known_action_ids(system: V7System) -> list[tuple[str, str]]:
    from v6.schema import V6_ACTIONS

    rows: dict[str, str] = {}
    for aid, spec in V6_ACTIONS.items():
        rows[aid] = f"{spec.name_ja} / {spec.name_en}"
    for aid in ("iv_fluid_resuscitation", "start_vasopressors", "start_tocilizumab"):
        rows.setdefault(aid, aid)
    for aid in system.manual.treatment_table:
        rows.setdefault(aid, aid)
    return sorted(rows.items())


def _manual_treatment_effects(blocks_dir: Path) -> dict[str, str]:
    raw = json.loads((blocks_dir / "state_manual.json").read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for ent in raw.get("treatments") or ():
        if isinstance(ent, dict) and isinstance(ent.get("action_ids"), list):
            for a in ent["action_ids"]:
                out[str(a)] = str(ent.get("effect", ""))
    return out


def extract_case_with_gemini(case_text: str, work_dir: Path, system: V7System, vocab: Vocab, blocks_dir: Path) -> tuple[Path, dict[str, Any]]:
    """新开一场 Gemini 对话，把自由文字病例抽成 case.json（落在 work_dir 给人看）。"""
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "病例原文.txt").write_text(case_text, encoding="utf-8")
    (work_dir / "词表.md").write_text(_render_vocab_md(vocab), encoding="utf-8")
    effects = _manual_treatment_effects(blocks_dir)
    act_lines = ["# 动作表（actions 的 action_id 只能用这里的名字）", ""]
    for aid, label in _known_action_ids(system):
        eff = effects.get(aid)
        act_lines.append(f"- `{aid}` ｜ {eff or label}")
    (work_dir / "动作表.md").write_text("\n".join(act_lines) + "\n", encoding="utf-8")
    (work_dir / "抽取规矩.md").write_text(EXTRACT_RULES, encoding="utf-8")
    prompt = "先读本目录的 `抽取规矩.md`，照它把 `病例原文.txt` 抽成本目录的 `case.json`。"
    (work_dir / "prompt.md").write_text(prompt, encoding="utf-8")
    if not AGY.exists():
        raise PlainStop("抽所见要用的 Gemini 命令行在这台机器上找不到，这次没法从自由文字里抽所见。")
    t0 = time.perf_counter()
    proc = subprocess.run(
        [str(AGY), "-p", prompt, "--model", AGY_MODEL, "--mode", "auto", "--settings", AGY_DENY,
         "--output-format", "json", "--print-timeout", "900s", "--log-file", str(work_dir / "agy.cli.log")],
        cwd=str(work_dir), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1000,
    )
    secs = time.perf_counter() - t0
    (work_dir / "agy.raw.json").write_text(proc.stdout or "", encoding="utf-8")
    (work_dir / "agy.stderr.txt").write_text(proc.stderr or "", encoding="utf-8")
    meta: dict[str, Any] = {"seconds": round(secs, 1), "exit": proc.returncode}
    try:
        r = json.loads(proc.stdout)
        meta["conversation_id"] = r.get("conversation_id")
        meta["denied_actions"] = r.get("denied_actions")
        meta["reply"] = r.get("response")
    except Exception:  # noqa: BLE001
        pass
    (work_dir / "agy.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    case_path = work_dir / "case.json"
    if not case_path.exists():
        raise PlainStop("从这段文字里没抽出任何所见（抽取那一步没有交回结果）。病例可能太短，或者没写具体的症状、体征、化验。")
    try:
        json.loads(case_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        raise PlainStop("抽取那一步交回的文件读不了，这次没法往下算。抽出来的原样留在了抽取目录里。")
    return case_path, meta


# ---------------------------------------------------------------------------
# 2. 病人
# ---------------------------------------------------------------------------


def load_patient(case_path: Path, vocab: Vocab, system: V7System, cutoff_day: float | None) -> tuple[V6Patient, dict[str, Any], list[str], list[dict[str, Any]]]:
    raw = json.loads(case_path.read_text(encoding="utf-8"))
    masked: list[dict[str, Any]] = []
    if cutoff_day is not None:
        patient, masked = load_early_patient_with_result_delay(case_path, vocab, cutoff_day=cutoff_day)
    else:
        patient = load_patient_from_case_json(case_path, vocab)
    notes: list[str] = []
    # 手册新写法声明过、v6 动作表不认的动作：从原文件补回来（否则加载时被丢掉）
    known = {(a.action_id, round(a.t_h, 3)) for a in patient.actions}
    extra: list[V6ActionEvent] = []
    for a in raw.get("actions") or ():
        aid = str(a.get("action_id", ""))
        day = a.get("day")
        if day is None or aid not in system.manual.treatment_table:
            continue
        th = float(day) * 24.0
        if cutoff_day is not None and th > cutoff_day * 24.0 + 1e-9:
            continue
        if (aid, round(th, 3)) not in known:
            extra.append(V6ActionEvent(action_id=aid, t_h=th, source_text=str(a.get("source_text_value", ""))))
    if extra:
        patient = dataclasses.replace(patient, actions=tuple(patient.actions) + tuple(extra))
    return patient, raw, notes, masked


def host_feature_overrides(raw: Mapping[str, Any]) -> dict[int, float]:
    hf = raw.get("host_features") or {}
    idx = {"cirrhosis_severity": 2, "ckd_severity": 3, "neutropenia_severity": 4, "immunosuppression": 5}
    out: dict[int, float] = {}
    for k, i in idx.items():
        v = hf.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) and float(v) > 0:
            out[i] = float(min(max(float(v), 0.0), 1.0))
    return out


# ---------------------------------------------------------------------------
# 3. 引擎：倒推、每张候选卡的格点细节、拿掉一条再算、往后预测、最想补的检查
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class CardDetail:
    did: str
    fw: ForwardOutput
    weights: np.ndarray          # (G,) 格点后验权
    flat_on: np.ndarray
    flat_sv: np.ndarray
    flat_hz: np.ndarray
    now_idx: int


def _infer(system: V7System, patient: V6Patient, vocab: Vocab, overrides: Mapping[int, float], screener: Any) -> Any:
    n = len(system.disease_blocks)
    return ei.infer_v7(
        system, patient, vocab, screener=screener, top_k_coarse=n, top_k_fine=n,
        patient_feature_overrides=overrides or None,
    )


def _prepared(system: V7System, patient: V6Patient, vocab: Vocab) -> Any:
    modeled = frozenset(i for i, rh in system.readout_block.heads.items() if rh.kind == "continuous") | frozenset(
        i for db in system.disease_blocks.values() for i, fh in db.focal_heads.items() if fh.kind == "continuous"
    )
    primary = {i: int(rh.read_slots[0]) for i, rh in system.readout_block.heads.items() if rh.kind == "continuous" and rh.read_slots}
    return ei._prepare_patient_blocks(patient, vocab, modeled_cont_items=modeled, explicit_baseline_labs=None, cont_primary_slot=primary)


def card_detail(system: V7System, patient: V6Patient, vocab: Vocab, did: str, prepared: Any, overrides: Mapping[int, float], horizon_h: float, extra_items: Sequence[str]) -> CardDetail:
    db = system.disease_blocks[did]
    on = np.asarray(db.onset_grid_h if db.onset_grid_h is not None else (-96.0, -48.0, -24.0, -6.0), dtype=np.float64)
    sv = np.asarray((0.6, 1.0, 1.6), dtype=np.float64)
    hz = np.asarray((-0.75, 0.0, 0.75), dtype=np.float64)
    m_on, m_sv, m_hz = np.meshgrid(on, sv, hz, indexing="ij")
    flat_on, flat_sv, flat_hz = m_on.ravel(), m_sv.ravel(), m_hz.ravel()
    n_in = system.patient_block.s0_net.n_in
    feats = []
    for h in flat_hz:
        v = ei.extract_patient_static_features(patient, n_in=n_in, host_z=float(h))
        for k, val in overrides.items():
            if 0 <= k < n_in - 1:
                v[k] = val
        feats.append(v)
    pf = np.stack(feats, axis=0)
    obs_ts = [o.t_h for o in patient.observations] or [0.0]
    dt = system.manual.dt_h
    t0 = math.floor(min(float(np.min(on)), min(obs_ts), 0.0) / dt) * dt
    t1 = math.ceil(max(max(obs_ts), patient.current_time_h() + horizon_h) / dt) * dt + dt
    t_h = np.arange(t0, t1 + 1e-6, dt, dtype=np.float64)
    obs_items = {o.item_id for o in patient.observations if o.item_id in vocab.items}
    fw = forward_simulate(
        manual=system.manual, patient_block=system.patient_block, mechanism_block=system.mechanism_block,
        readout_block=system.readout_block, diseases=(db,), vocab=vocab, t_h=t_h, patient_features=pf,
        onset_h_per_disease=(flat_on,), severity_per_disease=(flat_sv,),
        treatments=ei.map_v6_actions_to_v7_treatments(patient, system.manual.treatment_table),
        only_readout_items=tuple(sorted(obs_items | set(extra_items))),
    )
    ll = ei._score_forward_blocks(fw, prepared)[0]
    w = np.exp(ll - float(np.max(ll)))
    w /= float(np.sum(w))
    now_idx = int(np.argmin(np.abs(t_h - patient.current_time_h())))
    return CardDetail(did, fw, w, flat_on, flat_sv, flat_hz, now_idx)


def forecast_per_grid(cd: CardDetail, system: V7System, prepared: Any, vocab: Vocab, iid: str, days: Sequence[float]) -> np.ndarray | None:
    """(G, F) 每个格点的条件预测（变换空间），与引擎打分的噪声模型同一套（ei._forecast_candidate_z）。"""
    it = vocab.items.get(iid)
    if it is None or it.kind != "continuous" or iid not in cd.fw.personal_baselines:
        return None
    db = system.disease_blocks[cd.did]
    cont_by_id = {blk.item_id: blk for blk in prepared.cont_blocks}
    targets = [(iid, float(d)) for d in days]
    g = len(cd.weights)
    out = np.zeros((g, len(days)), dtype=np.float64)
    for gi in range(g):
        one = np.zeros(g, dtype=np.float64)
        one[gi] = 1.0
        z = ei._forecast_candidate_z(
            fw=cd.fw, db=db, readout_heads=system.readout_block.heads, prepared=prepared,
            cont_block_by_id=cont_by_id, grid_weights=one, forecast_targets=targets, vocab=vocab,
        )
        for fi, d in enumerate(days):
            out[gi, fi] = z.get((iid, float(d)), np.nan)
    return out


def _wquantile(vals: np.ndarray, w: np.ndarray, q: float) -> float:
    order = np.argsort(vals)
    v, ww = vals[order], w[order]
    c = np.cumsum(ww)
    c /= c[-1]
    return float(np.interp(q, c, v))


# ---------------------------------------------------------------------------
# 4. 排版（白话）
# ---------------------------------------------------------------------------


def _fmt_num(x: float) -> str:
    ax = abs(x)
    if ax >= 100:
        return f"{x:.0f}"
    if ax >= 10:
        return f"{x:.1f}".rstrip("0").rstrip(".")
    if ax >= 1:
        return f"{x:.2f}".rstrip("0").rstrip(".")
    return f"{x:.3g}"


def _item_name(vocab: Vocab, iid: str) -> str:
    it = vocab.items.get(iid)
    return f"{it.name_ja} / {it.name_en}" if it else iid


def _verdict_words(res: "ei.V7InferenceResult") -> str:
    """引擎判决照它自己判的那几条原因说白话（条件与 engine_inference.infer_v7 判决处逐条对应，只读结果里的数）。"""
    if res.verdict == "identified":
        return "认定是第 1 个"
    if res.verdict == "expand_list":
        if res.p_unknown >= 0.50:
            return "名单上都不像，要扩名单"
        return "名单上都不像，要扩名单（第 1 名比「都不像」好得不够多）"
    why = []
    if res.top_disease_prob < 0.90:
        why.append("第 1 名不到九成")
    if res.p_unknown >= 0.10:
        why.append("「都不像」还有一成以上")
    if res.gof_p < 0.02:
        why.append(f"第 1 名预计的样子和这些所见对得不够好（拟合检验 p={res.gof_p:.3g}）")
    if res.gof_unexplained_nats + res.gof_claimed_nats >= 8.0:
        why.append("有一大块所见第 1 名解释不了")
    return "还不敢认定（" + "；".join(why) + "）" if why else "还不敢认定"


def _card_name(system: V7System, did: str) -> str:
    if did == "__unknown__":
        return "都不像（名单外）"
    db = system.disease_blocks[did]
    return f"{db.name_ja} / {db.name_en}"


def _day(t_h: float) -> str:
    d = t_h / 24.0
    return f"d{d:g}" if abs(d - round(d)) < 1e-6 else f"d{d:.1f}"


def _obs_text(vocab: Vocab, o: Any) -> str:
    it = vocab.items.get(o.item_id)
    if o.value is None and o.censor_rule:
        sign = ">" if o.censor_rule == "above" else "<"
        return f"{sign}{_fmt_num(float(o.censor_threshold))}"
    if it is not None and it.kind == "binary":
        return "有" if (o.value or 0) >= 0.5 else "无"
    return _fmt_num(float(o.value)) if o.value is not None else "?"


def _slot_word(v: float) -> str:
    if v < 0.3:
        return "基本正常"
    if v < 0.75:
        return "轻"
    if v < 1.4:
        return "中"
    if v < 2.2:
        return "重"
    return "极重"


def _slot_label(hint: str) -> str:
    # 手册 hint 形如 "il6_acute_phase: 全身IL-6・急性期炎症 / Systemic ... (0=..., 1=..., 2=...)"
    body = hint.split(":", 1)[1].strip() if ":" in hint else hint
    return body.split("(")[0].strip()


def run(case_file: Path, out_file: Path, blocks_dir: Path, cutoff_day: float | None) -> str:
    t_all0 = time.perf_counter()
    vocab = load_v7_vocab(blocks_dir)
    system = load_v7_system(blocks_dir)
    ok_manifest, _msgs, bundle_sha = verify_v7_blocks_manifest(blocks_dir)
    if not system.disease_blocks:
        raise PlainStop("名单上一张病卡都没有，没法比。")

    extract_meta: dict[str, Any] | None = None
    extract_dir: Path | None = None
    text_in = case_file.suffix.lower() not in (".json",)
    if text_in:
        case_text = case_file.read_text(encoding="utf-8", errors="replace").strip()
        if len(case_text) < 20:
            raise PlainStop("病例太短了（不到二十个字），抽不出能比的所见。请多写一点：几岁、哪天起什么症状、体温血压呼吸、化验和影像。")
        extract_dir = out_file.with_name(out_file.stem + "_抽取")
        if extract_dir.exists():
            shutil.rmtree(extract_dir)
        case_path, extract_meta = extract_case_with_gemini(case_text, extract_dir, system, vocab, blocks_dir)
    else:
        case_path = case_file

    patient, raw, _notes, masked = load_patient(case_path, vocab, system, cutoff_day)
    used_obs = [o for o in patient.observations if o.item_id in vocab.items]
    if not used_obs:
        raise PlainStop("从这个病例里没读到引擎认得的任何所见（症状、体征、化验、影像都没有对上词表），没法往下算。")
    overrides = host_feature_overrides(raw)

    t_eng0 = time.perf_counter()
    screener = ei.CoarseScreener.build(system, vocab)
    res = _infer(system, patient, vocab, overrides, screener)
    post = res.posterior
    ranked = sorted([d for d in post if d != "__unknown__"], key=lambda d: -post[d])
    p_unk = post.get("__unknown__", 0.0)

    # 拿掉一条（同一项的全部时点算一条）再算一遍
    items_in_case = sorted({o.item_id for o in used_obs})
    explained = ranked[:TOP_N_EXPLAINED]
    loo: dict[str, dict[str, float]] = {d: {} for d in explained}
    for iid in items_in_case:
        p2 = dataclasses.replace(patient, observations=tuple(o for o in patient.observations if o.item_id != iid))
        if not any(o.item_id in vocab.items for o in p2.observations):
            continue
        r2 = _infer(system, p2, vocab, overrides, screener)
        for d in explained:
            loo[d][iid] = _log_odds(res, d) - _log_odds(r2, d)

    # 每张靠前卡的格点细节（身体状态、往后预测、下一项检查都从这里来）
    prepared = _prepared(system, patient, vocab)
    horizon_h = max(FORECAST_DAYS_AHEAD) * 24.0
    cand_items: set[str] = set()
    for d in ranked[:2]:
        cand_items |= set(system.disease_blocks[d].focal_heads)
    cand_items |= set(system.readout_block.heads)
    details = {d: card_detail(system, patient, vocab, d, prepared, overrides, horizon_h, sorted(cand_items)) for d in ranked[:TOP_N_EXPLAINED]}

    # 往后几天：各卡按把握加权、每卡内按格点权，取加权中位数和 10–90% 范围（变换空间里算，再换回原单位）
    now_d = patient.current_time_h() / 24.0
    fc_days = [now_d + a for a in FORECAST_DAYS_AHEAD]
    obs_cont = [i for i in items_in_case if vocab.items[i].kind == "continuous"]
    fc_items = [i for i in FORECAST_PRIORITY if i in obs_cont]
    fc_items += [i for i in obs_cont if i not in fc_items]
    fc_items += [i for i in FORECAST_PRIORITY if i not in fc_items and i in system.readout_block.heads]
    fc_items = fc_items[:MAX_FORECAST_ITEMS]
    p_known = sum(post[d] for d in details) or 1.0
    forecast_rows: list[tuple[str, list[tuple[float, float, float]]]] = []
    for iid in fc_items:
        it = vocab.items[iid]
        vals, wts = [], []
        for d, cd in details.items():
            z = forecast_per_grid(cd, system, prepared, vocab, iid, fc_days)
            if z is None:
                continue
            vals.append(z)
            wts.append(np.repeat((post[d] / p_known) * cd.weights[:, None], len(fc_days), axis=1))
        if not vals:
            continue
        zv = np.concatenate(vals, axis=0)
        wv = np.concatenate(wts, axis=0)
        lo_b, hi_b = get_v7_continuous_bounds(it)
        cols = []
        for fi in range(len(fc_days)):
            m = np.isfinite(zv[:, fi])
            if not np.any(m):
                cols.append((math.nan, math.nan, math.nan))
                continue
            q = [_wquantile(zv[m, fi], wv[m, fi], qq) for qq in (0.5, 0.1, 0.9)]
            cols.append(tuple(float(min(max(it.untransform(x), lo_b), hi_b)) for x in q))
        forecast_rows.append((iid, cols))

    # 最想补的检查：前两名之间，结果最能把它们分开的那项（按引擎的读数和噪声尺度算的互信息，单位比特）
    next_tests: list[tuple[float, str, str, str]] = []
    if len(ranked) >= 2:
        d1, d2 = ranked[0], ranked[1]
        # 只问「这项结果能把这两个病分开多少」：两者各算一半，与眼下谁的把握大无关
        w1 = w2 = 0.5
        observed = {o.item_id for o in used_obs}
        for iid in sorted(cand_items):
            it = vocab.items.get(iid)
            if it is None or (it.category or "") in EXAM_CATEGORIES_EXCLUDED:
                continue
            if it.kind == "binary":
                if iid in observed:
                    continue
                ps = []
                for d in (d1, d2):
                    cd = details[d]
                    arr = cd.fw.readout_p.get(iid)
                    ps.append(float(cd.weights @ arr[:, cd.now_idx]) if arr is not None else (it.healthy_prevalence or 0.02))
                pm = w1 * ps[0] + w2 * ps[1]
                h = lambda p: 0.0 if p <= 0 or p >= 1 else -(p * math.log2(p) + (1 - p) * math.log2(1 - p))  # noqa: E731
                mi = h(pm) - (w1 * h(ps[0]) + w2 * h(ps[1]))
                desc = f"{_card_name(system, d1).split(' / ')[0]}下有的机会 {ps[0]*100:.0f}%，{_card_name(system, d2).split(' / ')[0]}下 {ps[1]*100:.0f}%"
            else:
                mus, sds = [], []
                for d in (d1, d2):
                    cd = details[d]
                    z = forecast_per_grid(cd, system, prepared, vocab, iid, [now_d])
                    if z is None or not np.all(np.isfinite(z)):
                        mus = []
                        break
                    mu = float(cd.weights @ z[:, 0])
                    var_grid = float(cd.weights @ (z[:, 0] - mu) ** 2)
                    sig = ei._item_sigma(it)
                    mus.append(mu)
                    sds.append(math.sqrt(var_grid + (0.66 * sig) ** 2))
                if not mus:
                    continue
                xs = np.linspace(min(mus) - 5 * max(sds), max(mus) + 5 * max(sds), 600)
                pdf = [np.exp(-0.5 * ((xs - m) / s) ** 2) / (s * math.sqrt(2 * math.pi)) for m, s in zip(mus, sds)]
                mix = w1 * pdf[0] + w2 * pdf[1]
                dx = float(xs[1] - xs[0])
                with np.errstate(divide="ignore", invalid="ignore"):
                    kl = lambda p: float(np.nansum(np.where(p > 1e-300, p * np.log2(p / np.maximum(mix, 1e-300)), 0.0)) * dx)  # noqa: E731
                mi = w1 * kl(pdf[0]) + w2 * kl(pdf[1])
                v1, v2 = it.untransform(mus[0]), it.untransform(mus[1])
                unit = it.unit or ""
                desc = f"{_card_name(system, d1).split(' / ')[0]}下预计约 {_fmt_num(v1)}，{_card_name(system, d2).split(' / ')[0]}下约 {_fmt_num(v2)} {unit}".rstrip()
                if iid in observed:
                    desc += "（已测过，这是再测一次）"
            next_tests.append((mi, iid, desc, it.category or ""))
        next_tests.sort(key=lambda r: -r[0])
    eng_secs = time.perf_counter() - t_eng0

    # ---------------- 排版 ----------------
    L: list[str] = []
    n_cards = len(system.disease_blocks)
    L.append(f"VeSMed 看这个病例：{raw.get('case_id') or case_file.stem}")
    L.append(f"（名单上 {n_cards} 张病卡；块的指纹 {bundle_sha[:12]}{'' if ok_manifest else '，与清单对不上'}；看到第 {now_d:g} 天为止）")
    L.append("")
    L.append("一、读到了什么")
    by_item: dict[str, list[Any]] = {}
    for o in sorted(used_obs, key=lambda o: (o.item_id, o.t_h)):
        by_item.setdefault(o.item_id, []).append(o)
    modeled = set(system.readout_block.heads) | {i for db in system.disease_blocks.values() for i in db.focal_heads}
    parts = []
    for iid, obs in by_item.items():
        it = vocab.items[iid]
        vals = "、".join(f"{_day(o.t_h)} {_obs_text(vocab, o)}" for o in obs[:4])
        mark = "†" if (it.category or "") == "context" else ("" if iid in modeled else ("*" if it.kind == "continuous" else "°"))
        unit = f" {it.unit}" if (it.kind == "continuous" and it.unit) else ""
        parts.append(f"{it.name_ja} {vals}{unit}{mark}")
    for i in range(0, len(parts), 4):
        L.append("  " + "；".join(parts[i:i + 4]))
    acts = sorted(patient.actions, key=lambda a: a.t_h)
    unmodeled = [vocab.items[i].kind for i in by_item if i not in modeled and (vocab.items[i].category or "") != "context"]
    if any((vocab.items[i].category or "") == "context" for i in by_item):
        L.append("  （带 † 的：背景（既往歴・生活歴・曝露歴这类），引擎这一版只当背景，不拿它打分）")
    if "continuous" in unmodeled:
        L.append("  （带 * 的：引擎没有这项的读数，这次没进打分）")
    if any(k != "continuous" for k in unmodeled):
        L.append("  （带 ° 的：引擎没有这项的读数，每个病都按健康人身上见到它的机会算，不分病；只在和「都不像」比时起作用）")
    if acts:
        L.append("  处理：" + "；".join(f"{_day(a.t_h)} {_action_name(a.action_id, blocks_dir)}" for a in acts))
    feat_names = {2: "肝硬化", 3: "慢性肾病", 4: "粒细胞缺乏", 5: "免疫抑制"}
    if overrides:
        L.append("  背景：" + "、".join(f"{feat_names[k]} {v:g}" for k, v in sorted(overrides.items())))
    not_used: list[str] = []
    for u in raw.get("unmapped_findings") or ():
        if isinstance(u, dict):
            not_used.append(f"{u.get('text', '')}（{u.get('reason', '')}）")
    for ax in getattr(patient, "unmapped", ()) or ():
        not_used.append(f"{ax[0]}（词表里没有这一项）")
    for a in raw.get("actions") or ():
        aid = str(a.get("action_id", ""))
        if aid and not any(x.action_id == aid for x in patient.actions) and (cutoff_day is None or float(a.get("day", 0)) <= cutoff_day):
            not_used.append(f"处理 {aid}（引擎的治疗表里没有）")
    for m in masked:
        not_used.append(f"{_item_name(vocab, m.get('item_id', ''))} 第{float(m.get('t_h', 0))/24:g}天采的（截止时结果还没回来）")
    if cutoff_day is not None:
        n_late = sum(1 for sec in ("lab_trajectories", "observations", "imaging") for x in (raw.get(sec) or ())
                     for d in ([o.get("day") for o in x.get("observations", [])] if isinstance(x, dict) and "observations" in x else [x.get("day") if isinstance(x, dict) else None])
                     if isinstance(d, (int, float)) and d > cutoff_day)
        if n_late:
            not_used.append(f"第 {cutoff_day:g} 天以后的 {n_late} 条所见（这次只看到第 {cutoff_day:g} 天）")
    L.append("  没用上：" + ("；".join(not_used[:8]) + (f"；另 {len(not_used) - 8} 条见抽取目录" if len(not_used) > 8 else "") if not_used else "无"))
    L.append("")

    L.append("二、最像哪个病（把握）")
    for i, d in enumerate(ranked[:TOP_N_SHOWN], 1):
        L.append(f"  {i}. {_card_name(system, d)}　{post[d]*100:.0f}%")
    L.append(f"  都不像（名单上没有）：{p_unk*100:.0f}%")
    L.append(f"  引擎的判决：{_verdict_words(res)}")
    if res.verdict == "expand_list" and p_unk >= 0.5:
        L.append("  （名单上的 %d 个病没有一个对得上这些所见。）" % n_cards)
    L.append("")

    L.append("三、凭什么（拿掉这一条再算一遍：有这条比没这条，它对「其余所有可能（含都不像）」的赔率是几倍；×N = 加分，÷N = 扣分）")
    last_val = {iid: _obs_text(vocab, obs[-1]) for iid, obs in by_item.items()}
    for d in explained:
        contrib = sorted(loo[d].items(), key=lambda kv: -abs(kv[1]))
        plus = [(i, v) for i, v in contrib if v > LOG_ODDS_SHOWN][:4]
        minus = [(i, v) for i, v in contrib if v < -LOG_ODDS_SHOWN][:3]
        short = _card_name(system, d).split(" / ")[0]
        ptxt = "、".join(f"{vocab.items[i].name_ja}（{last_val[i]}）×{_ratio(v)}" for i, v in plus) or "无"
        mtxt = "、".join(f"{vocab.items[i].name_ja}（{last_val[i]}）÷{_ratio(-v)}" for i, v in minus) or "无"
        L.append(f"  {short}：加分 {ptxt}；扣分 {mtxt}")
    L.append("")

    L.append("四、它认为病人身体现在的状态（按前几名各自的最可能格点）")
    for d in explained[:2]:
        cd = details[d]
        db = system.disease_blocks[d]
        g = int(np.argmax(cd.weights))
        onset_days = -float(cd.weights @ cd.flat_on) / 24.0 + now_d
        sev = float(cd.flat_sv[g])
        z = cd.fw.lesion_states[d][:, :, cd.now_idx]
        z0, z1 = float(cd.weights @ z[:, 0]), float(cd.weights @ z[:, 1])
        ls = (db_notes := _unit_notes(blocks_dir, d)).get("z0"), db_notes.get("z1")
        short = _card_name(system, d).split(" / ")[0]
        L.append(f"  若是{short}：起病约在 {onset_days:.1f} 天前，病情{SEVERITY_WORDS.get(round(sev, 1), f'{sev:g}')}（{sev:g}）；"
                 f"病灶 z0={z0:.2f}（{_short_note(ls[0])}），z1={z1:.2f}（{_short_note(ls[1])}）")
        st = cd.weights @ cd.fw.state_history[:, :, cd.now_idx]
        top_slots = [(i, float(v)) for i, v in enumerate(st) if v >= 0.3]
        top_slots.sort(key=lambda kv: -kv[1])
        if top_slots:
            L.append("    偏离正常的格：" + "；".join(f"{_slot_label(system.manual.slots[i].hint).split(' / ')[0]} {v:.1f}（{_slot_word(v)}）" for i, v in top_slots[:6]))
        else:
            L.append("    状态线上各格都还在正常附近")
    L.append("")

    L.append("五、往后几天它预计怎么走（各病按把握加权；括号是 10–90% 的范围，只含它对病和病程拿不准的部分）")
    hdr = "、".join(f"d{d:g}" for d in fc_days)
    for iid, cols in forecast_rows:
        it = vocab.items[iid]
        cells = "  ".join(f"{_fmt_num(m)}（{_fmt_num(lo)}–{_fmt_num(hi)}）" if math.isfinite(m) else "—" for m, lo, hi in cols)
        L.append(f"  {it.name_ja}{(' ' + it.unit) if it.unit else ''}［{hdr}］：{cells}")
    L.append("  （按病例里已经做了的处理往下推；没写的处理当作没做）")
    L.append("")

    L.append("六、它最想补的检查（结果最能把前两名分开的；数字 = 两者各半时这项结果能分开多少，单位比特，1 = 一测就分清）")
    if next_tests:
        for mi, iid, desc, _cat in next_tests[:3]:
            L.append(f"  {_item_name(vocab, iid)}：{mi:.2f}　{desc}")
    else:
        L.append("  只有一个候选，不用分。")
    L.append("")
    tot = time.perf_counter() - t_all0
    ex = f"抽所见 {extract_meta['seconds']:.0f} 秒，" if extract_meta else ""
    L.append(f"七、用时：{ex}引擎 {eng_secs:.1f} 秒（其中一次倒推 {res.timing_ms['total_ms']/1000:.2f} 秒；其余是逐条拿掉重算、预测和挑检查），合计 {tot:.0f} 秒")
    if extract_dir is not None:
        L.append(f"（抽出来的所见：{extract_dir / 'case.json'}）")
    text = "\n".join(L) + "\n"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(text, encoding="utf-8")
    return text


def _action_name(aid: str, blocks_dir: Path) -> str:
    from v6.schema import V6_ACTIONS

    if aid in V6_ACTIONS:
        return V6_ACTIONS[aid].name_ja
    eff = _manual_treatment_effects(blocks_dir).get(aid)
    if eff:
        return eff.split("/")[0].split("：")[0].strip()[:30]
    return aid


def _unit_notes(blocks_dir: Path, did: str) -> dict[str, str]:
    try:
        raw = json.loads((blocks_dir / "diseases" / f"{did}.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    un = raw.get("unit_notes") or {}
    ls = un.get("lesion_states") if isinstance(un, dict) else None
    out: dict[str, str] = {}
    if isinstance(ls, dict):
        for k in ("z0", "z1"):
            if isinstance(ls.get(k), str):
                out[k] = ls[k]
    return out


def _short_note(s: str | None) -> str:
    if not s:
        return "卡上没写这一格的意思"
    s = s.split("(")[0].split("（")[0].strip()
    return s[:40]


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="丢一个病例进来，看 VeSMed 自己怎么想")
    ap.add_argument("--case-file", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--cutoff-day", type=float, default=None, help="只看到第几天（结构化病例用；不给 = 全部看）")
    args = ap.parse_args(list(argv) if argv is not None else None)
    try:
        text = run(args.case_file, args.out, args.blocks_dir, args.cutoff_day)
    except PlainStop as e:
        msg = f"VeSMed：{e}\n"
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(msg, encoding="utf-8")
        sys.stdout.write(msg)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
