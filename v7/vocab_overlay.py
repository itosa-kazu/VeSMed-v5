"""词表追加（第六步）：块目录里可选的 `vocab_additions.json`，叠在基础词表（v6 加载的 core_vocab + 床旁检验）之上。

- 只许追加：id 或别名与已有的 id / 别名重名一律报错（AGENTS.md「词表修订只能追加条目或别名，不能改已有 id 的含义」）。
- 不存在这个文件时，结果与 `load_v6_vocab()` 完全相同（第五步及以前的块不受影响）。
- 拆旧词（第六步之二）：顶层可选 `splits: {旧 id: [新 id, ...]}`。旧 id 不删（以前的病例还用它、照旧读得进）；
  拆出来的新 id 必须在词表或本文件的 items 里。入口给抽所见那场看的词表里不再列被拆的旧 id。拆成什么由填数那场定，这里只查读得进。
- 这里只查「程序读得了、算得动」：字段齐、种类是 binary / continuous、健康范围是两个有限数且下限 < 上限（对数项两端 > 0）、
  健康人出现率在 (0, 1)。数多大合不合医学一概不管。

用法：
  from v7.vocab_overlay import load_v7_vocab
  vocab = load_v7_vocab(blocks_dir)
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from v6.schema import load_v6_vocab
from vocab.vocab import Item, Vocab

VOCAB_ADDITIONS_NAME = "vocab_additions.json"
_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def additions_path(blocks_dir: Path) -> Path:
    return Path(blocks_dir) / VOCAB_ADDITIONS_NAME


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x))


def check_vocab_additions(raw: Any, base: Vocab) -> list[tuple[str, str]]:
    """返回 [(where, error)]；空 = 读得进。"""
    errs: list[tuple[str, str]] = []
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        return [("", "顶层要是 {\"items\": [...]}")]
    taken = set(base.items) | set(base.alias_to_item) | set(base.flags) | set(base.alias_to_flag)
    for k, it in enumerate(raw["items"]):
        w = f"items[{k}]"
        if not isinstance(it, dict):
            errs.append((w, "每项要是一个对象"))
            continue
        iid = it.get("id")
        w = f"items[{k}]({iid})"
        if not isinstance(iid, str) or not _ID_RE.match(iid):
            errs.append((w, f"id {iid!r} 要是小写英文、数字、下划线"))
            continue
        if iid in taken:
            errs.append((w, f"id {iid!r} 与词表已有的 id 或别名重名（只许追加，不许重写）"))
        for key in ("name_ja", "name_en", "category"):
            if not isinstance(it.get(key), str) or not it.get(key).strip():
                errs.append((w, f"缺 {key}"))
        kind = it.get("kind")
        if kind not in ("binary", "continuous"):
            errs.append((w, f"kind 要是 binary 或 continuous，现在 {kind!r}"))
        elif kind == "continuous":
            hr = it.get("healthy_range")
            if not (isinstance(hr, list) and len(hr) == 2 and all(_finite(x) for x in hr) and float(hr[0]) < float(hr[1])):
                errs.append((w, f"continuous 要有 healthy_range [下限, 上限]（有限数、下限 < 上限），现在 {hr!r}"))
            elif bool(it.get("log_scale", False)) and float(hr[0]) <= 0.0:
                errs.append((w, f"log_scale 为 true 时 healthy_range 两端要 > 0，现在 {hr!r}"))
        else:
            hp = it.get("healthy_prevalence")
            if not (_finite(hp) and 0.0 < float(hp) < 1.0):
                errs.append((w, f"binary 要有 healthy_prevalence（大于 0、小于 1 的数），现在 {hp!r}"))
        aliases = it.get("aliases") or []
        if not isinstance(aliases, list) or not all(isinstance(a, str) for a in aliases):
            errs.append((w, "aliases 要是字符串列表"))
            aliases = []
        for a in aliases:
            if a in taken or a == iid:
                errs.append((w, f"别名 {a!r} 与已有的 id 或别名重名"))
        taken.add(iid)
        taken.update(aliases)
    splits = raw.get("splits")
    if splits is not None:
        new_ids = {it.get("id") for it in raw["items"] if isinstance(it, dict)}
        if not isinstance(splits, dict):
            errs.append(("splits", "splits 要是 {旧 id: [新 id, ...]}"))
        else:
            for old_id, new_list in splits.items():
                w = f"splits[{old_id}]"
                if old_id not in base.items:
                    errs.append((w, f"旧 id {old_id!r} 不在词表里"))
                if not (isinstance(new_list, list) and new_list and all(isinstance(x, str) for x in new_list)):
                    errs.append((w, "要是非空的新 id 列表"))
                    continue
                for x in new_list:
                    if x not in base.items and x not in new_ids:
                        errs.append((w, f"新 id {x!r} 不在词表里，也不在 items 里"))
                    if x == old_id:
                        errs.append((w, f"新 id {x!r} 与旧 id 相同"))
    return errs


def _item_from_raw(raw: dict[str, Any]) -> Item:
    hr = raw.get("healthy_range")
    kind = raw["kind"]
    return Item(
        id=raw["id"],
        name_en=raw["name_en"],
        name_ja=raw["name_ja"],
        category=raw["category"],
        kind=kind,
        unit=raw.get("unit") if kind == "continuous" else None,
        log_scale=bool(raw.get("log_scale", False)) if kind == "continuous" else False,
        healthy_range=(float(hr[0]), float(hr[1])) if (kind == "continuous" and hr) else None,
        healthy_prevalence=float(raw["healthy_prevalence"]) if kind == "binary" else None,
        uln=float(hr[1]) if (kind == "continuous" and hr) else None,
        lln=float(hr[0]) if (kind == "continuous" and hr) else None,
        aliases=tuple(raw.get("aliases") or ()),
        parent=None,
        source="v7_vocab_additions",
    )


def apply_vocab_additions(vocab: Vocab, raw: Any) -> Vocab:
    errs = check_vocab_additions(raw, vocab)
    if errs:
        raise ValueError("; ".join(f"{w}: {e}" for w, e in errs))
    for r in raw["items"]:
        it = _item_from_raw(r)
        vocab.items[it.id] = it
        for a in it.aliases:
            vocab.alias_to_item[a] = it.id
    vocab.v7_splits = {str(k): [str(x) for x in v] for k, v in (raw.get("splits") or {}).items()}  # type: ignore[attr-defined]
    return vocab


def vocab_splits(vocab: Vocab) -> dict[str, list[str]]:
    """被拆的旧 id -> 拆出来的新 id（没有 splits 时为空）。"""
    return dict(getattr(vocab, "v7_splits", {}) or {})


def load_v7_vocab(blocks_dir: Path | None = None) -> Vocab:
    """基础词表 + 块目录里的 vocab_additions.json（有才叠）。"""
    vocab = load_v6_vocab()
    if blocks_dir is None:
        from .block_io import DEFAULT_BLOCKS_DIR

        blocks_dir = DEFAULT_BLOCKS_DIR
    p = additions_path(Path(blocks_dir))
    if p.exists():
        apply_vocab_additions(vocab, json.loads(p.read_text(encoding="utf-8")))
    return vocab
