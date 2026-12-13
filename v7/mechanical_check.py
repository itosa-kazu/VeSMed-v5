"""只当关卡的机械检查（第五步，业主 12-13 22:03「别让程序插手语意的事」）。

只查程序读不读得了、算不算得动，不查任何数的大小合不合医学：
1. 文件读得了（JSON 能解析）；
2. 格式和格数对（各块按接口能装起来：输入输出个数、格号在范围里、所见 id 在词表里且种类一致、焦点头输入 4 个）；
3. 数都是有限的数（没有 NaN / Infinity）；
4. 输入在引擎算得动的范围内（延迟不超过手册 max_lag_h、半衰期和时间常数 > 0、起病网格在 [-2160, 0]、
   宿主向量下标在 h 的维数里）；
5. 接线：病卡往某格施的推力要有机制子块在 drive_slots 里接（否则那份推力什么也不做）；
6. 没病的人放着不动保持正常（无病、零特征跑 14 天，状态线和读数一点不动）；
7. 每张卡在轻 / 中 / 重 × 宿主三档、带全部治疗信号时往前推，状态、病灶和读数都是有限数；整套倒推在一个最小输入上跑得完；
8. 词表追加（块目录里可选的 vocab_additions.json，第六步）：读得了、只追加不重名、种类是 binary / continuous、
   continuous 的健康范围是有限数且下限 < 上限、binary 的健康人出现率在 (0, 1)。
指纹由 `python -m v7.block_io --verify` 另查。

坏了只报「哪个文件、哪一格、报错原话」，不说该改成什么。

用法：python -m v7.mechanical_check [--blocks-dir v7/blocks]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

from v6.schema import V6Observation, V6Patient, load_v6_vocab
from vocab.vocab import Vocab

from .block_io import (
    DEFAULT_BLOCKS_DIR,
    load_disease_block,
    load_mechanism_block,
    load_patient_block,
    load_readout_block,
    load_state_manual,
)
from .engine_blocks import ONSET_GRID_MIN_H, SparseMLPBlock, TreatmentEvent, V7System
from .engine_forward import forward_simulate
from .vocab_overlay import VOCAB_ADDITIONS_NAME, additions_path, apply_vocab_additions, check_vocab_additions


def _leaves(o: Any, p: str = ""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _leaves(v, f"{p}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _leaves(v, f"{p}[{i}]")
    else:
        yield p, o


def run_mechanical_checks(blocks_dir: Path, vocab: Vocab | None = None) -> tuple[list[dict[str, str]], int]:
    """返回 (problems, n_checks)。problems 每条 {file, where, error}；空 = 全过。"""
    problems: list[dict[str, str]] = []
    n_checks = 0

    def bad(file: str, where: str, error: str) -> None:
        problems.append({"file": file, "where": where, "error": error})

    # 词表：基础词表 + 块目录里可选的 vocab_additions.json（第六步；只查读得进、只追加、种类和健康范围是算得动的数）
    if vocab is None:
        vocab = load_v6_vocab()
        vpath = additions_path(blocks_dir)
        if vpath.exists():
            n_checks += 1
            try:
                vraw = json.loads(vpath.read_text(encoding="utf-8"))
            except Exception as e:  # noqa: BLE001
                bad(VOCAB_ADDITIONS_NAME, "", f"JSON 读不了: {e}")
                return problems, n_checks
            for where, err in check_vocab_additions(vraw, vocab):
                bad(VOCAB_ADDITIONS_NAME, where, err)
            if problems:
                return problems, n_checks
            apply_vocab_additions(vocab, vraw)

    files = [blocks_dir / n for n in ("state_manual.json", "patient_block.json", "mechanism_block.json", "readout_block.json")]
    files += sorted((blocks_dir / "diseases").glob("*.json"))
    raw: dict[Path, Any] = {}
    # 1 + 3：读得了、数有限
    for f in files:
        n_checks += 1
        rel = str(f.relative_to(blocks_dir)).replace("\\", "/")
        if not f.exists():
            bad(rel, "", "文件不存在")
            continue
        try:
            obj = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            bad(rel, "", f"JSON 读不了: {e}")
            continue
        raw[f] = obj
        n_checks += 1
        for path, v in _leaves(obj):
            if isinstance(v, float) and not math.isfinite(v):
                bad(rel, path, f"不是有限的数: {v}")
    if problems:
        return problems, n_checks

    # 2：各块按接口装得起来
    loaded: dict[str, Any] = {}
    for f, loader, key in (
        (files[0], load_state_manual, "manual"),
        (files[1], load_patient_block, "patient"),
        (files[2], load_mechanism_block, "mechanism"),
        (files[3], load_readout_block, "readout"),
    ):
        n_checks += 1
        try:
            loaded[key] = loader(f)
        except Exception as e:  # noqa: BLE001
            bad(f.name, "", f"装不起来: {type(e).__name__}: {e}")
    diseases: dict[str, Any] = {}
    for f in files[4:]:
        n_checks += 1
        rel = "diseases/" + f.name
        try:
            db = load_disease_block(f)
        except Exception as e:  # noqa: BLE001
            bad(rel, "", f"装不起来: {type(e).__name__}: {e}")
            continue
        if db.disease_id != f.stem:
            bad(rel, "disease_id", f"disease_id {db.disease_id!r} 与文件名 {f.stem!r} 不一致")
        diseases[db.disease_id] = (db, f, raw.get(f) or {})
    if problems:
        return problems, n_checks

    manual = loaded["manual"]
    pb = loaded["patient"]
    mb = loaded["mechanism"]
    rb = loaded["readout"]
    d_dim = manual.state_dim
    h_dim = manual.h_dim
    max_lag = manual.max_lag_h

    def slots_ok(file: str, where: str, slots: Any) -> None:
        nonlocal n_checks
        n_checks += 1
        for s in slots:
            if not (0 <= int(s) < d_dim):
                bad(file, where, f"格号 {s} 不在 0..{d_dim - 1}")

    def lags_ok(file: str, where: str, lags: Any) -> None:
        nonlocal n_checks
        n_checks += 1
        for v in lags:
            if not (0.0 <= float(v) <= max_lag + 1e-9):
                bad(file, where, f"延迟 {v} 小时不在 0..{max_lag:g}（手册 max_lag_h）")

    def film_ok(file: str, where: str, net: SparseMLPBlock) -> None:
        nonlocal n_checks
        n_checks += 1
        for i in net.film_h_indices:
            if not (0 <= int(i) < h_dim):
                bad(file, where + ".film_h_indices", f"宿主向量下标 {i} 不在 0..{h_dim - 1}")

    def item_ok(file: str, where: str, key: str, item_id: str, kind: str) -> None:
        nonlocal n_checks
        n_checks += 1
        if key != item_id:
            bad(file, where, f"键 {key!r} 与 item_id {item_id!r} 不一致")
        it = vocab.items.get(item_id)
        if it is None:
            bad(file, where, f"{item_id!r} 不在词表里（引擎读不进这一项）")
        elif it.kind != kind:
            bad(file, where, f"{item_id!r} 在词表里是 {it.kind}，这里写成 {kind}")

    def pos_ok(file: str, where: str, v: float, allow_zero: bool = False) -> None:
        nonlocal n_checks
        n_checks += 1
        if not math.isfinite(v) or (v < 0.0 if allow_zero else v <= 0.0):
            bad(file, where, f"{v} 应为{'>= 0' if allow_zero else '> 0'}的有限数")

    slots_ok("patient_block.json", "write_s0_slots", pb.write_s0_slots)
    film_ok("patient_block.json", "s0_net", pb.s0_net)
    film_ok("patient_block.json", "h_net", pb.h_net)
    if pb.baseline_net is not None:
        film_ok("patient_block.json", "baseline_net", pb.baseline_net)
        for iid in pb.baseline_item_ids:
            n_checks += 1
            if iid not in vocab.items:
                bad("patient_block.json", "baseline_item_ids", f"{iid!r} 不在词表里")
    n_checks += 1
    if len(manual.slots) != len(raw[files[0]].get("slots", [])):
        bad("state_manual.json", "slots", "格数对不上")

    drive_read: set[int] = set()
    for sb in mb.subblocks:
        w = f"subblocks[{sb.subblock_id}]"
        slots_ok("mechanism_block.json", w + ".read_slots", sb.read_slots)
        slots_ok("mechanism_block.json", w + ".drive_slots", sb.drive_slots)
        slots_ok("mechanism_block.json", w + ".write_slots", sb.write_slots)
        lags_ok("mechanism_block.json", w + ".read_lags_h", sb.read_lags_h)
        film_ok("mechanism_block.json", w + ".net", sb.net)
        drive_read |= set(int(s) for s in sb.drive_slots)

    for key, rh in rb.heads.items():
        w = f"heads[{key}]"
        item_ok("readout_block.json", w, key, rh.item_id, rh.kind)
        slots_ok("readout_block.json", w + ".read_slots", rh.read_slots)
        lags_ok("readout_block.json", w + ".read_lags_h", rh.read_lags_h)
        pos_ok("readout_block.json", w + ".half_life_h", rh.half_life_h)
        pos_ok("readout_block.json", w + ".lag_h", rh.lag_h, allow_zero=True)
        film_ok("readout_block.json", w + ".net", rh.net)

    for did, (db, f, _obj) in sorted(diseases.items()):
        rel = "diseases/" + f.name
        slots_ok(rel, "read_global_slots", db.read_global_slots)
        slots_ok(rel, "write_drive_slots", db.write_drive_slots)
        n_checks += 1
        dead = [s for s in db.write_drive_slots if 0 <= s < d_dim and s not in drive_read]
        if dead:
            bad(rel, "write_drive_slots", f"往格 {dead} 施的推力没有任何机制子块在 drive_slots 里接（这份推力不起作用）")
        pos_ok(rel, "tau_z_h[0]", db.tau_z_h[0])
        pos_ok(rel, "tau_z_h[1]", db.tau_z_h[1])
        n_checks += 1
        if min(db.etio_treatment_channels) < 0:
            bad(rel, "etio_treatment_channels", "通道号要 >= 0")
        film_ok(rel, "core_net", db.core_net)
        if db.onset_grid_h is not None:
            n_checks += 1
            if any((v > 0.0 or v < ONSET_GRID_MIN_H) for v in db.onset_grid_h):
                bad(rel, "onset_grid_h", f"起病网格要在 [{ONSET_GRID_MIN_H:g}, 0]")
        for key, fh in db.focal_heads.items():
            w = f"focal_heads[{key}]"
            item_ok(rel, w, key, fh.item_id, fh.kind)
            n_checks += 1
            if fh.net.n_in != 4:
                bad(rel, w + ".net", f"焦点头输入要 4 个（z0, z1, severity, tau_log），现在 {fh.net.n_in}")
            pos_ok(rel, w + ".half_life_h", fh.half_life_h)
            pos_ok(rel, w + ".lag_h", fh.lag_h, allow_zero=True)
            film_ok(rel, w + ".net", fh.net)
    if problems:
        return problems, n_checks

    system = V7System(manual=manual, patient_block=pb, mechanism_block=mb, readout_block=rb,
                      disease_blocks={k: v[0] for k, v in diseases.items()})
    n_in = pb.s0_net.n_in

    # 6：没病的人放着不动保持正常
    n_checks += 1
    t_h = np.arange(0.0, 14.0 * 24.0 + 1e-6, manual.dt_h, dtype=np.float64)
    try:
        fw0 = forward_simulate(
            manual=manual, patient_block=pb, mechanism_block=mb, readout_block=rb, diseases=(), vocab=vocab,
            t_h=t_h, patient_features=np.zeros((1, n_in)), onset_h_per_disease=(), severity_per_disease=(),
        )
        st = np.abs(fw0.state_history)
        if not np.all(np.isfinite(st)) or float(np.max(st)) >= 1e-9:
            idx = np.unravel_index(int(np.nanargmax(np.where(np.isfinite(st), st, np.inf))), st.shape)
            bad("（整套）", f"无病零特征 第 {int(idx[1])} 格", f"没病的人放着不动，这一格自己动到了 {float(fw0.state_history[idx]):.3g}")
        for iid, arr in fw0.readout_expected.items():
            base = float(fw0.personal_baselines[iid][0])
            drift = float(np.max(np.abs(arr - base))) if np.all(np.isfinite(arr)) else math.inf
            if not drift < 1e-6:
                bad("（整套）", f"无病零特征 读数 {iid}", f"没病的人放着不动，读数偏离平时值 {drift:.3g}")
        for iid, arr in fw0.readout_p.items():
            n_checks += 0
            if not np.all(np.isfinite(arr)):
                bad("（整套）", f"无病零特征 读数 {iid}", "出现概率不是有限的数")
    except Exception as e:  # noqa: BLE001
        bad("（整套）", "无病零特征前推", f"跑不动: {type(e).__name__}: {e}")

    # 7：每张卡往前推都是有限数（轻/中/重 × 宿主三档；带上全部治疗信号）
    etio_n = max([max(db.etio_treatment_channels) + 1 for db, _f, _o in diseases.values()] + [3])
    phys_n = max([max(sb.phys_treatment_channels) + 1 for sb in mb.subblocks if sb.phys_treatment_channels] + [4])
    read_n = max([max(rh.readout_treatment_channels) + 1 for rh in rb.heads.values() if rh.readout_treatment_channels] + [4])
    tx = tuple(TreatmentEvent(f"e{c}", 24.0, None, "step", 1.0, "etio", c) for c in range(etio_n)) + tuple(
        TreatmentEvent(f"p{c}", 24.0, None, "step", 1.0, "phys", c) for c in range(phys_n)) + tuple(
        TreatmentEvent(f"r{c}", 24.0, None, "step", 1.0, "readout", c) for c in range(read_n))
    sev = np.repeat(np.asarray([0.6, 1.0, 1.6]), 3)
    hz = np.tile(np.asarray([-0.75, 0.0, 0.75]), 3)
    pf = np.zeros((9, n_in))
    pf[:, -1] = hz
    for did, (db, f, _o) in sorted(diseases.items()):
        rel = "diseases/" + f.name
        t0 = min(0.0, min(db.onset_grid_h) if db.onset_grid_h else 0.0)
        t_d = np.arange(t0, 14.0 * 24.0 + 1e-6, manual.dt_h, dtype=np.float64)
        for label, events in (("不治疗", ()), ("第 1 天起全部治疗信号", tx)):
            n_checks += 1
            try:
                fw = forward_simulate(
                    manual=manual, patient_block=pb, mechanism_block=mb, readout_block=rb, diseases=(db,), vocab=vocab,
                    t_h=t_d, patient_features=pf, onset_h_per_disease=(np.full(9, t0),), severity_per_disease=(sev,),
                    treatments=events,
                )
            except Exception as e:  # noqa: BLE001
                bad(rel, f"前推（{label}）", f"跑不动: {type(e).__name__}: {e}")
                continue
            if not np.all(np.isfinite(fw.state_history)):
                bad(rel, f"前推（{label}）", "状态线出现不是有限的数")
            if not np.all(np.isfinite(fw.lesion_states[did])):
                bad(rel, f"前推（{label}）", "病灶 z0/z1 出现不是有限的数")
            for iid in sorted(set(fw.readout_expected) | set(fw.readout_p)):
                for nm, dct in (("期望值", fw.readout_expected), ("出现概率", fw.readout_p)):
                    arr = dct.get(iid)
                    if arr is not None and not np.all(np.isfinite(arr)):
                        bad(rel, f"前推（{label}）读数 {iid}", f"{nm}不是有限的数")

    # 整套倒推在一个最小输入上跑得完（软件冒烟，不当实验）
    n_checks += 1
    try:
        from . import engine_inference as ei

        pat = V6Patient(case_id="mechanical_smoke", observations=(V6Observation("body_temperature", 0.0, 37.0),))
        res = ei.infer_v7(system, pat, vocab, top_k_coarse=len(diseases), top_k_fine=len(diseases))
        if not all(math.isfinite(v) for v in res.posterior.values()) or abs(sum(res.posterior.values()) - 1.0) > 1e-6:
            bad("（整套）", "倒推冒烟", f"后验不是有限的或加起来不是 1: {res.posterior}")
    except Exception as e:  # noqa: BLE001
        bad("（整套）", "倒推冒烟", f"跑不动: {type(e).__name__}: {e}")
    return problems, n_checks


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeSMed v7 机械关卡（只查格式和算不算得动）")
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--json-out", type=Path, default=None)
    args = ap.parse_args(argv)
    probs, n = run_mechanical_checks(args.blocks_dir)
    if args.json_out:
        args.json_out.write_text(json.dumps({"n_checks": n, "problems": probs}, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    if not probs:
        print(f"MECH_OK {n} checks")
        return 0
    print(f"MECH_FAIL {len(probs)} problems / {n} checks")
    for p in probs:
        print(f"- {p['file']} | {p['where']} | {p['error']}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
