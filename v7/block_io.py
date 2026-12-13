"""VeSMed V7 成品权重块 JSON 序列化、反序列化与逐块 SHA256 指纹管理。

支持将 StateManual、PatientBlock、MechanismBlock、ReadoutBlock 与每张 DiseaseBlock
以可读、可审计、可哈希冻结的 JSON 格式存放在 v7/blocks/ 下。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from .engine_blocks import (
    DiseaseBlock,
    FocalHead,
    MechanismBlock,
    MechanismSubblock,
    PatientBlock,
    ReadoutBlock,
    ReadoutHead,
    SlotSpec,
    SparseMLPBlock,
    StateManual,
    TreatmentChannelSpec,
    V7System,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BLOCKS_DIR = ROOT / "v7" / "blocks"


def _round_list(arr: np.ndarray, ndigits: int = 6) -> Any:
    return np.round(arr.astype(np.float64), ndigits).tolist()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def serialize_mlp(mlp: SparseMLPBlock) -> dict[str, Any]:
    return {
        "activation": mlp.activation,
        "weights": [_round_list(w) for w in mlp.weights],
        "biases": [_round_list(b) for b in mlp.biases],
        "film_h_indices": list(mlp.film_h_indices),
        "film_w_gamma": _round_list(mlp.film_w_gamma) if mlp.film_w_gamma is not None else None,
        "film_w_beta": _round_list(mlp.film_w_beta) if mlp.film_w_beta is not None else None,
    }


def deserialize_mlp(obj: dict[str, Any]) -> SparseMLPBlock:
    return SparseMLPBlock(
        weights=tuple(np.asarray(w, dtype=np.float64) for w in obj["weights"]),
        biases=tuple(np.asarray(b, dtype=np.float64) for b in obj["biases"]),
        activation=str(obj.get("activation", "relu")),
        film_h_indices=tuple(int(i) for i in obj.get("film_h_indices", ())),
        film_w_gamma=(np.asarray(obj["film_w_gamma"], dtype=np.float64) if obj.get("film_w_gamma") is not None else None),
        film_w_beta=(np.asarray(obj["film_w_beta"], dtype=np.float64) if obj.get("film_w_beta") is not None else None),
    )


def save_state_manual(
    manual: StateManual,
    path: Path,
    *,
    extra_docs: dict[str, Any] | None = None,
) -> str:
    payload: dict[str, Any] = {
        "schema_version": "v7_state_manual_v1",
        "state_dim": manual.state_dim,
        "dt_h": manual.dt_h,
        "max_lag_h": manual.max_lag_h,
        "h_dim": manual.h_dim,
        "scale_convention": "0.0=健康 (Healthy), 1.0=中等度 (Moderate), 2.0=重症/危重 (Severe/Critical), clipped to [0.0, 4.0]",
        "slots": [
            {
                "slot_id": s.slot_id,
                "hint": s.hint,
                "added_on": s.added_on,
                "default_tau_h": s.default_tau_h,
                "deprecated": s.deprecated,
            }
            for s in manual.slots
        ],
    }
    if extra_docs:
        payload.update(extra_docs)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return sha256_file(path)


def load_state_manual(path: Path) -> StateManual:
    obj = json.loads(path.read_text(encoding="utf-8"))
    slots = tuple(
        SlotSpec(
            slot_id=int(s["slot_id"]),
            hint=str(s["hint"]),
            added_on=str(s["added_on"]),
            default_tau_h=float(s["default_tau_h"]),
            deprecated=bool(s.get("deprecated", False)),
        )
        for s in obj["slots"]
    )
    return StateManual(
        slots=slots,
        dt_h=float(obj.get("dt_h", 2.0)),
        max_lag_h=float(obj.get("max_lag_h", 48.0)),
        h_dim=int(obj.get("h_dim", 8)),
        treatment_table=parse_treatment_table(obj.get("treatments") or ()),
    )


def parse_treatment_table(entries: Any) -> dict[str, tuple[TreatmentChannelSpec, ...]]:
    """读手册 treatments 里的新写法条目（带 action_ids 与 channels 的）；旧写法条目（无 action_ids）不在这里，照代码原对照走。

    同一个动作名出现在几条新写法条目里时，各条的信号合在一起（按条目次序）。
    """
    table: dict[str, list[TreatmentChannelSpec]] = {}
    for idx, ent in enumerate(entries):
        if not isinstance(ent, dict) or "action_ids" not in ent:
            continue
        aids = ent.get("action_ids")
        chans = ent.get("channels")
        if not isinstance(aids, list) or not all(isinstance(a, str) and a for a in aids):
            raise ValueError(f"treatments[{idx}] ({ent.get('id')!r}): action_ids must be a list of non-empty strings")
        if not isinstance(chans, list) or not chans:
            raise ValueError(f"treatments[{idx}] ({ent.get('id')!r}): channels must be a non-empty list")
        specs: list[TreatmentChannelSpec] = []
        for c in chans:
            if not isinstance(c, dict):
                raise ValueError(f"treatments[{idx}] ({ent.get('id')!r}): each channel must be an object")
            tgt = str(c.get("target"))
            if tgt not in ("etio", "phys", "readout"):
                raise ValueError(f"treatments[{idx}] ({ent.get('id')!r}): channel target must be etio/phys/readout, got {tgt!r}")
            ch = c.get("channel_idx")
            if isinstance(ch, bool) or not isinstance(ch, int) or ch < 0:
                raise ValueError(f"treatments[{idx}] ({ent.get('id')!r}): channel_idx must be an int >= 0, got {ch!r}")
            wf = str(c.get("waveform", "step"))
            if wf not in ("step", "pulse"):
                raise ValueError(f"treatments[{idx}] ({ent.get('id')!r}): waveform must be step/pulse, got {wf!r}")
            dur = float(c.get("pulse_duration_h", 24.0))
            if not math.isfinite(dur) or dur <= 0.0:
                raise ValueError(f"treatments[{idx}] ({ent.get('id')!r}): pulse_duration_h must be finite and > 0")
            specs.append(TreatmentChannelSpec(target=tgt, channel_idx=int(ch), waveform=wf, pulse_duration_h=dur))
        for a in aids:
            table.setdefault(a, []).extend(specs)
    return {a: tuple(v) for a, v in table.items()}


def save_patient_block(pb: PatientBlock, path: Path, *, notes: dict[str, Any] | None = None) -> str:
    payload: dict[str, Any] = {
        "schema_version": "v7_patient_block_v1",
        "n_params": pb.n_params(),
        "write_s0_slots": list(pb.write_s0_slots),
        "h_dim": pb.h_dim,
        "n_host_latents": pb.n_host_latents,
        "s0_net": serialize_mlp(pb.s0_net),
        "h_net": serialize_mlp(pb.h_net),
        "baseline_item_ids": list(pb.baseline_item_ids),
        "baseline_net": serialize_mlp(pb.baseline_net) if pb.baseline_net is not None else None,
    }
    if notes:
        payload["notes"] = notes
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return sha256_file(path)


def load_patient_block(path: Path) -> PatientBlock:
    obj = json.loads(path.read_text(encoding="utf-8"))
    return PatientBlock(
        write_s0_slots=tuple(int(i) for i in obj["write_s0_slots"]),
        h_dim=int(obj["h_dim"]),
        s0_net=deserialize_mlp(obj["s0_net"]),
        h_net=deserialize_mlp(obj["h_net"]),
        baseline_item_ids=tuple(str(i) for i in obj.get("baseline_item_ids", ())),
        baseline_net=(deserialize_mlp(obj["baseline_net"]) if obj.get("baseline_net") is not None else None),
        n_host_latents=int(obj.get("n_host_latents", 1)),
    )


def save_mechanism_block(mb: MechanismBlock, path: Path, *, notes: dict[str, Any] | None = None) -> str:
    payload: dict[str, Any] = {
        "schema_version": "v7_mechanism_block_v1",
        "n_params": mb.n_params(),
        "n_subblocks": len(mb.subblocks),
        "subblocks": [
            {
                "subblock_id": sb.subblock_id,
                "is_feedback": sb.is_feedback,
                "read_slots": list(sb.read_slots),
                "read_lags_h": list(sb.read_lags_h),
                "drive_slots": list(sb.drive_slots),
                "phys_treatment_channels": list(sb.phys_treatment_channels),
                "write_slots": list(sb.write_slots),
                "n_params": sb.n_params(),
                "net": serialize_mlp(sb.net),
            }
            for sb in mb.subblocks
        ],
    }
    if notes:
        payload["notes"] = notes
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return sha256_file(path)


def load_mechanism_block(path: Path) -> MechanismBlock:
    obj = json.loads(path.read_text(encoding="utf-8"))
    sbs = tuple(
        MechanismSubblock(
            subblock_id=str(sb["subblock_id"]),
            read_slots=tuple(int(i) for i in sb["read_slots"]),
            read_lags_h=tuple(float(v) for v in sb["read_lags_h"]),
            drive_slots=tuple(int(i) for i in sb["drive_slots"]),
            phys_treatment_channels=tuple(int(i) for i in sb["phys_treatment_channels"]),
            write_slots=tuple(int(i) for i in sb["write_slots"]),
            net=deserialize_mlp(sb["net"]),
            is_feedback=bool(sb.get("is_feedback", False)),
        )
        for sb in obj["subblocks"]
    )
    return MechanismBlock(subblocks=sbs)


def save_readout_block(rb: ReadoutBlock, path: Path, *, notes: dict[str, Any] | None = None) -> str:
    payload: dict[str, Any] = {
        "schema_version": "v7_readout_block_v1",
        "n_params": rb.n_params(),
        "n_heads": len(rb.heads),
        "heads": {
            iid: {
                "item_id": rh.item_id,
                "kind": rh.kind,
                "read_slots": list(rh.read_slots),
                "read_lags_h": list(rh.read_lags_h),
                "readout_treatment_channels": list(rh.readout_treatment_channels),
                "half_life_h": rh.half_life_h,
                "lag_h": rh.lag_h,
                "n_params": rh.n_params(),
                "net": serialize_mlp(rh.net),
            }
            for iid, rh in sorted(rb.heads.items())
        },
    }
    if notes:
        payload["notes"] = notes
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return sha256_file(path)


def load_readout_block(path: Path) -> ReadoutBlock:
    obj = json.loads(path.read_text(encoding="utf-8"))
    heads: dict[str, ReadoutHead] = {}
    for iid, rh in obj["heads"].items():
        heads[iid] = ReadoutHead(
            item_id=str(rh["item_id"]),
            kind=str(rh["kind"]),
            read_slots=tuple(int(i) for i in rh["read_slots"]),
            read_lags_h=tuple(float(v) for v in rh["read_lags_h"]),
            readout_treatment_channels=tuple(int(i) for i in rh["readout_treatment_channels"]),
            net=deserialize_mlp(rh["net"]),
            half_life_h=float(rh.get("half_life_h", 24.0)),
            lag_h=float(rh.get("lag_h", 0.0)),
        )
    return ReadoutBlock(heads=heads)


def save_disease_block(
    db: DiseaseBlock,
    path: Path,
    *,
    notes: dict[str, Any] | None = None,
    unit_notes: dict[str, Any] | None = None,
) -> str:
    payload: dict[str, Any] = {
        "schema_version": "v7_disease_block_v1",
        "disease_id": db.disease_id,
        "parent_group": db.parent_group,
        "name_ja": db.name_ja,
        "name_en": db.name_en,
        "n_params": db.n_params(),
        "differentials": list(db.differentials),
        "read_global_slots": list(db.read_global_slots),
        "write_drive_slots": list(db.write_drive_slots),
        "tau_z_h": list(db.tau_z_h),
        "etio_treatment_channels": list(db.etio_treatment_channels),
        **({"onset_grid_h": list(db.onset_grid_h)} if db.onset_grid_h is not None else {}),
        "core_net": serialize_mlp(db.core_net),
        "focal_heads": {
            iid: {
                "item_id": fh.item_id,
                "kind": fh.kind,
                "lag_h": fh.lag_h,
                "half_life_h": fh.half_life_h,
                "n_params": fh.n_params(),
                "net": serialize_mlp(fh.net),
            }
            for iid, fh in sorted(db.focal_heads.items())
        },
    }
    if unit_notes:
        payload["unit_notes"] = unit_notes
    if notes:
        payload["notes"] = notes
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return sha256_file(path)


def load_disease_block(path: Path) -> DiseaseBlock:
    obj = json.loads(path.read_text(encoding="utf-8"))
    fheads: dict[str, FocalHead] = {}
    for iid, fh in obj.get("focal_heads", {}).items():
        fheads[iid] = FocalHead(
            item_id=str(fh["item_id"]),
            kind=str(fh["kind"]),
            net=deserialize_mlp(fh["net"]),
            lag_h=float(fh.get("lag_h", 0.0)),
            half_life_h=float(fh.get("half_life_h", 12.0)),
        )
    raw_diffs = obj.get("differentials") or ()
    return DiseaseBlock(
        disease_id=str(obj["disease_id"]),
        parent_group=str(obj["parent_group"]),
        name_ja=str(obj["name_ja"]),
        name_en=str(obj["name_en"]),
        read_global_slots=tuple(int(i) for i in obj["read_global_slots"]),
        write_drive_slots=tuple(int(i) for i in obj["write_drive_slots"]),
        core_net=deserialize_mlp(obj["core_net"]),
        tau_z_h=(float(obj["tau_z_h"][0]), float(obj["tau_z_h"][1])),
        etio_treatment_channels=(int(obj["etio_treatment_channels"][0]), int(obj["etio_treatment_channels"][1])),
        focal_heads=fheads,
        differentials=tuple(str(x) for x in raw_diffs),
        onset_grid_h=(tuple(float(v) for v in obj["onset_grid_h"]) if obj.get("onset_grid_h") is not None else None),
    )


def save_v7_system_and_manifest(
    system: V7System,
    blocks_dir: Path = DEFAULT_BLOCKS_DIR,
    *,
    manual_extra_docs: dict[str, Any] | None = None,
    shared_notes: dict[str, dict[str, Any]] | None = None,
    disease_notes: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    blocks_dir = blocks_dir.resolve()
    root_res = ROOT.resolve()
    blocks_dir.mkdir(parents=True, exist_ok=True)
    sn = shared_notes or {}
    dn = disease_notes or {}

    manual_path = blocks_dir / "state_manual.json"
    pat_path = blocks_dir / "patient_block.json"
    mech_path = blocks_dir / "mechanism_block.json"
    read_path = blocks_dir / "readout_block.json"

    hashes: dict[str, dict[str, Any]] = {
        "state_manual": {
            "path": str(manual_path.relative_to(root_res)).replace("\\", "/"),
            "state_dim": system.manual.state_dim,
            "sha256": save_state_manual(system.manual, manual_path, extra_docs=manual_extra_docs),
        },
        "patient_block": {
            "path": str(pat_path.relative_to(root_res)).replace("\\", "/"),
            "n_params": system.patient_block.n_params(),
            "sha256": save_patient_block(system.patient_block, pat_path, notes=sn.get("patient_block")),
        },
        "mechanism_block": {
            "path": str(mech_path.relative_to(root_res)).replace("\\", "/"),
            "n_params": system.mechanism_block.n_params(),
            "n_subblocks": len(system.mechanism_block.subblocks),
            "sha256": save_mechanism_block(system.mechanism_block, mech_path, notes=sn.get("mechanism_block")),
        },
        "readout_block": {
            "path": str(read_path.relative_to(root_res)).replace("\\", "/"),
            "n_params": system.readout_block.n_params(),
            "n_heads": len(system.readout_block.heads),
            "sha256": save_readout_block(system.readout_block, read_path, notes=sn.get("readout_block")),
        },
    }

    dis_hashes: dict[str, dict[str, Any]] = {}
    for did, db in sorted(system.disease_blocks.items()):
        dp = blocks_dir / "diseases" / f"{did}.json"
        dis_hashes[did] = {
            "path": str(dp.relative_to(root_res)).replace("\\", "/"),
            "name_ja": db.name_ja,
            "name_en": db.name_en,
            "parent_group": db.parent_group,
            "n_params": db.n_params(),
            "sha256": save_disease_block(db, dp, notes=dn.get(did)),
        }

    # 总指纹 = 所有块 sha256 按固定顺序拼接再哈希
    h_all = hashlib.sha256()
    for k in ("state_manual", "patient_block", "mechanism_block", "readout_block"):
        h_all.update(f"{k}:{hashes[k]['sha256']}\n".encode("utf-8"))
    for did in sorted(dis_hashes.keys()):
        h_all.update(f"disease:{did}:{dis_hashes[did]['sha256']}\n".encode("utf-8"))

    manifest = {
        "schema_version": "v7_blocks_manifest_v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bundle_sha256": h_all.hexdigest(),
        "shared_blocks": hashes,
        "disease_blocks": dis_hashes,
    }
    (blocks_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def load_v7_system(
    blocks_dir: Path = DEFAULT_BLOCKS_DIR,
    *,
    disease_ids: Sequence[str] | None = None,
) -> V7System:
    manual = load_state_manual(blocks_dir / "state_manual.json")
    pb = load_patient_block(blocks_dir / "patient_block.json")
    mb = load_mechanism_block(blocks_dir / "mechanism_block.json")
    rb = load_readout_block(blocks_dir / "readout_block.json")
    dis_dir = blocks_dir / "diseases"
    diseases: dict[str, DiseaseBlock] = {}
    if dis_dir.exists():
        for p in sorted(dis_dir.glob("*.json")):
            db = load_disease_block(p)
            if disease_ids is None or db.disease_id in disease_ids:
                diseases[db.disease_id] = db
    return V7System(manual=manual, patient_block=pb, mechanism_block=mb, readout_block=rb, disease_blocks=diseases)


def _rel_path_str(fp: Path, blocks_dir: Path) -> str:
    root_res = ROOT.resolve()
    fp_res = fp.resolve()
    try:
        return str(fp_res.relative_to(root_res)).replace("\\", "/")
    except ValueError:
        try:
            return str(fp_res.relative_to(blocks_dir.resolve())).replace("\\", "/")
        except ValueError:
            return str(fp_res).replace("\\", "/")


def _resolve_manifest_entry_path(rel_str: str, blocks_dir: Path) -> Path:
    p_root = ROOT / rel_str
    if p_root.exists():
        return p_root
    p_local = blocks_dir / rel_str
    if p_local.exists():
        return p_local
    return p_root


def refresh_v7_blocks_manifest(blocks_dir: Path = DEFAULT_BLOCKS_DIR) -> dict[str, Any]:
    """直接从 blocks_dir 磁盘 JSON 读取并反序列化校验全部块，重新计算逐文件 SHA256 与总指纹并写回 manifest.json。
    不改动任何块 JSON 本身，适用于直接编辑 JSON 填数或补充文档字段后的指纹刷新。
    """
    blocks_dir = blocks_dir.resolve()
    manual_path = blocks_dir / "state_manual.json"
    pat_path = blocks_dir / "patient_block.json"
    mech_path = blocks_dir / "mechanism_block.json"
    read_path = blocks_dir / "readout_block.json"

    manual = load_state_manual(manual_path)
    pb = load_patient_block(pat_path)
    mb = load_mechanism_block(mech_path)
    rb = load_readout_block(read_path)

    shared_hashes: dict[str, dict[str, Any]] = {
        "state_manual": {
            "path": _rel_path_str(manual_path, blocks_dir),
            "state_dim": manual.state_dim,
            "sha256": sha256_file(manual_path),
        },
        "patient_block": {
            "path": _rel_path_str(pat_path, blocks_dir),
            "n_params": pb.n_params(),
            "sha256": sha256_file(pat_path),
        },
        "mechanism_block": {
            "path": _rel_path_str(mech_path, blocks_dir),
            "n_params": mb.n_params(),
            "n_subblocks": len(mb.subblocks),
            "sha256": sha256_file(mech_path),
        },
        "readout_block": {
            "path": _rel_path_str(read_path, blocks_dir),
            "n_params": rb.n_params(),
            "n_heads": len(rb.heads),
            "sha256": sha256_file(read_path),
        },
    }

    # 第六步：可选的词表追加（有这个文件才进指纹；没有时总指纹与第五步及以前的算法完全相同）
    voc_path = blocks_dir / "vocab_additions.json"
    if voc_path.exists():
        n_items = len((json.loads(voc_path.read_text(encoding="utf-8")) or {}).get("items") or [])
        shared_hashes["vocab_additions"] = {
            "path": _rel_path_str(voc_path, blocks_dir),
            "n_items": n_items,
            "sha256": sha256_file(voc_path),
        }

    dis_hashes: dict[str, dict[str, Any]] = {}
    dis_dir = blocks_dir / "diseases"
    if dis_dir.exists():
        for dp in sorted(dis_dir.glob("*.json")):
            db = load_disease_block(dp)
            dis_hashes[db.disease_id] = {
                "path": _rel_path_str(dp, blocks_dir),
                "name_ja": db.name_ja,
                "name_en": db.name_en,
                "parent_group": db.parent_group,
                "n_params": db.n_params(),
                "sha256": sha256_file(dp),
            }

    h_all = hashlib.sha256()
    for k in ("state_manual", "patient_block", "mechanism_block", "readout_block"):
        h_all.update(f"{k}:{shared_hashes[k]['sha256']}\n".encode("utf-8"))
    if "vocab_additions" in shared_hashes:
        h_all.update(f"vocab_additions:{shared_hashes['vocab_additions']['sha256']}\n".encode("utf-8"))
    for did in sorted(dis_hashes.keys()):
        h_all.update(f"disease:{did}:{dis_hashes[did]['sha256']}\n".encode("utf-8"))

    manifest = {
        "schema_version": "v7_blocks_manifest_v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bundle_sha256": h_all.hexdigest(),
        "shared_blocks": shared_hashes,
        "disease_blocks": dis_hashes,
    }
    (blocks_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest


def verify_v7_blocks_manifest(blocks_dir: Path = DEFAULT_BLOCKS_DIR) -> tuple[bool, list[str], str]:
    mpath = blocks_dir / "manifest.json"
    if not mpath.exists():
        return False, [f"Missing manifest: {mpath}"], ""
    m = json.loads(mpath.read_text(encoding="utf-8"))
    errs: list[str] = []
    h_all = hashlib.sha256()
    for k in ("state_manual", "patient_block", "mechanism_block", "readout_block"):
        info = m["shared_blocks"][k]
        fp = _resolve_manifest_entry_path(info["path"], blocks_dir)
        actual = sha256_file(fp) if fp.exists() else "MISSING"
        if actual != info["sha256"]:
            errs.append(f"{k}: expected {info['sha256']}, got {actual}")
        h_all.update(f"{k}:{actual}\n".encode("utf-8"))
    voc_info = m["shared_blocks"].get("vocab_additions")
    voc_disk = blocks_dir / "vocab_additions.json"
    if voc_info is not None:
        fp = _resolve_manifest_entry_path(voc_info["path"], blocks_dir)
        actual = sha256_file(fp) if fp.exists() else "MISSING"
        if actual != voc_info["sha256"]:
            errs.append(f"vocab_additions: expected {voc_info['sha256']}, got {actual}")
        h_all.update(f"vocab_additions:{actual}\n".encode("utf-8"))
    elif voc_disk.exists():
        errs.append("vocab_additions.json 在块目录里，但 manifest 没有记它（先 --refresh-manifest）")
    for did in sorted(m["disease_blocks"].keys()):
        info = m["disease_blocks"][did]
        fp = _resolve_manifest_entry_path(info["path"], blocks_dir)
        actual = sha256_file(fp) if fp.exists() else "MISSING"
        if actual != info["sha256"]:
            errs.append(f"disease:{did}: expected {info['sha256']}, got {actual}")
        h_all.update(f"disease:{did}:{actual}\n".encode("utf-8"))
    bundle = h_all.hexdigest()
    if bundle != m["bundle_sha256"]:
        errs.append(f"bundle_sha256 mismatch: expected {m['bundle_sha256']}, got {bundle}")
    return len(errs) == 0, errs, bundle


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeSMed V7 块包指纹刷新与校验工具")
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--refresh-manifest", action="store_true", help="按磁盘 JSON 重新计算并写入 manifest.json")
    ap.add_argument("--verify", action="store_true", help="校验 manifest.json 与磁盘文件指纹一致")
    args = ap.parse_args(argv)

    if not args.refresh_manifest and not args.verify:
        args.verify = True

    if args.refresh_manifest:
        m = refresh_v7_blocks_manifest(args.blocks_dir)
        print(f"[v7.block_io] manifest refreshed: bundle_sha256={m['bundle_sha256']}")
        for k in ("state_manual", "patient_block", "mechanism_block", "readout_block"):
            print(f"  {k:16s} sha256={m['shared_blocks'][k]['sha256'][:16]}...")
        if "vocab_additions" in m["shared_blocks"]:
            print(f"  vocab_additions  sha256={m['shared_blocks']['vocab_additions']['sha256'][:16]}...")
        for did in sorted(m["disease_blocks"].keys()):
            print(f"  disease:{did:24s} sha256={m['disease_blocks'][did]['sha256'][:16]}...")

    if args.verify or args.refresh_manifest:
        ok, errs, bundle = verify_v7_blocks_manifest(args.blocks_dir)
        if not ok:
            print("[v7.block_io] VERIFY FAILED:", file=sys.stderr)
            for e in errs:
                print(f"  - {e}", file=sys.stderr)
            return 2
        print(f"[v7.block_io] VERIFY OK: bundle_sha256={bundle}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
