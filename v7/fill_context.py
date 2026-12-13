"""VeSMed V7 填卡上下文拼装器（第三步任务 D）：固定、确定性、可截断审计的病卡填数上下文。

严格按固定次序拼装 5 段（第 0 段目标卡本身 + 第 1–4 段四样上下文）：
  0. 目标病卡现存 JSON（要填的对象本身，单列最前，注明不算后四样）；
  1. 状态线手册（state_manual.json：24 格定义、治疗表示、各块接口与输入输出排布）；
  2. 共享块现存数值（病人块全部 + 机制块/读数块不属于任何状态格的全局部分）；
  3. 与目标卡读写同格的其他块和卡（机制子块、读数头、其他病卡；仅收重合格数 > 0；
     按重合格数降序、并列按单位名升序；第 4 段会出现的病卡此处仅留「见第 4 段」索引行不重复）；
  4. 目标卡声明的鉴别对象（differentials，按名称升序；尚未成卡的列名字注明「尚未成卡」）。

保证：
- 零时间戳、全部集合先排序、JSON 统一 sort_keys=True + 固定缩进，同一输入两次输出逐字节一致；
- 超出 max_chars 时从末尾往前整单位截断，并在正文末尾与结构化清单里显式写明截去的所有单位。

用法:
  python -m v7.fill_context <card_id> [--blocks-dir v7/blocks] [--max-chars N] [--out path]
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .block_io import DEFAULT_BLOCKS_DIR

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class FillContextSectionManifest:
    section_id: int
    title: str
    included_units: tuple[str, ...]
    truncated_units: tuple[str, ...]


@dataclass(frozen=True)
class FillContext:
    card_id: str
    text: str
    total_chars: int
    max_chars: int | None
    truncated: bool
    sections: tuple[FillContextSectionManifest, ...]
    truncated_units: tuple[str, ...]

    def manifest_dict(self) -> dict[str, Any]:
        return {
            "card_id": self.card_id,
            "total_chars": self.total_chars,
            "max_chars": self.max_chars,
            "truncated": self.truncated,
            "sections": [asdict(s) for s in self.sections],
            "truncated_units": list(self.truncated_units),
        }


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False, separators=(",", ": "))


def _card_slots(card_obj: dict[str, Any]) -> set[int]:
    return {int(x) for x in (card_obj.get("read_global_slots") or ())} | {
        int(x) for x in (card_obj.get("write_drive_slots") or ())
    }


def _subblock_slots(sb_obj: dict[str, Any]) -> set[int]:
    return (
        {int(x) for x in (sb_obj.get("read_slots") or ())}
        | {int(x) for x in (sb_obj.get("drive_slots") or ())}
        | {int(x) for x in (sb_obj.get("write_slots") or ())}
    )


def _readout_head_slots(rh_obj: dict[str, Any]) -> set[int]:
    return {int(x) for x in (rh_obj.get("read_slots") or ())}


def _render_units(
    section_headers: dict[int, str],
    units: list[tuple[int, str, str]],
    footer: str = "",
) -> str:
    parts: list[str] = []
    emitted_sec: set[int] = set()
    for sec_id, _uid, body in units:
        if sec_id not in emitted_sec:
            emitted_sec.add(sec_id)
            parts.append(section_headers[sec_id])
        parts.append(body)
    text = "\n\n".join(parts) + "\n"
    if footer:
        text += footer
    return text


def build_fill_context(
    card_id: str,
    *,
    blocks_dir: Path = DEFAULT_BLOCKS_DIR,
    max_chars: int | None = None,
) -> FillContext:
    """按固定 0 + 1..4 顺序为指定病卡拼装确定性填数上下文与结构化截断清单。"""
    if max_chars is not None and max_chars <= 0:
        raise ValueError(f"max_chars must be positive, got {max_chars}")

    blocks_dir = Path(blocks_dir)
    manual_path = blocks_dir / "state_manual.json"
    patient_path = blocks_dir / "patient_block.json"
    mech_path = blocks_dir / "mechanism_block.json"
    readout_path = blocks_dir / "readout_block.json"
    diseases_dir = blocks_dir / "diseases"
    target_path = diseases_dir / f"{card_id}.json"

    if not target_path.exists():
        raise FileNotFoundError(f"Target disease card JSON not found: {target_path}")

    target_obj = json.loads(target_path.read_text(encoding="utf-8"))
    manual_obj = json.loads(manual_path.read_text(encoding="utf-8"))
    patient_obj = json.loads(patient_path.read_text(encoding="utf-8"))
    mech_obj = json.loads(mech_path.read_text(encoding="utf-8"))
    readout_obj = json.loads(readout_path.read_text(encoding="utf-8"))

    # 加载目录下全部其他病卡
    all_cards: dict[str, dict[str, Any]] = {}
    if diseases_dir.exists():
        for dp in sorted(diseases_dir.glob("*.json")):
            obj = json.loads(dp.read_text(encoding="utf-8"))
            did = str(obj.get("disease_id") or dp.stem)
            all_cards[did] = obj

    target_slots = _card_slots(target_obj)
    diff_ids = sorted({str(x) for x in (target_obj.get("differentials") or ()) if str(x) and str(x) != card_id})
    diff_set = set(diff_ids)

    section_titles: dict[int, str] = {
        0: "第 0 段：当前目标病卡现存数值（要填的对象本身，不算在后四样上下文内）",
        1: "第 1 段：状态线手册（24 格定义、治疗表示、各块接口与输入输出排布）",
        2: "第 2 段：共享块现存数值（病人块全部 + 机制块/读数块不属于任何格的全局部分）",
        3: "第 3 段：与本卡读写同格的其他块和卡（重合格数降序，并列按单位名升序）",
        4: "第 4 段：本卡声明的鉴别对象（differentials，按名称升序）",
    }
    section_headers = {sid: f"## {title}" for sid, title in section_titles.items()}

    units: list[tuple[int, str, str]] = []

    # --- 第 0 段：目标病卡本身 ---
    u0_id = f"target_card:{card_id}"
    u0_body = (
        f"注：本段为待填/待审目标病卡 `{card_id}` 的现存完整数值（目标对象本身，不计入后续第 1–4 段上下文）。\n"
        f"本卡格集合（read_global_slots ∪ write_drive_slots）= `{sorted(target_slots)}`\n"
        f"```json\n{_canonical_json(target_obj)}\n```"
    )
    units.append((0, u0_id, u0_body))

    # --- 第 1 段：手册 ---
    u1_id = "state_manual"
    u1_body = f"```json\n{_canonical_json(manual_obj)}\n```"
    units.append((1, u1_id, u1_body))

    # --- 第 2 段：共享块（病人块全部 + 机制/读数不属于任何格的全局部分）---
    units.append((2, "patient_block", f"### patient_block\n```json\n{_canonical_json(patient_obj)}\n```"))

    global_mech_sbs = sorted(
        [sb for sb in (mech_obj.get("subblocks") or ()) if len(_subblock_slots(sb)) == 0],
        key=lambda sb: str(sb.get("subblock_id", "")),
    )
    global_readout_heads = {
        iid: rh
        for iid, rh in sorted((readout_obj.get("heads") or {}).items())
        if len(_readout_head_slots(rh)) == 0
    }
    if global_mech_sbs or global_readout_heads:
        global_payload: dict[str, Any] = {}
        if global_mech_sbs:
            global_payload["mechanism_global_subblocks"] = global_mech_sbs
        if global_readout_heads:
            global_payload["readout_global_heads"] = global_readout_heads
        units.append(
            (
                2,
                "shared_global_slotless",
                f"### shared_global_slotless\n```json\n{_canonical_json(global_payload)}\n```",
            )
        )
    else:
        units.append(
            (
                2,
                "shared_global_slotless",
                "### shared_global_slotless\n无（机制块全部子块与读数块全部读数头均绑定至具体状态格，按重合度列入第 3 段）。",
            )
        )

    # --- 第 3 段：与本卡读写同格的机制子块、读数头、其他病卡 ---
    overlap_entries: list[tuple[int, str, list[int], str]] = []

    for sb in mech_obj.get("subblocks") or ():
        sid_sb = str(sb["subblock_id"])
        sb_slots = _subblock_slots(sb)
        inter = sorted(sb_slots & target_slots)
        if not inter:
            continue
        uid = f"mechanism_subblock:{sid_sb}"
        body = (
            f"### {uid} (overlap={len(inter)}, shared_slots={inter})\n"
            f"```json\n{_canonical_json(sb)}\n```"
        )
        overlap_entries.append((len(inter), uid, inter, body))

    for iid, rh in sorted((readout_obj.get("heads") or {}).items()):
        rh_slots = _readout_head_slots(rh)
        inter = sorted(rh_slots & target_slots)
        if not inter:
            continue
        uid = f"readout_head:{iid}"
        body = (
            f"### {uid} (overlap={len(inter)}, shared_slots={inter})\n"
            f"```json\n{_canonical_json(rh)}\n```"
        )
        overlap_entries.append((len(inter), uid, inter, body))

    for did, cobj in sorted(all_cards.items()):
        if did == card_id:
            continue
        c_slots = _card_slots(cobj)
        inter = sorted(c_slots & target_slots)
        if not inter:
            continue
        uid = f"disease_card:{did}"
        if did in diff_set:
            body = f"### {uid} (overlap={len(inter)}, shared_slots={inter}) — 见第 4 段"
        else:
            body = (
                f"### {uid} (overlap={len(inter)}, shared_slots={inter})\n"
                f"```json\n{_canonical_json(cobj)}\n```"
            )
        overlap_entries.append((len(inter), uid, inter, body))

    overlap_entries.sort(key=lambda item: (-item[0], item[1]))
    if overlap_entries:
        for _cnt, uid, _inter, body in overlap_entries:
            units.append((3, uid, body))
    else:
        units.append((3, "overlap_none", "无（没有任何其他块或病卡与本卡读写相同状态格）。"))

    # --- 第 4 段：本卡声明的鉴别对象（differentials，按名称升序）---
    if not diff_ids:
        units.append((4, "differentials_none", "无（当前病卡未声明 differentials）。"))
    else:
        for did in diff_ids:
            uid = f"differential:{did}"
            if did in all_cards:
                body = f"### {uid}\n```json\n{_canonical_json(all_cards[did])}\n```"
            else:
                body = f"### {uid} — 尚未成卡（当前目录未找到 `{did}.json`）"
            units.append((4, uid, body))

    # --- 组装与从末尾整单位截断（D4）---
    kept_units = list(units)
    dropped_rev: list[tuple[int, str]] = []

    full_text = _render_units(section_headers, kept_units)
    if max_chars is not None and len(full_text) > max_chars:
        while kept_units:
            sec_d, uid_d, _body_d = kept_units.pop()
            dropped_rev.append((sec_d, uid_d))
            dropped_ordered = [u for _s, u in reversed(dropped_rev)]
            footer = (
                f"\n---\n因字数上限（max_chars={max_chars}）从末尾整单位截去 {len(dropped_ordered)} 个单位："
                f"{', '.join(dropped_ordered)}\n"
            )
            candidate_text = _render_units(section_headers, kept_units, footer=footer) if kept_units else footer.lstrip("\n")
            if len(candidate_text) <= max_chars:
                full_text = candidate_text
                break
        else:
            # 极端情形：max_chars 甚至短于完整截断提示语本身
            dropped_ordered = [u for _s, u in reversed(dropped_rev)]
            short_footer = f"因字数上限（max_chars={max_chars}）截去全部 {len(dropped_ordered)} 个单位：{', '.join(dropped_ordered)}"
            full_text = short_footer[:max_chars]

    dropped_in_doc_order = list(reversed(dropped_rev))
    sec_manifests: list[FillContextSectionManifest] = []
    for sid in (0, 1, 2, 3, 4):
        inc = tuple(uid for s, uid, _b in kept_units if s == sid)
        trc = tuple(uid for s, uid in dropped_in_doc_order if s == sid)
        sec_manifests.append(
            FillContextSectionManifest(
                section_id=sid,
                title=section_titles[sid],
                included_units=inc,
                truncated_units=trc,
            )
        )

    return FillContext(
        card_id=card_id,
        text=full_text,
        total_chars=len(full_text),
        max_chars=max_chars,
        truncated=bool(dropped_in_doc_order),
        sections=tuple(sec_manifests),
        truncated_units=tuple(uid for _s, uid in dropped_in_doc_order),
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="VeSMed V7 病卡填数上下文拼装器（确定性、可截断审计）")
    ap.add_argument("card_id", type=str, help="目标病卡 disease_id（例如 acute_cholangitis）")
    ap.add_argument("--blocks-dir", type=Path, default=DEFAULT_BLOCKS_DIR)
    ap.add_argument("--max-chars", type=int, default=None, help="可选总字数上限；超限时从末尾整单位截断并显式报告")
    ap.add_argument("--out", type=Path, default=None, help="可选正文输出文件路径")
    ap.add_argument("--manifest-out", type=Path, default=None, help="可选结构化清单 JSON 输出路径")
    args = ap.parse_args(argv)

    ctx = build_fill_context(args.card_id, blocks_dir=args.blocks_dir, max_chars=args.max_chars)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(ctx.text, encoding="utf-8")
    else:
        sys.stdout.write(ctx.text)

    if args.manifest_out is not None:
        args.manifest_out.parent.mkdir(parents=True, exist_ok=True)
        args.manifest_out.write_text(
            json.dumps(ctx.manifest_dict(), indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    summary_stream = sys.stderr if args.out is None else sys.stdout
    print(
        f"[v7.fill_context] card={ctx.card_id} chars={ctx.total_chars} "
        f"max_chars={ctx.max_chars} truncated={ctx.truncated} "
        f"n_truncated_units={len(ctx.truncated_units)}",
        file=summary_stream,
    )
    for sm in ctx.sections:
        print(
            f"  sec{sm.section_id}: included={len(sm.included_units)} truncated={len(sm.truncated_units)}",
            file=summary_stream,
        )
    if args.out is not None:
        print(f"  saved: {args.out}", file=summary_stream)
    if args.manifest_out is not None:
        print(f"  manifest: {args.manifest_out}", file=summary_stream)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
